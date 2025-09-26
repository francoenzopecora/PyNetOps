#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Wizard System Manager - Handles system diagnostics and maintenance tasks
Extracted from monolithic WizardManager.py
"""

import os
import sys
import tempfile
import glob
import shutil
import subprocess
import platform
import socket
import re
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple
import colorama
from colorama import Fore, Style

from UnifiedLogger import get_logger


class WizardSystemManager:
    """Manages system diagnostics, cleanup, and maintenance tasks"""
    
    def __init__(self):
        self.logger = get_logger("wizard_system_manager")
    
    def run_enhanced_system_status(self):
        """Execute diagnostic commands and show .NET, MSBuild and PowerShell system status"""
        print(f"{Fore.CYAN}🔍 Información general del entorno .NET:{Style.RESET_ALL}")
        print(self._run_cmd(["dotnet", "--info"]))

        print(f"\n{Fore.CYAN}📦 SDKs de .NET instalados:{Style.RESET_ALL}")
        print(self._run_cmd(["dotnet", "--list-sdks"]))

        print(f"\n{Fore.CYAN}🧬 Runtimes de .NET instalados:{Style.RESET_ALL}")
        print(self._run_cmd(["dotnet", "--list-runtimes"]))

        print(f"\n{Fore.CYAN}🆗 Versión actual del SDK en uso:{Style.RESET_ALL}")
        print(self._run_cmd(["dotnet", "--version"]))

        print(f"\n{Fore.CYAN}🔄 Actualizaciones disponibles para SDKs y runtimes:{Style.RESET_ALL}")
        print(self._run_cmd(["dotnet", "sdk", "check"]))

        print(f"\n{Fore.CYAN}🛠️ MSBuild instalado (PowerShell):{Style.RESET_ALL}")
        print(self._run_cmd(["powershell", "-Command", "Get-Command msbuild"]))

        print(f"\n{Fore.CYAN}📍 Ruta típica de MSBuild VS2022:{Style.RESET_ALL}")
        msbuild_path = r'C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe'
        print(self._run_cmd([msbuild_path, "-version"]))

        print(f"\n{Fore.CYAN}🧠 Módulos PowerShell instalados (PowerShellGet):{Style.RESET_ALL}")
        print(self._run_cmd(["powershell", "-Command", "Get-InstalledModule"]))

        print(f"\n{Fore.CYAN}📚 Módulos disponibles en el sistema:{Style.RESET_ALL}")
        print(self._run_cmd(["powershell", "-Command", "Get-Module -ListAvailable"]))

        print(f"\n{Fore.CYAN}🧪 Versión de PowerShell:{Style.RESET_ALL}")
        print(self._run_cmd(["powershell", "-Command", "$PSVersionTable.PSVersion"]))

        print(f"\n{Fore.CYAN}🏛️ Versiones de .NET Framework instaladas (legacy):{Style.RESET_ALL}")
        netfx_cmd = (
            "Get-ChildItem 'HKLM:\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP' -Recurse | "
            "Get-ItemProperty -Name Version -EA 0 | "
            "Where { $_.PSChildName -match '^(?!S)\\p{L}' } | "
            "Select PSChildName, Version"
        )
        print(self._run_cmd(["powershell", "-Command", netfx_cmd]))

        # Analyze results and create summary
        self._display_system_summary()
    
    def _display_system_summary(self):
        """Display system analysis summary"""
        print(f"\n{Fore.CYAN}📊 RESUMEN DEL SISTEMA:{Style.RESET_ALL}")
        
        # Check .NET SDK
        dotnet_version = self._run_cmd(["dotnet", "--version"])
        sdks = self._run_cmd(["dotnet", "--list-sdks"])
        runtimes = self._run_cmd(["dotnet", "--list-runtimes"])
        
        if "Error" in dotnet_version:
            print(f"{Fore.RED}❌ .NET SDK: No instalado{Style.RESET_ALL}")
            print(f"  📥 Instalar desde: https://dotnet.microsoft.com/download")
        else:
            print(f"{Fore.GREEN}✅ .NET SDK v{dotnet_version}{Style.RESET_ALL}")
            if sdks:
                print(f"  📦 SDKs instalados: {sdks.count(chr(10)) + 1}")
            if runtimes:
                print(f"  🏃 Runtimes instalados: {runtimes.count(chr(10)) + 1}")
        
        # Check MSBuild
        msbuild_result = self._run_cmd(["powershell", "-Command", "Get-Command msbuild"])
        if "Error" in msbuild_result or not msbuild_result:
            print(f"{Fore.RED}❌ MSBuild: No instalado{Style.RESET_ALL}")
            print(f"  📥 Instalar Visual Studio Build Tools desde:")
            print(f"     https://visualstudio.microsoft.com/visual-cpp-build-tools/")
        else:
            print(f"{Fore.GREEN}✅ MSBuild: Instalado{Style.RESET_ALL}")
            msbuild_version = self._run_cmd([r'C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe', "-version"])
            if not "Error" in msbuild_version:
                print(f"  🔨 Versión: {msbuild_version.splitlines()[0]}")
        
        # Check PowerShell
        ps_version = self._run_cmd(["powershell", "-Command", "$PSVersionTable.PSVersion"])
        if "Error" in ps_version:
            print(f"{Fore.RED}❌ PowerShell: Error al detectar versión{Style.RESET_ALL}")
            print(f"  📥 Actualizar PowerShell desde:")
            print(f"     https://github.com/PowerShell/PowerShell/releases")
        else:
            print(f"{Fore.GREEN}✅ PowerShell: {ps_version.splitlines()[0]}{Style.RESET_ALL}")
        
        # Check .NET Framework (Windows only)
        if platform.system().lower() == 'windows':
            framework_result = self._run_cmd(["powershell", "-Command", 
                "Get-ChildItem 'HKLM:\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP' -Recurse | " +
                "Get-ItemProperty -Name Version -EA 0 | Where { $_.PSChildName -match '^(?!S)\\p{L}' } | " +
                "Select PSChildName, Version"])
            
            if not "Error" in framework_result and framework_result.strip():
                print(f"{Fore.GREEN}✅ .NET Framework: Instalado{Style.RESET_ALL}")
                latest_version = None
                for line in framework_result.splitlines():
                    if 'v4.' in line.lower():
                        latest_version = line
                if latest_version:
                    print(f"  📦 Versión más reciente: {latest_version.strip()}")
            else:
                print(f"{Fore.YELLOW}[WARNING] .NET Framework: No detectado{Style.RESET_ALL}")
                print(f"  📥 Instalar desde: https://dotnet.microsoft.com/download/dotnet-framework")
        
        self._display_recommendations(dotnet_version, msbuild_result)
    
    def _display_recommendations(self, dotnet_version: str, msbuild_result: str):
        """Display system recommendations"""
        print(f"\n{Fore.YELLOW}💡 RECOMENDACIONES:{Style.RESET_ALL}")
        if "Error" in dotnet_version or "Error" in msbuild_result:
            print("• Instala las herramientas faltantes usando los enlaces proporcionados")
            print("• Después de instalar, reinicia tu terminal")
            print("• Vuelve a ejecutar este diagnóstico para verificar la instalación")
        else:
            print("• Tu sistema tiene todas las herramientas necesarias instaladas")
            print("• Mantén tus herramientas actualizadas para mejor compatibilidad")
    
    def cleanup_temp_files(self) -> int:
        """Clean temporary files and directories, especially those starting with 'deploy'"""
        temp_dirs = [
            tempfile.gettempdir(),
            os.path.join(os.getcwd(), 'temp'),
            os.path.join(os.getcwd(), 'tmp')
        ]
        
        # Updated patterns to include folders starting with "deploy"
        patterns = ['deployer_*', 'deploy*', '*.tmp', '*.temp', '.deploy_*']
        cleaned_count = 0
        cleaned_size = 0
        
        print(f"{Fore.CYAN}🔍 Buscando en directorios temporales:{Style.RESET_ALL}")
        for temp_dir in temp_dirs:
            if os.path.exists(temp_dir):
                print(f"  📁 {temp_dir}")
        
        for temp_dir in temp_dirs:
            if os.path.exists(temp_dir):
                for pattern in patterns:
                    matches = glob.glob(os.path.join(temp_dir, pattern))
                    for file_path in matches:
                        try:
                            # Calculate size before deletion
                            if os.path.isfile(file_path):
                                size = os.path.getsize(file_path)
                                os.remove(file_path)
                                cleaned_size += size
                                cleaned_count += 1
                                print(f"  🗑️ Eliminado archivo: {os.path.basename(file_path)} ({self._format_size(size)})")
                            elif os.path.isdir(file_path):
                                size = self._get_dir_size(file_path)
                                shutil.rmtree(file_path)
                                cleaned_size += size
                                cleaned_count += 1
                                print(f"  🗑️ Eliminado directorio: {os.path.basename(file_path)} ({self._format_size(size)})")
                        except Exception as e:
                            print(f"  ❌ Error eliminando {file_path}: {e}")
        
        print(f"\n{Fore.GREEN}✅ Limpieza completada:{Style.RESET_ALL}")
        print(f"  📊 Archivos/directorios eliminados: {cleaned_count}")
        print(f"  💾 Espacio liberado: {self._format_size(cleaned_size)}")
        
        return cleaned_count
    
    def validate_json_config(self, file_path: Path) -> Tuple[bool, Optional[Dict[str, Any]]]:
        """Validate and show information about a JSON configuration file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            print(f"{Fore.GREEN}✅ Archivo JSON válido: {file_path.name}{Style.RESET_ALL}")
            
            # Show basic configuration info
            if 'name' in config_data:
                print(f"  📝 Nombre: {config_data['name']}")
            
            if 'repo' in config_data:
                print(f"  📦 Repositorio: {config_data['repo']}")
                print(f"  🌿 Rama: {config_data.get('branch', 'main')}")
            elif 'local_source_path' in config_data:
                print(f"  📁 Fuente local: {config_data['local_source_path']}")
            
            if 'build_tool' in config_data:
                print(f"  🔨 Herramienta: {config_data['build_tool']}")
            
            if 'deploy_target' in config_data:
                target = config_data['deploy_target']
                if target.get('tipo') == 'local':
                    print(f"  📂 Destino: {target.get('ruta', 'N/A')}")
                elif target.get('tipo') == 'remote':
                    print(f"  🌐 Remoto: {target.get('usuario')}@{target.get('host')}:{target.get('ruta')}")
            
            # Describe what this config would do
            action_description = self._describe_config_action(config_data)
            print(f"  🎯 Acción: {action_description}")
            
            return True, config_data
            
        except json.JSONDecodeError as e:
            print(f"\n{Fore.RED}❌ Error de formato JSON: {e}{Style.RESET_ALL}")
            return False, None
        except FileNotFoundError:
            print(f"\n{Fore.RED}❌ Archivo no encontrado: {file_path}{Style.RESET_ALL}")
            return False, None
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error al leer el archivo: {e}{Style.RESET_ALL}")
            return False, None
    
    def find_available_port(self, start_port: int = 8080, end_port: int = 8180) -> int:
        """Find an available port in the specified range"""
        for port in range(start_port, end_port + 1):
            if self.is_port_available(port):
                return port
        
        return 8080  # Fallback
    
    def is_port_available(self, port: int) -> bool:
        """Check if a port is available"""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('localhost', port))
                return True
        except OSError:
            return False
        except:
            return True  # Assume available if check fails
    
    def validate_version_format(self, version: str) -> bool:
        """Validate version format (e.g., 1.0, 1.2.3)"""
        pattern = r'^\d+(\.\d+)*$'
        return bool(re.match(pattern, version))
    
    def increment_version(self, version: str) -> str:
        """Increment version number"""
        try:
            parts = version.split('.')
            if len(parts) >= 2:
                # Increment minor version
                parts[-1] = str(int(parts[-1]) + 1)
            else:
                # Add minor version
                parts.append('1')
            return '.'.join(parts)
        except:
            return "1.0"  # Fallback
    
    def _run_cmd(self, cmd: List[str], shell: bool = False) -> str:
        """Run a command and return its output"""
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, shell=shell, timeout=20)
            return result.stdout.strip() if result.returncode == 0 else result.stderr.strip()
        except Exception as e:
            return f"Error: {e}"
    
    def _format_size(self, size_bytes: int) -> str:
        """Format size in bytes to human readable format"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"
    
    def _get_dir_size(self, path: str) -> int:
        """Get total size of directory"""
        total_size = 0
        try:
            for dirpath, dirnames, filenames in os.walk(path):
                for filename in filenames:
                    filepath = os.path.join(dirpath, filename)
                    try:
                        total_size += os.path.getsize(filepath)
                    except (OSError, FileNotFoundError):
                        pass
        except:
            pass
        return total_size
    
    def _describe_config_action(self, config_data: Dict[str, Any]) -> str:
        """Describe what a specific configuration would do"""
        actions = []
        
        # Source action
        if 'repo' in config_data:
            actions.append(f"Clonar {config_data['repo']}")
        elif 'local_source_path' in config_data:
            actions.append(f"Usar fuente local")
        
        # Build action
        build_tool = config_data.get('build_tool', 'dotnet')
        actions.append(f"Build con {build_tool}")
        
        # Deploy action
        if 'deploy_target' in config_data:
            target = config_data['deploy_target']
            if target.get('tipo') == 'local':
                actions.append(f"Deploy local")
            elif target.get('tipo') == 'remote':
                actions.append(f"Deploy remoto")
            elif target.get('tipo') == 'iis':
                actions.append(f"Deploy IIS")
        
        return " → ".join(actions)
