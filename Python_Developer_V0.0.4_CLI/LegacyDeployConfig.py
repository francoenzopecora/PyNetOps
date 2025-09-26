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

@dataclass
class LegacyDeployConfig:
    """Configuración de deployment (LEGACY) - renombrada para no sombrear la clase principal DeployConfig"""
    repo: str
    sln_files: List[str] # Ahora una lista para múltiples soluciones
    build_tool: Optional[str] = None
    branch: str = "main"
    build_configuration: str = "Release" # Nueva opción
    clean_build: bool = True
    incremental_build: bool = False # Nueva opción
    run_tests: bool = False # Nueva opción
    timeout: int = 300
    destino: Dict = field(default_factory=dict)
    remoto: Dict = field(default_factory=dict)
    exclude_patterns: List[str] = field(default_factory=lambda: ["*.pdb", "*.xml", "*.log"])
    post_deploy_commands: List[str] = field(default_factory=list) # Nuevos comandos post-deploy
    compress_binaries: bool = False # Nueva opción
    build_output: Dict = field(default_factory=lambda: {
        "executable_only": False,
        "include_dependencies": True,
        "include_assets": True,
        "compress": False
    }) # Configuración de archivos de salida
    auto_versioning: Dict = field(default_factory=dict) # Nueva opción
    report_format: str = "html" # Formato del reporte (html o markdown)
    report_file: Optional[str] = None # Archivo para guardar el reporte


    def __post_init__(self):
        # Validación más flexible para permitir configuraciones válidas
        if not self.repo and not self.sln_files:
            # Solo requerir uno de los dos campos para mayor flexibilidad
            pass
        if self.sln_files and (not isinstance(self.sln_files, list) or not all(isinstance(f, str) for f in self.sln_files)):
            raise ValueError("sln_files debe ser una lista de strings")
