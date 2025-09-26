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
from ConfigManager import ConfigManager
from GitManager import GitManager
from BuildManager import BuildManager
from IISManager import IISManager
from DeployManager import DeployManager
from DeployConfig import DeployConfig

class PyDeployer:
    def __init__(self, log_file: Optional[str] = None, config_dir: str = 'configs'):
        self.logger = Logger(log_file=log_file)
        self.config_manager = ConfigManager(config_dir, self.logger)
        self.git_manager = GitManager(self.logger)
        self.build_manager = BuildManager(self.logger)
        self.iis_manager = IISManager(self.logger)
        self.deploy_manager = DeployManager(self.logger, self.git_manager, self.build_manager)
        self.stop_event = threading.Event()
        self._setup_signal_handlers()

        # Initialize wizard_manager for Slack notifications (will be set later to avoid circular dependency)
        self.wizard_manager = None
        
        # Display tool availability on startup
        self._display_tool_status()

    def deploy_from_config(self, config: 'DeployConfig', stop_flag_path: Optional[str] = None, deployment_details: Dict = None) -> bool:
        """
        Ejecuta un deployment completo basado en una configuración DeployConfig
        """
        start_time = time.time()
        _bc = getattr(config, 'build_config', {}) or {}
        _tool = _bc.get('tool', 'auto')
        config_name = getattr(config, 'name', f"Deploy-{_tool}-{int(time.time())}")
    
        # Generar ID único para este deployment
        deployment_id = f"dep_{int(time.time())}_{os.urandom(4).hex()}"
    
        # Crear logger específico para ESTE deployment
        deployment_logger = Logger(
            operation_type="deployment", 
            deployment_id=deployment_id
        )
    
        deployment_logger.info(f"Iniciando deployment: {config_name}")
        deployment_logger.info(f"{'='*60}")

        # Display configuration summary usando el logger específico
        self._display_config_summary(config, deployment_logger)

        # Use provided deployment_details or create new ones
        if deployment_details is None:
            deployment_details = {
                "start_time": start_time,
                "warnings": [],
                "files_copied": 0,
                "build_time": 0,
                "deploy_time": 0,
                "sln_files": getattr(config, 'sln_files', []),
                "repository_url": getattr(config, 'repo', ''),
                "config_name": config.name if hasattr(config, 'name') else '',
                "deployment_id": deployment_id,
                "log_file": deployment_logger.log_file
            }

        def should_stop():
            if self.stop_event.is_set():
                deployment_logger.warning("🛑 Se detectó la señal de stop (Ctrl+C). Terminando el despliegue.")
                return True
            if stop_flag_path and Path(stop_flag_path).exists():
                deployment_logger.info("Se detectó el archivo de stop. Terminando el despliegue.")
                return True
            return False

        with tempfile.TemporaryDirectory(prefix="deployer_") as temp_dir:
            deployment_logger.info(f"Usando directorio temporal: {temp_dir}")
        
            try:
                # Pasar el deployment_logger específico a _execute_deployment
                success = self._execute_deployment(
                    config, temp_dir, should_stop, deployment_details, deployment_logger
                )
            
                end_time = time.time()
                total_time = end_time - start_time
                deployment_details["total_time"] = total_time

                if success:
                    deployment_logger.success(f"✅ Deployment completado exitosamente en {total_time:.2f} segundos")
                    deployment_logger.info(f"📊 Resumen del deployment:")
                    deployment_logger.info(f"   • ID: {deployment_id}")
                    deployment_logger.info(f"   • Duración: {total_time:.2f}s")
                    deployment_logger.info(f"   • Archivo de log: {os.path.basename(deployment_logger.log_file)}")
                    deployment_logger.info(f"   • Resultado: ✅ ÉXITO")
                
                    # Enviar notificación de éxito (si wizard_manager está disponible)
                    if hasattr(self, 'wizard_manager') and self.wizard_manager:
                        self.wizard_manager._send_slack_notification("complete", config, "success", deployment_details)
                    return True
                else:
                    deployment_logger.error(f"❌ Deployment falló después de {total_time:.2f} segundos")
                    deployment_logger.info(f"📊 Resumen del deployment:")
                    deployment_logger.info(f"   • ID: {deployment_id}")
                    deployment_logger.info(f"   • Duración: {total_time:.2f}s")
                    deployment_logger.info(f"   • Archivo de log: {os.path.basename(deployment_logger.log_file)}")
                    deployment_logger.info(f"   • Resultado: ❌ FALLO")
                
                    # Enviar notificación de fallo (si wizard_manager está disponible)
                    if hasattr(self, 'wizard_manager') and self.wizard_manager:
                        self.wizard_manager._send_slack_notification("complete", config, "error", deployment_details, 
                                                                "Deployment falló durante la ejecución")
                    return False
                
            except Exception as e:
                end_time = time.time()
                total_time = end_time - start_time
                deployment_details["total_time"] = total_time
            
                error_msg = str(e)
                deployment_logger.error(f"❌ Error durante deployment: {error_msg}")
                deployment_logger.info(f"📊 Resumen del deployment:")
                deployment_logger.info(f"   • ID: {deployment_id}")
                deployment_logger.info(f"   • Duración: {total_time:.2f}s")
                deployment_logger.info(f"   • Archivo de log: {os.path.basename(deployment_logger.log_file)}")
                deployment_logger.info(f"   • Resultado: ❌ ERROR")
            
             # Enviar notificación de error (si wizard_manager está disponible)
                if hasattr(self, 'wizard_manager') and self.wizard_manager:
                    self.wizard_manager._send_slack_notification("complete", config, "error", deployment_details, error_msg)
            
                import traceback
                deployment_logger.error(f"Traceback completo: {traceback.format_exc()}")
                return False
    
    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        def signal_handler(signum, frame):
            self.logger.warning(f"\n🛑 Señal de interrupción recibida (Ctrl+C). Cancelando deployment...")
            self.stop_event.set()
            # Give some time for cleanup
            threading.Timer(5.0, self._force_exit).start()
        
        signal.signal(signal.SIGINT, signal_handler)
        if hasattr(signal, 'SIGTERM'):
            signal.signal(signal.SIGTERM, signal_handler)
    
    def _force_exit(self):
        """Force exit if graceful shutdown takes too long"""
        if self.stop_event.is_set():
            self.logger.error("[WARNING] Forzando salida despues de timeout de limpieza")
            os._exit(1)
    
    def _display_tool_status(self):
        """Display available build tools"""
        self.logger.info("=== ESTADO DE HERRAMIENTAS DE BUILD ===")
        self.logger.info(f"dotnet CLI: {'[OK] Disponible' if self.build_manager.dotnet_available else '[ERROR] No disponible'}")
        self.logger.info(f"MSBuild: {'[OK] Disponible' if self.build_manager.msbuild_available else '[ERROR] No disponible'}")
        self.logger.info("==========================================")

    
    
    def _display_config_summary(self, config: 'DeployConfig', logger: Logger = None):
        """Display deployment configuration summary usando logger específico"""
        # Usar el logger proporcionado o el logger global por defecto
        logger = logger or self.logger
    
        logger.info("=== CONFIGURACIÓN DE DEPLOYMENT ===")
        _bc = getattr(config, 'build_config', {}) or {}
        _tool = _bc.get('tool', 'auto')
        config_name = getattr(config, 'name', f"Deploy-{_tool}-{int(time.time())}")
        logger.info(f"Nombre: {config_name}")
        deploy_type = getattr(config, 'deploy_type', 'auto-detect')
        logger.info(f"Tipo: {deploy_type}")
    
        if config.repo:
            logger.info(f"Repositorio: {config.repo}")
            logger.info(f"Rama: {config.branch}")
        elif config.local_source_path:
            logger.info(f"Fuente local: {config.local_source_path}")
    
        # Mostrar build_config normalizado
        _bc = getattr(config, 'build_config', {}) or {}
        logger.info(f"Herramienta de build: {_bc.get('tool', 'auto')}")
        logger.info(f"Configuración: {_bc.get('configuration', 'Release')}")
        logger.info(f"Clean build: {bool(_bc.get('clean', True))}")
    
        # Usar destino en lugar de deploy_target
        deploy_target = getattr(config, 'destino', {}) or getattr(config, 'deploy_target', {})
        if deploy_target.get('tipo') == 'local':
            logger.info(f"Destino local: {deploy_target.get('ruta')}")
        elif deploy_target.get('tipo') == 'remote':
            logger.info(f"Destino remoto: {deploy_target.get('usuario')}@{deploy_target.get('host')}:{deploy_target.get('ruta')}")
    
        logger.info("====================================")

    def _execute_deployment(self, config: 'DeployConfig', temp_dir: str, 
                       stop_check_callback: Callable[[], bool], 
                       deployment_details: Dict = None,
                       deployment_logger: Logger = None) -> bool:
    
     # Usar el deployment_logger proporcionado
     logger = deployment_logger or self.logger
    
     if stop_check_callback(): 
         logger.warning("🛑 Operación cancelada por el usuario")
         return False

     source_path = temp_dir
     if config.repo:
         logger.info(f"📥 Clonando repositorio: {config.repo} (rama: {config.branch})")
         if not self.git_manager.clone_repo(config.repo, config.branch, temp_dir, stop_check_callback):
             logger.error("❌ Falló la clonación del repositorio")
             return False
         logger.success("✅ Repositorio clonado exitosamente")
     elif getattr(config, 'local_source_path', None):
         logger.info(f"📁 Usando fuente local: {config.local_source_path}")
         source_path = config.local_source_path
         if not os.path.exists(source_path):
             logger.error(f"❌ La ruta local no existe: {source_path}")
             return False

     if stop_check_callback(): 
         logger.warning("🛑 Operación cancelada por el usuario")
         return False

     # Usar build_config normalizado
     _bc = getattr(config, 'build_config', {}) or {}
     _tool = _bc.get('tool', 'auto')
    
     if _tool and _tool != 'none':
         logger.info("🔨 Iniciando proceso de build...")
         build_start = time.time()
         
         output_dirs = self.build_manager.build_solutions(source_path, config, stop_check_callback)
         build_end = time.time()
        
         if output_dirs is None:
             logger.error("❌ build_solutions retornó None - build falló")
             return False
        
         if deployment_details:
             deployment_details["build_time"] = build_end - build_start
        
         if not output_dirs:
             logger.error("❌ Falló el proceso de build. No se generaron directorios de salida.")
             return False
            
         logger.success(f"✅ Build completado. Directorios de salida: {len(output_dirs)}")
     else:
         logger.info("⏭️ Saltando build - copiando archivos fuente directamente")
         output_dirs = [source_path]  # Deploy directly from source

     if stop_check_callback(): 
         logger.warning("🛑 Operación cancelada por el usuario")
         return False

     logger.info("🚀 Iniciando fase de despliegue...")
     deploy_start = time.time()
     
     # Llamada CORREGIDA - 5 argumentos en total
     result = self.deploy_manager.deploy(
         output_dirs, 
         config, 
         stop_check_callback, 
         deployment_details, 
         logger  # operation_logger
     )
    
     deploy_end = time.time()
    
     if deployment_details:
         deployment_details["deploy_time"] = deploy_end - deploy_start
    
     if result:
         logger.success(f"✅ Fase de despliegue completada en {deploy_end - deploy_start:.2f} segundos")
     else:
         logger.error(f"❌ Fase de despliegue falló después de {deploy_end - deploy_start:.2f} segundos")
            
     return result
    
    def quick_build(self, source_path: str, build_tool: str = 'auto', command: str = 'build', 
                    configuration: str = 'Release', **kwargs) -> bool:
         """Quick build method for simple scenarios"""
         build_config = {
             'tool': build_tool,
             'command': command,
             'configuration': configuration,
             **kwargs
         }
        
         config = DeployConfig(
             name="Quick Build",
             deploy_type="none",
             build_config={
                 'tool': build_tool,
                 'command': 'build',
                 'configuration': configuration,
                 'clean': kwargs.get('clean', True)
             },
             deploy_target={'tipo': 'none'},
             repo="",
             branch="main",
             local_source_path=source_path,
             sln_files=[],
             exclude_patterns=[],
             destino={'tipo': 'none'}
         )
        
         return self.build_manager.build_solutions(source_path, config, lambda: False) is not None
