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

class ConfigManager:
    def __init__(self, config_dir: str, logger):
        self.config_dir = Path(config_dir)
        self.logger = logger
        self.config_dir.mkdir(exist_ok=True)

    def list_configs(self) -> List[Path]:
        return list(self.config_dir.glob('*.json'))

    def load_config(self, name: str) -> Optional[Dict]:
        # Normalize name: remove folder prefixes and .json suffix
        clean_name = name.replace('\\', '/').replace('configs/', '')
        if clean_name.endswith('.json'):
            clean_name = clean_name[:-5]
        
        config_path = self.config_dir / f"{clean_name}.json"
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return None

    def save_config(self, name: str, config_data: Dict):
        config_path = self.config_dir / f"{name}.json"
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=4)
