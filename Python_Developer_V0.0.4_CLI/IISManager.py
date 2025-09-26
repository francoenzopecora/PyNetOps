import os
import sys
import argparse
import json
import time
import tempfile
import shutil
import subprocess
import threading
import webbrowser
import logging
import fnmatch
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Callable, Any
import colorama
from colorama import Fore, Style
import zipfile
import tarfile
import stat
import platform
import hashlib
import re
import queue
import signal
import contextlib
import socket
import requests
import psutil
import ctypes
import datetime
from urllib.parse import urlparse

# Import required classes
from Logger import Logger

class IISManager:
    def _run_powershell_command(self, command: str) -> dict:
        """Runs a PowerShell command and returns its output."""
        try:
            result = subprocess.run(
                ["powershell", "-Command", command],
                capture_output=True,
                text=True,
                timeout=60
            )
            if result.returncode == 0:
                return {'success': True, 'output': result.stdout}
            else:
                return {'success': False, 'error': result.stderr}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    """Comprehensive IIS management with intelligent versioning and automatic rollback"""
    
    def __init__(self, logger: Logger):
        self.logger = logger
        self.iis_root = Path("C:\\inetpub\\wwwroot")
        self._check_iis_availability()
        # Debug: confirm method availability at runtime
        try:
            has_cleanup = hasattr(self, '_cleanup_all_project_versions')
        except Exception:
            pass

    def _check_iis_availability(self) -> bool:
        """Check if IIS is installed and available using multiple detection methods"""
        
        # Método 1: Verificar servicio W3SVC (World Wide Web Publishing Service)
        try:
            result = subprocess.run(
                ["powershell", "-Command", "Get-Service -Name W3SVC -ErrorAction SilentlyContinue | Select-Object Status, DisplayName"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0 and result.stdout.strip():
                self.logger.info("[OK] IIS detectado via servicio W3SVC")
                self._get_iis_version_info()
                return True
        except Exception as e:
            print(f"{Fore.RED}Método 1 falló : .{e}")
        
        # Método 2: Verificar IIS Manager
        try:
            result = subprocess.run(
                ["powershell", "-Command", "Get-Command iisreset -ErrorAction SilentlyContinue"],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                self.logger.info("[OK] IIS detectado via comando iisreset")
                self._get_iis_version_info()
                return True
        except Exception as e:
             print(f"{Fore.RED}Método 2 falló : .{e}")
        
        # Método 3: Verificar módulo WebAdministration de PowerShell
        try:
            result = subprocess.run(
                ["powershell", "-Command", "Import-Module WebAdministration -ErrorAction SilentlyContinue; Get-Module WebAdministration"],
                capture_output=True, text=True, timeout=10
            )
            if "WebAdministration" in result.stdout:
                self.logger.info("[OK] IIS detectado via módulo WebAdministration")
                self._get_iis_version_info()
                return True
        except Exception as e:
            print(f"{Fore.RED}Método 3 falló : .{e}")
        
        # Método 4: Verificar archivos de IIS en System32
        try:
            iis_paths = [
                r"C:\Windows\System32\inetsrv\iisreset.exe",
                r"C:\Windows\System32\inetsrv\w3wp.exe",
                r"C:\Windows\System32\inetsrv\appcmd.exe"
            ]
            
            for path in iis_paths:
                if Path(path).exists():
                    self.logger.info(f"[OK] IIS detectado via archivo: {path}")
                    self._get_iis_version_info()
                    return True
        except Exception as e:
             print(f"{Fore.RED}Método 4 falló : .{e}")
        
        # Método 5: Verificar registro de Windows
        try:
            result = subprocess.run(
                ["powershell", "-Command", "Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\InetStp' -ErrorAction SilentlyContinue | Select-Object MajorVersion, MinorVersion"],
                capture_output=True, text=True, timeout=10
            )
            if "MajorVersion" in result.stdout:
                self.logger.info("[OK] IIS detectado via registro de Windows")
                self._get_iis_version_info()
                return True
        except Exception as e:
             print(f"{Fore.RED}Método 5 falló : .{e}")
        
        # Método 6: Verificar WindowsFeature (método original mejorado)
        try:
            result = subprocess.run(
                ["powershell", "-Command", "Get-WindowsOptionalFeature -Online -FeatureName IIS-WebServerRole -ErrorAction SilentlyContinue | Select-Object State"],
                capture_output=True, text=True, timeout=10
            )
            if "Enabled" in result.stdout:
                self.logger.info("[OK] IIS detectado via Windows Features")
                self._get_iis_version_info()
                return True
        except Exception as e:
             print(f"{Fore.RED}Método 6 falló : .{e}")
        
        # Si todos los métodos fallan
        self.logger.error("[ERROR] IIS no detectado con ningun metodo")
        self.logger.info("[INFO] Metodos de deteccion utilizados:")
        self.logger.info("   1. Servicio W3SVC")
        self.logger.info("   2. Comando iisreset")
        self.logger.info("   3. Módulo WebAdministration")
        self.logger.info("   4. Archivos de sistema IIS")
        self.logger.info("   5. Registro de Windows")
        self.logger.info("   6. Windows Features")
        return False
    
    def _get_iis_version_info(self):
        """Get detailed IIS version information"""
        try:
            # Obtener versión desde el registro
            result = subprocess.run(
                ["powershell", "-Command", """
                $iis = Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\InetStp' -ErrorAction SilentlyContinue
                if ($iis) {
                    Write-Output "IIS Version: $($iis.MajorVersion).$($iis.MinorVersion)"
                    Write-Output "Setup String: $($iis.SetupString)"
                }
                """],
                capture_output=True, text=True, timeout=10
            )
            
            if result.returncode == 0 and result.stdout.strip():
                version_info = result.stdout.strip()
                self.logger.info(f"[INFO] Informacion de IIS: {version_info}")
            
            # Obtener estado del servicio
            service_result = subprocess.run(
                ["powershell", "-Command", "Get-Service W3SVC | Select-Object Status, StartType"],
                capture_output=True, text=True, timeout=10
            )
            
            if service_result.returncode == 0:
                service_info = service_result.stdout.strip()
                self.logger.info(f"[INFO] Estado del servicio W3SVC: {service_info}")
                
        except Exception as e:
             print(f"{Fore.RED}Error obteniendo informacion de la version IIS : .{e}")
    
    def get_project_versions(self, project_name: str) -> List[str]:
        """Get all existing versions of a project"""
        project_dir = self.iis_root / project_name
        if not project_dir.exists():
            return []
        
        versions = []
        for item in project_dir.iterdir():
            if item.is_dir() and item.name.replace('.', '').isdigit():
                versions.append(item.name)
        
        # Sort versions numerically
        versions.sort(key=lambda x: [int(i) for i in x.split('.')])
        return versions
    
    def get_next_version(self, project_name: str) -> str:
        """Generate next version number intelligently"""
        existing_versions = self.get_project_versions(project_name)
        
        if not existing_versions:
            return "1.0"
        
        # Get the latest version and increment
        latest = existing_versions[-1]
        major, minor = map(int, latest.split('.'))
        return f"{major}.{minor + 1}"
    
    def find_available_port(self, start_port: int = 8080) -> int:
        """Find an available port for IIS site"""
        import socket
        
        for port in range(start_port, start_port + 100):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('localhost', port))
                    return port
            except OSError:
                continue
        
        raise Exception("No hay puertos disponibles en el rango 8080-8180")
    
    def set_folder_permissions(self, folder_path: Path) -> bool:
        """Set proper NTFS permissions for IIS"""
        try:
            # PowerShell script to set permissions
            ps_script = f"""
            $path = "{folder_path}"
            $acl = Get-Acl $path
            
            # Add IUSR permissions
            $accessRule = New-Object System.Security.AccessControl.FileSystemAccessRule("IUSR","FullControl","ContainerInherit,ObjectInherit","None","Allow")
            $acl.SetAccessRule($accessRule)
            
            # Add IIS_IUSRS permissions
            $accessRule = New-Object System.Security.AccessControl.FileSystemAccessRule("IIS_IUSRS","FullControl","ContainerInherit,ObjectInherit","None","Allow")
            $acl.SetAccessRule($accessRule)
            
            # Add Everyone permissions
            $accessRule = New-Object System.Security.AccessControl.FileSystemAccessRule("Everyone","ReadAndExecute","ContainerInherit,ObjectInherit","None","Allow")
            $acl.SetAccessRule($accessRule)
            
            Set-Acl -Path $path -AclObject $acl
            Write-Host "Permissions set successfully"
            """
            
            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, timeout=30
            )
            
            if result.returncode == 0:
                self.logger.success(f"✅ Permisos configurados para: {folder_path}")
                return True
            else:
                self.logger.error(f"❌ Error configurando permisos: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"❌ Excepción configurando permisos: {e}")
            return False
    
    def create_application_pool(self, pool_name: str) -> bool:
        """Create and configure IIS Application Pool"""
        try:
            ps_script = f"""
            Import-Module WebAdministration
            
            # Remove existing pool if it exists
            if (Get-IISAppPool -Name "{pool_name}" -ErrorAction SilentlyContinue) {{
                Remove-WebAppPool -Name "{pool_name}"
                Start-Sleep -Seconds 2
            }}
            
            # Create new application pool
            New-WebAppPool -Name "{pool_name}"
            Set-ItemProperty -Path "IIS:\\AppPools\\{pool_name}" -Name processModel.identityType -Value ApplicationPoolIdentity
            Set-ItemProperty -Path "IIS:\\AppPools\\{pool_name}" -Name recycling.periodicRestart.time -Value "00:00:00"
            
            Write-Host "Application Pool created: {pool_name}"
            """
            
            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, timeout=30
            )
            
            if result.returncode == 0:
                self.logger.success(f"✅ Application Pool creado: {pool_name}")
                return True
            else:
                self.logger.error(f"❌ Error creando Application Pool: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"❌ Excepción creando Application Pool: {e}")
            return False
    
    def create_iis_site(self, site_name: str, physical_path: Path, port: int, app_pool: str) -> bool:
        """Create IIS website"""
        try:
            ps_script = f"""
            Import-Module WebAdministration
            
            # Remove existing site if it exists
            if (Get-Website -Name "{site_name}" -ErrorAction SilentlyContinue) {{
                Remove-Website -Name "{site_name}"
                Start-Sleep -Seconds 2
            }}
            
            # Create new website
            New-Website -Name "{site_name}" -PhysicalPath "{physical_path}" -Port {port} -ApplicationPool "{app_pool}"
            
            # Start the website
            Start-Website -Name "{site_name}"
            
            Write-Host "Website created: {site_name} on port {port}"
            """
            
            result = subprocess.run(
                ["powershell", "-Command", ps_script],
                capture_output=True, text=True, timeout=30
            )
            
            if result.returncode == 0:
                self.logger.success(f"[OK] Sitio IIS creado: {site_name} en puerto {port}")
                return True
            else:
                self.logger.error(f"[ERROR] Error creando sitio IIS: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"[ERROR] Excepcion creando sitio IIS: {e}")
            return False
    
    def cleanup_old_app_pools(self, project_name: str, current_version: str) -> bool:
        """Remove old application pools to prevent accumulation"""
        try:
            versions = self.get_project_versions(project_name)
            
            for version in versions:
                if version != current_version:
                    old_pool_name = f"{project_name}-{version}"
                    
                    ps_script = f"""
                    Import-Module WebAdministration
                    if (Get-IISAppPool -Name "{old_pool_name}" -ErrorAction SilentlyContinue) {{
                        Remove-WebAppPool -Name "{old_pool_name}"
                        Write-Host "Removed old app pool: {old_pool_name}"
                    }}
                    """
                    
                    subprocess.run(
                        ["powershell", "-Command", ps_script],
                        capture_output=True, text=True, timeout=15
                    )
            
            self.logger.info(f"🧹 Application Pools antiguos limpiados para {project_name}")
            return True
            
        except Exception as e:
            self.logger.warning(f"⚠️ Error limpiando Application Pools: {e}")
            return False
    
    def get_current_active_version(self, project_name: str) -> str:
        """Get the currently active version of a project from IIS sites"""
        try:
            sites = self.get_iis_sites()
            
            # Find the active (Started) site for this project
            for site in sites:
                site_name = site['name']
                if site['state'] == 'Started' and project_name in site_name:
                    # Extract version from site name like "jbl-mantenimiento-1.0"
                    if '-' in site_name and site_name.split('-')[-1].replace('.', '').isdigit():
                        version = site_name.split('-')[-1]
                        print(f"Found active version {version} for project {project_name}")  
                        return version
            
            # If no active site found, find the most recently stopped site
            stopped_sites = []
            for site in sites:
                site_name = site['name']
                if site['state'] == 'Stopped' and project_name in site_name:
                    if '-' in site_name and site_name.split('-')[-1].replace('.', '').isdigit():
                        version = site_name.split('-')[-1]
                        stopped_sites.append(version)
            
            if stopped_sites:
                # Sort versions and return the highest (most recent)
                stopped_sites.sort(key=lambda v: [int(x) for x in v.split('.')])
                latest_stopped = stopped_sites[-1]
                print(f"No active site found, using latest stopped site version: {latest_stopped}")
                return latest_stopped
            
            # Last resort: check filesystem
            versions = self.get_project_versions(project_name)
            if versions:
                latest_version = versions[0]  # Use first (oldest) as current if all stopped
                print(f"No IIS sites found, using oldest filesystem version as current: {latest_version}")
                return latest_version
            
            return "1.0"  # Default fallback
            
        except Exception as e:
            self.logger.error(f"Error getting current active version: {e}")
            return "1.0"  # Default fallback
    
    def get_iis_sites(self) -> List[Dict[str, str]]:
        """Get list of IIS sites with their details"""
        try:
            # Use the exact command that works in PowerShell
            ps_command = """
            Import-Module WebAdministration
            Get-ChildItem IIS:\\Sites | ForEach-Object {
                $name = $_.Name
                $state = $_.State
                $port = 'N/A'
                if ($_.Bindings.Collection) {
                    $httpBinding = $_.Bindings.Collection | Where-Object {$_.protocol -eq 'http'} | Select-Object -First 1
                    if ($httpBinding) {
                        $port = $httpBinding.bindingInformation.Split(':')[1]
                    }
                }
                Write-Output "$name|$state|$port"
            }
            """
            
            result = subprocess.run(
                ['powershell', '-Command', ps_command],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            sites = []
            if result.returncode == 0 and result.stdout.strip():
                # Debug: Log raw output
                for line in result.stdout.strip().split('\n'):
                    line = line.strip()
                    
                    if line and '|' in line:
                        parts = line.split('|')
                        
                        if len(parts) >= 3:
                            site_info = {
                                'name': parts[0].strip(),
                                'state': parts[1].strip(),
                                'port': parts[2].strip()
                            }
                            sites.append(site_info)
            else:
                self.logger.warning(f"⚠️ PowerShell command failed. Return code: {result.returncode}")
                self.logger.warning(f"⚠️ STDOUT: '{result.stdout}'")
                self.logger.warning(f"⚠️ STDERR: '{result.stderr}'")
            
            if not sites:
                self.logger.warning("⚠️ No se encontraron sitios IIS o error en el comando")
                
            return sites
                
        except Exception as e:
            self.logger.error(f"❌ Error listando sitios IIS: {e}")
            return []
    
    def _parse_sites_text_fallback(self, output: str) -> List[Dict[str, str]]:
        """Fallback text parsing for IIS sites when JSON fails"""
        try:
            # Simple text-based parsing as fallback
            ps_simple = """
            Import-Module WebAdministration
            Get-Website | ForEach-Object {
                $port = ($_.Bindings.Collection | Where-Object {$_.protocol -eq 'http'} | Select-Object -First 1).bindingInformation.Split(':')[1]
                if (!$port) { $port = 'N/A' }
                Write-Host "$($_.Name)|$($_.State)|$port"
            }
            """
            
            result = subprocess.run(
                ['powershell', '-Command', ps_simple],
                capture_output=True,
                text=True,
                timeout=30
            )
            
            sites = []
            if result.returncode == 0:
                for line in result.stdout.strip().split('\n'):
                    if '|' in line:
                        parts = line.strip().split('|')
                        if len(parts) >= 3:
                            sites.append({
                                'name': parts[0],
                                'state': parts[1],
                                'port': parts[2]
                            })
            
            return sites
        except:
            return []
    
    def _check_admin_privileges(self) -> bool:
        """Check if running with administrator privileges"""
        try:
            return ctypes.windll.shell32.IsUserAnAdmin()
        except:
            return False
    
    def _elevate_privileges(self) -> bool:
        """Automatically restart the application with administrator privileges"""
        try:
            if self._check_admin_privileges():
                return True
                
            self.logger.info("🔐 Elevando permisos de administrador...")
            
            # Get current script path and arguments
            script_path = os.path.abspath(sys.argv[0])
            args = ' '.join(sys.argv[1:]) if len(sys.argv) > 1 else ''
            
            # Create PowerShell command to run as administrator
            ps_command = f"Start-Process -FilePath 'python' -ArgumentList '\"{script_path}\" {args}' -Verb RunAs -Wait"
            
            # Execute elevation
            result = subprocess.run(
                ['powershell', '-Command', ps_command],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                self.logger.success("✅ Aplicación reiniciada con permisos de administrador")
                sys.exit(0)  # Exit current process since elevated version is running
            else:
                self.logger.error(f"❌ Error al elevar permisos: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"❌ Error durante elevación de permisos: {e}")
            return False
    
    def _show_admin_warning(self, operation: str = "IIS deployment"):
        """Show warning when admin privileges are needed"""
        self.logger.warning(f"[ALERTA] {operation} requiere permisos de administrador")
        self.logger.info("[INFO] Para resolver este problema:")
        self.logger.info("  1. Cierra esta aplicacion")
        self.logger.info("  2. Haz clic derecho en PowerShell o CMD")
        self.logger.info("  3. Selecciona 'Ejecutar como administrador'")
        self.logger.info("  4. Vuelve a ejecutar el comando")
        self.logger.info("[INFO] Alternativamente, ejecuta desde un IDE con permisos elevados")
    
    def deploy_to_iis(self, project_name: str, source_path: Path, version: str = None) -> dict:
        """Deploy project to IIS with intelligent versioning"""
        try:
            # Check admin privileges first and auto-elevate if needed
            if not self._check_admin_privileges():
                self.logger.warning("⚠️ Se requieren permisos de administrador para deployment IIS")
                if not self._elevate_privileges():
                    self._show_admin_warning("Deployment IIS")
                    return {'success': False, 'error': 'Se requieren permisos de administrador para deployment IIS'}
                # If we reach here, elevation failed, so return error
                return {'success': False, 'error': 'No se pudieron obtener permisos de administrador'}
            
            # Generate version if not provided
            if not version:
                version = self.get_next_version(project_name)
            
            # Create deployment paths
            project_dir = self.iis_root / project_name
            version_dir = project_dir / version
            
            # Create directories with admin check
            try:
                version_dir.mkdir(parents=True, exist_ok=True)
            except PermissionError as e:
                self._show_admin_warning("Creacion de directorios IIS")
                raise Exception(f"Error de permisos creando directorio: {e}")
            
            # Copy files
            self.logger.info(f"📂 Copiando archivos a: {version_dir}")
            shutil.copytree(source_path, version_dir, dirs_exist_ok=True)
            
            # Set permissions
            if not self.set_folder_permissions(version_dir):
                raise Exception("Error configurando permisos")
            
            # Check for existing sites of the same project to reuse port
            existing_port = self._get_existing_project_port(project_name)
            if existing_port:
                port = existing_port
                self.logger.info(f"🔄 Reutilizando puerto {port} del proyecto existente")
            else:
                port = self.find_available_port()
                self.logger.info(f"🆕 Usando nuevo puerto {port}")
            
            # Create application pool and site
            app_pool_name = f"{project_name}-{version}"
            site_name = f"{project_name}-{version}"
            
            # Cleanup old version before creating new one
            self._cleanup_old_iis_version(project_name, version)
            
            if not self.create_application_pool(app_pool_name):
                raise Exception("Error creando Application Pool")
            
            if not self.create_iis_site(site_name, version_dir, port, app_pool_name):
                raise Exception("Error creando sitio IIS")
            
            return {
                'success': True,
                'project_name': project_name,
                'version': version,
                'path': str(version_dir),
                'port': port,
                'url': f"http://localhost:{port}",
                'site_name': site_name,
                'app_pool': app_pool_name
            }
            
        except Exception as e:
            self.logger.error(f"[ERROR] Error en deploy IIS: {e}")
            return {'success': False, 'error': str(e)}
    
    def rollback_to_version(self, project_name: str, target_version: str) -> dict:
        """Rollback to a previous version with comprehensive IIS site management"""
        try:
            self.logger.info(f"🔄 Iniciando rollback de {project_name} a versión {target_version}")
            
            # Check admin privileges first and auto-elevate if needed
            if not self._check_admin_privileges():
                self.logger.warning("⚠️ Se requieren permisos de administrador para rollback IIS")
                if not self._elevate_privileges():
                    self._show_admin_warning("Rollback IIS")
                    return {'success': False, 'error': 'Se requieren permisos de administrador para rollback IIS'}
                # If we reach here, elevation failed, so return error
                return {'success': False, 'error': 'No se pudieron obtener permisos de administrador'}
            
            # Verify target version exists
            versions = self.get_project_versions(project_name)
            if target_version not in versions:
                raise Exception(f"Versión {target_version} no encontrada en filesystem")
            
            version_dir = self.iis_root / project_name / target_version
            if not version_dir.exists():
                raise Exception(f"Directorio de versión {version_dir} no existe")
            
            # Get current active version from IIS (not filesystem)
            current_active_version = self.get_current_active_version(project_name)
            
            if current_active_version == target_version:
                self.logger.info(f"✅ Ya estás en la versión {target_version}")
                return {
                    'success': True, 
                    'message': 'Ya en la versión solicitada',
                    'project_name': project_name,
                    'version': target_version,
                    'path': str(version_dir),
                    'url': f"http://localhost:8080",
                    'app_pool': f"{project_name}-{target_version}"
                }
            
            # Step 1: Remove ALL existing sites and pools for this project
            self.logger.info(f"🧹 Eliminando todas las versiones existentes de {project_name}")
            cleanup = getattr(self, '_cleanup_all_project_versions', None)
            if callable(cleanup):
                cleanup(project_name)
            else:
                self.logger.warning("⚠️ _cleanup_all_project_versions no disponible, usando limpieza básica")
                self._cleanup_all_project_versions_basic(project_name)
            
            # Step 2: Find available port (prefer existing project port or 8080)
            existing_port = self._get_existing_project_port(project_name)
            if existing_port:
                target_port = existing_port
                self.logger.info(f"🔄 Reutilizando puerto {target_port} del proyecto")
            else:
                target_port = 8080
                sites = self.get_iis_sites()
                used_ports = [int(site['port']) for site in sites if site['port'].isdigit()]
                if target_port in used_ports:
                    target_port = self.find_available_port()
                self.logger.info(f"🆕 Usando puerto {target_port}")
            
            # Step 3: Create the selected version (only this one will exist)
            target_site = f"{project_name}-{target_version}"
            target_pool = f"{project_name}-{target_version}"
            
            self.logger.info(f"🚀 Creando única versión activa: {target_site}")
            
            # Create application pool
            self.logger.info(f"🔧 Creando Application Pool: {target_pool}")
            if not self.create_application_pool(target_pool):
                self.logger.warning(f"⚠️ Problema creando pool, intentando con PowerShell...")
            
            # Create IIS site
            self.logger.info(f"🌐 Creando sitio IIS: {target_site}")
            if not self.create_iis_site(target_site, version_dir, target_port, target_pool):
                self.logger.warning(f"⚠️ Problema creando sitio, forzando con PowerShell...")
                
                # Force creation with PowerShell
                ps_force_create = f"""
                Import-Module WebAdministration
                try {{
                    # Create app pool if not exists
                    if (!(Get-IISAppPool -Name "{target_pool}" -ErrorAction SilentlyContinue)) {{
                        New-WebAppPool -Name "{target_pool}"
                        Set-ItemProperty -Path "IIS:\\AppPools\\{target_pool}" -Name processModel.identityType -Value ApplicationPoolIdentity
                    }}
                    
                    # Create website
                    New-Website -Name "{target_site}" -PhysicalPath "{version_dir}" -Port {target_port} -ApplicationPool "{target_pool}"
                    Start-Website -Name "{target_site}"
                    Write-Host "SUCCESS_CREATED"
                }} catch {{
                    Write-Host "ERROR: $($_.Exception.Message)"
                }}
                """
                
                result = subprocess.run(
                    ["powershell", "-Command", ps_force_create],
                    capture_output=True, text=True, timeout=30
                )
                
                if "SUCCESS_CREATED" not in result.stdout:
                    raise Exception(f"No se pudo crear el sitio {target_site}: {result.stdout}")
                
                self.logger.success(f"✅ Sitio {target_site} creado con PowerShell")
            
            # Step 4: Verify the rollback was successful
            self.logger.info("🔍 Verificando rollback...")
            sites_after = self.get_iis_sites()
            
            # Check that only the target site exists and is running, with retries
            new_site_started = False
            actual_port = target_port
            for i in range(5): # Retry up to 5 times
                sites_after = self.get_iis_sites()
                for site in sites_after:
                    if site['name'] == target_site and site['state'] == 'Started':
                        new_site_started = True
                        actual_port = site['port']
                        self.logger.success(f"✅ Única versión activa: {target_site} en puerto {actual_port} (intento {i+1})")
                        break
                if new_site_started:
                    break
                self.logger.info(f"Reintentando verificación en 1 segundo... ({i+1}/5)")
                time.sleep(1)
            
            if not new_site_started:
                raise Exception(f"No se pudo activar el sitio {target_site} para completar el rollback")
            
            self.logger.success(f"✅ Rollback completado exitosamente a versión {target_version}")
            
            return {
                'success': True,
                'project_name': project_name,
                'version': target_version,
                'path': str(version_dir),
                'port': actual_port,
                'url': f"http://localhost:{actual_port}",
                'site_name': target_site,
                'app_pool': target_pool
            }
            
        except Exception as e:
            self.logger.error(f"❌ Error en rollback: {e}")
            import traceback
            traceback.print_exc()
            return {'success': False, 'error': str(e)}
    
    def validate_deployment(self, deployment_info: dict) -> bool:
        """Validate deployment post-deploy"""
        try:
            path = Path(deployment_info.get('path', ''))
            url = deployment_info.get('url', '')
            
            # Check if files exist
            if not path.exists():
                self.logger.error("❌ La carpeta de deployment no existe")
                return False
            
            # Check for Bootstrap CSS (specific requirement)
            bootstrap_css = path / "wwwroot" / "lib" / "bootstrap" / "dist" / "css" / "bootstrap.min.css"
            if bootstrap_css.exists():
                self.logger.success("✅ Bootstrap CSS encontrado")
            else:
                self.logger.warning("⚠️ Bootstrap CSS no encontrado")
            
            # Test HTTP response
            try:
                import requests
                response = requests.get(url, timeout=10)
                if response.status_code == 200:
                    self.logger.success(f"✅ Sitio responde correctamente: {url}")
                    return True
                else:
                    self.logger.warning(f"⚠️ Sitio responde con código: {response.status_code}")
                    return False
            except requests.RequestException as e:
                self.logger.warning(f"⚠️ Error probando URL: {e}")
                return False
                
        except Exception as e:
            self.logger.error(f"❌ Error validando deployment: {e}")
            return False

    def _get_existing_project_port(self, project_name: str) -> int:
        """Get port from existing IIS sites of the same project"""
        try:
            sites = self.get_iis_sites()
            for site in sites:
                if project_name in site['name'] and site['port'].isdigit():
                    print(f"Encontrado puerto existente {site['port']} para proyecto {project_name}")
                    return int(site['port'])
            return None
        except Exception as e:
            print(f"{Fore.RED}Error obteniendo puerto existente: {e}")
            return None

    def _cleanup_all_project_versions_basic(self, project_name: str):
        """Basic cleanup method that removes all versions of a project from IIS.
        This method removes sites and application pools for all versions of the specified project.
        """
        try:
            self.logger.info(f"🧹 Iniciando limpieza básica para proyecto: {project_name}")
            
            # Get all IIS sites
            sites = self.get_iis_sites()
            if not sites:
                self.logger.warning("No se encontraron sitios IIS")
                return
            
            # Find and remove all sites that match the project pattern
            removed_sites = []
            for site in sites:
                site_name = site.get('name', '')
                # Check if site belongs to this project (matches pattern: project-name-version)
                if site_name.startswith(f"{project_name}-") and site_name != project_name:
                    try:
                        # Remove the site
                        cmd = f'Remove-IISSite -Name "{site_name}" -Confirm:$false'
                        result = self._run_powershell_command(cmd)
                        if result['success']:
                            removed_sites.append(site_name)
                            self.logger.success(f"✅ Sitio removido: {site_name}")
                        else:
                            self.logger.warning(f"⚠️ No se pudo remover sitio {site_name}: {result.get('error', 'Error desconocido')}")
                    except Exception as e:
                        self.logger.warning(f"⚠️ Error al remover sitio {site_name}: {e}")
            
            # Remove application pools for removed sites
            for site_name in removed_sites:
                self.logger.info(f"Esperando 2 segundos antes de remover el pool de aplicación {site_name}...")
                time.sleep(2) # Wait for IIS to release handles
                try:
                    # Try to remove the application pool with the same name
                    cmd = f'Remove-IISAppPool -Name "{site_name}" -Confirm:$false'
                    result = self._run_powershell_command(cmd)
                    if result['success']:
                        self.logger.success(f"✅ Pool de aplicación removido: {site_name}")
                    else:
                        self.logger.warning(f"⚠️ No se pudo remover el pool de aplicación {site_name}: {result.get('error', 'Error desconocido')}")
                except Exception as e:
                    self.logger.warning(f"⚠️ Error al remover pool {site_name}: {e}")
            
            if removed_sites:
                self.logger.success(f"🧹 Limpieza completada. Sitios removidos: {len(removed_sites)}")
            else:
                self.logger.info("🧹 No se encontraron sitios para limpiar")
                
        except Exception as e:
            self.logger.warning(f"⚠️ Error durante limpieza básica: {e}")

    def _cleanup_old_iis_version(self, project_name: str, current_version: str):
        """Remove old IIS sites and pools for the same project, keeping files"""
        try:
            sites = self.get_iis_sites()
            for site in sites:
                site_name = site['name']
                # Check if it's the same project but different version
                if project_name in site_name and site_name != f"{project_name}-{current_version}":
                    # Extract version from site name
                    if '-' in site_name:
                        old_version = site_name.split('-')[-1]
                        if old_version != current_version:
                            self.logger.info(f"🧹 Eliminando sitio IIS anterior: {site_name}")
                            
                            # Stop and remove site
                            ps_remove_site = f"""
                            Import-Module WebAdministration
                            if (Get-Website -Name "{site_name}" -ErrorAction SilentlyContinue) {{
                                Stop-Website -Name "{site_name}" -ErrorAction SilentlyContinue
                                Remove-Website -Name "{site_name}" -ErrorAction SilentlyContinue
                                Write-Host "Sitio {site_name} eliminado"
                            }}
                            """
                            
                            subprocess.run(
                                ["powershell", "-Command", ps_remove_site],
                                capture_output=True, text=True, timeout=30
                            )
                            
                            # Remove application pool
                            old_pool = f"{project_name}-{old_version}"
                            ps_remove_pool = f"""
                            Import-Module WebAdministration
                            if (Get-IISAppPool -Name "{old_pool}" -ErrorAction SilentlyContinue) {{
                                Stop-WebAppPool -Name "{old_pool}" -ErrorAction SilentlyContinue
                                Remove-WebAppPool -Name "{old_pool}" -ErrorAction SilentlyContinue
                                Write-Host "Pool {old_pool} eliminado"
                            }}
                            """
                            
                            subprocess.run(
                                ["powershell", "-Command", ps_remove_pool],
                                capture_output=True, text=True, timeout=30
                            )
                            
                            self.logger.info(f"✅ Limpieza completada para versión anterior {old_version}")
                            
        except Exception as e:
            self.logger.warning(f"⚠️ Error durante limpieza de versiones anteriores: {e}")

    def _cleanup_all_project_versions(self, project_name: str):
        """Remove ALL IIS sites and pools for a project, keeping only filesystem files"""
        try:
            self.logger.info(f"🧹 Eliminando TODAS las versiones IIS de {project_name}")
            
            # Get all current sites
            sites = self.get_iis_sites()
            
            # Find all sites and pools for this project
            project_sites = []
            project_pools = []
            
            for site in sites:
                site_name = site['name']
                if project_name in site_name and '-' in site_name:
                    # Extract version from site name
                    version = site_name.split('-')[-1]
                    if version.replace('.', '').isdigit():  # Valid version format
                        project_sites.append(site_name)
                        project_pools.append(f"{project_name}-{version}")
            
            # Remove all sites
            for site_name in project_sites:
                self.logger.info(f"🗑️ Eliminando sitio: {site_name}")
                ps_remove_site = f"""
                Import-Module WebAdministration
                if (Get-Website -Name "{site_name}" -ErrorAction SilentlyContinue) {{
                    Stop-Website -Name "{site_name}" -ErrorAction SilentlyContinue
                    Remove-Website -Name "{site_name}" -ErrorAction SilentlyContinue
                    Write-Host "Sitio {site_name} eliminado"
                }}
                """
                
                subprocess.run(
                    ["powershell", "-Command", ps_remove_site],
                    capture_output=True, text=True, timeout=30
                )
            
            # Remove all pools
            for pool_name in project_pools:
                self.logger.info(f"🗑️ Eliminando pool: {pool_name}")
                ps_remove_pool = f"""
                Import-Module WebAdministration
                if (Get-IISAppPool -Name "{pool_name}" -ErrorAction SilentlyContinue) {{
                    Stop-WebAppPool -Name "{pool_name}" -ErrorAction SilentlyContinue
                    Remove-WebAppPool -Name "{pool_name}" -ErrorAction SilentlyContinue
                    Write-Host "Pool {pool_name} eliminado"
                }}
                """
                
                subprocess.run(
                    ["powershell", "-Command", ps_remove_pool],
                    capture_output=True, text=True, timeout=30
                )
            
            self.logger.success(f"✅ Eliminadas {len(project_sites)} sitios y {len(project_pools)} pools de {project_name}")
            
        except Exception as e:
            self.logger.warning(f"⚠️ Error durante limpieza completa: {e}")
