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

# Import COLOR_ENABLED from main module or define locally
try:
    from Python_Deployer_V4 import COLOR_ENABLED
except ImportError:
    COLOR_ENABLED = True

class Logger:
    def __init__(self, name='deployer', log_level='INFO', log_file=None, operation_type=None, deployment_id=None):
        # Definir operaciones que requieren logging a archivo
        self.FILE_LOGGING_OPERATIONS = ['deploy', 'build', 'rollback', 'deploy_iis', 'iis_deploy']
        
        # Crear carpeta logs si no existe
        logs_dir = Path("logs")
        logs_dir.mkdir(exist_ok=True, mode=0o755)
        
        # Generar ID único para el deployment si no se proporciona
        if not deployment_id:
            deployment_id = f"dep_{int(time.time())}_{os.urandom(4).hex()}"
        
        # Si no se proporciona log_file, generar uno basado en la operación y ID único
        if not log_file:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            if operation_type:
                log_file = os.path.join(logs_dir, f"{operation_type}_{timestamp}_{deployment_id}.log")
            else:
                log_file = os.path.join(logs_dir, f"deployment_{timestamp}_{deployment_id}.log")
        
        self.log_file = log_file
        self.operation_type = operation_type
        self.deployment_id = deployment_id
        
        # Determinar si debe hacer logging a archivo basado en el tipo de operación
        self.should_log_to_file = self._should_enable_file_logging(operation_type)
        
        self.logger = logging.getLogger(f"{name}_{deployment_id}")
        self.logger.setLevel(log_level)
        self.logger.propagate = False

        if self.logger.hasHandlers():
            self.logger.handlers.clear()

        # Siempre agregar console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(logging.Formatter('%(message)s'))
        self.logger.addHandler(console_handler)

        # Solo agregar file handler si la operación lo requiere
        if self.should_log_to_file:
            file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
            file_handler = logging.FileHandler(self.log_file, encoding='utf-8')
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(file_formatter)
            self.logger.addHandler(file_handler)
            
            # Log inicial solo si se está loggeando a archivo
            self.logger.info(f"🚀 INICIO DE DEPLOYMENT - ID: {deployment_id}")
            self.logger.info(f"📁 Archivo de log: {os.path.basename(self.log_file)}")
            self.logger.info(f"⏰ Hora de inicio: {datetime.datetime.now().isoformat()}")
            self.logger.info("=" * 60)
    
    def _should_enable_file_logging(self, operation_type):
        """Determina si debe habilitar logging a archivo basado en el tipo de operación"""
        if not operation_type:
            return False
        
        # Convertir a lowercase para comparación
        op_lower = operation_type.lower()
        
        # Verificar si la operación está en la lista de operaciones que requieren file logging
        return any(file_op in op_lower for file_op in self.FILE_LOGGING_OPERATIONS)

    def _log(self, level, message, color):
        """Método de logging con diagnóstico - evita duplicación usando solo logger handlers"""
        # Usar solo el logger configurado (que ya tiene StreamHandler para consola)
        # Aplicar color solo si es terminal interactivo
        if COLOR_ENABLED and color and sys.stdout.isatty():
            formatted_message = f"{color}{message}{Style.RESET_ALL}"
        else:
            formatted_message = message
            
        # El logger ya maneja tanto consola como archivo según configuración
        self.logger.log(level, formatted_message)

    # Mantener los demás métodos (info, success, warning, error) iguales
    def info(self, message, color=Fore.WHITE):
        self._log(logging.INFO, message, color)

    def success(self, message, color=Fore.GREEN):
        self._log(logging.INFO, message, color)

    def warning(self, message, color=Fore.YELLOW):
        self._log(logging.WARNING, message, color)

    def error(self, message, color=Fore.RED):
        self._log(logging.ERROR, message, color)
