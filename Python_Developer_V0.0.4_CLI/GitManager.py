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

class GitManager:
    def __init__(self, logger):
        self.logger = logger

    def clone_repo(self, repo_url, branch, dest_dir, stop_check_callback):
        self.logger.info(f"Clonando repositorio: {repo_url} (rama: {branch})")
        try:
            # Configure SSH for git operations if SSH URL is detected
            env = os.environ.copy()
            if repo_url.startswith('git@') or 'ssh://' in repo_url:
                self.logger.info("🔐 Detectada URL SSH - configurando autenticación...")
                # Set SSH options to avoid host key verification issues
                env['GIT_SSH_COMMAND'] = 'ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null'
            
            cmd = ["git", "clone", "--branch", branch, "--depth", "1", repo_url, dest_dir]
            
            # Use subprocess.run to prevent deadlocks
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                timeout=300, # 5-minute timeout for cloning
                encoding='utf-8',
                env=env
            )

            if result.returncode == 0:
                self.logger.success("Repositorio clonado con éxito.")
                return True
            else:
                # Enhanced error reporting for SSH issues
                error_msg = result.stderr.strip()
                if 'Permission denied' in error_msg or 'publickey' in error_msg:
                    self.logger.error("❌ Error de autenticación SSH:")
                    self.logger.error("   • Verifica que tu clave SSH esté configurada en GitHub")
                    self.logger.error("   • Ejecuta: ssh -T git@github.com para probar la conexión")
                    self.logger.error("   • O usa HTTPS en lugar de SSH")
                elif 'Host key verification failed' in error_msg:
                    self.logger.error("❌ Error de verificación de host SSH")
                    self.logger.error("   • Ejecuta: ssh-keyscan github.com >> ~/.ssh/known_hosts")
                else:
                    self.logger.error(f"Error al clonar: {error_msg}")
                return False

        except subprocess.TimeoutExpired:
            self.logger.error("Timeout durante la clonación del repositorio.")
            return False
        except Exception as e:
            self.logger.error(f"Excepción al clonar: {e}")
            return False
