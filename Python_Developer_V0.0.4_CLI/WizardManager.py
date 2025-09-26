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
from DeployConfig import DeployConfig
from IISManager import IISManager

# Import global variables
try:
    from Python_Deployer_V4 import VERSION, COLOR_ENABLED, SLACK_WEBHOOK_URL
except ImportError:
    VERSION = "4.2.0"
    COLOR_ENABLED = True
    SLACK_WEBHOOK_URL = "https://hooks.slack.com/services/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"

class WizardManager:
    def _enhanced_system_status(self):
        """Ejecuta comandos de diagnóstico y muestra el estado del sistema .NET, MSBuild y PowerShell"""
        import subprocess
        import os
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

        # Analizar resultados y crear resumen
        print(f"\n{Fore.CYAN}📊 RESUMEN DEL SISTEMA:{Style.RESET_ALL}")
        
        # Verificar .NET SDK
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
        
        # Verificar MSBuild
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
        
        # Verificar PowerShell
        ps_version = self._run_cmd(["powershell", "-Command", "$PSVersionTable.PSVersion"])
        if "Error" in ps_version:
            print(f"{Fore.RED}❌ PowerShell: Error al detectar versión{Style.RESET_ALL}")
            print(f"  📥 Actualizar PowerShell desde:")
            print(f"     https://github.com/PowerShell/PowerShell/releases")
        else:
            print(f"{Fore.GREEN}✅ PowerShell: {ps_version.splitlines()[0]}{Style.RESET_ALL}")
        
        # Verificar .NET Framework (solo en Windows)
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
        
        print(f"\n{Fore.YELLOW}💡 RECOMENDACIONES:{Style.RESET_ALL}")
        if "Error" in dotnet_version or "Error" in msbuild_result:
            print("• Instala las herramientas faltantes usando los enlaces proporcionados")
            print("• Después de instalar, reinicia tu terminal")
            print("• Vuelve a ejecutar este diagnóstico para verificar la instalación")
        else:
            print("• Tu sistema tiene todas las herramientas necesarias instaladas")
            print("• Mantén tus herramientas actualizadas para mejor compatibilidad")
        
        self._wait_for_user()

    def _run_cmd(self, cmd, shell=False):
        import subprocess
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, shell=shell, timeout=20)
            return result.stdout.strip() if result.returncode == 0 else result.stderr.strip()
        except Exception as e:
            return f"Error: {e}"
    """Sistema de menú interactivo para guiar al usuario en el proceso de deployment."""

    def __init__(self, deployer):
        self.deployer = deployer
        self.logger = deployer.logger

    def _clear_screen(self):
        """Limpia la pantalla de la consola."""
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def _cleanup_temp_files(self):
        """Limpia archivos temporales y directorios, especialmente los que empiezan con 'deploy'"""
        import tempfile
        import glob
        import shutil
        
        temp_dirs = [
            tempfile.gettempdir(),
            os.path.join(os.getcwd(), 'temp'),
            os.path.join(os.getcwd(), 'tmp')
        ]
        
        # Patrones actualizados para incluir carpetas que empiecen con "deploy"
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
                            # Calcular tamaño antes de eliminar
                            if os.path.isfile(file_path):
                                size = os.path.getsize(file_path)
                                os.remove(file_path)
                                cleaned_count += 1
                                cleaned_size += size
                                print(f"  🗑️ Archivo eliminado: {os.path.basename(file_path)} ({size} bytes)")
                            elif os.path.isdir(file_path):
                                # Calcular tamaño del directorio
                                dir_size = 0
                                for dirpath, dirnames, filenames in os.walk(file_path):
                                    for filename in filenames:
                                        filepath = os.path.join(dirpath, filename)
                                        try:
                                            dir_size += os.path.getsize(filepath)
                                        except:
                                            pass
                                
                                shutil.rmtree(file_path)
                                cleaned_count += 1
                                cleaned_size += dir_size
                                print(f"  🗂️ Directorio eliminado: {os.path.basename(file_path)} ({self._format_size(dir_size)})")
                        except Exception as e:
                            print(f"  ⚠️ No se pudo limpiar {os.path.basename(file_path)}: {e}")
        
        if cleaned_count > 0:
            print(f"\n{Fore.GREEN}📊 Resumen de limpieza:{Style.RESET_ALL}")
            print(f"  🗑️ Elementos eliminados: {cleaned_count}")
            print(f"  💾 Espacio liberado: {self._format_size(cleaned_size)}")
        
        return cleaned_count
    
    def _format_size(self, size_bytes: int) -> str:
        """Formatea el tamaño en bytes a una representación legible"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"
    
    def _validate_json_config(self, file_path):
        """Valida y muestra información de un archivo JSON de configuración"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            print(f"\n{Fore.GREEN}✅ JSON válido: {os.path.basename(file_path)}{Style.RESET_ALL}")
            
            # Mostrar información del config
            print(f"\n{Fore.CYAN}📋 INFORMACIÓN DE LA CONFIGURACIÓN:{Style.RESET_ALL}")
            
            if 'repo' in config_data:
                print(f"  🌐 Repositorio: {config_data['repo']}")
                print(f"  🌿 Rama: {config_data.get('branch', 'main')}")
            elif 'local_source_path' in config_data:
                print(f"  📁 Ruta local: {config_data['local_source_path']}")
            
            if 'sln_files' in config_data:
                print(f"  📦 Archivos .sln: {', '.join(config_data['sln_files'])}")
            
            print(f"  🔧 Herramienta de build: {config_data.get('build_tool', 'dotnet')}")
            print(f"  🧹 Limpiar antes de build: {'Sí' if config_data.get('clean_build', True) else 'No'}")
            
            if 'destino' in config_data:
                destino = config_data['destino']
                print(f"  🎯 Tipo de destino: {destino.get('tipo', 'local')}")
                if destino.get('tipo') == 'local':
                    print(f"  📂 Ruta de destino: {destino.get('ruta', 'N/A')}")
                elif destino.get('tipo') == 'remote':
                    print(f"  🖥️ Servidor: {destino.get('host', 'N/A')}")
                    print(f"  👤 Usuario: {destino.get('user', 'N/A')}")
            
            if 'exclude_patterns' in config_data:
                print(f"  🚫 Patrones excluidos: {', '.join(config_data['exclude_patterns'])}")
            
            print(f"\n{Fore.YELLOW}🎯 ACCIÓN QUE REALIZARÍA:{Style.RESET_ALL}")
            action_desc = self._describe_config_action(config_data)
            print(f"  {action_desc}")
            
            return True, config_data
            
        except json.JSONDecodeError as e:
            print(f"\n{Fore.RED}❌ Error de sintaxis JSON: {e}{Style.RESET_ALL}")
            return False, None
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error al leer el archivo: {e}{Style.RESET_ALL}")
            return False, None
    
    def _describe_config_action(self, config_data):
        """Describe qué haría una configuración específica"""
        actions = []
        
        # Origen
        if 'repo' in config_data:
            actions.append(f"Clonar repositorio {config_data['repo']} (rama: {config_data.get('branch', 'main')})")
        elif 'local_source_path' in config_data:
            actions.append(f"Usar código fuente local en {config_data['local_source_path']}")
        
        # Build
        build_tool = config_data.get('build_tool', 'dotnet')
        if config_data.get('clean_build', True):
            actions.append(f"Limpiar y compilar con {build_tool}")
        else:
            actions.append(f"Compilar con {build_tool}")
        
        # Deploy
        if 'destino' in config_data:
            destino = config_data['destino']
            if destino.get('tipo') == 'local':
                actions.append(f"Desplegar localmente en {destino.get('ruta', 'N/A')}")
            elif destino.get('tipo') == 'remote':
                actions.append(f"Desplegar remotamente en {destino.get('host', 'N/A')}")
            elif destino.get('tipo') == 'github':
                actions.append("Desplegar a GitHub")
        
        return " → ".join(actions)
    
    def _handle_system_status(self):
        """Muestra información detallada del sistema"""
        self._clear_screen()
        self._print_header("📊 ESTADO DETALLADO DEL SISTEMA 📊")
        
        print(f"{Fore.CYAN}🖥️ INFORMACIÓN DEL SISTEMA:{Style.RESET_ALL}")
        print(f"  Sistema Operativo: {platform.system()} {platform.release()}")
        print(f"  Arquitectura: {platform.machine()}")
        print(f"  Procesador: {platform.processor()}")
        print(f"  Python: {sys.version}")
        print(f"  Directorio de trabajo: {os.getcwd()}")
        
        print(f"\n{Fore.CYAN}🔧 HERRAMIENTAS DE BUILD:{Style.RESET_ALL}")
        
        # dotnet CLI
        if self.deployer.build_manager.dotnet_available:
            try:
                result = subprocess.run(['dotnet', '--version'], capture_output=True, text=True, timeout=10)
                dotnet_version = result.stdout.strip() if result.returncode == 0 else 'Unknown'
                print(f"  ✅ dotnet CLI: v{dotnet_version}")
                
                # SDKs
                sdk_result = subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True, timeout=10)
                if sdk_result.returncode == 0:
                    sdks = [line.split()[0] for line in sdk_result.stdout.strip().split('\n') if line.strip()]
                    if sdks:
                        print(f"  📦 SDKs instalados: {', '.join(sdks)}")
                
                # Runtimes
                runtime_result = subprocess.run(['dotnet', '--list-runtimes'], capture_output=True, text=True, timeout=10)
                if runtime_result.returncode == 0:
                    runtimes = [line.split()[0] for line in runtime_result.stdout.strip().split('\n') if line.strip()]
                    unique_runtimes = list(set(runtimes))
                    if unique_runtimes:
                        print(f"  🏃 Runtimes: {', '.join(unique_runtimes[:5])}")
                        
            except Exception as e:
                print(f"  ✅ dotnet CLI: Disponible (error obteniendo detalles: {e})")
        else:
            print(f"  ❌ dotnet CLI: No disponible")
        
        # MSBuild
        if self.deployer.build_manager.msbuild_available:
            try:
                result = subprocess.run(['msbuild', '-version'], capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    lines = result.stdout.strip().split('\n')
                    version_line = next((line for line in lines if 'Microsoft' in line and 'Build' in line), '')
                    if version_line:
                        print(f"  ✅ MSBuild: {version_line}")
                    else:
                        print(f"  ✅ MSBuild: Disponible")
                else:
                    print(f"  ✅ MSBuild: Disponible")
            except Exception as e:
                print(f"  ✅ MSBuild: Disponible (error obteniendo detalles: {e})")
        else:
            print(f"  ❌ MSBuild: No disponible")
        
        print(f"\n{Fore.CYAN}📁 CONFIGURACIONES DISPONIBLES:{Style.RESET_ALL}")
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if os.path.exists(configs_dir):
            json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
            if json_files:
                print(f"  📄 Archivos JSON encontrados: {len(json_files)}")
                for json_file in json_files[:10]:  # Mostrar máximo 10
                    print(f"    • {json_file}")
                if len(json_files) > 10:
                    print(f"    ... y {len(json_files) - 10} más")
            else:
                print(f"  📄 No se encontraron archivos de configuración JSON")
        else:
            print(f"  📄 Directorio 'configs' no existe")
        
        self._wait_for_user()
    
    def _handle_cleanup_temp_files(self):
        """Maneja la limpieza de archivos temporales"""
        self._clear_screen()
        self._print_header("🧹 LIMPIEZA DE ARCHIVOS TEMPORALES 🧹")
        
        print(f"{Fore.YELLOW}Buscando archivos temporales...{Style.RESET_ALL}")
        
        try:
            cleaned_count = self._cleanup_temp_files()
            
            if cleaned_count > 0:
                print(f"\n{Fore.GREEN}✅ Se limpiaron {cleaned_count} archivos/directorios temporales{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.CYAN}ℹ️ No se encontraron archivos temporales para limpiar{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error durante la limpieza: {e}{Style.RESET_ALL}")
        
        self._wait_for_user()
    
    def _run_iis_deploy_wizard(self):
        """Wizard completo para deploy en IIS con versionado inteligente"""
        self._clear_screen()
        self._print_header("🌐 DEPLOY EN IIS CON VERSIONADO INTELIGENTE")
        
        # Check admin privileges first and auto-elevate if needed
        if not ctypes.windll.shell32.IsUserAnAdmin():
            print(f"{Fore.YELLOW}⚠️ Se requieren permisos de administrador para deployment IIS{Style.RESET_ALL}")
            if not check_and_elevate_admin_privileges():
                print(f"{Fore.RED}❌ No se pudieron obtener permisos de administrador{Style.RESET_ALL}")
                self._wait_for_user()
                return
        
        # Inicializar IIS Manager
        iis_manager = IISManager(self.deployer.logger)
        
        # Paso 1: Obtener configuración de origen
        source_config = self._get_source_config()
        if not source_config:
            return
        
        # Paso 2: Configuración del proyecto
        self._clear_screen()
        self._print_header("🔧 CONFIGURACIÓN DEL PROYECTO")
        
        # Get smart default project name based on source
        suggested_name = source_config.get('suggested_project_name', '')
        if suggested_name:
            print(f"{Fore.CYAN}💡 Nombre sugerido basado en el origen: \"{suggested_name}\"{Style.RESET_ALL}")
            project_name = self._get_input("Nombre del proyecto (para IIS)", default=suggested_name)
        else:
            project_name = self._get_input("Nombre del proyecto (para IIS)")
        
        if not project_name:
            return
        
        # Paso 3: Configuración de build
        self._clear_screen()
        self._print_header("⚙️ CONFIGURACIÓN DE BUILD")
        
        build_tool_choice = self._get_user_choice(
            f"{Fore.GREEN}¿Qué herramienta de build deseas usar?{Style.RESET_ALL}",
            {
                "1": "🔧 dotnet (recomendado)",
                "2": "🏗️ MSBuild",
                "3": "🤖 Auto-detección",
                "0": "🔙 Cancelar"
            }
        )
        
        if build_tool_choice == "0":
            return
        
        build_tool_map = {"1": "dotnet", "2": "msbuild", "3": "auto"}
        build_tool = build_tool_map[build_tool_choice]
        
        config_choice = self._get_user_choice(
            f"{Fore.GREEN}¿Qué configuración de build?{Style.RESET_ALL}",
            {
                "1": "🚀 Release (recomendado)",
                "2": "🐛 Debug",
                "0": "🔙 Cancelar"
            }
        )
        
        if config_choice == "0":
            return
        
        configuration = "Release" if config_choice == "1" else "Debug"
        
        publish_type_choice = self._get_user_choice(
            f"{Fore.GREEN}¿Tipo de publicación?{Style.RESET_ALL}",
            {
                "1": "📦 Framework-dependent (recomendado)",
                "2": "📦 Self-contained",
                "0": "🔙 Cancelar"
            }
        )
        
        if publish_type_choice == "0":
            return
        
        self_contained = publish_type_choice == "2"
        
        # Paso 4: Configuración avanzada de IIS
        self._clear_screen()
        self._print_header("🌐 CONFIGURACIÓN IIS AVANZADA")
        
        # Configuración de puerto
        print(f"{Fore.CYAN}🔌 Configuración de puerto:{Style.RESET_ALL}")
        port_choice = self._get_user_choice(
            "Selecciona el puerto para el sitio IIS:",
            {
                "1": "🌐 Puerto 80 (HTTP estándar)",
                "2": "🔒 Puerto 443 (HTTPS estándar)", 
                "3": "🔧 Puerto 8080 (desarrollo)",
                "4": "🔧 Puerto 8081 (desarrollo alternativo)",
                "5": "🤖 Auto-detectar puerto disponible",
                "6": "✏️ Especificar puerto personalizado",
                "0": "🔙 Cancelar"
            }
        )
        
        if port_choice == "0":
            return
        
        if port_choice == "1":
            selected_port = 80
        elif port_choice == "2":
            selected_port = 443
        elif port_choice == "3":
            selected_port = 8080
        elif port_choice == "4":
            selected_port = 8081
        elif port_choice == "5":
            selected_port = self._find_available_port()
            print(f"{Fore.GREEN}✅ Puerto auto-detectado: {selected_port}{Style.RESET_ALL}")
        else:  # port_choice == "6"
            while True:
                try:
                    custom_port = int(input(f"{Fore.CYAN}Ingresa el puerto personalizado (1-65535): {Style.RESET_ALL}"))
                    if 1 <= custom_port <= 65535:
                        if self._is_port_available(custom_port):
                            selected_port = custom_port
                            break
                        else:
                            print(f"{Fore.YELLOW}⚠️ Puerto {custom_port} no está disponible{Style.RESET_ALL}")
                    else:
                        print(f"{Fore.RED}❌ Puerto debe estar entre 1 y 65535{Style.RESET_ALL}")
                except ValueError:
                    print(f"{Fore.RED}❌ Por favor ingresa un número válido{Style.RESET_ALL}")
        
        # Configuración de versión
        print(f"\n{Fore.CYAN}🔢 Configuración de versión:{Style.RESET_ALL}")
        version_choice = self._get_user_choice(
            "Selecciona la versión para este deployment:",
            {
                "1": "🔢 Versión por defecto (1.0)",
                "2": "✏️ Especificar versión manualmente",
                "3": "🤖 Auto-incrementar desde última versión",
                "0": "🔙 Cancelar"
            }
        )
        
        if version_choice == "0":
            return
        
        if version_choice == "1":
            selected_version = "1.0"
        elif version_choice == "2":
            while True:
                manual_version = input(f"{Fore.CYAN}Ingresa la versión (ej: 1.2, 2.0): {Style.RESET_ALL}").strip()
                if manual_version and self._validate_version_format(manual_version):
                    selected_version = manual_version
                    break
                else:
                    print(f"{Fore.RED}❌ Formato de versión inválido. Usa formato como 1.0, 1.2, 2.0{Style.RESET_ALL}")
        else:  # version_choice == "3"
            last_version = self._get_last_iis_version(project_name)
            selected_version = self._increment_version(last_version)
            print(f"{Fore.GREEN}✅ Versión auto-incrementada: {selected_version}{Style.RESET_ALL}")
        
        # Configuración de logging
        enable_logging = self._get_user_choice(
            "¿Deseas habilitar logging para este deployment?",
            {"1": "✅ Sí, habilitar logging", "2": "❌ No, continuar sin logging"}
        )
        
        log_filename = None
        if enable_logging == "1":
            log_filename = self._generate_log_filename(f"IIS_{project_name}")
            print(f"{Fore.GREEN}📝 Logging habilitado: logs/{log_filename}{Style.RESET_ALL}")
        
        # Paso 5: Mostrar resumen y obtener confirmación
        self._clear_screen()
        self._print_header("📋 RESUMEN DE CONFIGURACIÓN")
        
        # Usar valores configurados por el usuario
        next_version = selected_version
        available_port = selected_port
        
        print(f"{Fore.CYAN}📂 Origen:{Style.RESET_ALL}")
        if source_config['type'] == 'local':
            print(f"  📁 Carpeta local: {source_config['path']}")
        else:
            print(f"  🌐 Repositorio: {source_config['repo']}")
            print(f"  🌿 Rama: {source_config['branch']}")
        
        print(f"\n{Fore.CYAN}🔧 Configuración de Build:{Style.RESET_ALL}")
        print(f"  🛠️ Herramienta: {build_tool}")
        print(f"  ⚙️ Configuración: {configuration}")
        print(f"  📦 Tipo: {'Self-contained' if self_contained else 'Framework-dependent'}")
        
        print(f"\n{Fore.CYAN}🌐 Configuración IIS:{Style.RESET_ALL}")
        print(f"  📛 Nombre del proyecto: {project_name}")
        print(f"  🔢 Nueva versión: {next_version}")
        print(f"  📂 Ruta de publicación: C:\\inetpub\\wwwroot\\{project_name}\\{next_version}")
        print(f"  🌐 Puerto asignado: {available_port}")
        print(f"  🔗 URL: http://localhost:{available_port}")
        
        confirm = input(f"\n{Fore.YELLOW}¿Confirmar deployment? (s/n): {Style.RESET_ALL}").strip().lower()
        if confirm not in ['s', 'si', 'yes', 'y']:
            print(f"{Fore.YELLOW}Deployment cancelado.{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        # Paso 5: Ejecutar deployment
        self._clear_screen()
        self._print_header("🚀 EJECUTANDO DEPLOYMENT")
        
        try:
            # Crear configuración de deployment
            config = self._create_iis_deploy_config(source_config, build_tool, configuration, self_contained)
            
            # Crear logger específico para deployment IIS si logging está habilitado
            deployment_logger = None
            if enable_logging == "1":
                deployment_id = f"iis_dep_{int(time.time())}_{os.urandom(4).hex()}"
                deployment_logger = Logger(
                    operation_type="deploy_iis",
                    deployment_id=deployment_id,
                    log_file=f"logs/{log_filename}"
                )
            
            # Usar deployment_logger si está disponible, sino usar el logger por defecto
            logger = deployment_logger or self.deployer.logger
            
            # Crear directorio temporal para el build
            import tempfile
            with tempfile.TemporaryDirectory(prefix="iis_deploy_") as temp_dir:
                logger.info(f"📁 Directorio temporal: {temp_dir}")
                
                # Obtener código fuente
                if source_config['type'] == 'local':
                    source_path = source_config['local_path']
                    logger.info(f"📂 Usando fuente local: {source_path}")
                else:  # GitHub
                    source_path = temp_dir
                    logger.info(f"📥 Clonando desde GitHub...")
                    if not self.deployer.git_manager.clone_repo(
                        source_config['repo'], 
                        source_config['branch'], 
                        temp_dir, 
                        lambda: False
                    ):
                        raise Exception("Error clonando repositorio")
                
                # Ejecutar build
                logger.info("[BUILD] Iniciando proceso de build...")
                output_dirs = self.deployer.build_manager.build_solutions(
                    source_path, 
                    config, 
                    lambda: False
                )
                
                if not output_dirs:
                    logger.error("[ERROR] No se generaron directorios de salida")
                    # Intentar buscar directorios de publish manualmente
                    publish_dirs = list(Path(source_path).rglob("**/publish"))
                    bin_dirs = list(Path(source_path).rglob("**/bin/Release"))
                    
                    if publish_dirs:
                        output_dirs = [str(publish_dirs[0])]
                        logger.info(f"[INFO] Usando directorio publish encontrado: {output_dirs[0]}")
                    elif bin_dirs:
                        output_dirs = [str(bin_dirs[0])]
                        logger.info(f"[INFO] Usando directorio bin/Release encontrado: {output_dirs[0]}")
                    else:
                        raise Exception("No se encontraron directorios de salida válidos")
                
                # Deploy a IIS
                logger.info("[IIS] Iniciando deployment a IIS...")
                deploy_result = iis_manager.deploy_to_iis(project_name, Path(output_dirs[0]), next_version)
            
            if not deploy_result['success']:
                raise Exception(deploy_result['error'])
            
            # Validación post-deploy
            logger.info("[VALIDATE] Validando deployment...")
            validation_success = iis_manager.validate_deployment(deploy_result)
            
            # Mostrar resultado final
            self._clear_screen()
            self._print_header("✅ DEPLOYMENT COMPLETADO")
            
            print(f"{Fore.GREEN}[SUCCESS] Deployment exitoso!{Style.RESET_ALL}")
            print(f"\n{Fore.CYAN}[INFO] Detalles del deployment:{Style.RESET_ALL}")
            print(f"  [PROJECT] Proyecto: {deploy_result['project_name']}")
            print(f"  [VERSION] Version: {deploy_result['version']}")
            print(f"  [PATH] Ruta: {deploy_result['path']}")
            print(f"  [URL] URL: {deploy_result['url']}")
            print(f"  [POOL] Application Pool: {deploy_result['app_pool']}")
            print(f"  ✅ Validación: {'Exitosa' if validation_success else 'Con advertencias'}")
            
            if not validation_success:
                print(f"\n{Fore.YELLOW}[WARNING] El sitio fue desplegado pero la validacion mostro advertencias.{Style.RESET_ALL}")
                rollback_choice = input(f"{Fore.YELLOW}Deseas hacer rollback automatico? (s/n): {Style.RESET_ALL}").strip().lower()
                if rollback_choice in ['s', 'si', 'yes', 'y']:
                    self._perform_automatic_rollback(iis_manager, project_name)
            
        except Exception as e:
            self._clear_screen()
            self._print_header("❌ ERROR EN DEPLOYMENT")
            logger.error(f"[ERROR] Error durante el deployment: {e}")
            
            # Ofrecer rollback si hay versiones previas
            versions = iis_manager.get_project_versions(project_name)
            if len(versions) > 1:  # Si hay versiones anteriores
                rollback_choice = input(f"\n{Fore.YELLOW}¿Deseas hacer rollback a la versión anterior? (s/n): {Style.RESET_ALL}").strip().lower()
                if rollback_choice in ['s', 'si', 'yes', 'y']:
                    self._perform_automatic_rollback(iis_manager, project_name)
        
        self._wait_for_user()
    
    def _run_iis_rollback_wizard(self):
        """Wizard para rollback de versiones IIS"""
        self._clear_screen()
        self._print_header("🔄 ROLLBACK IIS")
        
        # Check admin privileges first and auto-elevate if needed
        if not ctypes.windll.shell32.IsUserAnAdmin():
            print(f"{Fore.YELLOW}⚠️ Se requieren permisos de administrador para rollback IIS{Style.RESET_ALL}")
            if not check_and_elevate_admin_privileges():
                print(f"{Fore.RED}❌ No se pudieron obtener permisos de administrador{Style.RESET_ALL}")
                self._wait_for_user()
                return
        
        # Inicializar IIS Manager
        iis_manager = IISManager(self.deployer.logger)
        
        # Paso 1: Listar sitios IIS existentes y permitir selección
        sites = iis_manager.get_iis_sites()
        
        if not sites:
            print(f"{Fore.RED}❌ No se encontraron sitios IIS o error al obtenerlos.{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}💡 Asegúrate de que IIS esté instalado y configurado.{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        # Filtrar sitios que no sean "Default Web Site"
        project_sites = [site for site in sites if site['name'] != 'Default Web Site']
        
        if not project_sites:
            print(f"{Fore.YELLOW}⚠️ No se encontraron sitios de proyectos (solo Default Web Site).{Style.RESET_ALL}")
            # Fallback to manual input
            project_name = self._get_input("Nombre del proyecto para rollback")
            if not project_name:
                return
        else:
            # Mostrar lista de sitios para selección
            print(f"{Fore.CYAN}🌐 Sitios IIS disponibles:{Style.RESET_ALL}")
            print(f"{Fore.WHITE}{'Nº':<3} {'Nombre':<30} {'Estado':<10} {'Puerto':<8}{Style.RESET_ALL}")
            print(f"{Fore.WHITE}{'-'*3} {'-'*30} {'-'*10} {'-'*8}{Style.RESET_ALL}")
            
            site_choices = {}
            for i, site in enumerate(project_sites, 1):
                state_color = Fore.GREEN if site['state'] == 'Started' else Fore.YELLOW
                print(f"{Fore.WHITE}{i:<3} {site['name']:<30} {state_color}{site['state']:<10}{Style.RESET_ALL} {Fore.CYAN}{site['port']:<8}{Style.RESET_ALL}")
                site_choices[str(i)] = site['name']
            
            site_choices["0"] = "🔙 Introducir nombre manualmente"
            
            selected_choice = self._get_user_choice(
                f"{Fore.GREEN}Selecciona el sitio para rollback:{Style.RESET_ALL}",
                site_choices
            )
            
            if selected_choice == "0":
                project_name = self._get_input("Nombre del proyecto para rollback")
                if not project_name:
                    return
            else:
                selected_site = site_choices[selected_choice]
                # Extract project name from site name (remove version suffix if present)
                if '-' in selected_site and selected_site.split('-')[-1].replace('.', '').isdigit():
                    # Site has version suffix like "jbl-mantenimiento-1.1"
                    project_name = '-'.join(selected_site.split('-')[:-1])
                else:
                    project_name = selected_site
                
                print(f"{Fore.CYAN}✅ Proyecto seleccionado: \"{project_name}\"{Style.RESET_ALL}")
        
        # Paso 2: Mostrar versiones disponibles
        versions = iis_manager.get_project_versions(project_name)
        
        if not versions:
            print(f"{Fore.RED}❌ No se encontraron versiones para el proyecto '{project_name}'.{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        if len(versions) == 1:
            print(f"{Fore.YELLOW}[WARNING] Solo hay una version disponible ({versions[0]}). No es posible hacer rollback.{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        # Get current active version from IIS site
        current_version = iis_manager.get_current_active_version(project_name)
        
        # Mostrar versiones disponibles con navegación bidireccional mejorada
        print(f"\n{Fore.CYAN}📋 Versiones disponibles para '{project_name}':{Style.RESET_ALL}")
        print(f"{Fore.WHITE}{'Nº':<3} {'Versión':<10} {'Estado':<15} {'Fecha':<20} {'Acción':<15}{Style.RESET_ALL}")
        print(f"{Fore.WHITE}{'-'*3} {'-'*10} {'-'*15} {'-'*20} {'-'*15}{Style.RESET_ALL}")
        
        version_choices = {}
        for i, version in enumerate(sorted(versions, key=lambda v: [int(x) for x in v.split('.')], reverse=True), 1):
            if version == current_version:
                status = f"{Fore.GREEN}🟢 ACTUAL{Style.RESET_ALL}"
                action = f"{Fore.YELLOW}(No disponible){Style.RESET_ALL}"
            else:
                status = f"{Fore.CYAN}📦 DISPONIBLE{Style.RESET_ALL}"
                action = f"{Fore.GREEN}✅ Rollback{Style.RESET_ALL}"
                version_choices[str(i)] = version
            
            # Get version deployment date if available
            deploy_date = self._get_version_deploy_date(project_name, version)
            
            print(f"{Fore.WHITE}{i:<3} {version:<10} {status:<25} {deploy_date:<20} {action:<25}{Style.RESET_ALL}")
        
        if not version_choices:
            print(f"{Fore.RED}❌ No hay versiones disponibles para rollback{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        # Agregar opciones adicionales
        version_choices["0"] = "🔙 Cancelar rollback"
        version_choices["a"] = "📊 Ver detalles de todas las versiones"
        version_choices["c"] = "🔄 Comparar versiones"
        
        print(f"\n{Fore.CYAN}Opciones adicionales:{Style.RESET_ALL}")
        print(f"  a. 📊 Ver detalles de todas las versiones")
        print(f"  c. 🔄 Comparar versiones")
        print(f"  0. 🔙 Cancelar rollback")
        
        # Seleccionar versión target con opciones mejoradas
        while True:
            version_choice = input(f"\n{Fore.GREEN}Selecciona una opción: {Style.RESET_ALL}").strip().lower()
            
            if version_choice == "0":
                print(f"{Fore.YELLOW}Rollback cancelado{Style.RESET_ALL}")
                self._wait_for_user()
                return
            elif version_choice == "a":
                self._show_version_details(iis_manager, project_name, versions)
                continue
            elif version_choice == "c":
                self._compare_versions(iis_manager, project_name, versions, current_version)
                continue
            elif version_choice in version_choices and version_choice not in ["0", "a", "c"]:
                target_version = version_choices[version_choice]
                break
            else:
                print(f"{Fore.RED}❌ Opción inválida. Intenta de nuevo.{Style.RESET_ALL}")
        
        # Confirmar rollback con información detallada
        print(f"\n{Fore.YELLOW}⚠️ CONFIRMACIÓN DE ROLLBACK{Style.RESET_ALL}")
        print(f"  📛 Proyecto: {project_name}")
        print(f"  🔄 Desde versión: {current_version}")
        print(f"  🎯 Hacia versión: {target_version}")
        
        # Mostrar impacto del rollback
        impact_info = self._analyze_rollback_impact(current_version, target_version)
        print(f"  📊 Impacto: {impact_info}")
        
        confirm_rollback = self._get_user_choice(
            f"{Fore.RED}¿Estás seguro de realizar este rollback?{Style.RESET_ALL}",
            {
                "1": "✅ Sí, realizar rollback",
                "2": "📋 Ver más detalles antes de decidir", 
                "0": "❌ Cancelar"
            }
        )
        
        if confirm_rollback == "0":
            print(f"{Fore.YELLOW}Rollback cancelado{Style.RESET_ALL}")
            self._wait_for_user()
            return
        elif confirm_rollback == "2":
            self._show_detailed_rollback_info(iis_manager, project_name, current_version, target_version)
            final_confirm = input(f"\n{Fore.RED}¿Proceder con el rollback? (s/n): {Style.RESET_ALL}").strip().lower()
            if final_confirm not in ['s', 'si', 'yes', 'y']:
                print(f"{Fore.YELLOW}Rollback cancelado{Style.RESET_ALL}")
                self._wait_for_user()
                return
        
        try:
            
            if target_version == current_version:
                print(f"{Fore.YELLOW}[WARNING] Ya estas en la version {target_version}.{Style.RESET_ALL}")
                self._wait_for_user()
                return
            
        except (ValueError, IndexError):
            print(f"{Fore.RED}❌ Selección inválida.{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        # Paso 4: Opción de logging
        enable_logging = self._get_user_choice(
            f"{Fore.GREEN}¿Deseas habilitar logging para este rollback?{Style.RESET_ALL}",
            {"1": "✅ Sí, habilitar logging", "2": "❌ No, continuar sin logging"}
        )
        
        log_filename = None
        if enable_logging == "1":
            log_filename = self._generate_log_filename(f"Rollback_{project_name}")
            print(f"{Fore.GREEN}📝 Logging habilitado: logs/{log_filename}{Style.RESET_ALL}")
        
        # Confirmación
        print(f"\n{Fore.YELLOW}[WARNING] Vas a hacer rollback de {current_version} a {target_version}.{Style.RESET_ALL}")
        confirm = input(f"{Fore.YELLOW}¿Confirmar rollback? (s/n): {Style.RESET_ALL}").strip().lower()
        
        if confirm not in ['s', 'si', 'yes', 'y']:
            print(f"{Fore.YELLOW}Rollback cancelado.{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        # Ejecutar rollback
        self._clear_screen()
        self._print_header("🔄 EJECUTANDO ROLLBACK")
        
        try:
            # Crear logger específico para rollback IIS si logging está habilitado
            deployment_logger = None
            if enable_logging == "1":
                deployment_id = f"rollback_{int(time.time())}_{os.urandom(4).hex()}"
                deployment_logger = Logger(
                    operation_type="rollback",
                    deployment_id=deployment_id,
                    log_file=f"logs/{log_filename}"
                )
            
            # Usar deployment_logger si está disponible, sino usar el logger por defecto
            logger = deployment_logger or self.deployer.logger
            
            logger.info(f"🔍 DEBUG - project_name: '{project_name}'")
            logger.info(f"🔍 DEBUG - target_version: '{target_version}'")
            logger.info(f"🔍 DEBUG - current_version: '{current_version}'")
            logger.info(f"🔍 DEBUG - versions list: {versions}")
            
            rollback_result = iis_manager.rollback_to_version(project_name, target_version)
            
            if rollback_result['success']:
                self._clear_screen()
                self._print_header("✅ ROLLBACK COMPLETADO")
                
                print(f"{Fore.GREEN}🎉 ¡Rollback exitoso!{Style.RESET_ALL}")
                print(f"\n{Fore.CYAN}📊 Detalles del rollback:{Style.RESET_ALL}")
                print(f"  📛 Proyecto: {rollback_result.get('project_name', project_name)}")
                print(f"  🔢 Versión activa: {rollback_result.get('version', target_version)}")
                print(f"  📂 Ruta: {rollback_result.get('path', 'N/A')}")
                print(f"  🌐 URL: {rollback_result.get('url', 'N/A')}")
                print(f"  🏊 Application Pool: {rollback_result.get('app_pool', 'N/A')}")
                
                # Validar el rollback
                validation_success = iis_manager.validate_deployment(rollback_result)
                print(f"  ✅ Validación: {'Exitosa' if validation_success else 'Con advertencias'}")
                
            else:
                raise Exception(rollback_result['error'])
                
        except Exception as e:
            self._clear_screen()
            self._print_header("❌ ERROR EN ROLLBACK")
            logger.error(f"❌ Error durante el rollback: {e}")
            print(f"🔍 DEBUG - Exception type: {type(e)}")
            print(f"🔍 DEBUG - Exception args: {e.args}")
            import traceback
            traceback.print_exc()
        
        self._wait_for_user()
    
    def _find_available_port(self, start_port: int = 8080, end_port: int = 8180) -> int:
        """Find an available port in the specified range"""
        import socket
        
        for port in range(start_port, end_port + 1):
            if self._is_port_available(port):
                return port
        
        # If no port found in range, try a wider range
        for port in range(8180, 9000):
            if self._is_port_available(port):
                return port
        
        return 8080  # Fallback
    
    def _is_port_available(self, port: int) -> bool:
        """Check if a port is available"""
        import socket
        
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(1)
                result = sock.connect_ex(('localhost', port))
                return result != 0  # Port is available if connection fails
        except:
            return True  # Assume available if check fails
    
    def _validate_version_format(self, version: str) -> bool:
        """Validate version format (e.g., 1.0, 1.2.3)"""
        import re
        
        # Allow formats like 1.0, 1.2, 1.2.3, etc.
        pattern = r'^\d+(\.\d+)*$'
        return bool(re.match(pattern, version))
    
    def _get_last_iis_version(self, project_name: str) -> str:
        """Get the last deployed version for a project"""
        try:
            iis_manager = IISManager(self.deployer.logger)
            versions = iis_manager.get_project_versions(project_name)
            
            if versions:
                # Sort versions and return the latest
                sorted_versions = sorted(versions, key=lambda v: [int(x) for x in v.split('.')])
                return sorted_versions[-1]
            else:
                return "0.0"  # Default if no versions found
        except:
            return "0.0"
    
    def _increment_version(self, version: str) -> str:
        """Increment version number"""
        try:
            parts = version.split('.')
            if len(parts) >= 2:
                # Increment minor version
                parts[1] = str(int(parts[1]) + 1)
            else:
                # Add minor version
                parts.append('1')
            
            return '.'.join(parts)
        except:
            return "1.0"  # Fallback
    
    def _create_iis_deploy_config(self, source_config: dict, build_tool: str, configuration: str, self_contained: bool):
        """Crea configuración para deployment IIS"""
        build_config = {
            'tool': build_tool,
            'command': 'publish',  # Siempre usar publish para IIS
            'configuration': configuration,
            'clean': True,
            'self_contained': self_contained
        }
        
        if source_config['type'] == 'local':
            return DeployConfig(
                name="IIS Deploy",
                deploy_type="local",
                build_config=build_config,
                deploy_target={'tipo': 'local', 'ruta': './temp_iis_deploy'},
                repo="",
                branch="main",
                local_source_path=source_config['path'],
                sln_files=[],
                exclude_patterns=["*.pdb", "*.xml", "*.log"],
                destino={'tipo': 'local', 'ruta': './temp_iis_deploy'}
            )
        else:
            return DeployConfig(
                name="IIS Deploy",
                deploy_type="github",
                build_config=build_config,
                deploy_target={'tipo': 'local', 'ruta': './temp_iis_deploy'},
                repo=source_config['repo'],
                branch=source_config['branch'],
                local_source_path=None,
                sln_files=[],
                exclude_patterns=["*.pdb", "*.xml", "*.log"],
                destino={'tipo': 'local', 'ruta': './temp_iis_deploy'}
            )
    
    def _perform_automatic_rollback(self, iis_manager: 'IISManager', project_name: str):
        """Realiza rollback automático a la versión anterior"""
        try:
            versions = iis_manager.get_project_versions(project_name)
            if len(versions) >= 2:
                previous_version = versions[-2]  # Penúltima versión
                self.deployer.logger.info(f"🔄 Realizando rollback automático a versión {previous_version}...")
                
                rollback_result = iis_manager.rollback_to_version(project_name, previous_version)
                
                if rollback_result['success']:
                    self.deployer.logger.success(f"✅ Rollback automático completado a versión {previous_version}")
                    print(f"{Fore.GREEN}✅ Rollback automático exitoso a versión {previous_version}{Style.RESET_ALL}")
                    print(f"🌐 URL: {rollback_result['url']}")
                else:
                    self.deployer.logger.error(f"❌ Error en rollback automático: {rollback_result['error']}")
            else:
                self.deployer.logger.warning("[WARNING] No hay versiones anteriores para rollback automatico")
                
        except Exception as e:
            self.deployer.logger.error(f"❌ Error en rollback automático: {e}")

    def _handle_check_status_and_install(self):
        """Maneja la verificación de estado e instalación de herramientas"""
        self._clear_screen()
        self._print_header("🔍 CHECK STATUS & INSTALAR HERRAMIENTAS")
        
        # Mostrar estado actual detallado
        self._display_detailed_system_info()
        
        self._wait_for_user()
    
    def _install_all_requirements(self):
        """Instala y verifica automáticamente todos los requerimientos necesarios"""
        import platform
        import subprocess
        import time
        
        self._clear_screen()
        self._print_header("🚀 INSTALACIÓN Y VERIFICACIÓN DE REQUERIMIENTOS")
        
        system = platform.system().lower()
        
        # 1. Verificación inicial del sistema
        print(f"{Fore.CYAN}🔍 Diagnóstico inicial del sistema:{Style.RESET_ALL}")
        self._enhanced_system_status()
        
        # 2. Verificar estado actual de las herramientas
        dotnet_available = self.deployer.build_manager.dotnet_available
        msbuild_available = self.deployer.build_manager.msbuild_available
        
        print(f"\n{Fore.YELLOW}� Estado actual de herramientas:{Style.RESET_ALL}")
        if dotnet_available and msbuild_available:
            print(f"{Fore.GREEN}✅ Todas las herramientas necesarias están instaladas{Style.RESET_ALL}")
            self._wait_for_user()
            return True
        
        tools_to_install = []
        if not dotnet_available:
            tools_to_install.append("🔹 .NET SDK y Runtime")
        if not msbuild_available:
            tools_to_install.append("🔹 MSBuild (Visual Studio Build Tools)")
        
        for tool in tools_to_install:
            print(f"{Fore.YELLOW}{tool}{Style.RESET_ALL}")
        
        # 3. Confirmación de instalación
        confirm = input(f"\n{Fore.CYAN}¿Proceder con la instalación automática? (s/N): {Style.RESET_ALL}").strip().lower()
        if confirm not in ['s', 'si', 'sí', 'y', 'yes']:
            print(f"{Fore.YELLOW}❌ Instalación cancelada por el usuario{Style.RESET_ALL}")
            self._wait_for_user()
            return False
        
        print(f"\n{Fore.GREEN}🚀 Iniciando instalación automática...{Style.RESET_ALL}")
        
        success = False
        try:
            if system == 'windows':
                success = self._install_windows_requirements(dotnet_available, msbuild_available)
            elif system == 'linux':
                success = self._install_linux_requirements(dotnet_available, msbuild_available)
            elif system == 'darwin':  # macOS
                success = self._install_macos_requirements(dotnet_available, msbuild_available)
            else:
                print(f"{Fore.RED}❌ Sistema operativo no soportado: {system}{Style.RESET_ALL}")
                self._show_manual_instructions(dotnet_available, msbuild_available)
                return False
                
        except Exception as e:
            print(f"{Fore.RED}❌ Error durante la instalación: {str(e)}{Style.RESET_ALL}")
            self._show_manual_instructions(dotnet_available, msbuild_available)
            return False
        
        if success:
            print(f"\n{Fore.GREEN}✅ Instalación completada. Verificando instalación...{Style.RESET_ALL}")
            
            # Esperar unos segundos para que el sistema registre las nuevas instalaciones
            print(f"{Fore.YELLOW}⏳ Esperando que el sistema registre los cambios...{Style.RESET_ALL}")
            time.sleep(5)
            
            print(f"\n{Fore.CYAN}🔍 DIAGNÓSTICO POST-INSTALACIÓN:{Style.RESET_ALL}")
            self._enhanced_system_status()
            
            # Verificar que todo se instaló correctamente
            new_dotnet_available = self.deployer.build_manager._check_dotnet_availability()
            new_msbuild_available = self.deployer.build_manager._check_msbuild_availability()
            
            if new_dotnet_available and new_msbuild_available:
                print(f"\n{Fore.GREEN}✅ Todas las herramientas se instalaron correctamente{Style.RESET_ALL}")
                return True
            else:
                print(f"\n{Fore.YELLOW}[WARNING] Algunas herramientas podrian requerir instalacion manual:{Style.RESET_ALL}")
                if not new_dotnet_available:
                    print("  - .NET SDK y Runtime")
                if not new_msbuild_available:
                    print("  - MSBuild (Visual Studio Build Tools)")
                self._show_manual_instructions(new_dotnet_available, new_msbuild_available)
                return False
        else:
            print(f"\n{Fore.RED}❌ La instalación automática falló{Style.RESET_ALL}")
            self._show_manual_instructions(dotnet_available, msbuild_available)
            return False
        
        self._wait_for_user()
        return success
    
    def _install_windows_requirements(self, dotnet_available, msbuild_available):
        """Instala requerimientos en Windows usando winget y chocolatey"""
        import subprocess
        
        # Verificar si winget está disponible
        winget_available = self._check_command_available("winget")
        choco_available = self._check_command_available("choco")
        
        print(f"\n{Fore.CYAN}🔍 Gestores de paquetes disponibles:{Style.RESET_ALL}")
        print(f"  • winget: {'✅' if winget_available else '❌'}")
        print(f"  • chocolatey: {'✅' if choco_available else '❌'}")
        
        success = True
        
        if not dotnet_available:
            print(f"\n{Fore.YELLOW}📦 Instalando .NET SDK...{Style.RESET_ALL}")
            if winget_available:
                if not self._run_installation_command(["winget", "install", "Microsoft.DotNet.SDK.8", "--accept-source-agreements", "--accept-package-agreements"]):
                    success = False
            elif choco_available:
                if not self._run_installation_command(["choco", "install", "dotnet-sdk", "-y"]):
                    success = False
            else:
                print(f"{Fore.RED}❌ No se encontró winget ni chocolatey{Style.RESET_ALL}")
                self._download_dotnet_windows()
                success = False
        
        if not msbuild_available:
            print(f"\n{Fore.YELLOW}🔧 Instalando Visual Studio Build Tools...{Style.RESET_ALL}")
            if winget_available:
                if not self._run_installation_command(["winget", "install", "Microsoft.VisualStudio.2022.BuildTools", "--accept-source-agreements", "--accept-package-agreements"]):
                    success = False
            elif choco_available:
                if not self._run_installation_command(["choco", "install", "visualstudio2022buildtools", "-y"]):
                    success = False
            else:
                print(f"{Fore.RED}❌ No se encontró winget ni chocolatey{Style.RESET_ALL}")
                self._download_buildtools_windows()
                success = False
        
        return success
    
    def _install_linux_requirements(self, dotnet_available, msbuild_available):
        """Instala requerimientos en Linux"""
        import subprocess
        import os
        
        # Detectar distribución
        distro = self._detect_linux_distro()
        print(f"\n{Fore.CYAN}🐧 Distribución detectada: {distro}{Style.RESET_ALL}")
        
        if not dotnet_available:
            print(f"\n{Fore.YELLOW}📦 Instalando .NET SDK...{Style.RESET_ALL}")
            
            if distro in ["ubuntu", "debian"]:
                commands = [
                    ["sudo", "apt-get", "update"],
                    ["sudo", "apt-get", "install", "-y", "wget"],
                    ["wget", "https://packages.microsoft.com/config/ubuntu/22.04/packages-microsoft-prod.deb", "-O", "packages-microsoft-prod.deb"],
                    ["sudo", "dpkg", "-i", "packages-microsoft-prod.deb"],
                    ["sudo", "apt-get", "update"],
                    ["sudo", "apt-get", "install", "-y", "dotnet-sdk-8.0"]
                ]
                for cmd in commands:
                    self._run_installation_command(cmd)
                    
            elif distro in ["fedora", "centos", "rhel"]:
                commands = [
                    ["sudo", "dnf", "install", "-y", "wget"],
                    ["sudo", "rpm", "--import", "https://packages.microsoft.com/keys/microsoft.asc"],
                    ["sudo", "wget", "-O", "/etc/yum.repos.d/microsoft-prod.repo", "https://packages.microsoft.com/config/fedora/37/prod.repo"],
                    ["sudo", "dnf", "install", "-y", "dotnet-sdk-8.0"]
                ]
                for cmd in commands:
                    self._run_installation_command(cmd)
                    
            elif distro == "arch":
                self._run_installation_command(["sudo", "pacman", "-S", "--noconfirm", "dotnet-sdk"])
            else:
                print(f"{Fore.YELLOW}[WARNING] Distribucion no reconocida, usando script universal...{Style.RESET_ALL}")
                self._install_dotnet_universal_linux()
        
        # En Linux, MSBuild viene incluido con .NET SDK
        if not msbuild_available:
            print(f"\n{Fore.GREEN}ℹ️ MSBuild se incluye con .NET SDK en Linux{Style.RESET_ALL}")
        
        return True
    
    def _install_macos_requirements(self, dotnet_available, msbuild_available):
        """Instala requerimientos en macOS"""
        import subprocess
        
        # Verificar si Homebrew está disponible
        brew_available = self._check_command_available("brew")
        
        print(f"\n{Fore.CYAN}🍺 Homebrew disponible: {'✅' if brew_available else '❌'}{Style.RESET_ALL}")
        
        if not dotnet_available:
            print(f"\n{Fore.YELLOW}📦 Instalando .NET SDK...{Style.RESET_ALL}")
            if brew_available:
                self._run_installation_command(["brew", "install", "dotnet"])
            else:
                print(f"{Fore.YELLOW}💡 Instalando Homebrew primero...{Style.RESET_ALL}")
                self._run_installation_command(["/bin/bash", "-c", "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"])
                self._run_installation_command(["brew", "install", "dotnet"])
        
        # En macOS, MSBuild viene incluido con .NET SDK
        if not msbuild_available:
            print(f"\n{Fore.GREEN}ℹ️ MSBuild se incluye con .NET SDK en macOS{Style.RESET_ALL}")
        
        return True
    
    def _check_command_available(self, command):
        """Verifica si un comando está disponible en el sistema"""
        import subprocess
        try:
            subprocess.run([command, "--version"], capture_output=True, check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    def _run_installation_command(self, command):
        """Ejecuta un comando de instalación con feedback visual"""
        import subprocess
        
        cmd_str = " ".join(command)
        print(f"{Fore.CYAN}🔧 Ejecutando: {cmd_str}{Style.RESET_ALL}")
        
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=300)
            if result.returncode == 0:
                print(f"{Fore.GREEN}✅ Comando ejecutado exitosamente{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}❌ Error en comando: {result.stderr[:200]}{Style.RESET_ALL}")
                return False
        except subprocess.TimeoutExpired:
            print(f"{Fore.RED}❌ Timeout en comando (5 min){Style.RESET_ALL}")
            return False
        except Exception as e:
            print(f"{Fore.RED}❌ Error ejecutando comando: {e}{Style.RESET_ALL}")
            return False
        
        return True
    
    def _detect_linux_distro(self):
        """Detecta la distribución de Linux"""
        import os
        
        try:
            with open('/etc/os-release', 'r') as f:
                content = f.read().lower()
                if 'ubuntu' in content:
                    return 'ubuntu'
                elif 'debian' in content:
                    return 'debian'
                elif 'fedora' in content:
                    return 'fedora'
                elif 'centos' in content:
                    return 'centos'
                elif 'rhel' in content or 'red hat' in content:
                    return 'rhel'
                elif 'arch' in content:
                    return 'arch'
        except:
            pass
        
        return 'unknown'
    
    def _install_dotnet_universal_linux(self):
        """Instala .NET usando el script universal de Microsoft"""
        commands = [
            ["wget", "https://dot.net/v1/dotnet-install.sh", "-O", "dotnet-install.sh"],
            ["chmod", "+x", "dotnet-install.sh"],
            ["./dotnet-install.sh", "--channel", "8.0"],
            ["echo", 'export PATH="$PATH:$HOME/.dotnet"', ">>", "$HOME/.bashrc"]
        ]
        
        for cmd in commands:
            self._run_installation_command(cmd)
    
    def _download_dotnet_windows(self):
        """Descarga .NET SDK para Windows manualmente"""
        import webbrowser
        print(f"{Fore.YELLOW}🌐 Abriendo página de descarga de .NET SDK...{Style.RESET_ALL}")
        webbrowser.open("https://dotnet.microsoft.com/download")
        print(f"{Fore.CYAN}📋 Por favor descarga e instala .NET SDK manualmente{Style.RESET_ALL}")
    
    def _download_buildtools_windows(self):
        """Descarga Build Tools para Windows manualmente"""
        import webbrowser
        print(f"{Fore.YELLOW}🌐 Abriendo página de descarga de Build Tools...{Style.RESET_ALL}")
        webbrowser.open("https://visualstudio.microsoft.com/downloads/#build-tools-for-visual-studio-2022")
        print(f"{Fore.CYAN}📋 Por favor descarga e instala Build Tools manualmente{Style.RESET_ALL}")
    
    def _show_manual_instructions(self, dotnet_available, msbuild_available):
        """Muestra instrucciones manuales de instalación"""
        print(f"\n{Fore.CYAN}📋 INSTRUCCIONES MANUALES:{Style.RESET_ALL}")
        
        if not dotnet_available:
            print(f"\n{Fore.YELLOW}🔸 .NET SDK:{Style.RESET_ALL}")
            print("  1. Visita: https://dotnet.microsoft.com/download")
            print("  2. Descarga la última versión de .NET SDK")
            print("  3. Ejecuta el instalador")
            print("  4. Verifica con: dotnet --version")
        
        if not msbuild_available:
            print(f"\n{Fore.YELLOW}🔸 MSBuild:{Style.RESET_ALL}")
            print("  Windows:")
            print("    1. Descarga Visual Studio Build Tools 2022")
            print("    2. Selecciona '.NET build tools'")
            print("  Linux/macOS:")
            print("    MSBuild se incluye con .NET SDK")
    
    def _get_dotnet_version(self):
        """Obtiene la versión de dotnet CLI"""
        import subprocess
        try:
            result = subprocess.run(['dotnet', '--version'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return f"v{result.stdout.strip()}"
        except:
            pass
        return "No disponible"
    
    def _get_dotnet_detailed_info(self):
        """Obtiene información detallada de .NET SDK"""
        import subprocess
        info = {
            'version': 'No disponible',
            'sdks': [],
            'runtimes': []
        }
        
        try:
            # Obtener versión principal
            result = subprocess.run(['dotnet', '--version'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                info['version'] = f"v{result.stdout.strip()}"
            
            # Obtener SDKs instalados
            result = subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                for line in result.stdout.strip().split('\n'):
                    if line.strip():
                        sdk_version = line.split()[0]
                        info['sdks'].append(sdk_version)
            
            # Obtener runtimes instalados
            result = subprocess.run(['dotnet', '--list-runtimes'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                runtimes = set()
                for line in result.stdout.strip().split('\n'):
                    if line.strip():
                        parts = line.split()
                        if len(parts) >= 2:
                            runtime_name = f"{parts[0]} {parts[1]}"
                            runtimes.add(runtime_name)
                info['runtimes'] = list(runtimes)
        except:
            pass
        
        return info
    
    def _get_msbuild_version(self):
        """Obtiene la versión de MSBuild con múltiples métodos"""
        import subprocess
        
        # Método 1: Comando directo msbuild
        try:
            result = subprocess.run(['msbuild', '/version'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                for line in lines:
                    if 'Microsoft' in line and 'Build Engine' in line:
                        return line.strip()
                return f"v{lines[-1].strip()}" if lines else "Disponible"
        except:
            pass
        
        # Método 2: MSBuild via dotnet
        try:
            result = subprocess.run(['dotnet', 'msbuild', '/version'], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                for line in lines:
                    if 'Microsoft' in line and 'Build Engine' in line:
                        return f"{line.strip()} (via dotnet)"
                return "Disponible (via dotnet)"
        except:
            pass
        
        # Método 3: Buscar en rutas de Visual Studio
        import os
        vs_paths = [
            r"C:\Program Files\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files\Microsoft Visual Studio\2022\Community\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files\Microsoft Visual Studio\2022\Professional\MSBuild\Current\Bin\MSBuild.exe",
            r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\MSBuild\Current\Bin\MSBuild.exe"
        ]
        
        for path in vs_paths:
            if os.path.exists(path):
                try:
                    result = subprocess.run([path, '/version'], capture_output=True, text=True, timeout=10)
                    if result.returncode == 0:
                        lines = result.stdout.strip().split('\n')
                        for line in lines:
                            if 'Microsoft' in line and 'Build Engine' in line:
                                vs_type = "BuildTools" if "BuildTools" in path else "Community" if "Community" in path else "Professional" if "Professional" in path else "Enterprise"
                                return f"{line.strip()} (VS {vs_type})"
                        return f"Disponible (VS {vs_type})"
                except:
                    continue
        
        return "No disponible"
    
    def _handle_system_status(self):
        """Muestra información detallada del sistema y diagnóstico de herramientas instaladas"""
        self._clear_screen()
        self._print_header("📊 ESTADO DETALLADO DEL SISTEMA Y HERRAMIENTAS 📊")
        import platform, sys, os
        print(f"{Fore.CYAN}🖥️ INFORMACIÓN DEL SISTEMA:{Style.RESET_ALL}")
        print(f"  Sistema Operativo: {platform.system()} {platform.release()}")
        print(f"  Arquitectura: {platform.machine()}")
        print(f"  Procesador: {platform.processor()}")
        print(f"  Python: {sys.version}")
        print(f"  Directorio de trabajo: {os.getcwd()}")

        print(f"\n{Fore.CYAN}🔧 DIAGNÓSTICO DE HERRAMIENTAS INSTALADAS:{Style.RESET_ALL}")
        self._enhanced_system_status()

        print(f"\n{Fore.CYAN}📁 CONFIGURACIONES DISPONIBLES:{Style.RESET_ALL}")
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if os.path.exists(configs_dir):
            json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
            print(f"  {len(json_files)} configuraciones encontradas.")
        else:
            print("  No existe el directorio de configuraciones.")
        self._wait_for_user()
        # Validar y mostrar información del JSON
        try:
            is_valid, config_data = self._validate_json_config(file_path)
            if is_valid:
                print(f"\n{Fore.GREEN}¿Deseas ejecutar esta configuración?{Style.RESET_ALL}")
                execute_choice = input(f"{Fore.CYAN}(s/n): {Style.RESET_ALL}").strip().lower()
                if execute_choice in ['s', 'si', 'y', 'yes']:
                    # Ejecutar la configuración
                    self._execute_json_config(selected_file, config_data)
                else:
                    print(f"{Fore.YELLOW}Operación cancelada{Style.RESET_ALL}")
            self._wait_for_user()
        except ValueError:
            print(f"{Fore.RED}❌ Por favor ingresa un número válido{Style.RESET_ALL}")
            self._wait_for_user()
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
            self._wait_for_user()
    
    def _execute_json_config(self, config_name):
        """Ejecuta una configuración JSON específica con manejo robusto de errores"""
        config_path = self.configs_dir / f"{config_name}.json"
        
        if not config_path.exists():
            print(f"{Fore.RED}❌ Archivo de configuración no encontrado: {config_path}{Style.RESET_ALL}")
            return False
        
        max_attempts = 3
        attempt = 0
        
        while attempt < max_attempts:
            try:
                print(f"\n{Fore.CYAN}📄 Cargando configuración: {config_name}.json (intento {attempt + 1}/{max_attempts}){Style.RESET_ALL}")
                
                with open(config_path, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                
                # Validar y completar la configuración
                config_data = self._validate_and_complete_json_config(config_data, config_name)
                
              
                
                # Crear objeto DeployConfig
                deploy_config = DeployConfig(
                    name=config_name,
                    deploy_type="auto-detect",
                    build_config={
                        'tool': config_data.get('build_tool', 'dotnet'),
                        'command': 'build',
                        'configuration': config_data.get('build_configuration', 'Release'),
                        'clean': config_data.get('clean_build', True)
                    },
                    deploy_target=config_data.get('destino', {}),
                    repo=config_data.get('repo', ''),
                    branch=config_data.get('branch', 'main'),
                    local_source_path=None,
                    sln_files=config_data.get('sln_files', []),
                    exclude_patterns=config_data.get('exclude_patterns', ["*.pdb", "*.xml", "*.log"]),
                    destino=config_data.get('destino', {})
                )
                
                # Ejecutar deployment
                print(f"\n{Fore.GREEN}🚀 Iniciando deployment con configuración: {config_name}{Style.RESET_ALL}")
                success = self.deployer.deploy_from_config(deploy_config)
                
                if success:
                    print(f"\n{Fore.GREEN}✅ Deployment completado exitosamente{Style.RESET_ALL}")
                    return True
                else:
                    print(f"\n{Fore.RED}❌ Deployment falló en intento {attempt + 1}{Style.RESET_ALL}")
                    if attempt < max_attempts - 1:
                        print(f"{Fore.YELLOW}🔄 Reintentando con configuración simplificada...{Style.RESET_ALL}")
                        # Simplificar configuración para el siguiente intento
                        config_data = self._simplify_config_for_retry(config_data)
                    else:
                        print(f"{Fore.YELLOW}🔄 Intentando recuperación de emergencia...{Style.RESET_ALL}")
                        return self._attempt_deployment_recovery(config_data, config_name)
                
                attempt += 1
                
            except json.JSONDecodeError as e:
                print(f"{Fore.RED}❌ Error al parsear JSON: {e}{Style.RESET_ALL}")
                print(f"{Fore.YELLOW}💡 Verifica la sintaxis del archivo {config_name}.json{Style.RESET_ALL}")
                return False
            except KeyboardInterrupt:
                print(f"\n{Fore.RED}❌ Operación cancelada por el usuario{Style.RESET_ALL}")
                return False
            except Exception as e:
                print(f"{Fore.RED}❌ Error ejecutando configuración (intento {attempt + 1}): {e}{Style.RESET_ALL}")
                if attempt < max_attempts - 1:
                    print(f"{Fore.YELLOW}🔄 Reintentando...{Style.RESET_ALL}")
                    attempt += 1
                else:
                    print(f"{Fore.YELLOW}🔄 Intentando recuperación de emergencia...{Style.RESET_ALL}")
                    try:
                        with open(config_path, 'r', encoding='utf-8') as f:
                            config_data = json.load(f)
                        return self._emergency_config_recovery(config_data, config_name)
                    except Exception as recovery_error:
                        print(f"{Fore.RED}❌ Error en recuperación de emergencia: {recovery_error}{Style.RESET_ALL}")
                        return False
        
        print(f"{Fore.RED}❌ Máximo de intentos alcanzado para {config_name}{Style.RESET_ALL}")
        return False

    def _simplify_config_for_retry(self, config_data):
        """Simplifica la configuración para reintentos"""
        simplified = config_data.copy()
        # Simplificar configuraciones que pueden causar problemas
        simplified['clean_build'] = False
        simplified['run_tests'] = False
        simplified['incremental_build'] = True
        return simplified

    def _emergency_config_recovery(self, config_data, config_name):
        """Método de recuperación de emergencia"""
        print(f"\n{Fore.RED}🚨 RECUPERACIÓN DE EMERGENCIA: {config_name}{Style.RESET_ALL}")
        
        # Crear configuración mínima
        emergency_config = DeployConfig(
            name="Emergency Deploy",
            deploy_type="auto-detect",
            build_config={
                'tool': 'dotnet',
                'command': 'build',
                'configuration': 'Release',
                'clean': True
            },
            deploy_target=config_data.get('destino', {"tipo": "local", "ruta": "./deploy"}),
            repo=config_data.get('repo', ''),
            branch=config_data.get('branch', 'main'),
            local_source_path=None,
            sln_files=config_data.get('sln_files', []),
            exclude_patterns=["*.pdb", "*.xml", "*.log"],
            destino=config_data.get('destino', {"tipo": "local", "ruta": "./deploy"})
        )
        
        try:
            success = self.deployer.deploy_from_config(emergency_config)
            return success
        except Exception as e:
            print(f"{Fore.RED}❌ Error en recuperación de emergencia: {e}{Style.RESET_ALL}")
            return False

    def _validate_and_complete_json_config(self, config_data, config_name):
        """Valida y completa datos del JSON con valores por defecto inteligentes"""
        print(f"{Fore.CYAN}🔍 Validando configuración JSON: {config_name}{Style.RESET_ALL}")
        
        # MEJORADO: Mapear sln_file a sln_files con validación robusta
        if 'sln_file' in config_data:
            sln_file_value = config_data['sln_file']
            print(f"{Fore.BLUE}🔍 Detectado campo 'sln_file': {sln_file_value} (tipo: {type(sln_file_value).__name__}){Style.RESET_ALL}")
            
            if isinstance(sln_file_value, list):
                config_data['sln_files'] = sln_file_value
                print(f"{Fore.GREEN}✅ Mapeado 'sln_file' (lista) a 'sln_files': {config_data['sln_files']}{Style.RESET_ALL}")
            elif isinstance(sln_file_value, str):
                config_data['sln_files'] = [sln_file_value]
                print(f"{Fore.GREEN}✅ Mapeado 'sln_file' (string) a 'sln_files': {config_data['sln_files']}{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}❌ Tipo de 'sln_file' no válido: {type(sln_file_value)}{Style.RESET_ALL}")
                config_data['sln_files'] = []
            
            # Remover el campo original para evitar confusión
            del config_data['sln_file']
        
        # Validar que sln_files sea una lista válida
        if 'sln_files' in config_data:
            if not isinstance(config_data['sln_files'], list):
                print(f"{Fore.YELLOW}[WARNING] 'sln_files' no es una lista, convirtiendo...{Style.RESET_ALL}")
                if isinstance(config_data['sln_files'], str):
                    config_data['sln_files'] = [config_data['sln_files']]
                else:
                    config_data['sln_files'] = []
            
            # Filtrar archivos vacíos o None
            config_data['sln_files'] = [f for f in config_data['sln_files'] if f and isinstance(f, str)]
            print(f"{Fore.BLUE}📁 Archivos .sln válidos: {len(config_data['sln_files'])}{Style.RESET_ALL}")
            for i, sln_file in enumerate(config_data['sln_files'], 1):
                print(f"  {i}. {sln_file}")
        
        # Validar repositorio
        if not config_data.get("repo"):
            print(f"{Fore.YELLOW}[WARNING] No se encontro repositorio en JSON{Style.RESET_ALL}")
            repo = input(f"{Fore.CYAN}URL del repositorio: {Style.RESET_ALL}").strip()
            if repo:
                config_data["repo"] = repo
        
        # Auto-detectar archivos .sln si no están especificados o están vacíos
        if not config_data.get('sln_files'):
            print(f"{Fore.YELLOW}🔍 Archivos .sln no especificados, auto-detectando...{Style.RESET_ALL}")
            current_dir = os.getcwd()
            sln_files = list(Path(current_dir).rglob("*.sln"))
            if sln_files:
                config_data['sln_files'] = [str(sln) for sln in sln_files]
                print(f"{Fore.GREEN}✅ Auto-detectados archivos .sln: {len(sln_files)} archivos{Style.RESET_ALL}")
                for i, sln_file in enumerate(config_data['sln_files'], 1):
                    print(f"  {i}. {sln_file}")
            else:
                sln_path = input(f"{Fore.CYAN}Ruta del archivo .sln: {Style.RESET_ALL}").strip()
                if sln_path:
                    config_data["sln_files"] = [sln_path]
        
        # Completar valores por defecto
        defaults = {
            "branch": "main",
            "build_tool": "dotnet",
            "build_configuration": "Release",
            "clean_build": True,
            "incremental_build": False,
            "run_tests": False,
            "timeout": 300,
            "exclude_patterns": ["*.pdb", "*.xml", "*.log"]
        }
        
        for key, default_value in defaults.items():
            if key not in config_data:
                config_data[key] = default_value
        
        # Validar destino
        if not config_data.get("destino"):
            print(f"{Fore.YELLOW}[WARNING] No se encontro configuracion de destino{Style.RESET_ALL}")
            dest_path = input(f"{Fore.CYAN}Ruta de destino [./deploy]: {Style.RESET_ALL}").strip() or "./deploy"
            config_data["destino"] = {
                "tipo": "local",
                "ruta": dest_path,
                "crear_timestamp": True
            }
        
        # Validar campos críticos
        missing_critical = []
        for field in critical_fields:
            if field not in config_data or not config_data[field]:
                missing_critical.append(field)
        
        # Auto-detectar archivos .sln si no están especificados o están vacíos
        if 'sln_files' in missing_critical or not config_data.get('sln_files'):
            print(f"{Fore.YELLOW}🔍 Archivos .sln no especificados o vacíos, auto-detectando...{Style.RESET_ALL}")
            current_dir = os.getcwd()
            sln_files = list(Path(current_dir).rglob("*.sln"))
            if sln_files:
                config_data['sln_files'] = [str(sln) for sln in sln_files]
                print(f"{Fore.GREEN}✅ Auto-detectados archivos .sln: {len(sln_files)} archivos{Style.RESET_ALL}")
                for i, sln_file in enumerate(config_data['sln_files'], 1):
                    print(f"  {i}. {sln_file}")
                if 'sln_files' in missing_critical:
                    missing_critical.remove('sln_files')
            else:
                print(f"{Fore.RED}❌ No se encontraron archivos .sln en el directorio actual{Style.RESET_ALL}")
        
        # Completar campos opcionales
        for field, default_value in optional_fields.items():
            if field not in config_data:
                config_data[field] = default_value
                print(f"{Fore.BLUE}➕ Campo completado '{field}': {default_value}{Style.RESET_ALL}")
        
        # Validar estructura de destino
        if 'destino' in config_data and isinstance(config_data['destino'], dict):
            destino = config_data['destino']
            if 'tipo' not in destino:
                destino['tipo'] = 'local'
                print(f"{Fore.BLUE}➕ Tipo de destino completado: local{Style.RESET_ALL}")
            if destino.get('tipo') == 'local' and 'ruta' not in destino:
                destino['ruta'] = './deploy'
                print(f"{Fore.BLUE}➕ Ruta de destino completada: ./deploy{Style.RESET_ALL}")
        
        # MEJORADO: Manejo de campos críticos faltantes con límite de intentos
        if missing_critical:
            print(f"\n{Fore.YELLOW}[WARNING] Campos criticos faltantes: {', '.join(missing_critical)}{Style.RESET_ALL}")
            max_attempts = 3
            for field in missing_critical:
                attempts = 0
                while attempts < max_attempts:
                    try:
                        if field == 'repo':
                            repo_url = input(f"{Fore.CYAN}URL del repositorio (intento {attempts + 1}/{max_attempts}): {Style.RESET_ALL}").strip()
                            if repo_url:
                                config_data['repo'] = repo_url
                                break
                            else:
                                print(f"{Fore.RED}❌ URL del repositorio requerida{Style.RESET_ALL}")
                        elif field == 'destino':
                            dest_path = input(f"{Fore.CYAN}Ruta de destino [./deploy] (intento {attempts + 1}/{max_attempts}): {Style.RESET_ALL}").strip() or "./deploy"
                            config_data['destino'] = {"tipo": "local", "ruta": dest_path}
                            break
                        elif field == 'sln_files':
                            sln_input = input(f"{Fore.CYAN}Ruta del archivo .sln (intento {attempts + 1}/{max_attempts}): {Style.RESET_ALL}").strip()
                            if sln_input:
                                config_data['sln_files'] = [sln_input]
                                break
                            else:
                                print(f"{Fore.RED}❌ Archivo .sln requerido{Style.RESET_ALL}")
                        attempts += 1
                    except KeyboardInterrupt:
                        print(f"\n{Fore.RED}❌ Operación cancelada por el usuario{Style.RESET_ALL}")
                        raise
                    except Exception as e:
                        print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
                        attempts += 1
                
                if attempts >= max_attempts:
                    print(f"{Fore.RED}❌ Máximo de intentos alcanzado para el campo '{field}'{Style.RESET_ALL}")
                    raise ValueError(f"No se pudo completar el campo crítico '{field}' después de {max_attempts} intentos")
        
        print(f"{Fore.GREEN}✅ Configuración JSON validada y completada{Style.RESET_ALL}")
        return config_data

    def _show_config_debug_info(self, config_data):
        """Muestra información detallada de debug sobre la configuración"""
        
        # Campos críticos
        critical_fields = ["repo", "sln_files", "sln_file", "destino"]
        for field in critical_fields:
            if field in config_data:
                value = config_data[field]
                if isinstance(value, (list, dict)):
                    print(f"  ✅ {field}: {type(value).__name__} con {len(value)} elementos")
                else:
                    print(f"  ✅ {field}: {value}")
            else:
                print(f"  ❌ {field}: NO ENCONTRADO")
        
        # Campos opcionales
        optional_fields = ["branch", "build_tool", "build_configuration", "clean_build"]
        print(f"\n{Fore.CYAN}📋 Campos opcionales:{Style.RESET_ALL}")
        for field in optional_fields:
            value = config_data.get(field, "NO DEFINIDO")
            print(f"  📄 {field}: {value}")
        
        # Estructura completa
        print(f"\n{Fore.CYAN}📊 Estructura completa del JSON:{Style.RESET_ALL}")
        import json
        try:
            formatted_json = json.dumps(config_data, indent=2, ensure_ascii=False)
            print(formatted_json[:500] + "..." if len(formatted_json) > 500 else formatted_json)
        except Exception as e:
            print(f"  ❌ Error formateando JSON: {e}")

    def _attempt_deployment_recovery(self, *args, **kwargs):
        """Intenta recuperar un deployment fallido - maneja múltiples formatos de parámetros"""
        print(f"{Fore.CYAN}🔧 Intentando recuperación de deployment...{Style.RESET_ALL}")
        
        # Determinar el formato de los parámetros
        if len(args) == 2:
            # Formato: (config_data, config_name)
            config_data, config_name = args
            return self._attempt_json_config_recovery(config_data, config_name)
        elif len(args) == 4:
            # Formato: (deploy_type, source_cfg, build_cfg, dest_cfg)
            deploy_type, source_cfg, build_cfg, dest_cfg = args
            return self._attempt_wizard_deployment_recovery(deploy_type, source_cfg, build_cfg, dest_cfg)
        else:
            raise ValueError(f"Parámetros incorrectos para _attempt_deployment_recovery: {args}")
    
    def _attempt_wizard_deployment_recovery(self, deploy_type, source_cfg, build_cfg, dest_cfg):
        """Recuperación específica para deployments del wizard"""
        # Crear configuración simplificada
        recovery_config = DeployConfig(
            name="Recovery Deploy",
            deploy_type="auto-detect",
            build_config={
                'tool': 'dotnet',
                'command': 'build',
                'configuration': 'Release',
                'clean': True
            },
            deploy_target=dest_cfg or {"tipo": "local", "ruta": "./deploy"},
            repo=source_cfg.get('repo', ''),
            branch=source_cfg.get('branch', 'main'),
            local_source_path=None,
            sln_files=source_cfg.get('sln_files', []),
            exclude_patterns=["*.pdb", "*.xml", "*.log"],
            destino=dest_cfg or {"tipo": "local", "ruta": "./deploy"}
        )
        
        return self._execute_recovery_config(recovery_config)
    
    def _attempt_json_config_recovery(self, config_data, config_name):
        """Recuperación específica para configuraciones JSON"""
        # Crear configuración de emergencia simplificada
        emergency_config = DeployConfig(
            name="Emergency Deploy",
            deploy_type="auto-detect",
            build_config={
                'tool': 'dotnet',
                'command': 'build',
                'configuration': 'Release',
                'clean': True
            },
            deploy_target={"tipo": "local", "ruta": "./deploy"},
            repo=config_data.get('repo', ''),
            branch=config_data.get('branch', 'main'),
            local_source_path=None,
            sln_files=config_data.get('sln_files', []),
            exclude_patterns=["*.pdb", "*.xml", "*.log"],
            destino={"tipo": "local", "ruta": "./deploy"}
        )
        
        return self._execute_recovery_config(emergency_config)
    
    def _execute_recovery_config(self, recovery_config):
        """Ejecuta la configuración de recuperación"""
        print(f"{Fore.YELLOW}🔄 Reintentando deployment con configuración simplificada...{Style.RESET_ALL}")
        
        try:
            success = self.deployer.deploy_from_config(recovery_config)
            if success:
                print(f"{Fore.GREEN}✅ ¡Recuperación exitosa! Deployment completado{Style.RESET_ALL}")
                return True
            else:
                print(f"{Fore.RED}❌ Recuperación falló - deployment no exitoso{Style.RESET_ALL}")
                return False
        except Exception as e:
            print(f"{Fore.RED}❌ Error en recuperación: {e}{Style.RESET_ALL}")
            raise

    # === HELPER METHODS FOR CONFIG EDITING ===
    
    def _edit_source_config(self, config_data):
        """Edita la configuración de fuente"""
        if 'repo' in config_data:
            new_repo = self._get_input("Nueva URL del repositorio", default=config_data['repo'], allow_empty_exit=True)
            if new_repo:
                config_data['repo'] = new_repo
            new_branch = self._get_input("Nueva rama", default=config_data.get('branch', 'main'))
            config_data['branch'] = new_branch
        elif 'local_source_path' in config_data:
            new_path = self._get_input("Nueva ruta local", default=config_data['local_source_path'], allow_empty_exit=True)
            if new_path:
                config_data['local_source_path'] = new_path

    def _edit_build_config(self, config_data):
        """Edita la configuración de build"""
        current_tool = config_data.get('build_tool', 'dotnet')
        tool_choice = self._get_user_choice(
            f"Herramienta actual: {current_tool}. ¿Cambiar?",
            {
                "1": "⚙️ dotnet CLI",
                "2": "🔧 MSBuild",
                "0": "🔙 Mantener actual"
            }
        )
        
        if tool_choice == "1":
            config_data['build_tool'] = 'dotnet'
        elif tool_choice == "2":
            config_data['build_tool'] = 'msbuild'

    def _edit_destination_config(self, config_data):
        """Edita la configuración de destino"""
        if 'destino' in config_data:
            destino = config_data['destino']
            if destino.get('tipo') == 'local':
                new_path = self._get_input("Nueva ruta de destino", default=destino.get('ruta'), allow_empty_exit=True)
                if new_path:
                    destino['ruta'] = new_path
            elif destino.get('tipo') == 'remote':
                new_host = self._get_input("Nuevo host", default=destino.get('host'), allow_empty_exit=True)
                if new_host:
                    destino['host'] = new_host
                new_user = self._get_input("Nuevo usuario", default=destino.get('user'), allow_empty_exit=True)
                if new_user:
                    destino['user'] = new_user

    def _edit_exclude_patterns(self, config_data):
        """Edita los patrones de exclusión"""
        current_patterns = config_data.get('exclude_patterns', [])
        current_str = ', '.join(current_patterns)
        new_patterns = self._get_input("Patrones de exclusión", default=current_str, allow_empty_exit=True)
        if new_patterns is not None:
            config_data['exclude_patterns'] = [p.strip() for p in new_patterns.split(',') if p.strip()]

    def _edit_full_json(self, config_data):
        """Permite editar el JSON completo"""
        print(f"\n{Fore.YELLOW}[WARNING] Edicion avanzada - Modifica el JSON completo{Style.RESET_ALL}")
        print(f"{Fore.CYAN}JSON actual:{Style.RESET_ALL}")
        current_json = json.dumps(config_data, indent=2, ensure_ascii=False)
        print(current_json)
        
        print(f"\n{Fore.YELLOW}Copia el JSON, modifícalo y pégalo de vuelta{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Presiona Enter 3 veces para cancelar{Style.RESET_ALL}")
        
        new_json = self._get_input("Nuevo JSON", allow_empty_exit=True)
        if new_json:
            try:
                new_config = json.loads(new_json)
                config_data.clear()
                config_data.update(new_config)
                print(f"{Fore.GREEN}✅ JSON actualizado correctamente{Style.RESET_ALL}")
            except json.JSONDecodeError as e:
                print(f"{Fore.RED}❌ Error en el JSON: {e}{Style.RESET_ALL}")

    # === SLACK NOTIFICATION SYSTEM ===
    
    def _send_slack_notification(self, message_type: str, config: 'DeployConfig', 
                                 status: str, details: Dict = None, error: str = None):
        """Envía notificación completa a Slack sobre el deployment"""
        try:
            # Determinar color y emoji según el estado
            if status == "success":
                color = "#36a64f"  # Verde
                emoji = "✅"
            elif status == "warning":
                color = "#ff9500"  # Naranja
                emoji = "[WARNING]"
            elif status == "error":
                color = "#ff0000"  # Rojo
                emoji = "❌"
            else:
                color = "#0099cc"  # Azul
                emoji = "🚀"
            
            # Información básica del deployment
            _bc = getattr(config, 'build_config', {}) or {}
            _tool = _bc.get('tool', 'auto')
            _cfg = _bc.get('configuration', 'Release')
            config_name = getattr(config, 'name', f"Deploy-{_tool}-{int(time.time())}")
            build_tool = _tool
            build_config = _cfg
            
            # Información de destino
            destino = getattr(config, 'destino', {}) or getattr(config, 'deploy_target', {})
            deploy_type = destino.get('tipo', 'local')
            
            # Rutas
            source_info = ""
            if hasattr(config, 'repo') and config.repo:
                source_info = f"📂 *Repositorio:* `{config.repo}`\n📌 *Rama:* `{getattr(config, 'branch', 'main')}`"
            elif hasattr(config, 'local_source_path'):
                source_info = f"📂 *Ruta Local:* `{config.local_source_path}`"
            else:
                source_info = "📂 *Fuente:* Auto-detectada"
            
            # Información de destino
            dest_info = ""
            if deploy_type == 'local':
                dest_info = f"🏠 *Destino Local:* `{destino.get('ruta', './deploy')}`"
            elif deploy_type == 'remote':
                dest_info = f"☁️ *Servidor Remoto:* `{destino.get('usuario', 'user')}@{destino.get('host', 'server')}:{destino.get('ruta', '/deploy')}`"
            elif deploy_type == 'github':
                dest_info = f"📦 *GitHub:* `{destino.get('repo', 'repository')}`"
            
            # Archivos excluidos
            exclude_patterns = getattr(config, 'exclude_patterns', [])
            exclude_info = f"🚫 *Archivos Excluidos:* `{', '.join(exclude_patterns)}`" if exclude_patterns else ""
            
            # Detalles adicionales
            additional_info = ""
            if details:
                if 'files_copied' in details:
                    additional_info += f"📁 *Archivos Copiados:* {details['files_copied']}\n"
                if 'build_time' in details:
                    additional_info += f"⏱️ *Tiempo de Build:* {details['build_time']:.2f}s\n"
                if 'deploy_time' in details:
                    additional_info += f"🚀 *Tiempo de Deploy:* {details['deploy_time']:.2f}s\n"
                if 'warnings' in details and details['warnings']:
                    additional_info += f"[WARNING] *Advertencias:* {len(details['warnings'])}\n"
            
            # Mensaje de error si existe
            error_info = ""
            if error:
                error_info = f"\n❌ *Error:*\n```{error[:500]}{'...' if len(error) > 500 else ''}```"
            
            # Construir el mensaje
            title = f"{emoji} Deployment {status.upper()}: {config_name}"
            
            payload = {
                "attachments": [
                    {
                        "color": color,
                        "title": title,
                        "fields": [
                            {
                                "title": "🔧 Configuración de Build",
                                "value": f"*Herramienta:* `{build_tool}`\n*Configuración:* `{build_config}`",
                                "short": True
                            },
                            {
                                "title": "🎯 Tipo de Deployment",
                                "value": f"*Tipo:* `{deploy_type.upper()}`",
                                "short": True
                            },
                            {
                                "title": "📍 Información de Fuente",
                                "value": source_info,
                                "short": False
                            },
                            {
                                "title": "🎯 Información de Destino", 
                                "value": dest_info,
                                "short": False
                            }
                        ],
                        "footer": f"Python Deployer V{VERSION}",
                        "ts": int(time.time())
                    }
                ]
            }
            
            # Agregar información adicional si existe
            if exclude_info:
                payload["attachments"][0]["fields"].append({
                    "title": "🚫 Exclusiones",
                    "value": exclude_info,
                    "short": False
                })
            
            if additional_info:
                payload["attachments"][0]["fields"].append({
                    "title": "📊 Estadísticas",
                    "value": additional_info.strip(),
                    "short": False
                })
            
            if error_info:
                payload["attachments"][0]["fields"].append({
                    "title": "❌ Detalles del Error",
                    "value": error_info,
                    "short": False
                })
            
            # Enviar notificación
            response = requests.post(SLACK_WEBHOOK_URL, json=payload, timeout=10)
            if response.status_code == 200:
                self.logger.info("📱 Notificación enviada a Slack exitosamente", color=Fore.GREEN)
            else:
                self.logger.warning(f"[WARNING] Error enviando notificacion a Slack: {response.status_code}")
                
        except Exception as e:
            self.logger.warning(f"[WARNING] Error enviando notificacion a Slack: {e}")

    def _print_header(self, title: str):
        """Imprime un encabezado estilizado."""
        separator = "=" * 60
        self.logger.info(f"\n{separator}", color=Fore.CYAN)
        self.logger.info(f"{title:^60}", color=Fore.CYAN)
        self.logger.info(f"{separator}\n", color=Fore.CYAN)

    def _wait_for_user(self, message: str = "Presiona Enter para continuar..."):
        """Espera a que el usuario presione Enter."""
        input(f"\n{Fore.YELLOW}{message}{Style.RESET_ALL}")

    def _get_user_choice(self, prompt: str, options: Dict[str, str]) -> str:
        """Muestra opciones y obtiene una elección válida del usuario."""
        while True:
            print(prompt)
            for key, value in options.items():
                print(f"  {Fore.WHITE}{key}.{Style.RESET_ALL} {value}")
            choice = input(f"\n{Fore.CYAN}Tu opción: {Style.RESET_ALL}").strip()
            if choice in options:
                return choice
            print(f"{Fore.RED}Opción no válida. Inténtalo de nuevo.{Style.RESET_ALL}")

    def run(self):
        """Inicia el wizard principal mejorado."""
        while True:
            self._clear_screen()
            self._print_header(f"PYTHON DEPLOYER V{VERSION} WIZARD")
            
            # Mostrar información del sistema
            self._display_system_info()
            
            print(f"{Fore.CYAN}¿Qué acción deseas realizar?{Style.RESET_ALL}")
            print(f"  1. 🚀 Deploy")
            print(f"  2. 🔧 Solo Build (sin deployment)")
            print(f"  3. 🌐 Deploy en IIS (con versionado inteligente)")
            print(f"  4. 🔄 Rollback IIS")
            print(f"  5. 📋 Gestión de Configuraciones")
            print(f"  6. 📊 Estado del Sistema")
            print(f"  7. 🔍 Check Status & Instalar Herramientas")
            print(f"  0. ❌ Salir")
            print()
            
            choice = input(f"{Fore.CYAN}Tu opción: {Style.RESET_ALL}").strip()
            if choice == "0":
                self.logger.success("¡Hasta luego!")
                break
            elif choice == "1":
                self._handle_deploy_menu()
            elif choice == "2":
                self._run_build_only_wizard()
            elif choice == "3":
                self._run_iis_deploy_wizard()
            elif choice == "4":
                self._run_iis_rollback_wizard()
            elif choice == "5":
                self._run_config_management_wizard()
            elif choice == "6":
                self._handle_enhanced_system_status()
            elif choice == "7":
                self._handle_check_status_and_install()
    
    def _handle_deploy_menu(self):
        """Maneja el menú de deployment con todas las opciones"""
        while True:
            self._clear_screen()
            self._print_header("🚀 OPCIONES DE DEPLOYMENT")
            
            choice = self._get_user_choice(
                f"{Fore.GREEN}¿Qué tipo de deployment deseas realizar?{Style.RESET_ALL}",
                {
                    "1": "🏠 Local (a una carpeta en esta máquina)",
                    "2": "☁️ Remoto (a un servidor vía SSH)",
                    "3": "📦 GitHub (a un repositorio)",
                    "4": "📄 Usar Configuración JSON",
                    "0": "🔙 Volver al menú principal"
                }
            )
            
            if choice == "0":
                return
            elif choice == "1":
                self._run_local_wizard()
                return
            elif choice == "2":
                self._run_remote_wizard()
                return
            elif choice == "3":
                self._run_github_wizard()
                return
            elif choice == "4":
                try:
                    print(f"\n{Fore.CYAN}🐛 DEBUG: Iniciando _handle_json_config()...{Style.RESET_ALL}")
                    self._handle_json_config()
                except Exception as e:
                    print(f"\n{Fore.RED}🐛 DEBUG ERROR: {type(e).__name__}: {str(e)}{Style.RESET_ALL}")
                    print(f"{Fore.YELLOW}📍 Ubicación del error: Método _handle_json_config(){Style.RESET_ALL}")
                    import traceback
                    print(f"\n{Fore.MAGENTA}🔍 Stack trace completo:{Style.RESET_ALL}")
                    traceback.print_exc()
                    self._wait_for_user()
                return
    
    def _handle_json_config(self):
        """Maneja la configuración JSON para deployment"""
        try:
            print(f"\n{Fore.CYAN}🐛 DEBUG: Método _handle_json_config() ejecutándose...{Style.RESET_ALL}")
            
            # Verificar qué objeto tenemos disponible
            print(f"{Fore.CYAN}🐛 DEBUG: Tipo de self: {type(self).__name__}{Style.RESET_ALL}")
            print(f"{Fore.CYAN}🐛 DEBUG: Tipo de self.deployer: {type(self.deployer).__name__}{Style.RESET_ALL}")
            
            # Listar métodos disponibles en self.deployer
            deployer_methods = [method for method in dir(self.deployer) if not method.startswith('_')]
            print(f"{Fore.CYAN}🐛 DEBUG: Métodos disponibles en deployer: {deployer_methods[:10]}...{Style.RESET_ALL}")
            
            # Buscar el método correcto
            if hasattr(self, 'deploy_with_existing_config'):
                print(f"{Fore.GREEN}✅ Método encontrado en WizardManager (self){Style.RESET_ALL}")
                self.deploy_with_existing_config()
            elif hasattr(self.deployer, 'deploy_with_existing_config'):
                print(f"{Fore.GREEN}✅ Método encontrado en PyDeployer{Style.RESET_ALL}")
                self.deployer.deploy_with_existing_config()
            else:
                # Crear una implementación básica inline
                print(f"{Fore.YELLOW}⚠️ Método no encontrado, creando implementación básica...{Style.RESET_ALL}")
                self._create_basic_json_config_handler()
            
        except Exception as e:
            print(f"\n{Fore.RED}🐛 DEBUG ERROR en _handle_json_config(): {type(e).__name__}: {str(e)}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}📍 Ubicación del error: Línea {e.__traceback__.tb_lineno if e.__traceback__ else 'N/A'}{Style.RESET_ALL}")
            import traceback
            traceback.print_exc()
            self._wait_for_user()
    
    def _create_basic_json_config_handler(self):
        """Implementación básica para manejar configuraciones JSON"""
        try:
            from pathlib import Path
            import json
            
            self._clear_screen()
            self._print_header("📄 USAR CONFIGURACIÓN JSON")
            
            configs_dir = Path("configs")
            if not configs_dir.exists():
                print(f"{Fore.YELLOW}⚠️ No existe el directorio de configuraciones.{Style.RESET_ALL}")
                self._wait_for_user()
                return
            
            config_files = list(configs_dir.glob("*.json"))
            if not config_files:
                print(f"{Fore.YELLOW}⚠️ No se encontraron configuraciones JSON.{Style.RESET_ALL}")
                self._wait_for_user()
                return
            
            print(f"{Fore.GREEN}📋 Configuraciones disponibles:{Style.RESET_ALL}\n")
            
            for i, config_file in enumerate(config_files, 1):
                try:
                    with open(config_file, 'r', encoding='utf-8') as f:
                        config = json.load(f)
                    
                    print(f"{Fore.CYAN}{i}. {config_file.name}{Style.RESET_ALL}")
                    print(f"   📂 Repositorio: {config.get('repo', 'N/A')}")
                    print(f"   🌿 Branch: {config.get('branch', 'N/A')}")
                    print(f"   🎯 Destino: {config.get('destino', {}).get('tipo', 'N/A')}")
                    print()
                    
                except Exception as e:
                    print(f"{Fore.RED}❌ Error leyendo {config_file.name}: {e}{Style.RESET_ALL}")
            
            choice = input(f"{Fore.CYAN}Selecciona configuración (número): {Style.RESET_ALL}").strip()
            
            if not choice.isdigit() or int(choice) < 1 or int(choice) > len(config_files):
                print(f"{Fore.RED}❌ Selección inválida.{Style.RESET_ALL}")
                self._wait_for_user()
                return
            
            selected_config = config_files[int(choice) - 1]
            
            with open(selected_config, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            print(f"\n{Fore.GREEN}🚀 Configuración seleccionada: {selected_config.stem}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}📄 Contenido de la configuración:{Style.RESET_ALL}")
            print(json.dumps(config, indent=2, ensure_ascii=False))
            
            # Selección de modo de deployment
            print(f"\n{Fore.CYAN}🎯 Selecciona el modo de deployment:{Style.RESET_ALL}")
            deployment_mode = self._get_user_choice(
                "¿Qué modo de deployment deseas usar?",
                {
                    "1": "📋 Minimal - Usar solo campos requeridos del JSON",
                    "2": "🔧 Completo - Configuración interactiva adicional",
                    "0": "🔙 Volver al menú anterior"
                }
            )
            
            if deployment_mode == "0":
                return
            elif deployment_mode == "1":
                # Modo minimal: validar que tenga campos requeridos
                if not self._validate_minimal_json_config(config):
                    print(f"{Fore.RED}❌ Configuración incompleta para modo minimal{Style.RESET_ALL}")
                    print(f"{Fore.YELLOW}💡 Usa modo completo para configurar campos faltantes{Style.RESET_ALL}")
                    self._wait_for_user()
                    return
                
                deploy_config = self._create_deploy_config_from_json(config, selected_config.stem)
            else:
                # Modo completo: permitir configuración adicional
                enhanced_config = self._enhance_json_config_for_complete_mode(config)
                if not enhanced_config:
                    return
                deploy_config = self._create_deploy_config_from_json(enhanced_config, selected_config.stem)
            
            if deploy_config:
                # Confirmar deployment
                print(f"\n{Fore.CYAN}¿Deseas ejecutar el deployment con esta configuración?{Style.RESET_ALL}")
                confirm = input(f"{Fore.CYAN}(s/n) [s]: {Style.RESET_ALL}").strip().lower()
                
                if confirm in ['', 's', 'si', 'y', 'yes']:
                    print(f"\n{Fore.GREEN}🚀 Iniciando deployment...{Style.RESET_ALL}")
                    
                    # Ejecutar deployment usando el deployer
                    success = self.deployer.deploy_from_config(deploy_config)
                    
                    if success:
                        print(f"\n{Fore.GREEN}✅ Deployment completado exitosamente{Style.RESET_ALL}")
                    else:
                        print(f"\n{Fore.RED}❌ Error durante el deployment{Style.RESET_ALL}")
                else:
                    print(f"\n{Fore.YELLOW}⏹️ Deployment cancelado por el usuario{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}❌ Error creando configuración de deployment{Style.RESET_ALL}")
            
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error en configuración JSON: {e}{Style.RESET_ALL}")
            import traceback
            traceback.print_exc()
        
        self._wait_for_user()
    
    def _validate_minimal_json_config(self, config: dict) -> bool:
        """Valida que la configuración JSON tenga los campos mínimos requeridos"""
        required_fields = ['repo', 'destino']
        
        for field in required_fields:
            if not config.get(field):
                print(f"{Fore.RED}❌ Campo requerido faltante: {field}{Style.RESET_ALL}")
                return False
        
        # Validar destino según tipo
        destino = config.get('destino', {})
        tipo = destino.get('tipo')
        
        if tipo == 'local':
            if not destino.get('ruta'):
                print(f"{Fore.RED}❌ Campo 'ruta' requerido para deployment local{Style.RESET_ALL}")
                return False
        elif tipo == 'remote':
            required_remote = ['host', 'usuario', 'ruta']
            for field in required_remote:
                if not destino.get(field):
                    print(f"{Fore.RED}❌ Campo '{field}' requerido para deployment remoto{Style.RESET_ALL}")
                    return False
        elif tipo == 'github':
            if not destino.get('repo'):
                print(f"{Fore.RED}❌ Campo 'repo' requerido para deployment GitHub{Style.RESET_ALL}")
                return False
        
        print(f"{Fore.GREEN}✅ Configuración minimal válida{Style.RESET_ALL}")
        return True
    
    def _enhance_json_config_for_complete_mode(self, config: dict) -> dict:
        """Permite al usuario mejorar la configuración JSON con opciones adicionales"""
        print(f"\n{Fore.CYAN}🔧 Modo completo - Configuración adicional:{Style.RESET_ALL}")
        
        enhanced_config = config.copy()
        
        # Configurar logging
        enable_logging = self._get_user_choice(
            "¿Deseas habilitar logging para este deployment?",
            {"1": "✅ Sí, habilitar logging", "2": "❌ No, continuar sin logging"}
        )
        
        if enable_logging == "1":
            log_filename = self._generate_log_filename(config.get('repo', 'deployment'))
            enhanced_config['logging'] = {
                'enabled': True,
                'filename': log_filename
            }
            print(f"{Fore.GREEN}📝 Logging habilitado: {log_filename}{Style.RESET_ALL}")
        
        # Configurar opciones de build
        configure_build = self._get_user_choice(
            "¿Deseas configurar opciones de build adicionales?",
            {"1": "✅ Sí, configurar build", "2": "❌ Usar configuración por defecto"}
        )
        
        if configure_build == "1":
            build_tool = self._get_user_choice(
                "Selecciona herramienta de build:",
                {"1": "dotnet", "2": "msbuild"}
            )
            enhanced_config['build_tool'] = 'dotnet' if build_tool == "1" else 'msbuild'
            
            clean_build = self._get_user_choice(
                "¿Realizar clean build?",
                {"1": "✅ Sí, clean build", "2": "❌ No, build incremental"}
            )
            enhanced_config['clean_build'] = clean_build == "1"
        
        # Configurar patrones de exclusión
        configure_exclusions = self._get_user_choice(
            "¿Deseas configurar patrones de exclusión personalizados?",
            {"1": "✅ Sí, configurar exclusiones", "2": "❌ Usar patrones por defecto"}
        )
        
        if configure_exclusions == "1":
            print(f"{Fore.CYAN}Patrones actuales: {enhanced_config.get('exclude_patterns', ['*.pdb', '*.xml', '*.log'])}{Style.RESET_ALL}")
            custom_patterns = input(f"{Fore.CYAN}Ingresa patrones adicionales (separados por coma): {Style.RESET_ALL}").strip()
            
            if custom_patterns:
                current_patterns = enhanced_config.get('exclude_patterns', ['*.pdb', '*.xml', '*.log'])
                new_patterns = [p.strip() for p in custom_patterns.split(',') if p.strip()]
                enhanced_config['exclude_patterns'] = current_patterns + new_patterns
                print(f"{Fore.GREEN}✅ Patrones actualizados{Style.RESET_ALL}")
        
        # Validar configuración mejorada
        if not self._validate_enhanced_config(enhanced_config):
            print(f"{Fore.RED}❌ Error en configuración mejorada{Style.RESET_ALL}")
            return None
        
        return enhanced_config
    
    def _validate_enhanced_config(self, config: dict) -> bool:
        """Valida configuración mejorada"""
        # Validar campos básicos primero
        if not self._validate_minimal_json_config(config):
            return False
        
        # Validaciones adicionales para configuración completa
        destino = config.get('destino', {})
        tipo = destino.get('tipo')
        
        # Validar configuración de logging si está habilitada
        logging_config = config.get('logging', {})
        if logging_config.get('enabled'):
            filename = logging_config.get('filename')
            if not filename:
                print(f"{Fore.RED}❌ Filename de log requerido cuando logging está habilitado{Style.RESET_ALL}")
                return False
        
        print(f"{Fore.GREEN}✅ Configuración completa válida{Style.RESET_ALL}")
        return True
    
    def _generate_log_filename(self, repo_or_name: str) -> str:
        """Genera nombre de archivo de log con timestamp y crea directorio logs"""
        import datetime
        from urllib.parse import urlparse
        from pathlib import Path
        import tempfile
    
        # ✅ CREAR DIRECTORIO LOGS (segunda verificación)
        logs_dir = Path("logs")
        try:
            logs_dir.mkdir(exist_ok=True, mode=0o755)
        except Exception as e:
            print(f"❌ Error creando directorio logs: {e}")
            # Fallback a directorio temporal
            logs_dir = Path(tempfile.gettempdir()) / "deployer_logs"
            logs_dir.mkdir(exist_ok=True)
    
        # Extraer nombre del proyecto del repo o usar nombre directamente
        if 'github.com' in repo_or_name:
            try:
                parsed = urlparse(repo_or_name)
                project_name = parsed.path.split('/')[-1].replace('.git', '')
            except:
                project_name = 'deployment'
        else:
            project_name = repo_or_name
    
        # Limpiar nombre del proyecto
        project_name = ''.join(c for c in project_name if c.isalnum() or c in '-_')
    
        # Generar timestamp
        now = datetime.datetime.now()
        timestamp = now.strftime("%d_%m_%Y__%H_%M")
    
        return f"{project_name}_{timestamp}.log"
        
    
    def _get_version_deploy_date(self, project_name: str, version: str) -> str:
        """Get deployment date for a specific version"""
        try:
            import os
            from pathlib import Path
            import datetime
            
            version_path = Path(f"C:\\inetpub\\wwwroot\\{project_name}\\{version}")
            if version_path.exists():
                timestamp = os.path.getctime(version_path)
                deploy_date = datetime.datetime.fromtimestamp(timestamp)
                return deploy_date.strftime("%Y-%m-%d %H:%M")
            else:
                return "N/A"
        except:
            return "N/A"
    
    def _show_version_details(self, iis_manager, project_name: str, versions: list):
        """Show detailed information about all versions"""
        print(f"\n{Fore.CYAN}📊 DETALLES DE VERSIONES - {project_name}{Style.RESET_ALL}")
        print(f"{Fore.WHITE}{'Versión':<10} {'Fecha Deploy':<20} {'Tamaño':<15} {'Estado':<15}{Style.RESET_ALL}")
        print(f"{Fore.WHITE}{'-'*10} {'-'*20} {'-'*15} {'-'*15}{Style.RESET_ALL}")
        
        for version in sorted(versions, key=lambda v: [int(x) for x in v.split('.')], reverse=True):
            deploy_date = self._get_version_deploy_date(project_name, version)
            size = self._get_version_size(project_name, version)
            status = self._get_version_status(iis_manager, project_name, version)
            
            print(f"{Fore.WHITE}{version:<10} {deploy_date:<20} {size:<15} {status:<25}{Style.RESET_ALL}")
        
        input(f"\n{Fore.CYAN}Presiona Enter para continuar...{Style.RESET_ALL}")
    
    def _compare_versions(self, iis_manager, project_name: str, versions: list, current_version: str):
        """Compare two versions"""
        print(f"\n{Fore.CYAN}🔄 COMPARAR VERSIONES{Style.RESET_ALL}")
        
        available_versions = [v for v in versions if v != current_version]
        if not available_versions:
            print(f"{Fore.YELLOW}No hay versiones disponibles para comparar{Style.RESET_ALL}")
            return
        
        print(f"Versión actual: {current_version}")
        print("Versiones disponibles:")
        for i, version in enumerate(available_versions, 1):
            print(f"  {i}. {version}")
        
        try:
            choice = int(input(f"{Fore.CYAN}Selecciona versión para comparar (número): {Style.RESET_ALL}")) - 1
            if 0 <= choice < len(available_versions):
                compare_version = available_versions[choice]
                
                print(f"\n{Fore.CYAN}📊 COMPARACIÓN: {current_version} vs {compare_version}{Style.RESET_ALL}")
                
                # Compare sizes
                current_size = self._get_version_size(project_name, current_version)
                compare_size = self._get_version_size(project_name, compare_version)
                print(f"Tamaño: {current_size} vs {compare_size}")
                
                # Compare dates
                current_date = self._get_version_deploy_date(project_name, current_version)
                compare_date = self._get_version_deploy_date(project_name, compare_version)
                print(f"Fecha: {current_date} vs {compare_date}")
                
                # Version comparison
                impact = self._analyze_rollback_impact(current_version, compare_version)
                print(f"Impacto del cambio: {impact}")
                
        except (ValueError, IndexError):
            print(f"{Fore.RED}Selección inválida{Style.RESET_ALL}")
        
        input(f"\n{Fore.CYAN}Presiona Enter para continuar...{Style.RESET_ALL}")
    
    def _analyze_rollback_impact(self, from_version: str, to_version: str) -> str:
        """Analyze the impact of rolling back from one version to another"""
        try:
            from_parts = [int(x) for x in from_version.split('.')]
            to_parts = [int(x) for x in to_version.split('.')]
            
            # Pad shorter version with zeros
            max_len = max(len(from_parts), len(to_parts))
            from_parts.extend([0] * (max_len - len(from_parts)))
            to_parts.extend([0] * (max_len - len(to_parts)))
            
            if from_parts > to_parts:
                # Rolling back to older version
                major_diff = from_parts[0] - to_parts[0]
                minor_diff = from_parts[1] - to_parts[1] if len(from_parts) > 1 else 0
                
                if major_diff > 0:
                    return f"🔴 ROLLBACK MAYOR ({major_diff} versiones principales)"
                elif minor_diff > 0:
                    return f"🟡 ROLLBACK MENOR ({minor_diff} versiones menores)"
                else:
                    return "🟢 ROLLBACK PATCH (cambios mínimos)"
            elif from_parts < to_parts:
                # Rolling forward to newer version
                return "🔵 FORWARD (avanzando a versión más nueva)"
            else:
                return "🟢 MISMA VERSIÓN"
        except:
            return "❓ IMPACTO DESCONOCIDO"
    
    def _show_detailed_rollback_info(self, iis_manager, project_name: str, current_version: str, target_version: str):
        """Show detailed information before rollback"""
        print(f"\n{Fore.CYAN}📋 INFORMACIÓN DETALLADA DEL ROLLBACK{Style.RESET_ALL}")
        
        print(f"\n{Fore.YELLOW}Versión Actual ({current_version}):{Style.RESET_ALL}")
        current_date = self._get_version_deploy_date(project_name, current_version)
        current_size = self._get_version_size(project_name, current_version)
        print(f"  📅 Fecha: {current_date}")
        print(f"  📦 Tamaño: {current_size}")
        
        print(f"\n{Fore.YELLOW}Versión Destino ({target_version}):{Style.RESET_ALL}")
        target_date = self._get_version_deploy_date(project_name, target_version)
        target_size = self._get_version_size(project_name, target_version)
        print(f"  📅 Fecha: {target_date}")
        print(f"  📦 Tamaño: {target_size}")
        
        print(f"\n{Fore.YELLOW}Impacto del Rollback:{Style.RESET_ALL}")
        impact = self._analyze_rollback_impact(current_version, target_version)
        print(f"  📊 {impact}")
        
        print(f"\n{Fore.YELLOW}Acciones que se realizarán:{Style.RESET_ALL}")
        print(f"  1. 🛑 Detener sitio IIS actual")
        print(f"  2. 🔄 Cambiar ruta física a versión {target_version}")
        print(f"  3. ♻️ Reciclar Application Pool")
        print(f"  4. 🚀 Reiniciar sitio IIS")
        print(f"  5. ✅ Validar funcionamiento")
    
    def _get_version_size(self, project_name: str, version: str) -> str:
        """Get the size of a version directory"""
        try:
            from pathlib import Path
            
            version_path = Path(f"C:\\inetpub\\wwwroot\\{project_name}\\{version}")
            if not version_path.exists():
                return "N/A"
            
            total_size = sum(f.stat().st_size for f in version_path.rglob('*') if f.is_file())
            
            # Convert to human readable format
            if total_size < 1024:
                return f"{total_size} B"
            elif total_size < 1024 * 1024:
                return f"{total_size / 1024:.1f} KB"
            elif total_size < 1024 * 1024 * 1024:
                return f"{total_size / (1024 * 1024):.1f} MB"
            else:
                return f"{total_size / (1024 * 1024 * 1024):.1f} GB"
        except:
            return "N/A"
    
    def _get_version_status(self, iis_manager, project_name: str, version: str) -> str:
        """Get the status of a specific version"""
        try:
            current_active = iis_manager.get_current_active_version(project_name)
            if version == current_active:
                return f"{Fore.GREEN}🟢 ACTIVA{Style.RESET_ALL}"
            else:
                return f"{Fore.CYAN}📦 INACTIVA{Style.RESET_ALL}"
        except:
            return f"{Fore.YELLOW}❓ DESCONOCIDO{Style.RESET_ALL}"
    
    def _create_deploy_config_from_json(self, config: dict, config_name: str):
        """Convierte configuración JSON a objeto DeployConfig con validación mejorada"""
        try:
            print(f"\n{Fore.CYAN}🔧 Creando configuración de deployment...{Style.RESET_ALL}")
            
            # Validar y completar datos faltantes
            config = self._validate_and_complete_config(config)
            if not config:
                return None
            
            # Determinar tipo de deployment basado en destino
            destino = config.get('destino', {})
            deploy_type = destino.get('tipo', 'local')
            
            # Configuración de build mejorada
            sln_files = config.get('sln_files', [])
            
            # Si no hay sln_files especificados, usar auto-detección
            if not sln_files:
                print(f"{Fore.YELLOW}⚠️ No se especificaron archivos .sln, se usará auto-detección{Style.RESET_ALL}")
            
            build_config = {
                "tool": config.get('build_tool', 'dotnet'),
                "configuration": "Release",
                "clean": config.get('clean_build', True),
                "timeout": config.get('timeout', 300),
                "sln_files": sln_files,
                "auto_detect": len(sln_files) == 0  # Flag para auto-detección
            }
            
            # Crear DeployConfig con todos los parámetros requeridos
            deploy_config = DeployConfig(
                name=config_name,
                deploy_type=deploy_type,
                build_config=build_config,
                deploy_target=destino,  # Parámetro requerido
                repo=config.get('repo', ''),
                branch=config.get('branch', 'main'),
                destino=destino,
                exclude_patterns=config.get('exclude_patterns', ["*.pdb", "*.xml", "*.log"])
            )
            
            print(f"{Fore.GREEN}✅ Configuración creada: {deploy_type} deployment{Style.RESET_ALL}")
            return deploy_config
            
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error creando configuración: {e}{Style.RESET_ALL}")
            import traceback
            traceback.print_exc()
            return None
    
    def _validate_and_complete_config(self, config: dict) -> dict:
        """Valida y completa configuración JSON con datos faltantes"""
        try:
            print(f"\n{Fore.CYAN}🔍 Validando configuración...{Style.RESET_ALL}")
            
            # Validar repositorio
            repo = config.get('repo', '').strip()
            if not repo:
                print(f"{Fore.YELLOW}⚠️ Repositorio no especificado{Style.RESET_ALL}")
                repo = input(f"{Fore.CYAN}Ingresa la URL del repositorio: {Style.RESET_ALL}").strip()
                if not repo:
                    print(f"{Fore.RED}❌ Repositorio es requerido{Style.RESET_ALL}")
                    return None
                config['repo'] = repo
            
            # Validar branch
            branch = config.get('branch', '').strip()
            if not branch:
                branch = input(f"{Fore.CYAN}Ingresa el branch [main]: {Style.RESET_ALL}").strip() or 'main'
                config['branch'] = branch
            
            # Validar destino
            destino = config.get('destino', {})
            if not destino or not destino.get('tipo'):
                print(f"{Fore.YELLOW}⚠️ Destino no especificado{Style.RESET_ALL}")
                print(f"  1. local - Deployment local")
                print(f"  2. remoto - Deployment remoto")
                print(f"  3. github - Deployment a GitHub")
                
                tipo_choice = input(f"{Fore.CYAN}Selecciona tipo de destino [1]: {Style.RESET_ALL}").strip() or "1"
                tipos = {"1": "local", "2": "remoto", "3": "github"}
                tipo = tipos.get(tipo_choice, "local")
                
                if tipo == "local":
                    ruta = input(f"{Fore.CYAN}Ruta de destino local: {Style.RESET_ALL}").strip()
                    destino = {"tipo": "local", "ruta": ruta}
                elif tipo == "remoto":
                    host = input(f"{Fore.CYAN}Host remoto: {Style.RESET_ALL}").strip()
                    usuario = input(f"{Fore.CYAN}Usuario: {Style.RESET_ALL}").strip()
                    ruta = input(f"{Fore.CYAN}Ruta remota: {Style.RESET_ALL}").strip()
                    destino = {"tipo": "remoto", "host": host, "usuario": usuario, "ruta": ruta}
                elif tipo == "github":
                    repo_destino = input(f"{Fore.CYAN}Repositorio de destino: {Style.RESET_ALL}").strip()
                    destino = {"tipo": "github", "repo": repo_destino}
                
                config['destino'] = destino
            
            # Validar herramienta de build
            if not config.get('build_tool'):
                config['build_tool'] = 'dotnet'
            
            # Validar timeout
            if not config.get('timeout'):
                config['timeout'] = 300
            
            print(f"{Fore.GREEN}✅ Configuración validada y completada{Style.RESET_ALL}")
            return config
            
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error validando configuración: {e}{Style.RESET_ALL}")
            return None
    
    def _handle_enhanced_system_status(self):
        """Maneja el estado del sistema mejorado con limpieza de archivos"""
        while True:
            self._clear_screen()
            self._print_header("📊 ESTADO DEL SISTEMA")
            
            # Mostrar información detallada del sistema
            self._display_detailed_system_info()
            
            choice = self._get_user_choice(
                f"{Fore.GREEN}¿Qué acción deseas realizar?{Style.RESET_ALL}",
                {
                    "1": "🔄 Actualizar Estado",
                    "2": "🧹 Limpiar Archivos Temporales",
                    "0": "🔙 Volver al menú principal"
                }
            )
            
            if choice == "0":
                return
            elif choice == "1":
                # Actualizar estado - simplemente continúa el loop
                continue
            elif choice == "2":
                self._handle_cleanup_temp_files()
                continue
    
    def _display_detailed_system_info(self):
        """Muestra información detallada del sistema"""
        import platform
        import os
        
        # Estado operacional
        status, description = self._get_operational_status()
        print(f"\n{Fore.CYAN}📊 ESTADO OPERACIONAL: {status}{Style.RESET_ALL}")
        print(f"  {description}")
        
        # Información del sistema
        print(f"\n{Fore.CYAN}💻 INFORMACIÓN DEL SISTEMA:{Style.RESET_ALL}")
        print(f"  🖥️ Sistema: {platform.system()} {platform.release()}")
        print(f"  🏗️ Arquitectura: {platform.machine()}")
        print(f"  Python: {platform.python_version()}")
        
        # Información de memoria y disco (opcional)
        try:
            import psutil
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('.')
            print(f"  💾 RAM: {memory.used // (1024**3):.1f}GB / {memory.total // (1024**3):.1f}GB ({memory.percent:.1f}%)")
            print(f"  💿 Disco: {disk.used // (1024**3):.1f}GB / {disk.total // (1024**3):.1f}GB ({disk.percent:.1f}%)")
        except ImportError:
            print(f"  💾 RAM: Información no disponible (psutil no instalado)")
            print(f"  💿 Disco: Información no disponible (psutil no instalado)")
        except:
            pass
        
        # Herramientas de build detalladas
        print(f"\n{Fore.CYAN}🔧 HERRAMIENTAS DE BUILD:{Style.RESET_ALL}")
        
        dotnet_available = self.deployer.build_manager.dotnet_available
        msbuild_available = self.deployer.build_manager.msbuild_available
        
        # Mostrar información detallada de .NET SDK
        dotnet_info = self._get_dotnet_detailed_info()
        if dotnet_available:
            print(f"  ✅ dotnet CLI: {dotnet_info['version']}")
            if dotnet_info['sdks']:
                print(f"    📦 SDKs: {', '.join(dotnet_info['sdks'][:3])}")
                if len(dotnet_info['sdks']) > 3:
                    print(f"    📦 ... y {len(dotnet_info['sdks']) - 3} más")
            if dotnet_info['runtimes']:
                print(f"    🏃 Runtimes: {', '.join(dotnet_info['runtimes'][:2])}")
                if len(dotnet_info['runtimes']) > 2:
                    print(f"    🏃 ... y {len(dotnet_info['runtimes']) - 2} más")
        else:
            print(f"  ❌ dotnet CLI: No disponible")
        
        if msbuild_available:
            msbuild_version = self._get_msbuild_version()
            print(f"  ✅ MSBuild: {msbuild_version}")
        else:
            print(f"  ❌ MSBuild: No disponible")
        
        # Información del directorio de trabajo
        print(f"\n{Fore.CYAN}📁 DIRECTORIO DE TRABAJO:{Style.RESET_ALL}")
        print(f"  📂 Actual: {os.getcwd()}")
        
        # Verificar directorio de configuraciones
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if os.path.exists(configs_dir):
            json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
            print(f"  📋 Configuraciones: {len(json_files)} archivos JSON")
        else:
            print(f"  📋 Configuraciones: Directorio 'configs' no existe")
        
        # Verificar directorio de logs
        logs_dir = os.path.join(os.getcwd(), 'logs')
        if os.path.exists(logs_dir):
            log_files = [f for f in os.listdir(logs_dir) if f.endswith('.log')]
            print(f"  📝 Logs: {len(log_files)} archivos")
        else:
            print(f"  📝 Logs: Directorio 'logs' no existe")
    
    def _get_operational_status(self):
        """Determina el estado operacional del sistema"""
        dotnet_available = self.deployer.build_manager.dotnet_available
        msbuild_available = self.deployer.build_manager.msbuild_available
        
        if dotnet_available and msbuild_available:
            return "🟢 OPERATIVO", "Todas las herramientas están disponibles"
        elif dotnet_available or msbuild_available:
            missing = []
            if not dotnet_available:
                missing.append("dotnet CLI")
            if not msbuild_available:
                missing.append("MSBuild")
            return "🟡 SEMI-OPERATIVO", f"Falta: {', '.join(missing)}"
        else:
            return "🔴 NO OPERATIVO", "Faltan herramientas esenciales"
    
    def _display_system_info(self):
        """Muestra estado operacional simplificado del sistema"""
        status, description = self._get_operational_status()
        self.logger.info(f"📊 {Fore.CYAN}ESTADO: {status}{Style.RESET_ALL}")
        self.logger.info(f"  {description}")
        print()  # Línea en blanco

    def _get_input(self, prompt: str, default: str = None, allow_empty_exit: bool = False) -> str:
        """Solicita un valor de texto al usuario con opción de salida automática."""
        prompt_suffix = f" [{default}]" if default else ""
        empty_count = 0
        
        while True:
            value = input(f"{Fore.CYAN}{prompt}{prompt_suffix}: {Style.RESET_ALL}").strip()
            if value:
                return value
            if default is not None:
                return default
            
            if allow_empty_exit:
                empty_count += 1
                if empty_count >= 3:
                    print(f"{Fore.YELLOW}❌ Saliendo automáticamente después de 3 intentos vacíos.{Style.RESET_ALL}")
                    return None
                print(f"{Fore.YELLOW}Campo vacío ({empty_count}/3). Presiona Enter 3 veces para salir.{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}Este campo no puede estar vacío.{Style.RESET_ALL}")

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
    
    def _extract_project_name_from_local_path(self, local_path: str) -> str:
        """Extract project name from local path by finding .sln files"""
        try:
            import glob
            path_obj = Path(local_path)
            
            # Look for .sln files in the directory
            sln_files = list(path_obj.glob('*.sln'))
            
            if sln_files:
                # Use the first .sln file name without extension
                return sln_files[0].stem
            
            # If no .sln file, use directory name
            return path_obj.name
        except:
            return ""
    
    def _get_source_config(self) -> dict:
        """Configura el origen del código fuente (local o GitHub)."""
        self._print_header("🔎 PASO 1: ORIGEN DEL CÓDIGO 🔎")
        source_type = self._get_user_choice(
            f"{Fore.GREEN}¿Dónde se encuentra el código fuente?{Style.RESET_ALL}",
            {
                "1": "📁 Directorio Local",
                "2": "🌐 Repositorio GitHub",
                "0": "🔙 Volver al menú principal"
            }
        )

        if source_type == "0":
            return None

        config = {"source_type": source_type}
        
        if source_type == "1": # Local
            config['type'] = 'local'
            config['local_path'] = self._get_input("Introduce la ruta al directorio local")
            # Extract suggested project name from local path
            if config['local_path']:
                config['suggested_project_name'] = self._extract_project_name_from_local_path(config['local_path'])
        elif source_type == "2": # GitHub
            config['type'] = 'github'
            config['repo'] = self._get_input("Introduce la URL del repositorio GitHub")
            config['branch'] = self._get_input("Introduce la rama", default="main")
            # Extract suggested project name from GitHub URL
            if config['repo']:
                config['suggested_project_name'] = self._extract_project_name_from_github_url(config['repo'])
        
        return config

    def _run_local_wizard(self):
        source_config = self._get_source_config()
        if not source_config:
            return
        build_config = self._get_build_config()
        if not build_config or build_config.get("action") == "back":
            return

        dest_config = self._get_local_destination_config()
        if not dest_config or dest_config.get("action") == "back":
            return

        self._confirm_and_execute("Local", source_config, build_config, dest_config)
    
    def _run_build_only_wizard(self):
        """Wizard para solo hacer build sin deployment"""
        self._clear_screen()
        self._print_header("🔧 SOLO BUILD - SIN DEPLOYMENT")
        
        source_config = self._get_source_config()
        if not source_config:
            return
        
        build_config = self._get_build_config()
        if not build_config or build_config.get("action") == "back":
            return
        
        # Debug: Log build config to see what we received
        print(f"{Fore.MAGENTA}🔍 DEBUG - Build config received: {build_config}{Style.RESET_ALL}")
        
        # Si es solo copia de archivos, pedir ruta de destino
        if build_config.get("tool") == "none" and build_config.get("command") == "copy":
            try:
                print(f"{Fore.GREEN}✅ Detected copy-only mode{Style.RESET_ALL}")
                self._clear_screen()
                self._print_header("📁 CONFIGURACIÓN DE COPIA DE ARCHIVOS")
                
                print(f"{Fore.CYAN}Se copiarán los archivos del repositorio sin compilar.{Style.RESET_ALL}")
                print(f"{Fore.YELLOW}💡 Especifica la ruta donde deseas copiar los archivos:{Style.RESET_ALL}")
                print(f"{Fore.YELLOW}   Ejemplo: C:\\Deploy\\MiProyecto o ./deploy{Style.RESET_ALL}")
                
                default_path = "./deploy"
                print(f"\n{Fore.CYAN}Ruta de destino [{default_path}]: {Style.RESET_ALL}", end="")
                dest_path = input().strip() or default_path
                
                # Debug: Log destination path
                print(f"{Fore.MAGENTA}🔍 DEBUG - Destination path: {dest_path}{Style.RESET_ALL}")
                
                # Configuración de destino para copia de archivos
                dest_config = {
                    "tipo": "local",
                    "ruta": dest_path,
                    "copy_only": True
                }
                
                print(f"{Fore.MAGENTA}🔍 DEBUG - Dest config created: {dest_config}{Style.RESET_ALL}")
                
            except Exception as e:
                print(f"{Fore.RED}❌ Error en configuración de copia: {e}{Style.RESET_ALL}")
                import traceback
                print(f"{Fore.RED}🔍 DEBUG - Traceback: {traceback.format_exc()}{Style.RESET_ALL}")
                return
        else:
            print(f"{Fore.YELLOW}ℹ️ Not copy-only mode, using build_only config{Style.RESET_ALL}")
            # Configuración de destino especial para solo build
            dest_config = {
                "tipo": "build_only",
                "show_output_dirs": True
            }
        
        self._confirm_and_execute("Build Only", source_config, build_config, dest_config)
    
    def _run_config_management_wizard(self):
        """Wizard para gestión de configuraciones"""
        while True:
            self._clear_screen()
            self._print_header("📋 GESTIÓN DE CONFIGURACIONES")
            
            choice = self._get_user_choice(
                "¿Qué quieres hacer?",
                {
                    "1": "📄 Listar configuraciones existentes",
                    "2": "➕ Crear nueva configuración",
                    "3": "✏️ Editar configuración existente",
                    "4": "🗑️ Eliminar configuración",
                    "5": "🧪 Probar configuración",
                    "0": "🔙 Volver al menú principal"
                }
            )
            
            if choice == "0":
                break
            elif choice == "1":
                self._list_configurations()
            elif choice == "2":
                self._create_new_configuration()
            elif choice == "3":
                self._edit_configuration()
            elif choice == "4":
                self._delete_configuration()
            elif choice == "5":
                self._test_configuration()

    def _run_remote_wizard(self):
        source_config = self._get_source_config()
        if not source_config:
            return
        build_config = self._get_build_config()
        if not build_config or build_config.get("action") == "back":
            return

        dest_config = self._get_remote_destination_config()
        if not dest_config or dest_config.get("action") == "back":
            return

        self._confirm_and_execute("Remote", source_config, build_config, dest_config)

    def _run_github_wizard(self):
        source_config = self._get_source_config()
        if not source_config:
            return
        build_config = self._get_build_config()
        if not build_config or build_config.get("action") == "back":
            return

        dest_config = self._get_github_destination_config()
        if not dest_config or dest_config.get("action") == "back":
            return

        self._confirm_and_execute("GitHub", source_config, build_config, dest_config)

    def _get_build_config(self) -> dict:
        """Configura el proceso de build (dotnet o MSBuild) con detección automática."""
        self._print_header("🛠️ PASO 2: CONFIGURACIÓN DE BUILD 🛠️")
        
        # Mostrar estado de herramientas disponibles
        dotnet_status = "✅ Disponible" if self.deployer.build_manager.dotnet_available else "❌ No disponible"
        msbuild_status = "✅ Disponible" if self.deployer.build_manager.msbuild_available else "❌ No disponible"
        
        self.logger.info(f"Estado de herramientas:")
        self.logger.info(f"  dotnet CLI: {dotnet_status}")
        self.logger.info(f"  MSBuild: {msbuild_status}")
        
        build_tool = self._get_user_choice(
            f"{Fore.GREEN}¿Qué herramienta de build quieres usar?{Style.RESET_ALL}",
            {
                "1": f"⚙️ dotnet CLI {dotnet_status}",
                "2": f"🔧 MSBuild {msbuild_status}",
                "3": "🤖 Auto-detectar (recomendado)",
                "4": "🚫 No compilar (solo copiar archivos)",
                "0": "🔙 Volver"
            }
        )

        if build_tool == "0":
            return {"action": "back"}
        if build_tool == "4":
            return {"tool": "none", "command": "copy"}
        
        tool_map = {"1": "dotnet", "2": "msbuild", "3": "auto"}
        config = {"tool": tool_map[build_tool]}

        if config["tool"] == "dotnet":
            if not self.deployer.build_manager.dotnet_available:
                self.logger.warning("dotnet CLI no está disponible. Cambiando a MSBuild.")
                config["tool"] = "msbuild"
                return self._get_msbuild_config(config)
            return self._get_dotnet_config(config)
        elif config["tool"] == "msbuild":
            if not self.deployer.build_manager.msbuild_available:
                self.logger.warning("MSBuild no está disponible. Cambiando a dotnet CLI.")
                config["tool"] = "dotnet"
                return self._get_dotnet_config(config)
            return self._get_msbuild_config(config)
        else:  # auto
            self.logger.info("Se detectará automáticamente la herramienta más apropiada")
            return config

    def _get_dotnet_config(self, config: dict) -> dict:
        """Configura un comando de dotnet con opciones avanzadas."""
        command_map = {
            "1": "build", "2": "publish", "3": "pack",
            "4": "test", "5": "restore", "6": "clean"
        }
        command_choice = self._get_user_choice(
            f"{Fore.GREEN}Elige un comando de dotnet:{Style.RESET_ALL}",
            {
                "1": "🔨 build - Compilar el proyecto", 
                "2": "📦 publish - Publicar aplicación", 
                "3": "📋 pack - Crear paquete NuGet",
                "4": "🧪 test - Ejecutar pruebas", 
                "5": "⬇️ restore - Restaurar paquetes", 
                "6": "🧹 clean - Limpiar artefactos",
                "0": "🔙 Atrás"
            }
        )
        if command_choice == "0":
            return self._get_build_config()
        
        config["command"] = command_map[command_choice]

        # Configuración (Debug/Release) para la mayoría de comandos
        if config["command"] in ["build", "publish", "pack", "test"]:
            config_choice = self._get_user_choice(
                "Elige la configuración:", 
                {"1": "Debug", "2": "Release", "0": "🔙 Atrás"}
            )
            if config_choice == "0": 
                return self._get_dotnet_config(config)
            config["configuration"] = "Debug" if config_choice == "1" else "Release"
        
        # Opciones específicas de publish
        if config["command"] == "publish":
            publish_type = self._get_user_choice(
                "Tipo de publicación:", 
                {
                    "1": "Framework-Dependent (requiere .NET runtime)", 
                    "2": "Self-Contained (incluye runtime)", 
                    "0": "🔙 Atrás"
                }
            )
            if publish_type == "0": 
                return self._get_dotnet_config(config)
            
            config["self_contained"] = (publish_type == "2")
            
            if config["self_contained"]:
                runtime_choice = self._get_user_choice(
                    "Elige el Runtime Identifier:",
                    {
                        "1": "win-x64 (Windows 64-bit)",
                        "2": "win-x86 (Windows 32-bit)",
                        "3": "linux-x64 (Linux 64-bit)",
                        "4": "osx-x64 (macOS 64-bit)",
                        "5": "Personalizado",
                        "0": "🔙 Atrás"
                    }
                )
                if runtime_choice == "0":
                    return self._get_dotnet_config(config)
                
                runtime_map = {
                    "1": "win-x64", "2": "win-x86", "3": "linux-x64", "4": "osx-x64"
                }
                
                if runtime_choice == "5":
                    config["runtime"] = self._get_input("Runtime Identifier personalizado")
                else:
                    config["runtime"] = runtime_map[runtime_choice]

        return config

    def _get_msbuild_config(self, config: dict) -> dict:
        """Configura un comando de MSBuild con opciones avanzadas."""
        target_map = {
            "1": "Build", "2": "Rebuild", "3": "Clean",
            "4": "Publish", "5": "Restore", "6": "Package"
        }
        target_choice = self._get_user_choice(
            f"{Fore.GREEN}Elige un target de MSBuild:{Style.RESET_ALL}",
            {
                "1": "🔨 Build - Compilar proyecto", 
                "2": "🔄 Rebuild - Recompilar completamente", 
                "3": "🧹 Clean - Limpiar artefactos",
                "4": "📦 Publish - Publicar aplicación", 
                "5": "⬇️ Restore - Restaurar paquetes", 
                "6": "📋 Package - Crear paquete",
                "0": "🔙 Atrás"
            }
        )
        if target_choice == "0":
            return self._get_build_config()
        
        config["command"] = target_map[target_choice]
        
        # Configuración (Debug/Release)
        if config["command"] in ["Build", "Rebuild", "Publish", "Package"]:
            config_choice = self._get_user_choice(
                "Elige la configuración:", 
                {"1": "Debug", "2": "Release", "0": "🔙 Atrás"}
            )
            if config_choice == "0": 
                return self._get_msbuild_config(config)
            config["configuration"] = "Debug" if config_choice == "1" else "Release"
        
        # Plataforma
        if config["command"] in ["Build", "Rebuild", "Publish", "Package"]:
            platform_choice = self._get_user_choice(
                "Elige la plataforma:",
                {
                    "1": "Any CPU",
                    "2": "x64",
                    "3": "x86",
                    "4": "ARM64",
                    "0": "🔙 Atrás"
                }
            )
            if platform_choice == "0":
                return self._get_msbuild_config(config)
            
            platform_map = {
                "1": "Any CPU", "2": "x64", "3": "x86", "4": "ARM64"
            }
            config["platform"] = platform_map[platform_choice]
        
        return config

    def _get_local_destination_config(self) -> dict:
        """Configura el destino para un deployment local."""
        self._print_header("🎯 PASO 3: DESTINO LOCAL 🎯")
        dest_path = self._get_input("Introduce la ruta de destino local")
        
        # Configurar logging
        enable_logging = self._get_user_choice(
            "¿Deseas habilitar logging para este deployment?",
            {"1": "✅ Sí, habilitar logging", "2": "❌ No, continuar sin logging"}
        )
        
        config = {"path": dest_path}
        
        if enable_logging == "1":
            config['enable_logging'] = True
            print(f"{Fore.GREEN}📝 Logging habilitado{Style.RESET_ALL}")
        
        return config

    def _get_remote_destination_config(self) -> dict:
        """Configura el destino para un deployment remoto."""
        self._print_header("🎯 PASO 3: DESTINO REMOTO (SSH) 🎯")
        config = {}
        config['host'] = self._get_input("Host del servidor remoto")
        config['user'] = self._get_input("Usuario")
        config['port'] = int(self._get_input("Puerto SSH", default="22"))
        config['path'] = self._get_input("Ruta de destino en el servidor")
        # Aquí se podría añadir lógica para elegir entre contraseña o clave SSH
        config['password'] = self._get_input("Contraseña (dejar en blanco si usas clave SSH)", default="")
        
        # Configurar logging
        enable_logging = self._get_user_choice(
            "¿Deseas habilitar logging para este deployment?",
            {"1": "✅ Sí, habilitar logging", "2": "❌ No, continuar sin logging"}
        )
        
        if enable_logging == "1":
            config['enable_logging'] = True
            print(f"{Fore.GREEN}📝 Logging habilitado{Style.RESET_ALL}")
        
        return config

    def _get_github_destination_config(self) -> dict:
        """Configura el destino para un deployment a GitHub con validación mejorada."""
        self._print_header("🎯 PASO 3: DESTINO GITHUB 🎯")
        config = {}
        
        # Get repository URL
        repo_url = self._get_input("URL del repositorio GitHub de destino")
        config['repo'] = repo_url
        config['branch'] = self._get_input("Rama de destino", default="main")
        
        # Smart token validation based on URL type
        if self._is_ssh_url(repo_url):
            print(f"{Fore.CYAN}🔑 URL SSH detectada - Token opcional{Style.RESET_ALL}")
            token = self._get_input("Token de acceso personal (opcional para SSH)", default="")
            if token and not self._validate_github_token(token):
                print(f"{Fore.YELLOW}⚠️ Formato de token inválido, continuando con SSH{Style.RESET_ALL}")
        elif self._is_https_url(repo_url):
            print(f"{Fore.CYAN}🔑 URL HTTPS detectada - Token requerido{Style.RESET_ALL}")
            while True:
                token = self._get_input("Token de acceso personal (requerido para HTTPS)")
                if self._validate_github_token(token):
                    break
                print(f"{Fore.RED}❌ Formato de token inválido. Debe comenzar con 'ghp_', 'gho_', 'ghu_', 'ghs_', o 'ghr_'{Style.RESET_ALL}")
        else:
            print(f"{Fore.YELLOW}⚠️ Formato de URL no reconocido, solicitando token{Style.RESET_ALL}")
            token = self._get_input("Token de acceso personal de GitHub")
        
        config['token'] = token
        
        # Configurar logging
        enable_logging = self._get_user_choice(
            "¿Deseas habilitar logging para este deployment?",
            {"1": "✅ Sí, habilitar logging", "2": "❌ No, continuar sin logging"}
        )
        
        if enable_logging == "1":
            config['enable_logging'] = True
            print(f"{Fore.GREEN}📝 Logging habilitado{Style.RESET_ALL}")
        
        return config
    
    def _is_ssh_url(self, url: str) -> bool:
        """Check if URL is SSH format"""
        return url.startswith('git@') or url.startswith('ssh://')
    
    def _is_https_url(self, url: str) -> bool:
        """Check if URL is HTTPS format"""
        return url.startswith('https://')
    
    def _validate_github_token(self, token: str) -> bool:
        """Validate GitHub token format"""
        if not token:
            return False
        
        # GitHub token prefixes
        valid_prefixes = ['ghp_', 'gho_', 'ghu_', 'ghs_', 'ghr_']
        
        # Check if token starts with valid prefix
        for prefix in valid_prefixes:
            if token.startswith(prefix):
                # Basic length validation (GitHub tokens are typically 40+ chars)
                return len(token) >= 40
        
        return False

    def _confirm_and_execute(self, deploy_type: str, source_cfg: dict, build_cfg: dict, dest_cfg: dict):
        """Muestra un resumen, pide confirmación y ejecuta el deployment."""
        self._clear_screen()
        self._print_header("✅ PASO 4: CONFIRMACIÓN FINAL ✅")

        self._print_summary(deploy_type, source_cfg, build_cfg, dest_cfg)

        # Different message for copy-only vs build deployments
        if dest_cfg.get('copy_only', False):
            action_text = "🚀 Sí, iniciar con el copiado"
        else:
            action_text = "🚀 Sí, iniciar deployment"
        
        confirm = self._get_user_choice(
            f"\n{Fore.GREEN}¿Quieres proceder con este deployment?{Style.RESET_ALL}",
            {"1": action_text, "0": "❌ No, cancelar y volver al menú"}
        )

        if confirm == "1":
            try:
                # Check if this is copy-only mode
                if dest_cfg.get('copy_only', False):
                    # For copy-only, skip build and go directly to file copy
                    success = self._execute_copy_only_deployment(source_cfg, dest_cfg)
                else:
                    # Extract project information for versioning
                    project_name = source_cfg.get('project_name', 'Wizard_Deploy')
                    
                    # Create deployment details for versioning
                    deployment_details = {
                        'project_name': project_name,
                        'repo_url': source_cfg.get('repo', ''),
                        'sln_name': f"{project_name}.sln"
                    }
                    
                    # Setup versioned destination if local deployment
                    if deploy_type.lower() == "local" and dest_cfg.get('path'):
                        base_dest_path = dest_cfg.get('path', './deploy')
                        versioned_dest_path = self._create_versioned_deployment_structure(
                            base_dest_path, deployment_details
                        )
                        # Update destination config with versioned path
                        dest_cfg['path'] = versioned_dest_path
                        dest_cfg['local_destination_path'] = versioned_dest_path
                        # Mark that versioning is already handled by WizardManager
                        dest_cfg['versioning_handled'] = True
                        deployment_details['versioning_handled'] = True
                        print(f"📁 Estructura versionada creada: {versioned_dest_path}")
                    
                    # Setup logging if enabled
                    log_file_path = None
                    if dest_cfg.get('enable_logging', False):
                        log_file_path = self._setup_deployment_logging(deployment_details)
                        print(f"📝 Logging habilitado: {log_file_path}")
                    
                    # Crear el objeto DeployConfig a partir de las selecciones del wizard
                    config = DeployConfig(
                        name=project_name,
                        deploy_type=deploy_type,
                        build_config={
                            'tool': build_cfg.get('tool', 'dotnet'),
                            'command': build_cfg.get('command', 'build'),
                            'configuration': build_cfg.get('configuration', 'Release'),
                            'clean': build_cfg.get('clean', True)
                        },
                        deploy_target=dest_cfg or {},
                        repo=source_cfg.get('repo', ''),
                        branch=source_cfg.get('branch', 'main'),
                        local_source_path=None,
                        sln_files=source_cfg.get('sln_files', []),
                        exclude_patterns=[],
                        destino=dest_cfg or {}
                    )
                    
                    # Pass deployment_details to avoid double versioning
                    success = self.deployer.deploy_from_config(config, None, deployment_details)
                    
                    # Log deployment result
                    if log_file_path:
                        result_msg = "¡Deployment completado con éxito!" if success else "Deployment falló"
                        self._log_deployment_result(log_file_path, success, result_msg, deployment_details)
                if success:
                    self.logger.success("¡Deployment completado con éxito!")
                else:
                    self.logger.error("Deployment no fue exitoso. Revisa los mensajes anteriores para más detalles.")
            except Exception as e:
                self.logger.error(f"Ha ocurrido un error durante el deployment: {e}")
                print(f"\n{Fore.YELLOW}🔍 Información de debug:{Style.RESET_ALL}")
                print(f"  📊 Tipo de deployment: {deploy_type}")
                print(f"  📁 Configuración de origen: {source_cfg}")
                print(f"  🔧 Configuración de build: {build_cfg}")
                print(f"  🎯 Configuración de destino: {dest_cfg}")
                
                # Intentar recuperación automática
                print(f"\n{Fore.CYAN}🛠️ Intentando recuperación automática...{Style.RESET_ALL}")
                try:
                    self._attempt_deployment_recovery(deploy_type, source_cfg, build_cfg, dest_cfg)
                except Exception as recovery_error:
                    print(f"{Fore.RED}❌ Recuperación falló: {recovery_error}{Style.RESET_ALL}")
                
                import traceback
                traceback.print_exc()
        else:
            self.logger.info("Deployment cancelado.")
        
        self._wait_for_user()
    
    def _copy_files_with_exclusions(self, src_path, dest_path, exclude_patterns):
        """Copy files from src to dest with exclusion patterns"""
        import shutil
        import fnmatch
        from pathlib import Path
        
        files_copied = 0
        
        def should_exclude(file_path, patterns):
            """Check if file should be excluded based on patterns"""
            file_name = file_path.name
            file_str = str(file_path)
            
            for pattern in patterns:
                if fnmatch.fnmatch(file_name, pattern) or fnmatch.fnmatch(file_str, pattern):
                    return True
                # Check if any parent directory matches the pattern
                for parent in file_path.parents:
                    if fnmatch.fnmatch(parent.name, pattern):
                        return True
            return False
        
        try:
            for item in src_path.rglob('*'):
                if item.is_file():
                    # Check if file should be excluded
                    if should_exclude(item, exclude_patterns):
                        continue
                    
                    # Calculate relative path and destination
                    rel_path = item.relative_to(src_path)
                    dest_file = dest_path / rel_path
                    
                    # Create parent directories if needed
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Copy file
                    shutil.copy2(item, dest_file)
                    files_copied += 1
                    
                    if files_copied % 100 == 0:
                        print(f"📄 Copiados {files_copied} archivos...")
            
            return files_copied
            
        except Exception as e:
            print(f"❌ Error copiando archivos: {e}")
            return 0
    
    def _execute_copy_only_deployment(self, source_cfg: dict, dest_cfg: dict) -> bool:
        """Execute copy-only deployment with versioned structure and logging"""
        try:
            # Extract project information for versioning
            project_name = source_cfg.get('project_name', 'Deploy_Binarios')
            repo_url = source_cfg.get('repo', '')
            branch = source_cfg.get('branch', 'main')
            
            # Create deployment details for versioning
            deployment_details = {
                'project_name': project_name,
                'repo_url': repo_url,
                'sln_name': f"{project_name}.sln"
            }
            
            print(f"Iniciando deployment: Copia de Archivos")
            print("=" * 60)
            print("=== CONFIGURACIÓN DE DEPLOYMENT ===")
            print(f"Nombre: {project_name}")
            print(f"Tipo: Copy Only")
            print(f"Repositorio: {repo_url or 'N/A'}")
            print(f"Rama: {branch}")
            print(f"Destino local: {dest_cfg.get('ruta', 'N/A')}")
            print("=" * 34)
            
            # Create temporary directory for cloning
            import tempfile
            import shutil
            from pathlib import Path
            
            temp_dir = tempfile.mkdtemp(prefix="deployer_")
            print(f"Usando directorio temporal: {temp_dir}")
            
            try:
                # Clone repository if URL provided
                if repo_url:
                    print(f"Clonando repositorio: {repo_url} (rama: {branch})")
                    
                    # Use git clone command
                    import subprocess
                    clone_cmd = ['git', 'clone', '--branch', branch, '--single-branch', repo_url, temp_dir]
                    result = subprocess.run(clone_cmd, capture_output=True, text=True, timeout=300)
                    
                    if result.returncode != 0:
                        self.logger.error(f"❌ Error clonando repositorio: {result.stderr}")
                        return False
                    
                    print("Repositorio clonado con éxito.")
                
                # Create versioned directory structure
                base_dest_path = dest_cfg.get('ruta', './deploy')
                versioned_dest_path = self._create_versioned_deployment_structure(
                    base_dest_path, deployment_details
                )
                
                print(f"📁 Estructura versionada creada: {versioned_dest_path}")
                
                # Setup logging if enabled
                log_file_path = None
                if dest_cfg.get('enable_logging', False):
                    log_file_path = self._setup_deployment_logging(deployment_details)
                    print(f"📝 Logging habilitado: {log_file_path}")
                
                print(f"Iniciando copia directa de archivos del repositorio...")
                print(f"📁 Directorio de destino: {versioned_dest_path}")
                print(f"📂 Copiando desde: {temp_dir}")
                
                # Define exclusion patterns
                exclude_patterns = [
                    '.git', '.gitignore', '.gitattributes',
                    'bin', 'obj', 'packages', 'node_modules',
                    '*.pdb', '*.xml', '*.log', '*.tmp',
                    '.vs', '.vscode', 'TestResults'
                ]
                
                # Copy files with exclusions to versioned directory
                files_copied = self._copy_files_with_exclusions(
                    Path(temp_dir), Path(versioned_dest_path), exclude_patterns
                )
                
                if files_copied == 0:
                    self.logger.error("❌ No se copiaron archivos")
                    return False
                
                # Log deployment success
                success_msg = f"✅ Copia completada: {files_copied} archivos copiados a {versioned_dest_path}"
                self.logger.success(success_msg)
                
                if log_file_path:
                    self._log_deployment_result(log_file_path, True, success_msg, deployment_details)
                
                return True
                
            finally:
                # Cleanup temporary directory
                try:
                    shutil.rmtree(temp_dir)
                except Exception as e:
                    self.logger.warning(f"⚠️ No se pudo limpiar directorio temporal: {e}")
                    
        except Exception as e:
            error_msg = f"❌ Error en copia de archivos: {e}"
            self.logger.error(error_msg)
            
            # Log deployment failure
            if 'log_file_path' in locals() and log_file_path:
                self._log_deployment_result(log_file_path, False, error_msg, deployment_details)
            
            import traceback
            traceback.print_exc()
            return False
    
    def _create_versioned_deployment_structure(self, base_path: str, deployment_details: Dict) -> str:
        """Create versioned directory structure for deployment with incremental versioning"""
        from pathlib import Path
        import re
        
        try:
            # Extract dynamic project name from repo URL or use provided name
            project_name = self._extract_project_name(deployment_details)
            
            # Create master folder path: base_path/ProjectName/
            base_path_obj = Path(base_path)
            master_folder = base_path_obj / project_name
            master_folder.mkdir(parents=True, exist_ok=True)
            
            # Find next version number by checking existing V-x.x folders
            next_version = self._get_next_version(master_folder)
            
            # Create versioned path: base_path/ProjectName/V-1.0/
            versioned_path = master_folder / next_version
            versioned_path.mkdir(parents=True, exist_ok=True)
            
            # Create subdirectories
            (versioned_path / "bin").mkdir(exist_ok=True)
            (versioned_path / "config").mkdir(exist_ok=True)
            (versioned_path / "logs").mkdir(exist_ok=True)
            
            print(f"📁 Estructura creada: {master_folder.name}/{next_version}")
            return str(versioned_path)
            
        except Exception as e:
            self.logger.warning(f"⚠️ Error creando estructura versionada: {e}")
            # Fallback to simple path
            return base_path

    def _extract_project_name(self, deployment_details: Dict) -> str:
        """Extract dynamic project name from repo URL or deployment details"""
        try:
            # Try to get from repo URL first
            repo_url = deployment_details.get('repo_url', '')
            if repo_url:
                # Extract project name from GitHub URL
                # https://github.com/user/project.git -> project
                import re
                match = re.search(r'/([^/]+?)(?:\.git)?/?$', repo_url)
                if match:
                    return match.group(1)
            
            # Fallback to provided project name
            project_name = deployment_details.get('project_name', '')
            if project_name and project_name != 'Deploy_Binarios':
                return project_name
            
            # Last fallback
            return 'Deploy_Binarios'
            
        except Exception:
            return 'Deploy_Binarios'

    def _get_next_version(self, master_folder: Path) -> str:
        """Get next incremental version (V-1.0, V-1.1, V-1.2, etc.)"""
        import re
        
        try:
            # Find all existing V-x.x folders
            version_pattern = re.compile(r'^V-(\d+)\.(\d+)$')
            existing_versions = []
            
            if master_folder.exists():
                for item in master_folder.iterdir():
                    if item.is_dir():
                        match = version_pattern.match(item.name)
                        if match:
                            major = int(match.group(1))
                            minor = int(match.group(2))
                            existing_versions.append((major, minor))
            
            if not existing_versions:
                # First version
                return "V-1.0"
            
            # Find highest version and increment
            existing_versions.sort()
            highest_major, highest_minor = existing_versions[-1]
            
            # Increment minor version
            next_minor = highest_minor + 1
            return f"V-{highest_major}.{next_minor}"
            
        except Exception as e:
            self.logger.warning(f"⚠️ Error determinando versión: {e}")
            return "V-1.0"

    def _setup_deployment_logging(self, deployment_details: Dict) -> str:
        """Setup logging for deployment"""
        import datetime
        from pathlib import Path
        
        try:
            project_name = deployment_details.get('project_name', 'Deploy_Binarios')
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            
            # Create logs directory
            logs_dir = Path("logs")
            logs_dir.mkdir(exist_ok=True)
            
            # Generate log filename
            log_filename = f"deployment_{timestamp}_{project_name}.log"
            log_file_path = logs_dir / log_filename
            
            # Initialize log file with header
            with open(log_file_path, 'w', encoding='utf-8') as f:
                f.write(f"=== DEPLOYMENT LOG ===\n")
                f.write(f"Project: {project_name}\n")
                f.write(f"Timestamp: {datetime.datetime.now().isoformat()}\n")
                f.write(f"Repo: {deployment_details.get('repo_url', 'N/A')}\n")
                f.write(f"{'='*50}\n\n")
            
            return str(log_file_path)
            
        except Exception as e:
            self.logger.warning(f"⚠️ Error configurando logging: {e}")
            return None

    def _log_deployment_result(self, log_file_path: str, success: bool, message: str, deployment_details: Dict):
        """Log deployment result to file"""
        import datetime
        
        try:
            if not log_file_path:
                return
                
            with open(log_file_path, 'a', encoding='utf-8') as f:
                f.write(f"[{datetime.datetime.now().isoformat()}] ")
                f.write(f"{'SUCCESS' if success else 'FAILURE'}: {message}\n")
                
                if not success:
                    f.write(f"Project: {deployment_details.get('project_name', 'N/A')}\n")
                    f.write(f"Repo: {deployment_details.get('repo_url', 'N/A')}\n")
                
                f.write("\n")
                
        except Exception as e:
            self.logger.warning(f"⚠️ Error escribiendo log: {e}")

    # Nuevos métodos para las funcionalidades añadidas
    def _list_configurations(self):
        """Lista todas las configuraciones disponibles"""
        self._clear_screen()
        self._print_header("📄 CONFIGURACIONES DISPONIBLES")
        
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if not os.path.exists(configs_dir):
            print(f"{Fore.RED}❌ El directorio 'configs' no existe{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
        if not json_files:
            print(f"{Fore.RED}❌ No se encontraron archivos de configuración{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        print(f"{Fore.GREEN}📁 Configuraciones encontradas ({len(json_files)}):{Style.RESET_ALL}")
        for i, json_file in enumerate(json_files, 1):
            file_path = os.path.join(configs_dir, json_file)
            file_size = os.path.getsize(file_path)
            
            # Mostrar información básica del JSON
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                
                deploy_type = config_data.get("destino", {}).get("tipo", "unknown")
                build_tool = config_data.get("build_tool", "dotnet")
                
                print(f"  {i}. {Fore.CYAN}{json_file}{Style.RESET_ALL} ({file_size} bytes)")
                print(f"     📦 Tipo: {deploy_type} | 🔧 Build: {build_tool}")
                
                if 'repo' in config_data:
                    print(f"     🌐 Repo: {config_data['repo']}")
                elif 'local_source_path' in config_data:
                    print(f"     📁 Local: {config_data['local_source_path']}")
                    
            except Exception as e:
                print(f"  {i}. {Fore.RED}{json_file}{Style.RESET_ALL} ({file_size} bytes) - ❌ Error: {e}")
        
        self._wait_for_user()
    
    def _create_new_configuration(self):
        """Crear nueva configuración interactivamente"""
        self._clear_screen()
        self._print_header("➕ CREAR NUEVA CONFIGURACIÓN")
        
        # Nombre de la configuración
        config_name = self._get_input("Nombre de la configuración", allow_empty_exit=True)
        if not config_name:
            return
        
        if not config_name.endswith('.json'):
            config_name += '.json'
        
        # Tipo de fuente
        source_type = self._get_user_choice(
            "¿Tipo de fuente de código?",
            {
                "1": "📁 Directorio Local",
                "2": "🌐 Repositorio GitHub",
                "0": "🔙 Cancelar"
            }
        )
        
        if source_type == "0":
            return
        
        config_data = {}
        
        if source_type == "1":
            local_path = self._get_input("Ruta del directorio local", allow_empty_exit=True)
            if not local_path:
                return
            config_data["local_source_path"] = local_path
        else:
            repo_url = self._get_input("URL del repositorio GitHub", allow_empty_exit=True)
            if not repo_url:
                return
            branch = self._get_input("Rama del repositorio", default="main")
            config_data["repo"] = repo_url
            config_data["branch"] = branch
        
        # Archivos .sln
        sln_files = self._get_input("Archivos .sln (separados por coma)", allow_empty_exit=True)
        if sln_files is None:
            return
        if sln_files:
            config_data["sln_files"] = [f.strip() for f in sln_files.split(',')]
        else:
            config_data["sln_files"] = []
        
        # Herramienta de build
        build_tool = self._get_user_choice(
            "¿Herramienta de build?",
            {
                "1": "⚙️ dotnet CLI",
                "2": "🔧 MSBuild",
                "0": "🔙 Cancelar"
            }
        )
        
        if build_tool == "0":
            return
        
        config_data["build_tool"] = "dotnet" if build_tool == "1" else "msbuild"
        config_data["clean_build"] = True
        config_data["timeout"] = 300
        
        # Destino
        dest_type = self._get_user_choice(
            "¿Tipo de destino?",
            {
                "1": "🏠 Local",
                "2": "☁️ Remoto (SSH)",
                "3": "📦 GitHub",
                "0": "🔙 Cancelar"
            }
        )
        
        if dest_type == "0":
            return
        
        if dest_type == "1":
            dest_path = self._get_input("Ruta de destino local", allow_empty_exit=True)
            if not dest_path:
                return
            config_data["destino"] = {
                "tipo": "local",
                "ruta": dest_path
            }
        elif dest_type == "2":
            host = self._get_input("Host del servidor", allow_empty_exit=True)
            if not host:
                return
            user = self._get_input("Usuario SSH", allow_empty_exit=True)
            if not user:
                return
            remote_path = self._get_input("Ruta remota", allow_empty_exit=True)
            if not remote_path:
                return
            
            config_data["destino"] = {
                "tipo": "remote",
                "host": host,
                "user": user,
                "ruta": remote_path,
                "puerto": 22
            }
        else:  # GitHub
            github_repo = self._get_input("Repositorio GitHub de destino", allow_empty_exit=True)
            if not github_repo:
                return
            config_data["destino"] = {
                "tipo": "github",
                "repo": github_repo
            }
        
        # Patrones de exclusión
        exclude_input = self._get_input("Patrones de exclusión (separados por coma)", default="*.pdb,*.xml,*.log")
        config_data["exclude_patterns"] = [p.strip() for p in exclude_input.split(',') if p.strip()]
        
        # Guardar configuración
        configs_dir = os.path.join(os.getcwd(), 'configs')
        os.makedirs(configs_dir, exist_ok=True)
        
        config_path = os.path.join(configs_dir, config_name)
        
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            
            print(f"\n{Fore.GREEN}✅ Configuración '{config_name}' creada exitosamente{Style.RESET_ALL}")
            print(f"📁 Guardada en: {config_path}")
            
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error al guardar la configuración: {e}{Style.RESET_ALL}")
        
        self._wait_for_user()
    
    def _edit_configuration(self):
        """Editar configuración existente"""
        self._clear_screen()
        self._print_header("✏️ EDITAR CONFIGURACIÓN")
        
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if not os.path.exists(configs_dir):
            print(f"{Fore.RED}❌ El directorio 'configs' no existe{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
        if not json_files:
            print(f"{Fore.RED}❌ No se encontraron archivos de configuración{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        print(f"{Fore.GREEN}📁 Selecciona una configuración para editar:{Style.RESET_ALL}")
        for i, json_file in enumerate(json_files, 1):
            print(f"  {i}. {json_file}")
        print(f"  0. 🔙 Cancelar")
        
        try:
            choice = int(input(f"\n{Fore.CYAN}Selecciona una opción (0-{len(json_files)}): {Style.RESET_ALL}").strip())
            
            if choice == 0:
                return
            elif 1 <= choice <= len(json_files):
                selected_file = json_files[choice - 1]
                config_path = os.path.join(configs_dir, selected_file)
                
                # Cargar configuración actual
                with open(config_path, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                
                print(f"\n{Fore.CYAN}📋 Configuración actual:{Style.RESET_ALL}")
                print(json.dumps(config_data, indent=2, ensure_ascii=False))
                
                # Opciones de edición
                edit_choice = self._get_user_choice(
                    "¿Qué quieres editar?",
                    {
                        "1": "🌐 Repositorio/Fuente",
                        "2": "🔧 Herramienta de build",
                        "3": "🎯 Destino",
                        "4": "🚫 Patrones de exclusión",
                        "5": "📝 Editar JSON completo",
                        "0": "🔙 Cancelar"
                    }
                )
                
                if edit_choice == "0":
                    return
                elif edit_choice == "1":
                    self._edit_source_config(config_data)
                elif edit_choice == "2":
                    self._edit_build_config(config_data)
                elif edit_choice == "3":
                    self._edit_destination_config(config_data)
                elif edit_choice == "4":
                    self._edit_exclude_patterns(config_data)
                elif edit_choice == "5":
                    self._edit_full_json(config_data)
                
                # Guardar cambios
                with open(config_path, 'w', encoding='utf-8') as f:
                    json.dump(config_data, f, indent=2, ensure_ascii=False)
                
                print(f"\n{Fore.GREEN}✅ Configuración actualizada exitosamente{Style.RESET_ALL}")
                
            else:
                print(f"{Fore.RED}❌ Opción inválida{Style.RESET_ALL}")
                
        except ValueError:
            print(f"{Fore.RED}❌ Por favor ingresa un número válido{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self._wait_for_user()
    
    def _delete_configuration(self):
        """Eliminar configuración"""
        self._clear_screen()
        self._print_header("🗑️ ELIMINAR CONFIGURACIÓN")
        
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if not os.path.exists(configs_dir):
            print(f"{Fore.RED}❌ El directorio 'configs' no existe{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
        if not json_files:
            print(f"{Fore.RED}❌ No se encontraron archivos de configuración{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        print(f"{Fore.GREEN}📁 Selecciona una configuración para eliminar:{Style.RESET_ALL}")
        for i, json_file in enumerate(json_files, 1):
            print(f"  {i}. {json_file}")
        print(f"  0. 🔙 Cancelar")
        
        try:
            choice = int(input(f"\n{Fore.CYAN}Selecciona una opción (0-{len(json_files)}): {Style.RESET_ALL}").strip())
            
            if choice == 0:
                return
            elif 1 <= choice <= len(json_files):
                selected_file = json_files[choice - 1]
                config_path = os.path.join(configs_dir, selected_file)
                
                # Confirmación
                confirm = input(f"\n{Fore.RED}[WARNING] Estas seguro de eliminar '{selected_file}'? (s/N): {Style.RESET_ALL}").strip().lower()
                
                if confirm in ['s', 'si', 'y', 'yes']:
                    os.remove(config_path)
                    print(f"\n{Fore.GREEN}✅ Configuración '{selected_file}' eliminada exitosamente{Style.RESET_ALL}")
                else:
                    print(f"\n{Fore.YELLOW}❌ Eliminación cancelada{Style.RESET_ALL}")
            else:
                print(f"{Fore.RED}❌ Opción inválida{Style.RESET_ALL}")
                
        except ValueError:
            print(f"{Fore.RED}❌ Por favor ingresa un número válido{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self._wait_for_user()
    
    def _edit_source_config(self, config_data):
        """Edita la configuración de fuente"""
        if 'repo' in config_data:
            new_repo = self._get_input("Nueva URL del repositorio", default=config_data['repo'], allow_empty_exit=True)
            if new_repo:
                config_data['repo'] = new_repo
            new_branch = self._get_input("Nueva rama", default=config_data.get('branch', 'main'))
            config_data['branch'] = new_branch
        elif 'local_source_path' in config_data:
            new_path = self._get_input("Nueva ruta local", default=config_data['local_source_path'], allow_empty_exit=True)
            if new_path:
                config_data['local_source_path'] = new_path

    def _edit_build_config(self, config_data):
        """Edita la configuración de build"""
        current_tool = config_data.get('build_tool', 'dotnet')
        tool_choice = self._get_user_choice(
            f"Herramienta actual: {current_tool}. ¿Cambiar?",
            {
                "1": "⚙️ dotnet CLI",
                "2": "🔧 MSBuild",
                "0": "🔙 Mantener actual"
            }
        )
        
        if tool_choice == "1":
            config_data['build_tool'] = 'dotnet'
        elif tool_choice == "2":
            config_data['build_tool'] = 'msbuild'

    def _edit_destination_config(self, config_data):
        """Edita la configuración de destino"""
        if 'destino' in config_data:
            destino = config_data['destino']
            if destino.get('tipo') == 'local':
                new_path = self._get_input("Nueva ruta de destino", default=destino.get('ruta'), allow_empty_exit=True)
                if new_path:
                    destino['ruta'] = new_path
            elif destino.get('tipo') == 'remote':
                new_host = self._get_input("Nuevo host", default=destino.get('host'), allow_empty_exit=True)
                if new_host:
                    destino['host'] = new_host
                new_user = self._get_input("Nuevo usuario", default=destino.get('user'), allow_empty_exit=True)
                if new_user:
                    destino['user'] = new_user

    def _edit_exclude_patterns(self, config_data):
        """Edita los patrones de exclusión"""
        current_patterns = config_data.get('exclude_patterns', [])
        current_str = ', '.join(current_patterns)
        new_patterns = self._get_input("Patrones de exclusión", default=current_str, allow_empty_exit=True)
        if new_patterns is not None:
            config_data['exclude_patterns'] = [p.strip() for p in new_patterns.split(',') if p.strip()]

    def _edit_full_json(self, config_data):
        """Permite editar el JSON completo"""
        print(f"\n{Fore.YELLOW}[WARNING] Edicion avanzada - Modifica el JSON completo{Style.RESET_ALL}")
        print(f"{Fore.CYAN}JSON actual:{Style.RESET_ALL}")
        current_json = json.dumps(config_data, indent=2, ensure_ascii=False)
        print(current_json)
        
        print(f"\n{Fore.YELLOW}Copia el JSON, modifícalo y pégalo de vuelta{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Presiona Enter 3 veces para cancelar{Style.RESET_ALL}")
        
        new_json = self._get_input("Nuevo JSON", allow_empty_exit=True)
        if new_json:
            try:
                new_config = json.loads(new_json)
                config_data.clear()
                config_data.update(new_config)
                print(f"{Fore.GREEN}✅ JSON actualizado correctamente{Style.RESET_ALL}")
            except json.JSONDecodeError as e:
                print(f"{Fore.RED}❌ Error en el JSON: {e}{Style.RESET_ALL}")

    def _test_configuration(self):
        """Prueba una configuración sin ejecutarla"""
        self._clear_screen()
        self._print_header("🧪 PROBAR CONFIGURACIÓN")
        
        configs_dir = os.path.join(os.getcwd(), 'configs')
        if not os.path.exists(configs_dir):
            print(f"{Fore.RED}❌ El directorio 'configs' no existe{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        json_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
        if not json_files:
            print(f"{Fore.RED}❌ No se encontraron archivos de configuración{Style.RESET_ALL}")
            self._wait_for_user()
            return
        
        print(f"{Fore.GREEN}📁 Selecciona una configuración para probar:{Style.RESET_ALL}")
        for i, json_file in enumerate(json_files, 1):
            print(f"  {i}. {json_file}")
        print(f"  0. 🔙 Cancelar")
        
        try:
            choice = int(input(f"\n{Fore.CYAN}Selecciona una opción (0-{len(json_files)}): {Style.RESET_ALL}").strip())
            
            if choice == 0:
                return
            elif 1 <= choice <= len(json_files):
                selected_file = json_files[choice - 1]
                config_path = os.path.join(configs_dir, selected_file)
                
                # Validar y mostrar información
                is_valid, config_data = self._validate_json_config(config_path)
                
                if is_valid:
                    print(f"\n{Fore.GREEN}✅ La configuración es válida y se puede ejecutar{Style.RESET_ALL}")
                    
                    # Verificar herramientas necesarias
                    build_tool = config_data.get('build_tool', 'dotnet')
                    if build_tool == 'dotnet' and not self.deployer.build_manager.dotnet_available:
                        print(f"{Fore.YELLOW}[WARNING] Advertencia: dotnet CLI no esta disponible{Style.RESET_ALL}")
                    elif build_tool == 'msbuild' and not self.deployer.build_manager.msbuild_available:
                        print(f"{Fore.YELLOW}[WARNING] Advertencia: MSBuild no esta disponible{Style.RESET_ALL}")
                    
                    # Verificar rutas
                    if 'local_source_path' in config_data:
                        if not os.path.exists(config_data['local_source_path']):
                            print(f"{Fore.YELLOW}[WARNING] Advertencia: La ruta local no existe: {config_data['local_source_path']}{Style.RESET_ALL}")
                    
                    if config_data.get('destino', {}).get('tipo') == 'local':
                        dest_path = config_data['destino'].get('ruta')
                        if dest_path and not os.path.exists(os.path.dirname(dest_path)):
                            print(f"{Fore.YELLOW}⚠️ Advertencia: El directorio de destino no existe: {dest_path}{Style.RESET_ALL}")
                
            else:
                print(f"{Fore.RED}❌ Opción inválida{Style.RESET_ALL}")
                
        except ValueError:
            print(f"{Fore.RED}❌ Por favor ingresa un número válido{Style.RESET_ALL}")
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self._wait_for_user()

    def _print_summary(self, deploy_type: str, source: dict, build: dict, dest: dict):
        """Imprime un resumen detallado y estilizado de la configuración."""
        self.logger.info(f"\n{Fore.YELLOW}--- RESUMEN DEL DEPLOYMENT ---", color=Fore.WHITE)
        self.logger.info(f"{Fore.CYAN}TIPO:{Style.RESET_ALL} {deploy_type}", color=Fore.WHITE)

        # Origen
        self.logger.info(f"\n{Fore.CYAN}🔎 Origen del Código:{Style.RESET_ALL}", color=Fore.WHITE)
        if source.get('local_path'):
            self.logger.info(f"  - Directorio Local: {source['local_path']}", color=Fore.WHITE)
        else:
            self.logger.info(f"  - Repositorio: {source['repo']}", color=Fore.WHITE)
            self.logger.info(f"  - Rama: {source['branch']}", color=Fore.WHITE)

        # Build
        self.logger.info(f"\n{Fore.CYAN}🛠️  Configuración de Build:{Style.RESET_ALL}", color=Fore.WHITE)
        if build['tool'] == 'none':
            self.logger.info("  - No se compilará, solo se copiarán los archivos.", color=Fore.WHITE)
        else:
            self.logger.info(f"  - Herramienta: {build['tool']}", color=Fore.WHITE)
            if 'command' in build:
                self.logger.info(f"  - Comando: {build['command']}", color=Fore.WHITE)
                if 'configuration' in build:
                    self.logger.info(f"  - Configuración: {build['configuration']}", color=Fore.WHITE)
                if 'self_contained' in build:
                    self.logger.info(f"  - Self-Contained: {'Sí' if build['self_contained'] else 'No'}", color=Fore.WHITE)
                if 'runtime' in build:
                    self.logger.info(f"  - Runtime: {build['runtime']}", color=Fore.WHITE)
            elif 'target' in build:
                self.logger.info(f"  - Target: {build['target']}", color=Fore.WHITE)

        # Destino
        self.logger.info(f"\n{Fore.CYAN}🎯 Destino del Deployment:{Style.RESET_ALL}", color=Fore.WHITE)
        if dest.get('tipo') == 'local':
            if dest.get('copy_only', False):
                self.logger.info(f"  - Tipo: Copia de Archivos", color=Fore.WHITE)
                self.logger.info(f"  - Ruta: {dest.get('ruta', './deploy')}", color=Fore.WHITE)
            else:
                self.logger.info(f"  - Tipo: Deployment Local", color=Fore.WHITE)
                self.logger.info(f"  - Ruta: {dest.get('ruta', './deploy')}", color=Fore.WHITE)
        elif dest.get('tipo') == 'remote':
            self.logger.info(f"  - Tipo: Deployment Remoto", color=Fore.WHITE)
            self.logger.info(f"  - Servidor: {dest.get('host', 'N/A')}", color=Fore.WHITE)
            self.logger.info(f"  - Usuario: {dest.get('usuario', 'N/A')}", color=Fore.WHITE)
            self.logger.info(f"  - Ruta: {dest.get('ruta', '/deploy')}", color=Fore.WHITE)
        elif dest.get('tipo') == 'github':
            self.logger.info(f"  - Tipo: Deployment a GitHub", color=Fore.WHITE)
            self.logger.info(f"  - Repositorio: {dest.get('repo', 'N/A')}", color=Fore.WHITE)
        elif dest.get('tipo') == 'build_only':
            self.logger.info(f"  - Solo build, sin deployment", color=Fore.WHITE)
        else:
            self.logger.info(f"  - Configuración personalizada", color=Fore.WHITE)
