#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistema de logging unificado para Python Deployer V4
Centraliza toda la configuración de logging y proporciona loggers thread-safe
"""

import logging
import logging.handlers
import os
import sys
import threading
from pathlib import Path
from typing import Optional, Dict, Any, Union
from datetime import datetime
import colorama
from colorama import Fore, Style

# Initialize colorama for cross-platform colored output
colorama.init(autoreset=True)


class ColoredFormatter(logging.Formatter):
    """Formatter que añade colores a los logs en consola"""
    
    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.MAGENTA + Style.BRIGHT,
    }
    
    def format(self, record):
        # Create a copy to avoid modifying the original record
        record_copy = logging.makeLogRecord(record.__dict__)
        
        # Add color to levelname
        if record_copy.levelname in self.COLORS:
            record_copy.levelname = f"{self.COLORS[record_copy.levelname]}{record_copy.levelname}{Style.RESET_ALL}"
        
        return super().format(record_copy)


class EnhancedLogger:
    """Enhanced logger wrapper with additional methods"""
    
    def __init__(self, logger: logging.Logger, deployment_id: Optional[str] = None):
        self.logger = logger
        self.deployment_id = deployment_id
        self.log_file = None
        
        # Extract log file from file handlers
        for handler in logger.handlers:
            if isinstance(handler, (logging.FileHandler, logging.handlers.RotatingFileHandler)):
                self.log_file = handler.baseFilename
                break
    
    def info(self, message: str):
        self.logger.info(message)
    
    def success(self, message: str):
        """Custom success level (treated as INFO with green color)"""
        self.logger.info(f"{Fore.GREEN}✅ {message}{Style.RESET_ALL}")
    
    def warning(self, message: str):
        self.logger.warning(message)
    
    def error(self, message: str):
        self.logger.error(message)
    
    def debug(self, message: str):
        self.logger.debug(message)
    
    def critical(self, message: str):
        self.logger.critical(message)
    
    def exception(self, message: str):
        """Log exception with traceback"""
        self.logger.exception(message)
    
    def set_level(self, level: Union[str, int]):
        """Set logging level"""
        if isinstance(level, str):
            level = getattr(logging, level.upper())
        self.logger.setLevel(level)
    
    def add_file_handler(self, file_path: Path, level: Optional[Union[str, int]] = None):
        """Add file handler to logger"""
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.handlers.RotatingFileHandler(
            file_path,
            maxBytes=10 * 1024 * 1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(formatter)
        
        if level:
            if isinstance(level, str):
                level = getattr(logging, level.upper())
            file_handler.setLevel(level)
        
        self.logger.addHandler(file_handler)
        self.log_file = str(file_path)


class DeploymentLogger(EnhancedLogger):
    """Logger específico para deployments con archivo dedicado"""
    
    def __init__(self, deployment_id: str, log_file: Optional[Path] = None):
        self.deployment_id = deployment_id
        
        # Create logger
        logger = logging.getLogger(f"deployment.{deployment_id}")
        logger.setLevel(logging.INFO)
        
        # Clear any existing handlers
        logger.handlers.clear()
        logger.propagate = False  # Prevent duplicate messages
        
        super().__init__(logger, deployment_id)
        
        # Determine log file
        if log_file:
            self.log_file_path = log_file
        else:
            try:
                from AppConfig import get_config
                config = get_config()
                self.log_file_path = config.get_log_file_path("deployment", deployment_id)
            except ImportError:
                # Fallback if AppConfig not available
                logs_dir = Path(__file__).parent / 'logs'
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                self.log_file_path = logs_dir / f"deployment_{timestamp}_{deployment_id}.log"
        
        # Add file handler
        self.add_file_handler(self.log_file_path)
        
        # Add console handler with colors
        console_handler = logging.StreamHandler(sys.stdout)
        console_formatter = ColoredFormatter(
            '%(asctime)s - [DEPLOY-%(deployment_id)s] - %(levelname)s - %(message)s',
            datefmt='%H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        self.logger.addHandler(console_handler)
        
        # Add deployment_id to all log records
        old_factory = logging.getLogRecordFactory()
        def record_factory(*args, **kwargs):
            record = old_factory(*args, **kwargs)
            record.deployment_id = deployment_id
            return record
        logging.setLogRecordFactory(record_factory)


# Global logger registry with thread safety
_loggers: Dict[str, EnhancedLogger] = {}
_logger_lock = threading.RLock()
_config_cache = None


def _get_config():
    """Get config with caching to avoid circular imports"""
    global _config_cache
    if _config_cache is None:
        try:
            from AppConfig import get_config
            _config_cache = get_config()
        except ImportError:
            # Fallback config
            class FallbackConfig:
                LOG_LEVEL = type('LogLevel', (), {'value': 'INFO'})()
                LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
                LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
                LOG_MAX_SIZE = 10 * 1024 * 1024
                LOG_BACKUP_COUNT = 5
                
                def get_log_file_path(self, operation_type="general", deployment_id=None):
                    logs_dir = Path(__file__).parent / 'logs'
                    logs_dir.mkdir(exist_ok=True)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    if deployment_id:
                        return logs_dir / f"{operation_type}_{timestamp}_{deployment_id}.log"
                    return logs_dir / f"{operation_type}_{timestamp}.log"
            
            _config_cache = FallbackConfig()
    
    return _config_cache


def get_logger(name: str, deployment_id: Optional[str] = None, 
               log_file: Optional[Path] = None) -> EnhancedLogger:
    """
    Obtiene un logger thread-safe con configuración unificada
    
    Args:
        name: Nombre del logger
        deployment_id: ID del deployment (para loggers específicos)
        log_file: Archivo de log específico (opcional)
    
    Returns:
        Enhanced logger configurado
    """
    
    # For deployment loggers, return DeploymentLogger
    if deployment_id:
        return DeploymentLogger(deployment_id, log_file)
    
    logger_key = name
    
    with _logger_lock:
        if logger_key not in _loggers:
            logger = logging.getLogger(name)
            logger.setLevel(logging.INFO)
            
            # Clear any existing handlers
            logger.handlers.clear()
            logger.propagate = False  # Prevent duplicate messages
            
            # Create enhanced logger wrapper
            enhanced_logger = EnhancedLogger(logger)
            
            # Console handler with colors
            console_handler = logging.StreamHandler(sys.stdout)
            console_formatter = ColoredFormatter(
                '%(asctime)s - [%(name)s] - %(levelname)s - %(message)s',
                datefmt='%H:%M:%S'
            )
            console_handler.setFormatter(console_formatter)
            logger.addHandler(console_handler)
            
            # File handler for general logs (can be disabled via env var)
            try:
                # Respect environment variable to disable general file logs
                # Set PYDEPLOYER_GENERAL_FILE_LOGS=0 to disable creating logs/general_*.log
                enable_general_file_logs = os.getenv('PYDEPLOYER_GENERAL_FILE_LOGS', '1')
                if enable_general_file_logs not in ('0', 'false', 'False'):
                    config = _get_config()
                    log_file_path = config.get_log_file_path("general")
                    enhanced_logger.add_file_handler(log_file_path)
                    
                    # Set log level from config
                    enhanced_logger.set_level(config.LOG_LEVEL.value)
                else:
                    # Explicitly note that general file logging is disabled
                    logger.debug("General file logging disabled by PYDEPLOYER_GENERAL_FILE_LOGS")
                
            except Exception as e:
                # Fallback if config is not available
                logger.warning(f"Could not configure file logging: {e}")
            
            _loggers[logger_key] = enhanced_logger
        
        return _loggers[logger_key]


def configure_root_logger():
    """Configura el logger raíz del sistema"""
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.WARNING)  # Only show warnings and errors from root
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Console handler for root logger (minimal output)
    console_handler = logging.StreamHandler(sys.stderr)
    console_formatter = ColoredFormatter(
        '%(name)s - %(levelname)s - %(message)s'
    )
    console_handler.setFormatter(console_formatter)
    console_handler.setLevel(logging.WARNING)
    root_logger.addHandler(console_handler)


def reset_loggers():
    """Reset all loggers (útil para testing)"""
    global _loggers, _config_cache
    with _logger_lock:
        for enhanced_logger in _loggers.values():
            for handler in enhanced_logger.logger.handlers[:]:
                handler.close()
                enhanced_logger.logger.removeHandler(handler)
        _loggers.clear()
        _config_cache = None


def set_global_log_level(level: Union[str, int]):
    """Set log level for all existing loggers"""
    if isinstance(level, str):
        level = getattr(logging, level.upper())
    
    with _logger_lock:
        for enhanced_logger in _loggers.values():
            enhanced_logger.set_level(level)


def get_deployment_logger(deployment_id: str, log_file: Optional[Path] = None) -> DeploymentLogger:
    """Convenience function to get deployment logger"""
    return DeploymentLogger(deployment_id, log_file)


# Configure root logger on import
configure_root_logger()
