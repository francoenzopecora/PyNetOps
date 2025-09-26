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

class ColoredFormatter(logging.Formatter):
    """Custom formatter to add colors to log messages"""
    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.RED + Style.BRIGHT,
        'SUCCESS': Fore.GREEN + Style.BRIGHT
    }

    def format(self, record):
        log_message = super().format(record)
        # Add a special level for success messages
        if not hasattr(record, 'levelname_original'):
            record.levelname_original = record.levelname
        
        color = self.COLORS.get(record.levelname_original, Fore.WHITE)
        return f"{color}{log_message}{Style.RESET_ALL}"
