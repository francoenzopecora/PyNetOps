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

class WizardMenu:
    """Sistema de menú interactivo mejorado con navegación cíclica y categorías"""
    
    def __init__(self, deployer):
        self.deployer = deployer
        self.logger = deployer.logger
        
    def clear_screen(self):
        """Limpia la pantalla según el sistema operativo"""
        os.system('cls' if os.name == 'nt' else 'clear')
        
    def print_header(self, title: str):
        """Imprime un encabezado con formato"""
        separator = "=" * 60
        print(f"\n{Fore.CYAN}{separator}")
        print(f"{title:^60}")
        print(f"{separator}{Style.RESET_ALL}\n")
        
    def print_separator(self):
        """Imprime un separador visual"""
        print(f"{Fore.BLUE}{'-' * 60}{Style.RESET_ALL}")
        
    def wait_for_user(self, message: str = "Presiona Enter para continuar..."):
        """Pausa y espera entrada del usuario"""
        print(f"\n{Fore.YELLOW}{message}{Style.RESET_ALL}")
        input()
        
    def show_main_menu(self):
        """Muestra el menú principal y maneja la navegación cíclica"""
        while True:
            self.clear_screen()
            self.print_header("PYTHON DEPLOYER - MENU PRINCIPAL")
            
            print(f"{Fore.GREEN}Selecciona una opción:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} 🚀 Build & Deploy - Compilar y desplegar proyectos")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} ⚙️  Configuración - Gestión de configuraciones")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} 🔧 Utilidades - Herramientas adicionales")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} 🔗 Test Connection - Probar conexiones")
            print(f"  {Fore.RED}0.{Style.RESET_ALL} ❌ Salir")
            
            self.print_separator()
            
            try:
                choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
                
                if choice == "1":
                    self.show_deploy_menu()
                elif choice == "2":
                    self.show_config_menu()
                elif choice == "3":
                    self.show_utilities_menu()
                elif choice == "4":
                    self.test_connection_interactive()
                elif choice == "0":
                    print(f"\n{Fore.GREEN}¡Gracias por usar Python Deployer!{Style.RESET_ALL}")
                    break
                else:
                    print(f"\n{Fore.RED}Opción inválida. Intenta de nuevo.{Style.RESET_ALL}")
                    self.wait_for_user()
                    
            except KeyboardInterrupt:
                print(f"\n\n{Fore.YELLOW}Operación cancelada por el usuario.{Style.RESET_ALL}")
                break
                
    def show_deploy_menu(self):
        """Menú unificado de Build & Deploy"""
        while True:
            self.clear_screen()
            self.print_header("BUILD & DEPLOY WIZARD")
            
            print(f"{Fore.GREEN}🚀 Operaciones completas (Build + Deploy):{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} 📁 Proyecto Local → Deploy")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} 🌐 Repositorio GitHub → Deploy")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} 🖥️  Proyecto Remoto → Deploy")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} ⚙️  Usar configuración existente")
            print(f"\n{Fore.YELLOW}🔧 Herramientas:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}5.{Style.RESET_ALL} 📋 Crear nueva configuración")
            print(f"  {Fore.WHITE}6.{Style.RESET_ALL} 🔄 Rollback")
            print(f"  {Fore.WHITE}7.{Style.RESET_ALL} 📊 Ver historial de deployments")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} ⬅️  Volver al menú principal")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.unified_local_wizard()
            elif choice == "2":
                self.unified_github_wizard()
            elif choice == "3":
                self.unified_remote_wizard()
            elif choice == "4":
                self.deploy_with_existing_config()
            elif choice == "5":
                self.create_config_interactive()
            elif choice == "6":
                self.rollback_interactive()
            elif choice == "7":
                self.show_deployment_history()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()

    def unified_local_wizard(self):
        """Wizard unificado para proyectos locales: Build + Deploy"""
        self.clear_screen()
        self.print_header("PROYECTO LOCAL - BUILD & DEPLOY")
        
        try:
            print(f"{Fore.GREEN}🔧 Configuración del proyecto local{Style.RESET_ALL}")
            
            # Paso 1: Seleccionar proyecto local
            project_path = input(f"{Fore.CYAN}Ruta del proyecto (.sln o directorio): {Style.RESET_ALL}").strip()
            if not project_path or not os.path.exists(project_path):
                print(f"{Fore.RED}❌ Ruta no válida o no existe.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            # Detectar archivos .sln
            sln_files = []
            if project_path.endswith('.sln'):
                sln_files = [os.path.basename(project_path)]
                project_path = os.path.dirname(project_path)
            else:
                sln_files = [f for f in os.listdir(project_path) if f.endswith('.sln')]
            
            if not sln_files:
                print(f"{Fore.RED}❌ No se encontraron archivos .sln en el directorio.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            # Paso 2: Configuración de build
            build_config = self._configure_build_settings()
            if not build_config:
                return
            
            # Paso 3: Configuración de output
            output_config = self._configure_output_settings()
            
            # Paso 4: Seleccionar destino
            print(f"\n{Fore.GREEN}🎯 Tipo de destino:{Style.RESET_ALL}")
            print(f"  1. 📁 Local (directorio en esta PC)")
            print(f"  2. 🌐 Remoto (SSH/SMB/FTP)")
            print(f"  3. 📦 GitHub (repositorio)")
            
            dest_choice = input(f"{Fore.CYAN}Selecciona destino [1]: {Style.RESET_ALL}").strip() or "1"
            
            if dest_choice == "1":
                destino = self._config_local_destination()
            elif dest_choice == "2":
                destino = self._config_remote_destination()
            elif dest_choice == "3":
                destino = self._config_github_destination()
            else:
                print(f"{Fore.RED}❌ Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            if not destino:
                return
            
            # Crear configuración temporal
            config = {
                "repo": project_path,
                "sln_files": sln_files,
                "branch": "local",
                "build_tool": build_config.get("tool"),
                "build_configuration": build_config.get("configuration", "Release"),
                "clean_build": build_config.get("clean", True),
                "timeout": build_config.get("timeout", 300),
                "build_output": output_config,
                "destino": destino,
                "exclude_patterns": ["*.pdb", "*.xml", "*.log"]
            }
            
            # Ejecutar build y deploy
            self._execute_unified_deployment(config, "local")
            
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()

    def unified_github_wizard(self):
        """Wizard unificado para repositorios GitHub: Clone + Build + Deploy"""
        self.clear_screen()
        self.print_header("REPOSITORIO GITHUB - BUILD & DEPLOY")
        
        try:
            print(f"{Fore.GREEN}🌐 Configuración del repositorio GitHub{Style.RESET_ALL}")
            
            # Paso 1: Datos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}❌ URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            
            # Paso 2: Configuración de build
            build_config = self._configure_build_settings()
            if not build_config:
                return
            
            # Paso 3: Configuración de output
            output_config = self._configure_output_settings()
            
            # Paso 4: Seleccionar destino
            print(f"\n{Fore.GREEN}🎯 Tipo de destino:{Style.RESET_ALL}")
            print(f"  1. 📁 Local (directorio en esta PC)")
            print(f"  2. 🌐 Remoto (SSH/SMB/FTP)")
            print(f"  3. 📦 GitHub (otro repositorio)")
            
            dest_choice = input(f"{Fore.CYAN}Selecciona destino [1]: {Style.RESET_ALL}").strip() or "1"
            
            if dest_choice == "1":
                destino = self._config_local_destination()
            elif dest_choice == "2":
                destino = self._config_remote_destination()
            elif dest_choice == "3":
                destino = self._config_github_destination()
            else:
                print(f"{Fore.RED}❌ Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            if not destino:
                return
            
            # Crear configuración temporal
            config = {
                "repo": repo_url,
                "sln_files": [],  # Se detectarán automáticamente
                "branch": branch,
                "build_tool": build_config.get("tool"),
                "build_configuration": build_config.get("configuration", "Release"),
                "clean_build": build_config.get("clean", True),
                "timeout": build_config.get("timeout", 300),
                "build_output": output_config,
                "destino": destino,
                "exclude_patterns": ["*.pdb", "*.xml", "*.log"]
            }
            
            # Ejecutar clone, build y deploy
            self._execute_unified_deployment(config, "github")
            
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()

    def unified_remote_wizard(self):
        """Wizard unificado para proyectos remotos: Download + Build + Deploy"""
        self.clear_screen()
        self.print_header("PROYECTO REMOTO - BUILD & DEPLOY")
        
        try:
            print(f"{Fore.GREEN}🖥️  Configuración del proyecto remoto{Style.RESET_ALL}")
            
            # Paso 1: Configuración de conexión remota para obtener el proyecto
            print(f"\n{Fore.CYAN}📥 Configuración de origen remoto:{Style.RESET_ALL}")
            
            source_config = {}
            source_config["host"] = input(f"{Fore.CYAN}Host del servidor remoto: {Style.RESET_ALL}").strip()
            if not source_config["host"]:
                print(f"{Fore.RED}❌ Host es requerido.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            source_config["usuario"] = input(f"{Fore.CYAN}Usuario: {Style.RESET_ALL}").strip()
            source_config["ruta_proyecto"] = input(f"{Fore.CYAN}Ruta del proyecto remoto: {Style.RESET_ALL}").strip()
            
            puerto = input(f"{Fore.CYAN}Puerto SSH [22]: {Style.RESET_ALL}").strip()
            source_config["puerto"] = int(puerto) if puerto else 22
            
            # Autenticación
            auth_choice = input(f"{Fore.CYAN}Autenticación (1=password, 2=SSH key) [1]: {Style.RESET_ALL}").strip() or "1"
            if auth_choice == "1":
                source_config["password"] = input(f"{Fore.CYAN}Password: {Style.RESET_ALL}").strip()
            else:
                source_config["clave_ssh_path"] = input(f"{Fore.CYAN}Ruta a clave SSH: {Style.RESET_ALL}").strip()
            
            # Paso 2: Configuración de build
            build_config = self._configure_build_settings()
            if not build_config:
                return
            
            # Paso 3: Configuración de output
            output_config = self._configure_output_settings()
            
            # Paso 4: Seleccionar destino
            print(f"\n{Fore.GREEN}🎯 Tipo de destino:{Style.RESET_ALL}")
            print(f"  1. 📁 Local (directorio en esta PC)")
            print(f"  2. 🌐 Remoto (SSH/SMB/FTP)")
            print(f"  3. 📦 GitHub (repositorio)")
            
            dest_choice = input(f"{Fore.CYAN}Selecciona destino [1]: {Style.RESET_ALL}").strip() or "1"
            
            if dest_choice == "1":
                destino = self._config_local_destination()
            elif dest_choice == "2":
                destino = self._config_remote_destination()
            elif dest_choice == "3":
                destino = self._config_github_destination()
            else:
                print(f"{Fore.RED}❌ Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            if not destino:
                return
            
            # Crear configuración temporal
            config = {
                "repo": f"remote://{source_config['host']}{source_config['ruta_proyecto']}",
                "source_config": source_config,
                "sln_files": [],  # Se detectarán después de descargar
                "branch": "remote",
                "build_tool": build_config.get("tool"),
                "build_configuration": build_config.get("configuration", "Release"),
                "clean_build": build_config.get("clean", True),
                "timeout": build_config.get("timeout", 300),
                "build_output": output_config,
                "destino": destino,
                "exclude_patterns": ["*.pdb", "*.xml", "*.log"]
            }
            
            # Ejecutar download, build y deploy
            self._execute_unified_deployment(config, "remote")
            
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()

    def deploy_with_existing_config(self):
        """Usar configuración existente para build y deploy"""
        self.clear_screen()
        self.print_header("USAR CONFIGURACION EXISTENTE")
        
        try:
            configs_dir = Path("configs")
            if not configs_dir.exists():
                print(f"{Fore.YELLOW}⚠️  No existe el directorio de configuraciones.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            config_files = list(configs_dir.glob("*.json"))
            if not config_files:
                print(f"{Fore.YELLOW}⚠️  No se encontraron configuraciones.{Style.RESET_ALL}")
                self.wait_for_user()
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
                self.wait_for_user()
                return
            
            selected_config = config_files[int(choice) - 1]
            
            with open(selected_config, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            print(f"\n{Fore.GREEN}🚀 Ejecutando deployment con {selected_config.stem}...{Style.RESET_ALL}")
            
            # Determinar tipo de fuente
            repo = config.get('repo', '')
            if repo.startswith('http') or repo.startswith('git@'):
                source_type = "github"
            elif repo.startswith('remote://'):
                source_type = "remote"
            else:
                source_type = "local"
            
            self._execute_unified_deployment(config, source_type)
            
        except Exception as e:
            print(f"{Fore.RED}❌ Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()

    def _configure_build_settings(self) -> Dict:
        """Configurar ajustes de build"""
        print(f"\n{Fore.GREEN}🔨 Configuración de build:{Style.RESET_ALL}")
        
        # Herramienta de build
        print(f"  1. dotnet CLI")
        print(f"  2. MSBuild")
        print(f"  3. Auto-detectar")
        
        tool_choice = input(f"{Fore.CYAN}Herramienta de build [3]: {Style.RESET_ALL}").strip() or "3"
        tools = {"1": "dotnet", "2": "msbuild", "3": None}
        tool = tools.get(tool_choice)
        
        # Configuración
        configuration = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
        
        # Build limpio
        clean_input = input(f"{Fore.CYAN}Build limpio? (s/n) [s]: {Style.RESET_ALL}").strip().lower()
        clean = clean_input not in ['n', 'no']
        
        # Timeout
        timeout_input = input(f"{Fore.CYAN}Timeout en segundos [300]: {Style.RESET_ALL}").strip()
        try:
            timeout = int(timeout_input) if timeout_input else 300
        except ValueError:
            timeout = 300
        
        return {
            "tool": tool,
            "configuration": configuration,
            "clean": clean,
            "timeout": timeout
        }

    def _configure_output_settings(self) -> Dict:
        """Configurar ajustes de output"""
        print(f"\n{Fore.GREEN}📦 Configuración de archivos de salida:{Style.RESET_ALL}")
        print(f"  1. Solo ejecutables (.exe)")
        print(f"  2. Archivos completos (ejecutables + dependencias)")
        
        output_choice = input(f"{Fore.CYAN}Tipo de salida [2]: {Style.RESET_ALL}").strip() or "2"
        executable_only = output_choice == "1"
        
        compress_input = input(f"{Fore.CYAN}¿Comprimir archivos? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
        compress = compress_input in ['s', 'si', 'yes', 'y']
        
        return {
            "executable_only": executable_only,
            "include_dependencies": not executable_only,
            "include_assets": not executable_only,
            "compress": compress
        }

    def _execute_unified_deployment(self, config: Dict, source_type: str):
        """Ejecutar el proceso completo de build y deploy"""
        try:
            print(f"\n{Fore.GREEN}🚀 Iniciando proceso de Build & Deploy...{Style.RESET_ALL}")
            
            # Crear directorio temporal con prefijo único
            with tempfile.TemporaryDirectory(prefix="deployer_") as temp_dir:
                print(f"{Fore.CYAN}📁 Directorio temporal: {temp_dir}{Style.RESET_ALL}")
                
                # Paso 1: Obtener código fuente
                if source_type == "github":
                    print(f"\n{Fore.YELLOW}📥 Clonando repositorio...{Style.RESET_ALL}")
                    if not self._clone_repository(config, temp_dir):
                        return False
                elif source_type == "remote":
                    print(f"\n{Fore.YELLOW}📥 Descargando proyecto remoto...{Style.RESET_ALL}")
                    if not self._download_remote_project(config, temp_dir):
                        return False
                elif source_type == "local":
                    print(f"\n{Fore.YELLOW}📥 Copiando proyecto local...{Style.RESET_ALL}")
                    if not self._copy_local_project(config, temp_dir):
                        return False
                
                # Paso 2: Detectar archivos .sln si no están especificados
                if not config.get("sln_files"):
                    # Verificar si hay sln_file (singular) en la configuración
                    if config.get("sln_file"):
                        config["sln_files"] = [config["sln_file"]]
                    else:
                        sln_files = []
                        for root, dirs, files in os.walk(temp_dir):
                            sln_files.extend([os.path.relpath(os.path.join(root, f), temp_dir) 
                                            for f in files if f.endswith('.sln')])
                        config["sln_files"] = sln_files
                
                if not config["sln_files"]:
                    print(f"{Fore.RED}❌ No se encontraron archivos .sln{Style.RESET_ALL}")
                    return False
                
                print(f"{Fore.GREEN}✅ Archivos .sln encontrados: {', '.join(config['sln_files'])}{Style.RESET_ALL}")
                
                # Paso 3: Validar y crear configuración
                deploy_config = self.deployer._validate_config(config)
                if not deploy_config:
                    print(f"{Fore.RED}❌ Error en la configuración{Style.RESET_ALL}")
                    return False
                
                # Paso 4: Ejecutar deployment
                print(f"\n{Fore.YELLOW}🔨 Iniciando build y deploy...{Style.RESET_ALL}")
                success = self.deployer._execute_deployment(
                    deploy_config, 
                    temp_dir,
                    stop_check_callback=None,
                    deploy_result={},
                    error_accumulator=[]
                )
                
                if success:
                    print(f"\n{Fore.GREEN}🎉 ¡Build & Deploy completado exitosamente!{Style.RESET_ALL}")
                    
                    # Mostrar resumen
                    destino = config["destino"]
                    print(f"\n{Fore.CYAN}📊 Resumen:{Style.RESET_ALL}")
                    print(f"   🎯 Destino: {destino['tipo']}")
                    if destino['tipo'] == 'local':
                        print(f"   📁 Ruta: {destino.get('ruta')}")
                    elif destino['tipo'] == 'github':
                        print(f"   📦 Repositorio: {destino.get('repo_owner')}/{destino.get('repo_name')}")
                    elif destino['tipo'] == 'remoto':
                        print(f"   🌐 Host: {destino.get('host')}:{destino.get('ruta_destino')}")
                else:
                    print(f"\n{Fore.RED}❌ Build & Deploy falló{Style.RESET_ALL}")
                
                return success
                
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error durante el proceso: {e}{Style.RESET_ALL}")
            return False

    def _clone_repository(self, config: Dict, temp_dir: str) -> bool:
        """Clonar repositorio GitHub"""
        try:
            return self.deployer.git_manager.clone_repo(
                config["repo"], 
                config["branch"], 
                temp_dir
            )
        except Exception as e:
            print(f"{Fore.RED}❌ Error clonando repositorio: {e}{Style.RESET_ALL}")
            return False

    def _download_remote_project(self, config: Dict, temp_dir: str) -> bool:
        """Descargar proyecto desde servidor remoto"""
        try:
            source_config = config.get("source_config", {})
            
            # Crear conexión remota
            remote_system = RemoteSystem(self.deployer.logger, source_config)
            if not remote_system.connect():
                print(f"{Fore.RED}❌ Error conectando al servidor remoto{Style.RESET_ALL}")
                return False
            
            # Descargar archivos del proyecto
            remote_path = source_config["ruta_proyecto"]
            success = remote_system.download_directory(remote_path, temp_dir)
            remote_system.disconnect()
            
            return success
            
        except Exception as e:
            print(f"{Fore.RED}❌ Error descargando proyecto remoto: {e}{Style.RESET_ALL}")
            return False

    def _copy_local_project(self, config: Dict, temp_dir: str) -> bool:
        """Copiar proyecto local al directorio temporal"""
        try:
            source_path = config["repo"]
            
            # Copiar archivos del proyecto
            for item in os.listdir(source_path):
                source_item = os.path.join(source_path, item)
                dest_item = os.path.join(temp_dir, item)
                
                if os.path.isdir(source_item):
                    shutil.copytree(source_item, dest_item)
                else:
                    shutil.copy2(source_item, dest_item)
            
            return True
            
        except Exception as e:
            print(f"{Fore.RED}❌ Error copiando proyecto local: {e}{Style.RESET_ALL}")
            return False

    def _config_local_destination(self) -> Dict:
        """Configurar destino local"""
        print(f"\n{Fore.GREEN}📁 Configuración de destino local:{Style.RESET_ALL}")
        
        ruta = input(f"{Fore.CYAN}Ruta de destino: {Style.RESET_ALL}").strip()
        if not ruta:
            print(f"{Fore.RED}❌ Ruta es requerida.{Style.RESET_ALL}")
            return None
        
        # Crear directorio si no existe
        try:
            os.makedirs(ruta, exist_ok=True)
        except Exception as e:
            print(f"{Fore.RED}❌ Error creando directorio: {e}{Style.RESET_ALL}")
            return None
        
        # Opciones adicionales
        timestamp_input = input(f"{Fore.CYAN}¿Crear carpeta con timestamp? (s/n) [s]: {Style.RESET_ALL}").strip().lower()
        crear_timestamp = timestamp_input not in ['n', 'no']
        
        return {
            "tipo": "local",
            "ruta": ruta,
            "crear_timestamp": crear_timestamp
        }

    def _config_remote_destination(self) -> Dict:
        """Configurar destino remoto"""
        print(f"\n{Fore.GREEN}🌐 Configuración de destino remoto:{Style.RESET_ALL}")
        
        host = input(f"{Fore.CYAN}Host del servidor: {Style.RESET_ALL}").strip()
        if not host:
            print(f"{Fore.RED}❌ Host es requerido.{Style.RESET_ALL}")
            return None
        
        usuario = input(f"{Fore.CYAN}Usuario: {Style.RESET_ALL}").strip()
        ruta_destino = input(f"{Fore.CYAN}Ruta de destino: {Style.RESET_ALL}").strip()
        
        puerto_input = input(f"{Fore.CYAN}Puerto [22]: {Style.RESET_ALL}").strip()
        puerto = int(puerto_input) if puerto_input else 22
        
        # Protocolo
        print(f"\n{Fore.CYAN}Protocolo de transferencia:{Style.RESET_ALL}")
        print(f"  1. SSH/SCP")
        print(f"  2. SMB")
        print(f"  3. FTP")
        
        protocolo_choice = input(f"{Fore.CYAN}Selecciona protocolo [1]: {Style.RESET_ALL}").strip() or "1"
        protocolos = {"1": "ssh", "2": "smb", "3": "ftp"}
        protocolo = protocolos.get(protocolo_choice, "ssh")
        
        # Autenticación
        auth_choice = input(f"{Fore.CYAN}Autenticación (1=password, 2=SSH key) [1]: {Style.RESET_ALL}").strip() or "1"
        
        destino = {
            "tipo": "remoto",
            "host": host,
            "usuario": usuario,
            "puerto": puerto,
            "ruta_destino": ruta_destino,
            "protocolo": protocolo
        }
        
        if auth_choice == "1":
            password = input(f"{Fore.CYAN}Password: {Style.RESET_ALL}").strip()
            destino["password"] = password
        else:
            clave_ssh = input(f"{Fore.CYAN}Ruta a clave SSH: {Style.RESET_ALL}").strip()
            destino["clave_ssh_path"] = clave_ssh
        
        return destino

    def _config_github_destination(self) -> Dict:
        """Configurar destino GitHub"""
        print(f"\n{Fore.GREEN}📦 Configuración de destino GitHub:{Style.RESET_ALL}")
        
        repo_owner = input(f"{Fore.CYAN}Owner del repositorio: {Style.RESET_ALL}").strip()
        if not repo_owner:
            print(f"{Fore.RED}❌ Owner es requerido.{Style.RESET_ALL}")
            return None
        
        repo_name = input(f"{Fore.CYAN}Nombre del repositorio: {Style.RESET_ALL}").strip()
        if not repo_name:
            print(f"{Fore.RED}❌ Nombre del repositorio es requerido.{Style.RESET_ALL}")
            return None
        
        # Tipo de deploy
        print(f"\n{Fore.CYAN}Tipo de deploy:{Style.RESET_ALL}")
        print(f"  1. Push a branch")
        print(f"  2. Crear release")
        
        deploy_choice = input(f"{Fore.CYAN}Selecciona tipo [1]: {Style.RESET_ALL}").strip() or "1"
        
        destino = {
            "tipo": "github",
            "repo_owner": repo_owner,
            "repo_name": repo_name
        }
        
        if deploy_choice == "1":
            branch = input(f"{Fore.CYAN}Branch de destino [deploy]: {Style.RESET_ALL}").strip() or "deploy"
            destino["deploy_type"] = "branch"
            destino["branch"] = branch
        else:
            tag_name = input(f"{Fore.CYAN}Tag del release: {Style.RESET_ALL}").strip()
            if not tag_name:
                print(f"{Fore.RED}❌ Tag es requerido para releases.{Style.RESET_ALL}")
                return None
            
            release_name = input(f"{Fore.CYAN}Nombre del release [{tag_name}]: {Style.RESET_ALL}").strip() or tag_name
            
            prerelease_input = input(f"{Fore.CYAN}¿Es pre-release? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
            prerelease = prerelease_input in ['s', 'si', 'yes', 'y']
            
            destino["deploy_type"] = "release"
            destino["tag_name"] = tag_name
            destino["release_name"] = release_name
            destino["prerelease"] = prerelease
        
        # Autenticación
        auth_choice = input(f"{Fore.CYAN}Autenticación (1=token, 2=SSH key) [1]: {Style.RESET_ALL}").strip() or "1"
        
        if auth_choice == "1":
            token = input(f"{Fore.CYAN}GitHub token: {Style.RESET_ALL}").strip()
            if not token:
                print(f"{Fore.RED}❌ Token es requerido.{Style.RESET_ALL}")
                return None
            destino["auth_method"] = "token"
            destino["token"] = token
        else:
            ssh_key = input(f"{Fore.CYAN}Ruta a clave SSH: {Style.RESET_ALL}").strip()
            destino["auth_method"] = "ssh"
            destino["clave_ssh_path"] = ssh_key
        
        return destino
                
    def show_local_deploy_menu(self):
        """Menú de deploy para proyectos locales"""
        while True:
            self.clear_screen()
            self.print_header("DEPLOY LOCAL")
            
            print(f"{Fore.GREEN}Operaciones de despliegue:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} Deploy Local")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} Deploy Remoto")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de deployment")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.deploy_local_interactive()
            elif choice == "2":
                self.deploy_remote_interactive()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_github_deploy_menu(self):
        """Menú de deploy para repositorios de GitHub"""
        while True:
            self.clear_screen()
            self.print_header("DEPLOY GITHUB")
            
            print(f"{Fore.GREEN}Operaciones de despliegue:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} Deploy Local desde GitHub")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} Deploy Remoto desde GitHub")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de deployment")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.deploy_github_local_interactive()
            elif choice == "2":
                self.deploy_github_remote_interactive()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_build_menu(self):
        """Redirigir al menú unificado"""
        self.show_deploy_menu()
                
    def show_local_build_menu(self):
        """Menú de build para proyectos locales"""
        while True:
            self.clear_screen()
            self.print_header("BUILD LOCAL - HERRAMIENTAS")
            
            print(f"{Fore.GREEN}Herramientas de compilación:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} dotnet CLI")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} MSBuild")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} Build automático (detectar herramienta)")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de build")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.show_dotnet_menu()
            elif choice == "2":
                self.show_msbuild_menu()
            elif choice == "3":
                self.build_auto_interactive()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_github_build_menu(self):
        """Menú de build para repositorios de GitHub"""
        while True:
            self.clear_screen()
            self.print_header("BUILD GITHUB - HERRAMIENTAS")
            
            print(f"{Fore.GREEN}Herramientas de compilación:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} dotnet CLI")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} MSBuild")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} Build automático (detectar herramienta)")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de build")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.show_dotnet_github_menu()
            elif choice == "2":
                self.show_msbuild_github_menu()
            elif choice == "3":
                self.build_github_auto_interactive()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_dotnet_menu(self):
        """Menú específico para dotnet CLI"""
        while True:
            self.clear_screen()
            self.print_header("DOTNET CLI - OPERACIONES")
            
            print(f"{Fore.GREEN}Comandos disponibles:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} build - Compilar proyecto")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} publish - Publicar aplicación")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} pack - Crear paquete NuGet")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} test - Ejecutar pruebas")
            print(f"  {Fore.WHITE}5.{Style.RESET_ALL} restore - Restaurar dependencias")
            print(f"  {Fore.WHITE}6.{Style.RESET_ALL} clean - Limpiar artifacts")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de build")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice in ["1", "2", "3", "4", "5", "6"]:
                commands = ["build", "publish", "pack", "test", "restore", "clean"]
                self.dotnet_command_interactive(commands[int(choice) - 1])
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_msbuild_menu(self):
        """Menú específico para MSBuild"""
        while True:
            self.clear_screen()
            self.print_header("MSBUILD - OPERACIONES")
            
            print(f"{Fore.GREEN}Comandos disponibles:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} Build - Compilar proyecto")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} Rebuild - Recompilar completamente")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} Clean - Limpiar artifacts")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} Publish - Publicar aplicación")
            print(f"  {Fore.WHITE}5.{Style.RESET_ALL} Restore - Restaurar paquetes")
            print(f"  {Fore.WHITE}6.{Style.RESET_ALL} Package - Crear paquete")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de build")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice in ["1", "2", "3", "4", "5", "6"]:
                commands = ["build", "rebuild", "clean", "publish", "restore", "package"]
                self.msbuild_command_interactive(commands[int(choice) - 1])
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_config_menu(self):
        """Menú de configuración"""
        while True:
            self.clear_screen()
            self.print_header("MENU DE CONFIGURACION")
            
            print(f"{Fore.GREEN}Gestión de configuraciones:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} Crear nueva configuración")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} Listar configuraciones")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} Editar configuración")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} Validar configuración")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú principal")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.create_config_interactive()
            elif choice == "2":
                self.list_configs_interactive()
            elif choice == "3":
                self.edit_config_interactive()
            elif choice == "4":
                self.validate_config_interactive()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                
    def show_utilities_menu(self):
        """Menú de utilidades"""
        while True:
            self.clear_screen()
            self.print_header("MENU DE UTILIDADES")
            
            print(f"{Fore.GREEN}Herramientas adicionales:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} Verificar dependencias del sistema")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} Limpiar archivos temporales")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} Ver logs del sistema")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} Información del sistema")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú principal")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.check_system_dependencies()
            elif choice == "2":
                self.cleanup_temp_files()
            elif choice == "3":
                self.show_system_logs()
            elif choice == "4":
                self.show_system_info()
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
    
    # GitHub repository cloning functionality
    def clone_github_repo(self, repo_url: str, branch: str = "main") -> Optional[str]:
        """Clona un repositorio de GitHub y retorna la ruta local"""
        try:
            # Crear directorio temporal
            temp_dir = tempfile.mkdtemp(prefix="github_clone_")
            
            print(f"\n{Fore.YELLOW}Clonando repositorio desde GitHub...{Style.RESET_ALL}")
            print(f"{Fore.CYAN}URL: {repo_url}{Style.RESET_ALL}")
            print(f"{Fore.CYAN}Branch: {branch}{Style.RESET_ALL}")
            
            # Configure SSH for git operations if SSH URL is detected
            env = os.environ.copy()
            if repo_url.startswith('git@') or 'ssh://' in repo_url:
                print(f"{Fore.YELLOW}🔐 Detectada URL SSH - configurando autenticación...{Style.RESET_ALL}")
                # Set SSH options to avoid host key verification issues
                env['GIT_SSH_COMMAND'] = 'ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null'
            
            # Comando git clone
            cmd = ["git", "clone", "-b", branch, repo_url, temp_dir]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300, env=env)
            
            if result.returncode != 0:
                error_msg = result.stderr.strip()
                if 'Permission denied' in error_msg or 'publickey' in error_msg:
                    print(f"{Fore.RED}❌ Error de autenticación SSH:{Style.RESET_ALL}")
                    print(f"{Fore.RED}   • Verifica que tu clave SSH esté configurada en GitHub{Style.RESET_ALL}")
                    print(f"{Fore.RED}   • Ejecuta: ssh -T git@github.com para probar la conexión{Style.RESET_ALL}")
                    print(f"{Fore.RED}   • O usa HTTPS en lugar de SSH{Style.RESET_ALL}")
                elif 'Host key verification failed' in error_msg:
                    print(f"{Fore.RED}❌ Error de verificación de host SSH{Style.RESET_ALL}")
                    print(f"{Fore.RED}   • Ejecuta: ssh-keyscan github.com >> ~/.ssh/known_hosts{Style.RESET_ALL}")
                else:
                    print(f"{Fore.RED}Error clonando repositorio: {error_msg}{Style.RESET_ALL}")
                shutil.rmtree(temp_dir, ignore_errors=True)
                return None
            
            print(f"{Fore.GREEN}✓ Repositorio clonado exitosamente en: {temp_dir}{Style.RESET_ALL}")
            return temp_dir
            
        except subprocess.TimeoutExpired:
            print(f"{Fore.RED}Timeout clonando repositorio{Style.RESET_ALL}")
            return None
        except Exception as e:
            print(f"{Fore.RED}Error: {e}{Style.RESET_ALL}")
            return None
    
    def find_solution_files(self, directory: str) -> List[str]:
        """Busca archivos .sln en el directorio clonado"""
        sln_files = []
        for root, dirs, files in os.walk(directory):
            for file in files:
                if file.endswith('.sln'):
                    sln_files.append(os.path.join(root, file))
        return sln_files
    
    # GitHub Build Menus
    def show_dotnet_github_menu(self):
        """Menú específico para dotnet CLI con GitHub"""
        while True:
            self.clear_screen()
            self.print_header("DOTNET CLI - GITHUB")
            
            print(f"{Fore.GREEN}Comandos disponibles:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} build - Compilar proyecto")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} publish - Publicar aplicación")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} pack - Crear paquete NuGet")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} test - Ejecutar pruebas")
            print(f"  {Fore.WHITE}5.{Style.RESET_ALL} restore - Restaurar dependencias")
            print(f"  {Fore.WHITE}6.{Style.RESET_ALL} clean - Limpiar artifacts")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de build GitHub")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice in ["1", "2", "3", "4", "5", "6"]:
                commands = ["build", "publish", "pack", "test", "restore", "clean"]
                self.dotnet_github_command_interactive(commands[int(choice) - 1])
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
    
    def show_msbuild_github_menu(self):
        """Menú específico para MSBuild con GitHub"""
        while True:
            self.clear_screen()
            self.print_header("MSBUILD - GITHUB")
            
            print(f"{Fore.GREEN}Comandos disponibles:{Style.RESET_ALL}")
            print(f"  {Fore.WHITE}1.{Style.RESET_ALL} Build - Compilar proyecto")
            print(f"  {Fore.WHITE}2.{Style.RESET_ALL} Rebuild - Recompilar completamente")
            print(f"  {Fore.WHITE}3.{Style.RESET_ALL} Clean - Limpiar artifacts")
            print(f"  {Fore.WHITE}4.{Style.RESET_ALL} Publish - Publicar aplicación")
            print(f"  {Fore.WHITE}5.{Style.RESET_ALL} Restore - Restaurar paquetes")
            print(f"  {Fore.WHITE}6.{Style.RESET_ALL} Package - Crear paquete")
            print(f"  {Fore.YELLOW}9.{Style.RESET_ALL} Volver al menú de build GitHub")
            
            self.print_separator()
            
            choice = input(f"{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice in ["1", "2", "3", "4", "5", "6"]:
                commands = ["build", "rebuild", "clean", "publish", "restore", "package"]
                self.msbuild_github_command_interactive(commands[int(choice) - 1])
            elif choice == "9":
                break
            else:
                print(f"\n{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
    
    # Interactive methods for menu operations
    def dotnet_command_interactive(self, command: str):
        """Ejecuta comando dotnet de forma interactiva"""
        self.clear_screen()
        self.print_header(f"DOTNET {command.upper()}")
        
        try:
            # Solicitar ruta del proyecto
            sln_path = input(f"{Fore.CYAN}Ruta del proyecto/solución: {Style.RESET_ALL}").strip()
            if not sln_path or not os.path.exists(sln_path):
                print(f"{Fore.RED}Ruta inválida o no existe.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            # Configuración para comandos que la requieren
            config = "Release"
            if command in ["build", "publish"]:
                config = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            
            # Opciones específicas para publish
            runtime_id = None
            self_contained = False
            framework = None
            output_path = None
            
            if command == "publish":
                runtime_id = input(f"{Fore.CYAN}Runtime ID (ej: win-x64, linux-x64) [opcional]: {Style.RESET_ALL}").strip() or None
                if runtime_id:
                    sc_input = input(f"{Fore.CYAN}Self-contained? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
                    self_contained = sc_input in ['s', 'si', 'yes', 'y']
                framework = input(f"{Fore.CYAN}Framework target [opcional]: {Style.RESET_ALL}").strip() or None
                output_path = input(f"{Fore.CYAN}Directorio de salida [opcional]: {Style.RESET_ALL}").strip() or None
            
            # Ejecutar comando
            print(f"\n{Fore.YELLOW}Ejecutando dotnet {command}...{Style.RESET_ALL}")
            build_manager = self.deployer.build_manager
            success = build_manager.build_dotnet_advanced(
                sln_path, command, config, output_path, 
                runtime_id=runtime_id, self_contained=self_contained, framework=framework
            )
            
            if success:
                print(f"\n{Fore.GREEN}✓ Comando completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error ejecutando el comando{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def msbuild_command_interactive(self, command: str):
        """Ejecuta comando MSBuild de forma interactiva"""
        self.clear_screen()
        self.print_header(f"MSBUILD {command.upper()}")
        
        try:
            # Solicitar ruta del proyecto
            sln_path = input(f"{Fore.CYAN}Ruta del proyecto/solución: {Style.RESET_ALL}").strip()
            if not sln_path or not os.path.exists(sln_path):
                print(f"{Fore.RED}Ruta inválida o no existe.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            # Configuración
            config = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            platform = input(f"{Fore.CYAN}Plataforma [Any CPU]: {Style.RESET_ALL}").strip() or "Any CPU"
            
            # Directorio de salida para publish/package
            output_path = None
            if command.lower() in ["publish", "package"]:
                output_path = input(f"{Fore.CYAN}Directorio de salida [opcional]: {Style.RESET_ALL}").strip() or None
            
            # Ejecutar comando
            print(f"\n{Fore.YELLOW}Ejecutando MSBuild {command}...{Style.RESET_ALL}")
            build_manager = self.deployer.build_manager
            success = build_manager.build_msbuild_advanced(
                sln_path, command, config, platform, output_path
            )
            
            if success:
                print(f"\n{Fore.GREEN}✓ Comando completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error ejecutando el comando{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    # GitHub Interactive Methods
    def dotnet_github_command_interactive(self, command: str):
        """Ejecuta comando dotnet desde repositorio GitHub"""
        self.clear_screen()
        self.print_header(f"DOTNET {command.upper()} - GITHUB")
        
        try:
            # Solicitar datos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            
            # Clonar repositorio
            temp_dir = self.clone_github_repo(repo_url, branch)
            if not temp_dir:
                self.wait_for_user()
                return
            
            # Buscar archivos .sln
            sln_files = self.find_solution_files(temp_dir)
            if not sln_files:
                print(f"{Fore.RED}No se encontraron archivos .sln en el repositorio.{Style.RESET_ALL}")
                shutil.rmtree(temp_dir, ignore_errors=True)
                self.wait_for_user()
                return
            
            # Seleccionar archivo .sln si hay múltiples
            sln_path = sln_files[0]
            if len(sln_files) > 1:
                print(f"\n{Fore.GREEN}Archivos .sln encontrados:{Style.RESET_ALL}")
                for i, sln in enumerate(sln_files, 1):
                    rel_path = os.path.relpath(sln, temp_dir)
                    print(f"  {i}. {rel_path}")
                
                try:
                    choice = int(input(f"{Fore.CYAN}Selecciona el archivo .sln [1]: {Style.RESET_ALL}").strip() or "1")
                    if 1 <= choice <= len(sln_files):
                        sln_path = sln_files[choice - 1]
                except ValueError:
                    pass
            
            # Configuración para comandos que la requieren
            config = "Release"
            if command in ["build", "publish"]:
                config = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            
            # Opciones específicas para publish
            runtime_id = None
            self_contained = False
            framework = None
            output_path = None
            
            if command == "publish":
                runtime_id = input(f"{Fore.CYAN}Runtime ID (ej: win-x64, linux-x64) [opcional]: {Style.RESET_ALL}").strip() or None
                if runtime_id:
                    sc_input = input(f"{Fore.CYAN}Self-contained? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
                    self_contained = sc_input in ['s', 'si', 'yes', 'y']
                framework = input(f"{Fore.CYAN}Framework target [opcional]: {Style.RESET_ALL}").strip() or None
                output_path = input(f"{Fore.CYAN}Directorio de salida [opcional]: {Style.RESET_ALL}").strip() or None
            
            # Ejecutar comando
            print(f"\n{Fore.YELLOW}Ejecutando dotnet {command}...{Style.RESET_ALL}")
            build_manager = self.deployer.build_manager
            success = build_manager.build_dotnet_advanced(
                sln_path, command, config, output_path, 
                runtime_id=runtime_id, self_contained=self_contained, framework=framework
            )
            
            if success:
                print(f"\n{Fore.GREEN}✓ Comando completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error ejecutando el comando{Style.RESET_ALL}")
            
            # Limpiar directorio temporal
            print(f"\n{Fore.YELLOW}Limpiando archivos temporales...{Style.RESET_ALL}")
            shutil.rmtree(temp_dir, ignore_errors=True)
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def msbuild_github_command_interactive(self, command: str):
        """Ejecuta comando MSBuild desde repositorio GitHub"""
        self.clear_screen()
        self.print_header(f"MSBUILD {command.upper()} - GITHUB")
        
        try:
            # Solicitar datos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            
            # Clonar repositorio
            temp_dir = self.clone_github_repo(repo_url, branch)
            if not temp_dir:
                self.wait_for_user()
                return
            
            # Buscar archivos .sln
            sln_files = self.find_solution_files(temp_dir)
            if not sln_files:
                print(f"{Fore.RED}No se encontraron archivos .sln en el repositorio.{Style.RESET_ALL}")
                shutil.rmtree(temp_dir, ignore_errors=True)
                self.wait_for_user()
                return
            
            # Seleccionar archivo .sln si hay múltiples
            sln_path = sln_files[0]
            if len(sln_files) > 1:
                print(f"\n{Fore.GREEN}Archivos .sln encontrados:{Style.RESET_ALL}")
                for i, sln in enumerate(sln_files, 1):
                    rel_path = os.path.relpath(sln, temp_dir)
                    print(f"  {i}. {rel_path}")
                
                try:
                    choice = int(input(f"{Fore.CYAN}Selecciona el archivo .sln [1]: {Style.RESET_ALL}").strip() or "1")
                    if 1 <= choice <= len(sln_files):
                        sln_path = sln_files[choice - 1]
                except ValueError:
                    pass
            
            # Configuración
            config = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            platform = input(f"{Fore.CYAN}Plataforma [Any CPU]: {Style.RESET_ALL}").strip() or "Any CPU"
            
            # Directorio de salida para publish/package
            output_path = None
            if command.lower() in ["publish", "package"]:
                output_path = input(f"{Fore.CYAN}Directorio de salida [opcional]: {Style.RESET_ALL}").strip() or None
            
            # Ejecutar comando
            print(f"\n{Fore.YELLOW}Ejecutando MSBuild {command}...{Style.RESET_ALL}")
            build_manager = self.deployer.build_manager
            success = build_manager.build_msbuild_advanced(
                sln_path, command, config, platform, output_path
            )
            
            if success:
                print(f"\n{Fore.GREEN}✓ Comando completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error ejecutando el comando{Style.RESET_ALL}")
            
            # Limpiar directorio temporal
            print(f"\n{Fore.YELLOW}Limpiando archivos temporales...{Style.RESET_ALL}")
            shutil.rmtree(temp_dir, ignore_errors=True)
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def build_github_auto_interactive(self):
        """Build automático desde GitHub detectando la herramienta"""
        self.clear_screen()
        self.print_header("BUILD AUTOMATICO - GITHUB")
        
        try:
            # Solicitar datos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            config = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            
            # Clonar repositorio
            temp_dir = self.clone_github_repo(repo_url, branch)
            if not temp_dir:
                self.wait_for_user()
                return
            
            # Buscar archivos .sln
            sln_files = self.find_solution_files(temp_dir)
            if not sln_files:
                print(f"{Fore.RED}No se encontraron archivos .sln en el repositorio.{Style.RESET_ALL}")
                shutil.rmtree(temp_dir, ignore_errors=True)
                self.wait_for_user()
                return
            
            sln_path = sln_files[0]
            if len(sln_files) > 1:
                print(f"\n{Fore.GREEN}Archivos .sln encontrados:{Style.RESET_ALL}")
                for i, sln in enumerate(sln_files, 1):
                    rel_path = os.path.relpath(sln, temp_dir)
                    print(f"  {i}. {rel_path}")
                
                try:
                    choice = int(input(f"{Fore.CYAN}Selecciona el archivo .sln [1]: {Style.RESET_ALL}").strip() or "1")
                    if 1 <= choice <= len(sln_files):
                        sln_path = sln_files[choice - 1]
                except ValueError:
                    pass
            
            print(f"\n{Fore.YELLOW}Detectando herramienta de build...{Style.RESET_ALL}")
            build_manager = self.deployer.build_manager
            tool = build_manager.detect_build_tool(sln_path)
            print(f"{Fore.CYAN}Herramienta detectada: {tool}{Style.RESET_ALL}")
            
            print(f"\n{Fore.YELLOW}Ejecutando build...{Style.RESET_ALL}")
            if tool == "dotnet":
                success = build_manager.build_dotnet_advanced(sln_path, "build", config)
            else:
                success = build_manager.build_msbuild_advanced(sln_path, "build", config)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Build completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el build{Style.RESET_ALL}")
            
            # Limpiar directorio temporal
            print(f"\n{Fore.YELLOW}Limpiando archivos temporales...{Style.RESET_ALL}")
            shutil.rmtree(temp_dir, ignore_errors=True)
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    # GitHub Deploy Methods
    def deploy_github_local_interactive(self):
        """Deploy local desde repositorio GitHub"""
        self.clear_screen()
        self.print_header("DEPLOY LOCAL - GITHUB")
        
        try:
            # Solicitar datos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            dest_path = input(f"{Fore.CYAN}Directorio de destino: {Style.RESET_ALL}").strip()
            if not dest_path:
                print(f"{Fore.RED}Directorio de destino es requerido.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            # Crear configuración temporal
            temp_config = {
                "repo": repo_url,
                "branch": branch,
                "build_tool": "dotnet",
                "build_configuration": "Release",
                "clean_build": True,
                "destino": {
                    "tipo": "local",
                    "ruta": dest_path
                }
            }
            
            # Crear archivo de configuración temporal
            temp_config_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
            json.dump(temp_config, temp_config_file, indent=2)
            temp_config_file.close()
            
            print(f"\n{Fore.YELLOW}Iniciando deploy local desde GitHub...{Style.RESET_ALL}")
            success = self.deployer.deploy_local(temp_config_file.name)
            
            # Limpiar archivo temporal
            os.unlink(temp_config_file.name)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Deploy local completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el deploy local{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def deploy_github_remote_interactive(self):
        """Deploy remoto desde repositorio GitHub"""
        self.clear_screen()
        self.print_header("DEPLOY REMOTO - GITHUB")
        
        try:
            # Solicitar datos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            
            # Datos de conexión remota
            print(f"\n{Fore.GREEN}Configuración del servidor remoto:{Style.RESET_ALL}")
            host = input(f"{Fore.CYAN}Host: {Style.RESET_ALL}").strip()
            port = input(f"{Fore.CYAN}Puerto [22]: {Style.RESET_ALL}").strip() or "22"
            username = input(f"{Fore.CYAN}Usuario: {Style.RESET_ALL}").strip()
            remote_path = input(f"{Fore.CYAN}Ruta de destino: {Style.RESET_ALL}").strip()
            
            if not all([host, username, remote_path]):
                print(f"{Fore.RED}Todos los campos de conexión remota son requeridos.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            # Crear configuración temporal
            temp_config = {
                "repo": repo_url,
                "branch": branch,
                "build_tool": "dotnet",
                "build_configuration": "Release",
                "clean_build": True,
                "destino": {
                    "tipo": "remoto",
                    "host": host,
                    "puerto": int(port),
                    "usuario": username,
                    "ruta": remote_path
                }
            }
            
            # Crear archivo de configuración temporal
            temp_config_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
            json.dump(temp_config, temp_config_file, indent=2)
            temp_config_file.close()
            
            print(f"\n{Fore.YELLOW}Iniciando deploy remoto desde GitHub...{Style.RESET_ALL}")
            success = self.deployer.deploy_remote(temp_config_file.name)
            
            # Limpiar archivo temporal
            os.unlink(temp_config_file.name)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Deploy remoto completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el deploy remoto{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def build_auto_interactive(self):
        """Build automático detectando la herramienta"""
        self.clear_screen()
        self.print_header("BUILD AUTOMATICO")
        
        try:
            sln_path = input(f"{Fore.CYAN}Ruta del proyecto/solución: {Style.RESET_ALL}").strip()
            if not sln_path or not os.path.exists(sln_path):
                print(f"{Fore.RED}Ruta inválida o no existe.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            config = input(f"{Fore.CYAN}Configuración (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            
            print(f"\n{Fore.YELLOW}Detectando herramienta de build...{Style.RESET_ALL}")
            build_manager = self.deployer.build_manager
            tool = build_manager.detect_build_tool(sln_path)
            print(f"{Fore.CYAN}Herramienta detectada: {tool}{Style.RESET_ALL}")
            
            print(f"\n{Fore.YELLOW}Ejecutando build...{Style.RESET_ALL}")
            if tool == "dotnet":
                success = build_manager.build_dotnet_advanced(sln_path, "build", config)
            else:
                success = build_manager.build_msbuild_advanced(sln_path, "build", config)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Build completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el build{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def deploy_local_interactive(self):
        """Deploy local interactivo"""
        self.clear_screen()
        self.print_header("DEPLOY LOCAL")
        
        try:
            config_path = input(f"{Fore.CYAN}Ruta del archivo de configuración: {Style.RESET_ALL}").strip()
            if not config_path or not os.path.exists(config_path):
                print(f"{Fore.RED}Archivo de configuración no encontrado.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"\n{Fore.YELLOW}Iniciando deploy local...{Style.RESET_ALL}")
            success = self.deployer.deploy_local(config_path)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Deploy local completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el deploy local{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def deploy_remote_interactive(self):
        """Deploy remoto interactivo"""
        self.clear_screen()
        self.print_header("DEPLOY REMOTO")
        
        try:
            config_path = input(f"{Fore.CYAN}Ruta del archivo de configuración: {Style.RESET_ALL}").strip()
            if not config_path or not os.path.exists(config_path):
                print(f"{Fore.RED}Archivo de configuración no encontrado.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"\n{Fore.YELLOW}Iniciando deploy remoto...{Style.RESET_ALL}")
            success = self.deployer.deploy_remote(config_path)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Deploy remoto completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el deploy remoto{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def rollback_interactive(self):
        """Rollback interactivo"""
        self.clear_screen()
        self.print_header("ROLLBACK")
        
        try:
            config_path = input(f"{Fore.CYAN}Ruta del archivo de configuración: {Style.RESET_ALL}").strip()
            if not config_path or not os.path.exists(config_path):
                print(f"{Fore.RED}Archivo de configuración no encontrado.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"\n{Fore.YELLOW}Iniciando rollback...{Style.RESET_ALL}")
            config = self.deployer.load_config(config_path)
            success = self.deployer.rollback(config)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Rollback completado exitosamente{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error en el rollback{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def test_connection_interactive(self):
        """Test de conexión interactivo"""
        self.clear_screen()
        self.print_header("TEST DE CONEXION")
        
        try:
            print(f"{Fore.GREEN}Parámetros de conexión:{Style.RESET_ALL}")
            host = input(f"{Fore.CYAN}Host: {Style.RESET_ALL}").strip()
            port = input(f"{Fore.CYAN}Puerto [22]: {Style.RESET_ALL}").strip() or "22"
            username = input(f"{Fore.CYAN}Usuario: {Style.RESET_ALL}").strip()
            
            kv_args = {
                'host': host,
                'port': int(port),
                'username': username
            }
            
            print(f"\n{Fore.YELLOW}Probando conexión...{Style.RESET_ALL}")
            success = self.deployer.test_connection(kv_args)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Conexión exitosa{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Error de conexión{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def show_deployment_history(self):
        """Muestra historial de deployments"""
        self.clear_screen()
        self.print_header("HISTORIAL DE DEPLOYMENTS")
        
        try:
            logs_dir = Path("logs")
            if not logs_dir.exists():
                print(f"{Fore.YELLOW}No se encontraron logs de deployment.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            log_files = list(logs_dir.glob("*.log"))
            if not log_files:
                print(f"{Fore.YELLOW}No se encontraron archivos de log.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"{Fore.GREEN}Archivos de log encontrados:{Style.RESET_ALL}")
            for i, log_file in enumerate(log_files[-10:], 1):  # Últimos 10
                print(f"  {i}. {log_file.name}")
            
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def create_config_interactive(self):
        """Crear configuración interactiva"""
        self.clear_screen()
        self.print_header("CREAR CONFIGURACION")
        
        try:
            print(f"{Fore.GREEN}Asistente de creación de configuración{Style.RESET_ALL}")
            
            # Datos básicos del repositorio
            repo_url = input(f"{Fore.CYAN}URL del repositorio: {Style.RESET_ALL}").strip()
            if not repo_url:
                print(f"{Fore.RED}URL del repositorio es requerida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            branch = input(f"{Fore.CYAN}Branch [main]: {Style.RESET_ALL}").strip() or "main"
            
            # Herramienta de build
            print(f"\n{Fore.GREEN}Herramienta de build:{Style.RESET_ALL}")
            print(f"  1. dotnet CLI")
            print(f"  2. MSBuild")
            print(f"  3. Auto-detectar")
            
            build_choice = input(f"{Fore.CYAN}Selecciona herramienta [3]: {Style.RESET_ALL}").strip() or "3"
            build_tools = {"1": "dotnet", "2": "msbuild", "3": None}
            build_tool = build_tools.get(build_choice)
            
            # Configuración de build
            build_config = input(f"{Fore.CYAN}Configuración de build (Debug/Release) [Release]: {Style.RESET_ALL}").strip() or "Release"
            
            clean_build_input = input(f"{Fore.CYAN}Build limpio? (s/n) [s]: {Style.RESET_ALL}").strip().lower()
            clean_build = clean_build_input not in ['n', 'no']
            
            timeout = input(f"{Fore.CYAN}Timeout en segundos [300]: {Style.RESET_ALL}").strip()
            try:
                timeout = int(timeout) if timeout else 300
            except ValueError:
                timeout = 300
            
            # Configuración de build output
            print(f"\n{Fore.GREEN}Configuración de archivos de salida:{Style.RESET_ALL}")
            print(f"  1. Solo ejecutables (.exe)")
            print(f"  2. Archivos completos (ejecutables + dependencias)")
            
            output_choice = input(f"{Fore.CYAN}Selecciona tipo de salida [2]: {Style.RESET_ALL}").strip() or "2"
            executable_only = output_choice == "1"
            
            compress_input = input(f"{Fore.CYAN}¿Comprimir archivos? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
            compress = compress_input in ['s', 'si', 'yes', 'y']
            
            build_output = {
                "executable_only": executable_only,
                "include_dependencies": not executable_only,
                "include_assets": not executable_only,
                "compress": compress
            }
            
            # Tipo de destino
            print(f"\n{Fore.GREEN}Tipo de destino:{Style.RESET_ALL}")
            print(f"  1. Local (directorio en esta computadora)")
            print(f"  2. Remoto (PC en la red via SSH/SMB/FTP)")
            print(f"  3. GitHub (repositorio GitHub)")
            
            dest_choice = input(f"{Fore.CYAN}Selecciona destino [1]: {Style.RESET_ALL}").strip() or "1"
            
            destino = {}
            if dest_choice == "1":
                destino = self._config_local_destination()
            elif dest_choice == "2":
                destino = self._config_remote_destination()
            elif dest_choice == "3":
                destino = self._config_github_destination()
            else:
                print(f"{Fore.RED}Opción inválida.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            if not destino:
                return
            
            # Patrones de exclusión
            print(f"\n{Fore.GREEN}Patrones de exclusión (opcional):{Style.RESET_ALL}")
            exclude_input = input(f"{Fore.CYAN}Patrones separados por comas [*.pdb,*.xml,*.log]: {Style.RESET_ALL}").strip()
            exclude_patterns = [p.strip() for p in exclude_input.split(",")] if exclude_input else ["*.pdb", "*.xml", "*.log"]
            
            # Crear configuración
            config = {
                "repo": repo_url,
                "branch": branch,
                "build_tool": build_tool,
                "build_configuration": build_config,
                "clean_build": clean_build,
                "timeout": timeout,
                "build_output": build_output,
                "destino": destino,
                "exclude_patterns": exclude_patterns
            }
            
            # Mostrar configuración
            print(f"\n{Fore.GREEN}Configuración creada:{Style.RESET_ALL}")
            print(json.dumps(config, indent=2, ensure_ascii=False))
            
            # Guardar configuración
            save_input = input(f"\n{Fore.CYAN}¿Guardar configuración? (s/n) [s]: {Style.RESET_ALL}").strip().lower()
            if save_input not in ['n', 'no']:
                filename = input(f"{Fore.CYAN}Nombre del archivo [config.json]: {Style.RESET_ALL}").strip() or "config.json"
                
                # Asegurar que el directorio configs existe
                configs_dir = Path("configs")
                configs_dir.mkdir(exist_ok=True)
                
                config_path = configs_dir / filename
                with open(config_path, 'w', encoding='utf-8') as f:
                    json.dump(config, f, indent=2, ensure_ascii=False)
                
                print(f"{Fore.GREEN}✓ Configuración guardada en: {config_path}{Style.RESET_ALL}")
            
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def _config_local_destination(self) -> Dict:
        """Configurar destino local"""
        try:
            destino = {"tipo": "local"}
            
            ruta_local = input(f"{Fore.CYAN}Ruta de destino local: {Style.RESET_ALL}").strip()
            if not ruta_local:
                print(f"{Fore.RED}Ruta de destino es requerida.{Style.RESET_ALL}")
                return {}
            
            destino["ruta"] = ruta_local
            
            timestamp_input = input(f"{Fore.CYAN}¿Agregar timestamp al directorio? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
            destino["add_timestamp"] = timestamp_input in ['s', 'si', 'yes', 'y']
            
            return destino
            
        except Exception as e:
            print(f"{Fore.RED}Error configurando destino local: {e}{Style.RESET_ALL}")
            return {}
    
    def _config_remote_destination(self) -> Dict:
        """Configurar destino remoto"""
        try:
            destino = {"tipo": "remoto"}
            
            # Protocolo
            print(f"\n{Fore.GREEN}Protocolo de conexión:{Style.RESET_ALL}")
            print(f"  1. SSH (recomendado)")
            print(f"  2. SMB/CIFS (Windows shares)")
            print(f"  3. FTP")
            
            protocol_choice = input(f"{Fore.CYAN}Selecciona protocolo [1]: {Style.RESET_ALL}").strip() or "1"
            protocols = {"1": "ssh", "2": "smb", "3": "ftp"}
            destino["protocolo"] = protocols.get(protocol_choice, "ssh")
            
            # Datos de conexión
            destino["host"] = input(f"{Fore.CYAN}Host remoto: {Style.RESET_ALL}").strip()
            if not destino["host"]:
                print(f"{Fore.RED}Host es requerido.{Style.RESET_ALL}")
                return {}
            
            if destino["protocolo"] == "ssh":
                puerto = input(f"{Fore.CYAN}Puerto SSH [22]: {Style.RESET_ALL}").strip()
                destino["puerto"] = int(puerto) if puerto else 22
            elif destino["protocolo"] == "ftp":
                puerto = input(f"{Fore.CYAN}Puerto FTP [21]: {Style.RESET_ALL}").strip()
                destino["puerto"] = int(puerto) if puerto else 21
            
            destino["usuario"] = input(f"{Fore.CYAN}Usuario: {Style.RESET_ALL}").strip()
            if not destino["usuario"]:
                print(f"{Fore.RED}Usuario es requerido.{Style.RESET_ALL}")
                return {}
            
            destino["ruta_destino"] = input(f"{Fore.CYAN}Ruta remota: {Style.RESET_ALL}").strip()
            if not destino["ruta_destino"]:
                print(f"{Fore.RED}Ruta remota es requerida.{Style.RESET_ALL}")
                return {}
            
            # Autenticación
            if destino["protocolo"] in ["ssh", "ftp"]:
                print(f"\n{Fore.GREEN}Método de autenticación:{Style.RESET_ALL}")
                print(f"  1. Password")
                if destino["protocolo"] == "ssh":
                    print(f"  2. Clave SSH")
                
                auth_choice = input(f"{Fore.CYAN}Selecciona método [1]: {Style.RESET_ALL}").strip() or "1"
                
                if auth_choice == "1":
                    destino["password"] = input(f"{Fore.CYAN}Password: {Style.RESET_ALL}").strip()
                elif auth_choice == "2" and destino["protocolo"] == "ssh":
                    destino["clave_ssh_path"] = input(f"{Fore.CYAN}Ruta a la clave SSH: {Style.RESET_ALL}").strip()
            
            # Opciones adicionales para SSH
            if destino["protocolo"] == "ssh":
                rsync_input = input(f"{Fore.CYAN}¿Usar rsync si está disponible? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
                destino["use_rsync"] = rsync_input in ['s', 'si', 'yes', 'y']
            
            return destino
            
        except Exception as e:
            print(f"{Fore.RED}Error configurando destino remoto: {e}{Style.RESET_ALL}")
            return {}
    
    def _config_github_destination(self) -> Dict:
        """Configurar destino GitHub"""
        try:
            destino = {"tipo": "github"}
            
            # Datos del repositorio
            repo_owner = input(f"{Fore.CYAN}Propietario del repositorio (usuario/organización): {Style.RESET_ALL}").strip()
            if not repo_owner:
                print(f"{Fore.RED}Propietario del repositorio es requerido.{Style.RESET_ALL}")
                return {}
            
            repo_name = input(f"{Fore.CYAN}Nombre del repositorio: {Style.RESET_ALL}").strip()
            if not repo_name:
                print(f"{Fore.RED}Nombre del repositorio es requerido.{Style.RESET_ALL}")
                return {}
            
            destino["repo_owner"] = repo_owner
            destino["repo_name"] = repo_name
            
            # Tipo de deployment
            print(f"\n{Fore.GREEN}Tipo de deployment:{Style.RESET_ALL}")
            print(f"  1. Push a rama (branch)")
            print(f"  2. Crear release con archivos")
            
            deploy_choice = input(f"{Fore.CYAN}Selecciona tipo [1]: {Style.RESET_ALL}").strip() or "1"
            deploy_types = {"1": "branch", "2": "release"}
            destino["deployment_type"] = deploy_types.get(deploy_choice, "branch")
            
            # Configuración específica por tipo
            if destino["deployment_type"] == "branch":
                destino["branch_dest"] = input(f"{Fore.CYAN}Rama de destino [deploy]: {Style.RESET_ALL}").strip() or "deploy"
            else:  # release
                destino["release_tag"] = input(f"{Fore.CYAN}Tag del release [auto]: {Style.RESET_ALL}").strip()
                destino["release_name"] = input(f"{Fore.CYAN}Nombre del release [auto]: {Style.RESET_ALL}").strip()
                destino["release_notes"] = input(f"{Fore.CYAN}Notas del release [auto]: {Style.RESET_ALL}").strip()
                
                prerelease_input = input(f"{Fore.CYAN}¿Marcar como pre-release? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
                destino["prerelease"] = prerelease_input in ['s', 'si', 'yes', 'y']
            
            # Método de autenticación
            print(f"\n{Fore.GREEN}Método de autenticación:{Style.RESET_ALL}")
            print(f"  1. HTTPS con token")
            print(f"  2. SSH con clave")
            
            auth_choice = input(f"{Fore.CYAN}Selecciona método [1]: {Style.RESET_ALL}").strip() or "1"
            
            if auth_choice == "1":
                destino["auth_method"] = "https"
                destino["token"] = input(f"{Fore.CYAN}Token de GitHub: {Style.RESET_ALL}").strip()
                if not destino["token"]:
                    print(f"{Fore.RED}Token es requerido para autenticación HTTPS.{Style.RESET_ALL}")
                    return {}
            else:
                destino["auth_method"] = "ssh"
                destino["ssh_key_path"] = input(f"{Fore.CYAN}Ruta a la clave SSH: {Style.RESET_ALL}").strip()
                if not destino["ssh_key_path"]:
                    print(f"{Fore.RED}Ruta a clave SSH es requerida.{Style.RESET_ALL}")
                    return {}
            
            # Opciones adicionales
            timestamp_input = input(f"{Fore.CYAN}¿Agregar timestamp? (s/n) [n]: {Style.RESET_ALL}").strip().lower()
            destino["add_timestamp"] = timestamp_input in ['s', 'si', 'yes', 'y']
            
            return destino
            
        except Exception as e:
            print(f"{Fore.RED}Error configurando destino GitHub: {e}{Style.RESET_ALL}")
            return {}
    
    def list_configs_interactive(self):
        """Listar configuraciones"""
        self.clear_screen()
        self.print_header("CONFIGURACIONES DISPONIBLES")
        
        try:
            configs_dir = Path("configs")
            if not configs_dir.exists():
                print(f"{Fore.YELLOW}Directorio de configuraciones no encontrado.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            config_files = list(configs_dir.glob("*.json"))
            if not config_files:
                print(f"{Fore.YELLOW}No se encontraron archivos de configuración.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"{Fore.GREEN}Configuraciones disponibles:{Style.RESET_ALL}")
            for i, config_file in enumerate(config_files, 1):
                print(f"  {i}. {config_file.name}")
            
            # Opción para editar configuración
            print(f"{Fore.GREEN}Opciones:{Style.RESET_ALL}")
            print(f"  E. Editar configuración")
            print(f"  D. Eliminar configuración")
            print(f"  Enter. Volver")
            
            choice = input(f"\n{Fore.CYAN}Selecciona una opción: {Style.RESET_ALL}").strip().upper()
            
            if choice == 'E':
                self.edit_config_interactive(config_files)
            elif choice == 'D':
                self.delete_config_interactive(config_files)
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def edit_config_interactive(self, config_files):
        """Editar configuración interactiva"""
        if not config_files:
            print(f"{Fore.YELLOW}No hay configuraciones disponibles para editar.{Style.RESET_ALL}")
            return
        
        print(f"\n{Fore.GREEN}Selecciona configuración a editar:{Style.RESET_ALL}")
        for i, config_file in enumerate(config_files, 1):
            print(f"  {i}. {config_file.name}")
        
        try:
            choice = input(f"{Fore.CYAN}Número de configuración: {Style.RESET_ALL}").strip()
            if not choice.isdigit() or int(choice) < 1 or int(choice) > len(config_files):
                print(f"{Fore.RED}Selección inválida.{Style.RESET_ALL}")
                return
            
            config_file = config_files[int(choice) - 1]
            
            # Cargar configuración actual
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            print(f"\n{Fore.GREEN}Editando: {config_file.name}{Style.RESET_ALL}")
            print(f"Presiona Enter para mantener el valor actual\n")
            
            # Editar campos
            new_repo = input(f"Repositorio [{config.get('repo', '')}]: ").strip()
            if new_repo:
                config['repo'] = new_repo
            
            new_branch = input(f"Branch [{config.get('branch', 'main')}]: ").strip()
            if new_branch:
                config['branch'] = new_branch
            
            new_build_config = input(f"Configuración [{config.get('build_configuration', 'Release')}]: ").strip()
            if new_build_config:
                config['build_configuration'] = new_build_config
            
            # Guardar cambios
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            
            print(f"{Fore.GREEN}✓ Configuración actualizada{Style.RESET_ALL}")
            
        except Exception as e:
            print(f"{Fore.RED}Error editando configuración: {e}{Style.RESET_ALL}")
    
    def delete_config_interactive(self, config_files):
        """Eliminar configuración interactiva"""
        if not config_files:
            print(f"{Fore.YELLOW}No hay configuraciones disponibles para eliminar.{Style.RESET_ALL}")
            return
        
        print(f"\n{Fore.GREEN}Selecciona configuración a eliminar:{Style.RESET_ALL}")
        for i, config_file in enumerate(config_files, 1):
            print(f"  {i}. {config_file.name}")
        
        try:
            choice = input(f"{Fore.CYAN}Número de configuración: {Style.RESET_ALL}").strip()
            if not choice.isdigit() or int(choice) < 1 or int(choice) > len(config_files):
                print(f"{Fore.RED}Selección inválida.{Style.RESET_ALL}")
                return
            
            config_file = config_files[int(choice) - 1]
            
            confirm = input(f"{Fore.YELLOW}¿Eliminar {config_file.name}? (s/n): {Style.RESET_ALL}").strip().lower()
            if confirm in ['s', 'si', 'yes', 'y']:
                config_file.unlink()
                print(f"{Fore.GREEN}✓ Configuración eliminada{Style.RESET_ALL}")
            else:
                print(f"{Fore.YELLOW}Operación cancelada{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"{Fore.RED}Error eliminando configuración: {e}{Style.RESET_ALL}")
    
    def validate_config_interactive(self):
        """Validar configuración interactiva"""
        self.clear_screen()
        self.print_header("VALIDAR CONFIGURACION")
        
        try:
            config_path = input(f"{Fore.CYAN}Ruta del archivo de configuración: {Style.RESET_ALL}").strip()
            if not config_path or not os.path.exists(config_path):
                print(f"{Fore.RED}Archivo de configuración no encontrado.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"\n{Fore.YELLOW}Validando configuración...{Style.RESET_ALL}")
            success = self.deployer.validate_config(config_path)
            
            if success:
                print(f"\n{Fore.GREEN}✓ Configuración válida{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.RED}✗ Configuración inválida{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def check_system_dependencies(self):
        """Verificar dependencias del sistema"""
        self.clear_screen()
        self.print_header("VERIFICACION DE DEPENDENCIAS")
        
        dependencies = [
            ("dotnet", ["dotnet", "--version"]),
            ("msbuild", ["dotnet", "msbuild", "-version"]),
            ("git", ["git", "--version"]),
            ("python", ["python", "--version"])
        ]
        
        for name, cmd in dependencies:
            try:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
                if result.returncode == 0:
                    version = result.stdout.strip().split('\n')[0]
                    print(f"{Fore.GREEN}✓ {name}: {version}{Style.RESET_ALL}")
                else:
                    print(f"{Fore.RED}✗ {name}: No disponible{Style.RESET_ALL}")
            except:
                print(f"{Fore.RED}✗ {name}: No disponible{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def cleanup_temp_files(self):
        """Limpiar archivos temporales"""
        self.clear_screen()
        self.print_header("LIMPIEZA DE ARCHIVOS TEMPORALES")
        
        try:
            temp_dir = Path(tempfile.gettempdir())
            print(f"{Fore.CYAN}📁 Directorio temporal del sistema: {temp_dir}{Style.RESET_ALL}")
            
            # Buscar diferentes patrones de archivos temporales
            patterns = [
                "deployer_*",
                "tmp*",  # Directorios temporales generales
                "*.tmp",
                "*.temp"
            ]
            
            total_cleaned = 0
            
            for pattern in patterns:
                temp_files = list(temp_dir.glob(pattern))
                
                if temp_files:
                    print(f"\n{Fore.YELLOW}🔍 Encontrados {len(temp_files)} archivos/directorios con patrón '{pattern}'{Style.RESET_ALL}")
                    
                    for temp_path in temp_files:
                        try:
                            # Solo limpiar directorios temporales que parecen ser del deployer
                            if temp_path.is_dir():
                                # Verificar si contiene archivos relacionados con git o build
                                if any(child.name in ['.git', 'bin', 'obj', '*.sln', '*.csproj'] 
                                      for child in temp_path.rglob('*')):
                                    print(f"  🗑️  Eliminando directorio: {temp_path.name}")
                                    shutil.rmtree(temp_path, ignore_errors=True)
                                    total_cleaned += 1
                            else:
                                # Archivos temporales específicos
                                if temp_path.suffix in ['.tmp', '.temp']:
                                    print(f"  🗑️  Eliminando archivo: {temp_path.name}")
                                    temp_path.unlink()
                                    total_cleaned += 1
                        except Exception as e:
                            print(f"  ❌ Error eliminando {temp_path.name}: {e}")
            
            if total_cleaned > 0:
                print(f"\n{Fore.GREEN}✅ Limpieza completada: {total_cleaned} elementos eliminados{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.YELLOW}ℹ️  No se encontraron archivos temporales para limpiar.{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"\n{Fore.RED}❌ Error durante la limpieza: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def show_logs_menu(self):
        """Menú de logs del sistema"""
        while True:
            self.clear_screen()
            self.print_header("LOGS DEL SISTEMA")
            
            print(f"{Fore.GREEN}Opciones de logs:{Style.RESET_ALL}")
            print(f"  1. Ver logs recientes")
            print(f"  2. Ver logs por fecha")
            print(f"  3. Buscar en logs")
            print(f"  4. Limpiar logs antiguos")
            print(f"  9. Volver al menú principal")
            
            choice = input(f"\n{Fore.CYAN}Ingresa tu opción: {Style.RESET_ALL}").strip()
            
            if choice == "1":
                self.view_recent_logs()
            elif choice == "2":
                self.view_logs_by_date()
            elif choice == "3":
                self.search_logs()
            elif choice == "4":
                self.cleanup_old_logs()
            elif choice == "9":
                break
            else:
                print(f"{Fore.RED}Opción inválida. Intenta de nuevo.{Style.RESET_ALL}")
                self.wait_for_user()
    
    def view_recent_logs(self):
        """Ver logs recientes"""
        self.clear_screen()
        self.print_header("LOGS RECIENTES")
        
        try:
            logs_dir = Path("logs")
            if not logs_dir.exists():
                print(f"{Fore.YELLOW}No existe el directorio de logs.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            log_files = sorted(logs_dir.glob("*.log"), key=lambda x: x.stat().st_mtime, reverse=True)
            
            if not log_files:
                print(f"{Fore.YELLOW}No se encontraron archivos de log.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"{Fore.GREEN}Archivos de log más recientes:{Style.RESET_ALL}\n")
            
            for i, log_file in enumerate(log_files[:10], 1):
                stat = log_file.stat()
                size = stat.st_size
                mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                print(f"{i:2}. {log_file.name}")
                print(f"    Tamaño: {size:,} bytes | Modificado: {mtime}")
            
            # Opción para ver contenido
            choice = input(f"\n{Fore.CYAN}Ver contenido de log (número) o Enter para volver: {Style.RESET_ALL}").strip()
            
            if choice.isdigit() and 1 <= int(choice) <= min(10, len(log_files)):
                selected_log = log_files[int(choice) - 1]
                self.display_log_content(selected_log)
                
        except Exception as e:
            print(f"{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def view_logs_by_date(self):
        """Ver logs por fecha"""
        self.clear_screen()
        self.print_header("LOGS POR FECHA")
        
        try:
            date_input = input(f"{Fore.CYAN}Fecha (YYYY-MM-DD) o Enter para hoy: {Style.RESET_ALL}").strip()
            
            if not date_input:
                target_date = datetime.now().strftime("%Y%m%d")
            else:
                try:
                    parsed_date = datetime.strptime(date_input, "%Y-%m-%d")
                    target_date = parsed_date.strftime("%Y%m%d")
                except ValueError:
                    print(f"{Fore.RED}Formato de fecha inválido. Use YYYY-MM-DD{Style.RESET_ALL}")
                    self.wait_for_user()
                    return
            
            logs_dir = Path("logs")
            if not logs_dir.exists():
                print(f"{Fore.YELLOW}No existe el directorio de logs.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            matching_logs = [f for f in logs_dir.glob("*.log") if target_date in f.name]
            
            if not matching_logs:
                print(f"{Fore.YELLOW}No se encontraron logs para la fecha {date_input or 'hoy'}.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"{Fore.GREEN}Logs encontrados para {date_input or 'hoy'}:{Style.RESET_ALL}\n")
            
            for i, log_file in enumerate(matching_logs, 1):
                print(f"{i}. {log_file.name}")
            
            choice = input(f"\n{Fore.CYAN}Ver contenido de log (número) o Enter para volver: {Style.RESET_ALL}").strip()
            
            if choice.isdigit() and 1 <= int(choice) <= len(matching_logs):
                selected_log = matching_logs[int(choice) - 1]
                self.display_log_content(selected_log)
                
        except Exception as e:
            print(f"{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def search_logs(self):
        """Buscar en logs"""
        self.clear_screen()
        self.print_header("BUSCAR EN LOGS")
        
        try:
            search_term = input(f"{Fore.CYAN}Término de búsqueda: {Style.RESET_ALL}").strip()
            if not search_term:
                print(f"{Fore.RED}Debe ingresar un término de búsqueda.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            logs_dir = Path("logs")
            if not logs_dir.exists():
                print(f"{Fore.YELLOW}No existe el directorio de logs.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            log_files = list(logs_dir.glob("*.log"))
            if not log_files:
                print(f"{Fore.YELLOW}No se encontraron archivos de log.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"{Fore.GREEN}Buscando '{search_term}' en logs...{Style.RESET_ALL}\n")
            
            found_matches = False
            for log_file in log_files:
                try:
                    with open(log_file, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                    
                    matches = [(i+1, line.strip()) for i, line in enumerate(lines) 
                              if search_term.lower() in line.lower()]
                    
                    if matches:
                        found_matches = True
                        print(f"{Fore.CYAN}{log_file.name}:{Style.RESET_ALL}")
                        for line_num, line in matches[:5]:  # Mostrar máximo 5 coincidencias por archivo
                            print(f"  Línea {line_num}: {line}")
                        if len(matches) > 5:
                            print(f"  ... y {len(matches) - 5} coincidencias más")
                        print()
                        
                except Exception as e:
                    print(f"{Fore.RED}Error leyendo {log_file.name}: {e}{Style.RESET_ALL}")
            
            if not found_matches:
                print(f"{Fore.YELLOW}No se encontraron coincidencias para '{search_term}'.{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def cleanup_old_logs(self):
        """Limpiar logs antiguos"""
        self.clear_screen()
        self.print_header("LIMPIAR LOGS ANTIGUOS")
        
        try:
            days_input = input(f"{Fore.CYAN}Eliminar logs más antiguos que (días) [30]: {Style.RESET_ALL}").strip()
            days = int(days_input) if days_input.isdigit() else 30
            
            logs_dir = Path("logs")
            if not logs_dir.exists():
                print(f"{Fore.YELLOW}No existe el directorio de logs.{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            cutoff_time = datetime.now() - timedelta(days=days)
            old_logs = []
            
            for log_file in logs_dir.glob("*.log"):
                if datetime.fromtimestamp(log_file.stat().st_mtime) < cutoff_time:
                    old_logs.append(log_file)
            
            if not old_logs:
                print(f"{Fore.GREEN}No hay logs antiguos para eliminar (>{days} días).{Style.RESET_ALL}")
                self.wait_for_user()
                return
            
            print(f"{Fore.YELLOW}Logs a eliminar ({len(old_logs)} archivos):{Style.RESET_ALL}")
            for log_file in old_logs:
                mtime = datetime.fromtimestamp(log_file.stat().st_mtime).strftime("%Y-%m-%d")
                print(f"  {log_file.name} ({mtime})")
            
            confirm = input(f"\n{Fore.CYAN}¿Confirmar eliminación? (s/n): {Style.RESET_ALL}").strip().lower()
            
            if confirm in ['s', 'si', 'yes', 'y']:
                deleted_count = 0
                for log_file in old_logs:
                    try:
                        log_file.unlink()
                        deleted_count += 1
                    except Exception as e:
                        print(f"{Fore.RED}Error eliminando {log_file.name}: {e}{Style.RESET_ALL}")
                
                print(f"{Fore.GREEN}✓ {deleted_count} archivos de log eliminados.{Style.RESET_ALL}")
            else:
                print(f"{Fore.YELLOW}Operación cancelada.{Style.RESET_ALL}")
                
        except Exception as e:
            print(f"{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
    
    def display_log_content(self, log_file):
        """Mostrar contenido de un archivo de log"""
        self.clear_screen()
        self.print_header(f"CONTENIDO: {log_file.name}")
        
        try:
            with open(log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            if not lines:
                print(f"{Fore.YELLOW}El archivo de log está vacío.{Style.RESET_ALL}")
                return
            
            print(f"{Fore.GREEN}Últimas 50 líneas:{Style.RESET_ALL}\n")
            
            # Mostrar las últimas 50 líneas
            for line in lines[-50:]:
                print(line.rstrip())
            
            if len(lines) > 50:
                print(f"\n{Fore.CYAN}... (mostrando últimas 50 de {len(lines)} líneas totales){Style.RESET_ALL}")
                
        except Exception as e:
            print(f"{Fore.RED}Error leyendo archivo: {e}{Style.RESET_ALL}")
    
    def show_system_info(self):
        """Mostrar información del sistema"""
        self.clear_screen()
        self.print_header("INFORMACION DEL SISTEMA")
        
        try:
            print(f"{Fore.GREEN}Sistema operativo:{Style.RESET_ALL} {platform.system()} {platform.release()}")
            print(f"{Fore.GREEN}Arquitectura:{Style.RESET_ALL} {platform.machine()}")
            print(f"{Fore.GREEN}Python:{Style.RESET_ALL} {platform.python_version()}")
            print(f"{Fore.GREEN}Directorio actual:{Style.RESET_ALL} {os.getcwd()}")
            
        except Exception as e:
            print(f"\n{Fore.RED}Error: {e}{Style.RESET_ALL}")
        
        self.wait_for_user()
