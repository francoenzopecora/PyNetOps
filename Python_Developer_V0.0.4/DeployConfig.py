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
class DeployConfig:
    name: str
    deploy_type: str
    build_config: Dict[str, Any]
    deploy_target: Dict[str, Any]
    repo: Optional[str] = None
    branch: Optional[str] = None
    local_source_path: Optional[str] = None
    sln_files: List[str] = field(default_factory=list)
    exclude_patterns: List[str] = field(default_factory=lambda: ["*.pdb", "*.xml", "*.log", ".git", ".vs", "obj", "bin"])
    destino: Optional[Dict[str, Any]] = None
    # CORREGIDO: Nuevo campo para configuración específica de IIS
    iis_config: Optional[Dict[str, Any]] = field(default_factory=dict)
    
    @classmethod
    def from_args(cls, args: argparse.Namespace) -> 'DeployConfig':
        """Create DeployConfig from command line arguments"""
        build_config = {
            'tool': args.build_tool,
            'command': args.build_command,
            'configuration': args.configuration,
            'clean': args.clean,
            'platform': getattr(args, 'platform', 'Any CPU'),
            'runtime': getattr(args, 'runtime', None),
            'self_contained': getattr(args, 'self_contained', False),
            'framework': getattr(args, 'framework', None),
            'output': getattr(args, 'output', None)
        }
        
        deploy_target = {
            'tipo': args.deploy_type,
            'ruta': getattr(args, 'dest_path', None),
            'host': getattr(args, 'host', None),
            'puerto': getattr(args, 'port', 22),
            'usuario': getattr(args, 'user', None),
            'password': getattr(args, 'password', None)
        }
        
        # CORREGIDO: Configuración de IIS desde argumentos
        iis_config = {
            'site_name': getattr(args, 'site_name', None),
            'app_pool': getattr(args, 'app_pool', None),
            'path': getattr(args, 'iis_path', None),
            'certificate': getattr(args, 'certificate', None)
        }
        
        return cls(
            name=f"CLI Deploy - {args.build_tool} {args.build_command}",
            deploy_type=args.deploy_type,
            build_config=build_config,
            deploy_target=deploy_target,
            repo=getattr(args, 'repo', None),
            branch=getattr(args, 'branch', 'main'),
            local_source_path=getattr(args, 'source', None),
            sln_files=getattr(args, 'sln_files', []),
            exclude_patterns=getattr(args, 'exclude', []),
            destino=deploy_target,
            iis_config=iis_config  # Pasa la nueva configuración de IIS
        )
