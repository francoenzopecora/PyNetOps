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

# Import Logger class
from Logger import Logger

class BuildManager:
    """Enhanced BuildManager with comprehensive dotnet CLI and MSBuild support"""
    
    def __init__(self, logger: Logger):
        self.logger = logger
        self.dotnet_available = self._check_dotnet_availability()
        self.msbuild_available = self._check_msbuild_availability()
    
    def _check_dotnet_availability(self) -> bool:
        """Check if dotnet CLI is available"""
        try:
            result = subprocess.run(["dotnet", "--version"], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                self.logger.info(f"dotnet CLI disponible: {result.stdout.strip()}")
                return True
        except Exception:
            pass
        self.logger.warning("dotnet CLI no está disponible")
        return False
    
    def _check_msbuild_availability(self) -> bool:
        """Check if MSBuild is available with multiple detection methods"""
        # Método 1: Comando directo msbuild
        try:
            result = subprocess.run(["msbuild", "/version"], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                self.logger.info("MSBuild disponible (comando directo)")
                return True
        except Exception:
            pass
        
        # Método 2: MSBuild incluido con .NET SDK
        try:
            result = subprocess.run(["dotnet", "msbuild", "/version"], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                self.logger.info("MSBuild disponible (via dotnet)")
                return True
        except Exception:
            pass
        
        # Método 3: Buscar en rutas comunes de Visual Studio
        import os
        vs_paths = [
            r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files\Microsoft Visual Studio\2022\Professional\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files (x86)\Microsoft Visual Studio\2019\BuildTools\MSBuild\Current\Bin\MSBuild.exe"
        ]
        
        for path in vs_paths:
            if os.path.exists(path):
                try:
                    result = subprocess.run([path, "/version"], capture_output=True, text=True, timeout=10)
                    if result.returncode == 0:
                        self.logger.info(f"MSBuild encontrado en: {path}")
                        return True
                except Exception:
                    continue
        
        self.logger.warning("MSBuild no está disponible")
        return False
    
    def detect_build_tool(self, project_path: str) -> str:
        """Auto-detect the best build tool for the project"""
        project_path = Path(project_path)
        
        # Check for SDK-style projects (prefer dotnet)
        if self._is_sdk_style_project(project_path):
            return "dotnet" if self.dotnet_available else "msbuild"
        
        # Check for .NET Framework projects (prefer MSBuild)
        if self._is_framework_project(project_path):
            return "msbuild" if self.msbuild_available else "dotnet"
        
        # Default preference
        return "dotnet" if self.dotnet_available else "msbuild"
    
    def _is_sdk_style_project(self, project_path: Path) -> bool:
        """Check if project uses SDK-style format"""
        if project_path.is_file() and project_path.suffix == '.sln':
            project_path = project_path.parent
        
        for csproj in project_path.rglob("*.csproj"):
            try:
                content = csproj.read_text(encoding='utf-8')
                if '<Project Sdk=' in content:
                    return True
            except Exception:
                continue
        return False
    
    def _is_framework_project(self, project_path: Path) -> bool:
        """Check if project targets .NET Framework"""
        if project_path.is_file() and project_path.suffix == '.sln':
            project_path = project_path.parent
        
        for csproj in project_path.rglob("*.csproj"):
            try:
                content = csproj.read_text(encoding='utf-8')
                if '<TargetFrameworkVersion>' in content or 'net4' in content.lower():
                    return True
            except Exception:
                continue
        return False

    def build_solutions(self, source_path: str, config: 'DeployConfig', stop_check_callback: Callable[[], bool]) -> Optional[List[str]]:
        """Build solutions using the enhanced build system"""
        # Handle case where config.sln_files might be None
        configured_slns = getattr(config, 'sln_files', None) or []
        sln_files = [Path(source_path) / sln for sln in configured_slns]
        
        # Auto-detect solution files if none specified, with better recursive search
        if not sln_files or not any(sln.exists() for sln in sln_files):
            self.logger.info("🔍 Buscando archivos .sln recursivamente...")
            sln_files = []
            for root, dirs, files in os.walk(source_path):
                for file in files:
                    if file.endswith('.sln'):
                        sln_path = Path(os.path.join(root, file))
                        self.logger.info(f"📁 Encontrado: {sln_path.relative_to(source_path)}")
                        sln_files.append(sln_path)
            
            if not sln_files:
                self.logger.error("No se encontraron archivos de solución (.sln)")
                return None
            
            if len(sln_files) > 1:
                self.logger.info(f"📋 {len(sln_files)} soluciones encontradas. Usando la primera: {sln_files[0].name}")
        
        # Procesar cada solución y acumular directorios de salida
        all_output_dirs = []
        successful_builds = 0
        
        for i, sln_path in enumerate(sln_files, 1):
            if not sln_path.exists():
                self.logger.error(f"No se encontró el archivo de solución: {sln_path}")
                continue

            self.logger.info(f"🔨 Procesando solución {i}/{len(sln_files)}: {sln_path.name}")

            # Normalizar desde config.build_config si está disponible
            bc = getattr(config, 'build_config', {}) or {}
            
            # Manejar auto-detección de herramienta de build
            build_tool = bc.get('tool', 'auto')
            if build_tool == 'auto':
                build_tool = self.detect_build_tool(str(sln_path))
                self.logger.info(f"🤖 Auto-detección: usando {build_tool}")
            
            command = bc.get('command', 'build')
            configuration = bc.get('configuration', 'Release')
            
            # Crear build_config a pasar a los ejecutores
            build_config = {
                'tool': build_tool,
                'command': command,
                'configuration': configuration,
                'clean': bool(bc.get('clean', True)),
                'incremental_build': bool(bc.get('incremental_build', False)),
                'run_tests': bool(bc.get('run_tests', False))
            }
            
            success = False
            if build_tool == "dotnet":
                success = self._execute_dotnet_command(sln_path, command, build_config, stop_check_callback)
            elif build_tool == "msbuild":
                success = self._execute_msbuild_command(sln_path, command, build_config, stop_check_callback)
            
            if success:
                successful_builds += 1
                # Recopilar directorios de salida de esta solución
                if hasattr(self, '_last_output_dirs') and self._last_output_dirs:
                    all_output_dirs.extend(self._last_output_dirs)
                    self._last_output_dirs = []
            else:
                # Si falla pero hay directorios de salida, continuar
                if hasattr(self, '_last_output_dirs') and self._last_output_dirs:
                    self.logger.warning(f"⚠️ Solución {sln_path.name} reportó fallo, pero se detectaron directorios de salida. Continuando.")
                    all_output_dirs.extend(self._last_output_dirs)
                    self._last_output_dirs = []
                    successful_builds += 1
                else:
                    self.logger.warning(f"⚠️ Falló el build de {sln_path.name}, continuando con siguiente solución...")
        
        # Verificar si al menos una solución fue exitosa
        if successful_builds == 0:
            self.logger.error("❌ Todas las soluciones fallaron en el build")
            return None
        
        self.logger.success(f"✅ {successful_builds}/{len(sln_files)} soluciones procesadas exitosamente")

        # Retornar directorios acumulados de todas las soluciones
        if all_output_dirs:
            self.logger.success(f"✅ Directorios de salida recopilados: {len(all_output_dirs)} directorios")
            for i, output_dir in enumerate(all_output_dirs, 1):
                self.logger.info(f"  {i}. {output_dir}")
            return all_output_dirs
        
        # Fallback: Find all output directories (legacy method)
        output_dirs = self._find_all_output_directories(source_path)
        if not output_dirs:
            self.logger.warning("No se encontraron directorios de salida específicos. Usando directorio fuente.")
            # Fallback to source directory if no specific output dirs found
            return [source_path]
        
        self.logger.success(f"Directorios de salida encontrados: {len(output_dirs)} directorios")
        for i, output_dir in enumerate(output_dirs, 1):
            self.logger.info(f"  {i}. {output_dir}")
        return output_dirs
    
    def _should_exclude_file(self, file_path: Path, exclude_patterns: List[str]) -> bool:
        """Check if file should be excluded based on patterns"""
        import fnmatch
        
        file_name = file_path.name
        file_str = str(file_path)
        
        for pattern in exclude_patterns:
            if fnmatch.fnmatch(file_name, pattern) or fnmatch.fnmatch(file_str, pattern):
                return True
            # Check if any parent directory matches the pattern
            for parent in file_path.parents:
                if fnmatch.fnmatch(parent.name, pattern):
                    return True
        return False
    
    def _extract_project_name_from_deployment(self, deployment_details: Dict = None) -> str:
        """Extract project name from deployment details for folder creation"""
        if not deployment_details:
            return ""
        
        # Try to get from .sln files first
        sln_files = deployment_details.get('sln_files', [])
        if sln_files:
            sln_path = Path(sln_files[0])
            return sln_path.stem
        
        # Try to get from repository URL
        repo_url = deployment_details.get('repo', '')
        if repo_url:
            return self._extract_project_name_from_github_url(repo_url)
        
        # Try to get from config name
        config_name = deployment_details.get('config_name', '')
        if config_name:
            return config_name
        
        return ""
    
    def _extract_project_name_from_github_url(self, github_url: str) -> str:
        """Extract project name from GitHub URL"""
        try:
            # Handle different GitHub URL formats
            # git@github.com:user/repo.git -> repo
            # https://github.com/user/repo.git -> repo
            # https://github.com/user/repo -> repo
            
            if '@github.com:' in github_url:
                # SSH format: git@github.com:user/repo.git
                repo_part = github_url.split('@github.com:')[1]
            elif 'github.com/' in github_url:
                # HTTPS format: https://github.com/user/repo.git
                repo_part = github_url.split('github.com/')[1]
            else:
                return ""
            
            # Remove .git extension if present
            if repo_part.endswith('.git'):
                repo_part = repo_part[:-4]
            
            # Extract repository name (last part after /)
            if '/' in repo_part:
                return repo_part.split('/')[-1]
            
            return repo_part
        except:
            return ""
    
    def cleanup_temp_directories(self):
        """Limpia todas las carpetas temporales del deployer"""
        temp_dir = tempfile.gettempdir()
        try:
            for item in os.listdir(temp_dir):
                if item.startswith('deployer_'):
                    path = os.path.join(temp_dir, item)
                    if os.path.isdir(path):
                        self.logger.info(f"🧹 Limpiando directorio temporal: {path}")
                        shutil.rmtree(path, ignore_errors=True)
        except Exception as e:
            self.logger.error(f"Error limpiando directorios temporales: {e}")

    def _execute_dotnet_command(self, sln_path: Path, command: str, build_config: dict, stop_check_callback: Callable[[], bool]) -> bool:
        """Execute dotnet CLI commands with enhanced support for large builds"""
        configuration = build_config.get('configuration', 'Release')
        start_time = time.time()
        
        # FORCE PUBLISH for ASP.NET Core projects to ensure wwwroot is included
        if command == 'build':
            self.logger.warning("⚠️ Cambiando 'dotnet build' a 'dotnet publish' para incluir archivos estáticos")
            command = 'publish'
        
        # Initialize output directories list
        if not hasattr(self, '_last_output_dirs'):
            self._last_output_dirs = []
        else:
            # Clear previous output directories
            self._last_output_dirs = []
        
        # Registrar manejador de señales para CTRL+C
        def signal_handler(signum, frame):
            self.logger.warning("\n⚠️ CTRL+C detectado - Limpiando y saliendo...")
            if 'process' in locals():
                process.terminate()
            self.cleanup_temp_directories()
            sys.exit(1)
        
        # Registrar el manejador para SIGINT (CTRL+C)
        signal.signal(signal.SIGINT, signal_handler)
        
        try:
            # 1. Check for LibMan dependencies and restore if needed
            self._restore_libman_if_needed(sln_path)
            
            # 2. Restore NuGet packages first
            if command in ['build', 'publish']:
                self.logger.info(f"🔄 Restaurando paquetes NuGet para {sln_path.name}...")
                restore_cmd = ["dotnet", "restore", str(sln_path), "--verbosity", "minimal"]
                if not self._run_command_with_timeout(restore_cmd, "Restore de paquetes", stop_check_callback, timeout=300):
                    self.logger.error("❌ Falló la restauración de paquetes")
                    return False
                self.logger.success("✅ Restore completado")

            # 3. Clean if requested
            if build_config.get('clean', True) and command != 'clean':
                self.logger.info(f"🧹 Limpiando solución {sln_path.name}...")
                if not self._run_command_with_timeout(["dotnet", "clean", str(sln_path)], "Limpieza", stop_check_callback, timeout=120):
                    self.logger.error("❌ Falló la limpieza")
                    return False
                self.logger.success("✅ Limpieza completada")

            # 4. Find web projects instead of using solution file
            web_projects = self._find_web_projects(sln_path.parent)
            
            if not web_projects:
                self.logger.error(f"❌ No se encontraron proyectos web (.csproj) en la ruta: {sln_path.parent}")
                return False

            # 4. Process each web project found
            all_success = True
            for project_path in web_projects:
                self.logger.info(f"▶️ Publicando proyecto web: {project_path.name}")
                import tempfile
                output_dir = os.path.join(tempfile.gettempdir(), f"deployer_{project_path.stem}_{int(time.time())}")
                os.makedirs(output_dir, exist_ok=True)
                
                cmd = ["dotnet", "publish", str(project_path), "-c", configuration]
                cmd.extend([
                    "--verbosity", "minimal",
                    "--nologo",
                    "--no-restore",
                    "-o", output_dir
                ])
                
                # Add publish-specific parameters from config
                if build_config.get('self_contained'):
                    cmd.extend(["--self-contained", "true"])
                elif 'self_contained' in build_config:
                    cmd.extend(["--self-contained", "false"])
                
                if build_config.get('runtime'):
                    cmd.extend(["-r", build_config['runtime']])
                
                if build_config.get('framework'):
                    cmd.extend(["-f", build_config['framework']])

                if self._run_command_with_timeout(cmd, f"dotnet publish para {project_path.name}", stop_check_callback, timeout=1800):
                    self.logger.success(f"✅ Publicación de {project_path.name} completada en: {output_dir}")
                    self._last_output_dirs.append(output_dir)

                    # --- DEBUG: List published files ---
                    print(f"--- Contenido de {output_dir} ---")
                    try:
                        for root, _, files in os.walk(output_dir):
                            for name in files:
                                print(os.path.join(root, name).replace(output_dir, ""))
                    except Exception as e:
                        print(f"No se pudo listar el contenido: {e}")
                    print("-------------------------------------")
                    # --- END DEBUG ---

                else:
                    self.logger.error(f"❌ Falló la publicación para {project_path.name}")
                    all_success = False
                    break # Stop on first failure
            
            return all_success
        
        except Exception as e:
            self.logger.error(f"❌ Error ejecutando dotnet {command}: {e}")
            return False
        finally:
            # Restore original signal handler
            signal.signal(signal.SIGINT, signal.SIG_DFL)
    
    def _find_web_projects(self, sln_path: Path) -> List[Path]:
        """Find ASP.NET Core web projects in the solution"""
        try:
            sln_dir = sln_path.parent if sln_path.is_file() else sln_path
            web_projects = []
            
            # Look for .csproj files that are web projects
            for csproj_file in sln_dir.rglob("*.csproj"):
                try:
                    content = csproj_file.read_text(encoding='utf-8')
                    # Check for web project indicators
                    web_indicators = [
                        'Microsoft.AspNetCore.App',
                        'Microsoft.NET.Sdk.Web',
                        '<Project Sdk="Microsoft.NET.Sdk.Web">',
                        'AspNetCore',
                        'wwwroot'
                    ]
                    
                    if any(indicator in content for indicator in web_indicators):
                        web_projects.append(csproj_file)
                        self.logger.info(f"🌐 Proyecto web detectado: {csproj_file.name}")
                        
                except Exception as e:
                    print(f"{Fore.RED}Error leyendo {csproj_file}: {e}")
                    continue
            
            return web_projects
            
        except Exception as e:
            self.logger.error(f"Error buscando proyectos web: {e}")
            return []
    
    def _restore_libman_if_needed(self, sln_path: Path) -> bool:
        """Check for LibMan configuration and restore client-side libraries"""
        try:
            # Look for libman.json in project directories
            sln_dir = sln_path.parent if sln_path.is_file() else sln_path
            
            libman_files = list(sln_dir.rglob("libman.json"))
            if not libman_files:
                self.logger.info("ℹ️ No se encontraron archivos libman.json")
                return True
            
            self.logger.info(f"📦 Encontrados {len(libman_files)} archivos libman.json")
            
            for libman_file in libman_files:
                project_dir = libman_file.parent
                self.logger.info(f"🔄 Restaurando LibMan en: {project_dir}")
                
                # Try libman restore
                cmd = ["libman", "restore"]
                try:
                    result = subprocess.run(
                        cmd, 
                        cwd=str(project_dir),
                        capture_output=True, 
                        text=True, 
                        timeout=120
                    )
                    
                    if result.returncode == 0:
                        self.logger.success(f"✅ LibMan restore completado en {project_dir}")
                    else:
                        self.logger.warning(f"⚠️ LibMan restore falló en {project_dir}: {result.stderr}")
                        # Try alternative: dotnet tool run libman restore
                        alt_cmd = ["dotnet", "tool", "run", "libman", "restore"]
                        alt_result = subprocess.run(
                            alt_cmd,
                            cwd=str(project_dir),
                            capture_output=True,
                            text=True,
                            timeout=120
                        )
                        if alt_result.returncode == 0:
                            self.logger.success(f"✅ LibMan restore completado (dotnet tool) en {project_dir}")
                        else:
                            self.logger.error(f"❌ LibMan restore falló completamente en {project_dir}")
                            
                except subprocess.TimeoutExpired:
                    self.logger.error(f"⏰ Timeout en LibMan restore para {project_dir}")
                except FileNotFoundError:
                    self.logger.warning("⚠️ LibMan CLI no encontrado, saltando restore de client libraries")
                    break
                    
            return True
            
        except Exception as e:
            self.logger.error(f"❌ Error en LibMan restore: {e}")
            return False
    
    def _run_command_with_timeout(self, cmd: List[str], description: str, stop_check_callback: Callable[[], bool], timeout: int = 600) -> bool:
        """Execute command with timeout using subprocess.run to avoid deadlocks"""
        self.logger.info(f"{description} - Comando: {' '.join(cmd)}")
        
        try:
            start_time = time.time()
            
            # Use subprocess.run with timeout and UTF-8 encoding to avoid Unicode errors
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=os.getcwd(),
                encoding='utf-8',
                errors='replace'  # Replace invalid characters instead of failing
            )
            
            elapsed = time.time() - start_time
            
            if result.returncode == 0:
                self.logger.success(f"✅ {description} completado en {elapsed:.2f}s")
                if result.stdout and result.stdout.strip():
                    # Only show relevant output
                    lines = result.stdout.strip().split('\n')
                    relevant_lines = [line for line in lines if any(keyword in line.lower() 
                                    for keyword in ['error', 'warning', 'failed', 'success', 'completed', 'published'])]
                    if relevant_lines:
                        for line in relevant_lines[-10:]:  # Show last 10 relevant lines
                            self.logger.info(f"  {line}")
                return True
            else:
                self.logger.error(f"❌ {description} falló (código: {result.returncode})")
                if result.stderr and result.stderr.strip():
                    self.logger.error(f"Error: {result.stderr.strip()}")
                if result.stdout and result.stdout.strip():
                    self.logger.info(f"Salida: {result.stdout.strip()}")
                return False
                
        except subprocess.TimeoutExpired:
            self.logger.error(f"⏰ Timeout ({timeout}s) ejecutando: {' '.join(cmd)}")
            return False
        except UnicodeDecodeError as e:
            self.logger.error(f"❌ Error de codificación Unicode: {e}")
            self.logger.error(f"🔍 DEBUG - Comando: {' '.join(cmd)}")
            return False
        except Exception as e:
            self.logger.error(f"❌ Error ejecutando '{' '.join(cmd)}': {e}")
            self.logger.error(f"🔍 DEBUG - Tipo de error: {type(e).__name__}")
            import traceback
            self.logger.error(f"🔍 DEBUG - Traceback: {traceback.format_exc()}")
            return False

    def _execute_msbuild_command(self, sln_path: Path, command: str, build_config: dict, stop_check_callback: Callable[[], bool]) -> bool:
        """Execute MSBuild commands with full parameter support"""
        configuration = build_config.get('configuration', 'Release')
        platform = build_config.get('platform', 'Any CPU')
        
        # Clean if requested
        if build_config.get('clean', True) and command.lower() != 'clean':
            clean_cmd = ["msbuild", str(sln_path), "/t:Clean", f"/p:Configuration={configuration}", f"/p:Platform={platform}"]
            if not self._run_command(clean_cmd, "Limpiando solución...", stop_check_callback):
                return False
        
        # Base MSBuild command
        cmd = ["msbuild", str(sln_path)]
        
        # Add target based on command
        if command.lower() == 'build':
            cmd.append("/t:Build")
        elif command.lower() == 'rebuild':
            cmd.append("/t:Rebuild")
        elif command.lower() == 'clean':
            cmd.append("/t:Clean")
        elif command.lower() == 'publish':
            cmd.append("/t:Publish")
        elif command.lower() == 'restore':
            cmd.append("/t:Restore")
        elif command.lower() == 'package':
            cmd.append("/t:Package")
        else:
            self.logger.error(f"Comando MSBuild no soportado: {command}")
            return False
        
        # Add standard properties
        cmd.extend([
            f"/p:Configuration={configuration}",
            f"/p:Platform={platform}"
        ])
        
        # Add output directory if specified
        if build_config.get('output'):
            cmd.append(f"/p:OutputPath={build_config['output']}")
        
        # Add additional MSBuild properties
        if build_config.get('verbosity'):
            cmd.append(f"/v:{build_config['verbosity']}")
        
        return self._run_command(cmd, f"Ejecutando MSBuild {command}...", stop_check_callback)

    def build_dotnet_advanced(self, sln_path: str, command: str, configuration: str = "Release", 
                          output_path: str = None, runtime_id: str = None, 
                          self_contained: bool = False, framework: str = None) -> bool:
        """Advanced dotnet build with all parameters"""
        build_config = {
            'configuration': configuration,
            'output': output_path,
            'runtime': runtime_id,
            'self_contained': self_contained,
            'framework': framework
        }
        return self._execute_dotnet_command(Path(sln_path), command, build_config, lambda: False)

    def build_msbuild_advanced(self, sln_path: str, command: str, configuration: str = "Release", 
                           platform: str = "Any CPU", output_path: str = None) -> bool:
        """Advanced MSBuild with all parameters"""
        build_config = {
            'configuration': configuration,
            'platform': platform,
            'output': output_path
        }
        return self._execute_msbuild_command(Path(sln_path), command, build_config, lambda: False)

    def _run_command(self, cmd: List[str], description: str, stop_check_callback: Callable[[], bool]) -> bool:
        """Execute command with enhanced error handling and logging"""
        self.logger.info(f"{description} - Comando: {' '.join(cmd)}")
        
        def ctrl_c_handler(signum, frame):
            if 'process' in locals():
                self.logger.warning("\n⚠️ CTRL+C detectado - Cancelando operación...")
                process.terminate()
                time.sleep(1)  # Give process time to terminate gracefully
                if process.poll() is None:  # If still running
                    process.kill()  # Force kill if needed
            raise KeyboardInterrupt
        
        # Set up CTRL+C handler
        original_handler = signal.signal(signal.SIGINT, ctrl_c_handler)
        
        try:
            process = subprocess.Popen(
                cmd, 
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE, 
                text=True, 
                encoding='utf-8',
                errors='replace',
                cwd=os.getcwd()
            )
            
            stdout_lines = []
            stderr_lines = []
            
            while process.poll() is None:
                if stop_check_callback():
                    process.terminate()
                    self.logger.warning(f"\n⚠️ Proceso '{' '.join(cmd)}' cancelado por el usuario.")
                    return False
                try:
                    time.sleep(0.1)
                except KeyboardInterrupt:
                    process.terminate()
                    self.logger.warning("\n⚠️ Operación cancelada por el usuario (CTRL+C)")
                    return False
            
            stdout, stderr = process.communicate()
            
            if process.returncode == 0:
                self.logger.success(f"Comando '{' '.join(cmd)}' completado con éxito.")
                if stdout.strip():
                    self.logger.info(f"Salida: {stdout.strip()}")
                return True
            else:
                self.logger.error(f"Error en comando '{' '.join(cmd)}' (código: {process.returncode})")
                if stderr.strip():
                    self.logger.error(f"Error: {stderr.strip()}")
                if stdout.strip():
                    self.logger.info(f"Salida: {stdout.strip()}")
                return False
                
        except Exception as e:
            self.logger.error(f"Excepción ejecutando '{' '.join(cmd)}': {e}")
            return False

    def _find_all_output_directories(self, root_dir: str) -> List[str]:
        """Find ALL output directories - ENHANCED with better detection"""
        output_dirs = set()
        root_path = Path(root_dir)
        
        self.logger.info(f"🔍 Buscando directorios de salida en: {root_dir}")
        
        # Find bin directories
        bin_dirs_found = 0
        for bin_dir in root_path.rglob("bin"):
            bin_dirs_found += 1
            self.logger.info(f"📁 Encontrado directorio bin: {bin_dir}")
            
            # Add Release directories
            release_dir = bin_dir / "Release"
            if release_dir.exists() and any(release_dir.iterdir()):
                framework_dirs = [d for d in release_dir.iterdir() if d.is_dir() and d.name.startswith('net')]
                if framework_dirs:
                    for fw_dir in framework_dirs:
                        self.logger.info(f"  ✓ Release framework: {fw_dir}")
                        output_dirs.add(str(fw_dir))
                else:
                    self.logger.info(f"  ✓ Release: {release_dir}")
                    output_dirs.add(str(release_dir))
            
            # Add Debug directories if no Release found
            debug_dir = bin_dir / "Debug"
            if debug_dir.exists() and any(debug_dir.iterdir()):
                framework_dirs = [d for d in debug_dir.iterdir() if d.is_dir() and d.name.startswith('net')]
                if framework_dirs:
                    for fw_dir in framework_dirs:
                        self.logger.info(f"  ✓ Debug framework: {fw_dir}")
                        output_dirs.add(str(fw_dir))
                else:
                    self.logger.info(f"  ✓ Debug: {debug_dir}")
                    output_dirs.add(str(debug_dir))
        
        # Also find publish directories
        publish_dirs_found = 0
        for publish_dir in root_path.rglob("publish"):
            if publish_dir.exists() and any(publish_dir.iterdir()):
                publish_dirs_found += 1
                self.logger.info(f"📦 Encontrado directorio publish: {publish_dir}")
                output_dirs.add(str(publish_dir))
        
        self.logger.info(f"📊 Resumen: {bin_dirs_found} directorios bin, {publish_dirs_found} directorios publish")
        
        return list(output_dirs)
