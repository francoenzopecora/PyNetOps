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

# Import paramiko with fallback
try:
    import paramiko
except ImportError:
    paramiko = None

class RemoteSystem:
    """Clase para manejar conexiones y operaciones remotas"""
    
    def __init__(self, logger, config):
        self.logger = logger
        self.config = config
        self.ssh_client = None
        self.sftp_client = None
        
    def connect(self) -> bool:
        """Conectar al sistema remoto"""
        if not paramiko:
            self.logger.error("Paramiko no está disponible. Instala con: pip install paramiko")
            return False
            
        try:
            self.ssh_client = paramiko.SSHClient()
            self.ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            # Configurar autenticación
            if "password" in self.config:
                self.ssh_client.connect(
                    hostname=self.config["host"],
                    port=self.config.get("puerto", 22),
                    username=self.config["usuario"],
                    password=self.config["password"]
                )
            elif "clave_ssh_path" in self.config:
                self.ssh_client.connect(
                    hostname=self.config["host"],
                    port=self.config.get("puerto", 22),
                    username=self.config["usuario"],
                    key_filename=self.config["clave_ssh_path"]
                )
            else:
                self.logger.error("No se especificó método de autenticación")
                return False
            
            self.sftp_client = self.ssh_client.open_sftp()
            return True
            
        except Exception as e:
            self.logger.error(f"Error conectando al servidor remoto: {e}")
            return False
    
    def disconnect(self):
        """Desconectar del sistema remoto"""
        try:
            if self.sftp_client:
                self.sftp_client.close()
            if self.ssh_client:
                self.ssh_client.close()
        except Exception as e:
            self.logger.error(f"Error desconectando: {e}")
    
    def download_directory(self, remote_path: str, local_path: str) -> bool:
        """Descargar directorio completo desde servidor remoto"""
        try:
            if not self.sftp_client:
                return False
            
            # Crear directorio local si no existe
            os.makedirs(local_path, exist_ok=True)
            
            # Descargar recursivamente
            self._download_recursive(remote_path, local_path)
            return True
            
        except Exception as e:
            self.logger.error(f"Error descargando directorio: {e}")
            return False
    
    def _download_recursive(self, remote_path: str, local_path: str):
        """Descargar archivos recursivamente"""
        try:
            # Listar contenido del directorio remoto
            items = self.sftp_client.listdir_attr(remote_path)
            
            for item in items:
                remote_item = f"{remote_path}/{item.filename}"
                local_item = os.path.join(local_path, item.filename)
                
                if stat.S_ISDIR(item.st_mode):
                    # Es un directorio, crear localmente y descargar recursivamente
                    os.makedirs(local_item, exist_ok=True)
                    self._download_recursive(remote_item, local_item)
                else:
                    # Es un archivo, descargarlo
                    self.sftp_client.get(remote_item, local_item)
                    
        except Exception as e:
            self.logger.error(f"Error en descarga recursiva: {e}")
            raise
