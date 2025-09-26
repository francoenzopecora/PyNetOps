#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sistema de configuración centralizado para Python Deployer V4
Elimina inconsistencias de configuración y proporciona un punto único de verdad
"""

import os
import threading
from pathlib import Path
from typing import Dict, Any, Optional, Union
from dataclasses import dataclass, field
from enum import Enum


class LogLevel(Enum):
    """Niveles de logging disponibles"""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DeploymentType(Enum):
    """Tipos de deployment soportados"""
    LOCAL = "local"
    REMOTE = "remote"
    GITHUB = "github"
    IIS = "iis"


@dataclass
class AppConfig:
    """Configuración centralizada de la aplicación con thread-safety"""
    
    # Configuración del servidor web (puerto unificado)
    WEB_HOST: str = field(default_factory=lambda: os.environ.get('WEB_HOST', '127.0.0.1'))
    WEB_PORT: int = field(default_factory=lambda: int(os.environ.get('WEB_PORT', '6543')))
    WEB_THREADS: int = field(default_factory=lambda: int(os.environ.get('WEB_THREADS', '6')))
    WEB_DEBUG: bool = field(default_factory=lambda: os.environ.get('WEB_DEBUG', 'true').lower() in ('true', '1', 'yes'))
    
    # Configuración de logging unificada
    LOG_LEVEL: LogLevel = field(default_factory=lambda: LogLevel(os.environ.get('LOG_LEVEL', 'INFO')))
    LOG_FORMAT: str = '%(asctime)s - %(name)s - %(levelname)s - [%(filename)s:%(lineno)d] - %(message)s'
    LOG_DATE_FORMAT: str = '%Y-%m-%d %H:%M:%S'
    LOG_MAX_SIZE: int = 10 * 1024 * 1024  # 10MB
    LOG_BACKUP_COUNT: int = 5
    
    # Configuración de directorios (thread-safe initialization)
    BASE_DIR: Path = field(default_factory=lambda: Path(__file__).parent)
    CONFIGS_DIR: Optional[Path] = None
    DEPLOY_DIR: Optional[Path] = None
    LOGS_DIR: Optional[Path] = None
    TEMP_FLAGS_DIR: Optional[Path] = None
    WEBAPP_DIR: Optional[Path] = None
    STATIC_DIR: Optional[Path] = None
    TEMPLATES_DIR: Optional[Path] = None
    
    # Configuración de seguridad
    REQUIRE_ADMIN: bool = field(default_factory=lambda: os.environ.get('REQUIRE_ADMIN', 'true').lower() in ('true', '1', 'yes'))
    SESSION_SECRET: str = field(default_factory=lambda: os.environ.get('SESSION_SECRET', 'default-secret-change-in-production'))
    ADMIN_TOKEN: Optional[str] = field(default_factory=lambda: os.environ.get('ADMIN_TOKEN'))
    
    # Configuración de deployment
    DEFAULT_TIMEOUT: int = field(default_factory=lambda: int(os.environ.get('DEPLOYMENT_TIMEOUT', '1800')))
    MAX_CONCURRENT_DEPLOYMENTS: int = field(default_factory=lambda: int(os.environ.get('MAX_CONCURRENT_DEPLOYMENTS', '3')))
    DEPLOYMENT_RETRY_COUNT: int = field(default_factory=lambda: int(os.environ.get('DEPLOYMENT_RETRY_COUNT', '3')))
    DEPLOYMENT_CLEANUP_INTERVAL: int = 300  # 5 minutos
    
    # Configuración de IIS
    IIS_DEFAULT_PORT_RANGE: tuple = (8080, 8180)
    IIS_CLEANUP_OLD_VERSIONS: bool = True
    IIS_MAX_VERSIONS_TO_KEEP: int = 5
    IIS_SITE_PREFIX: str = "PyDeployer"
    
    # Configuración de Git
    GIT_CLONE_TIMEOUT: int = field(default_factory=lambda: int(os.environ.get('GIT_CLONE_TIMEOUT', '600')))
    GIT_DEFAULT_BRANCH: str = field(default_factory=lambda: os.environ.get('GIT_DEFAULT_BRANCH', 'main'))
    GIT_CLONE_DEPTH: int = 1
    
    # Configuración de notificaciones
    SLACK_WEBHOOK_URL: Optional[str] = field(default_factory=lambda: os.environ.get('SLACK_WEBHOOK_URL'))
    ENABLE_NOTIFICATIONS: bool = field(default_factory=lambda: os.environ.get('ENABLE_NOTIFICATIONS', 'false').lower() in ('true', '1', 'yes'))
    
    # Thread safety
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)
    _initialized: bool = field(default=False, init=False, repr=False)
    
    def __post_init__(self):
        """Inicialización post-creación thread-safe"""
        with self._lock:
            if not self._initialized:
                self._initialize_paths()
                self.ensure_directories()
                self._initialized = True
    
    def _initialize_paths(self) -> None:
        """Inicializa paths de directorios"""
        self.CONFIGS_DIR = self.BASE_DIR / 'configs'
        self.DEPLOY_DIR = self.BASE_DIR / 'deploy'
        self.LOGS_DIR = self.BASE_DIR / 'logs'
        self.TEMP_FLAGS_DIR = self.BASE_DIR / 'temp_deploy_flags'
        self.WEBAPP_DIR = self.BASE_DIR / 'webapp'
        self.STATIC_DIR = self.WEBAPP_DIR / 'static'
        self.TEMPLATES_DIR = self.WEBAPP_DIR / 'templates'
    
    def ensure_directories(self) -> None:
        """Asegura que todos los directorios necesarios existan"""
        directories = [
            self.CONFIGS_DIR,
            self.DEPLOY_DIR,
            self.LOGS_DIR,
            self.TEMP_FLAGS_DIR,
            self.WEBAPP_DIR / 'data',
            self.STATIC_DIR / 'css',
            self.STATIC_DIR / 'js',
        ]
        
        for directory in directories:
            if directory:
                directory.mkdir(parents=True, exist_ok=True)
    
    def get_web_url(self) -> str:
        """Retorna la URL completa del servidor web"""
        return f"http://{self.WEB_HOST}:{self.WEB_PORT}"
    
    def get_log_file_path(self, operation_type: str = "general", deployment_id: str = None) -> Path:
        """Genera path para archivo de log con naming consistente"""
        from datetime import datetime
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if deployment_id:
            filename = f"{operation_type}_{timestamp}_{deployment_id}.log"
        else:
            filename = f"{operation_type}_{timestamp}.log"
        
        return self.LOGS_DIR / filename
    
    def get_configs_path(self) -> Path:
        """Retorna path del directorio de configuraciones"""
        return self.CONFIGS_DIR
    
    def get_deploy_base_path(self) -> Path:
        """Retorna path base para deployments"""
        return self.DEPLOY_DIR
    
    def get_logs_path(self) -> Path:
        """Retorna path del directorio de logs"""
        return self.LOGS_DIR
    
    def is_admin_required(self) -> bool:
        """Verifica si se requieren permisos de administrador"""
        return self.REQUIRE_ADMIN
    
    def validate_admin_token(self, token: str) -> bool:
        """Valida token de administrador si está configurado"""
        if not self.ADMIN_TOKEN:
            return True  # No token required
        return token == self.ADMIN_TOKEN
    
    def get_deployment_types(self) -> list:
        """Retorna lista de tipos de deployment soportados"""
        return [dt.value for dt in DeploymentType]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convierte configuración a diccionario para serialización"""
        return {
            'web_host': self.WEB_HOST,
            'web_port': self.WEB_PORT,
            'web_debug': self.WEB_DEBUG,
            'log_level': self.LOG_LEVEL.value,
            'require_admin': self.REQUIRE_ADMIN,
            'base_dir': str(self.BASE_DIR),
            'configs_dir': str(self.CONFIGS_DIR),
            'deploy_dir': str(self.DEPLOY_DIR),
            'logs_dir': str(self.LOGS_DIR),
            'max_concurrent_deployments': self.MAX_CONCURRENT_DEPLOYMENTS,
            'deployment_timeout': self.DEFAULT_TIMEOUT,
            'git_clone_timeout': self.GIT_CLONE_TIMEOUT,
            'iis_port_range': self.IIS_DEFAULT_PORT_RANGE,
            'notifications_enabled': self.ENABLE_NOTIFICATIONS
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AppConfig':
        """Crea configuración desde diccionario"""
        # Set environment variables temporarily for initialization
        env_mapping = {
            'WEB_HOST': data.get('web_host'),
            'WEB_PORT': str(data.get('web_port', 6543)),
            'WEB_DEBUG': str(data.get('web_debug', True)).lower(),
            'LOG_LEVEL': data.get('log_level', 'INFO'),
            'REQUIRE_ADMIN': str(data.get('require_admin', True)).lower(),
            'DEPLOYMENT_TIMEOUT': str(data.get('deployment_timeout', 1800)),
            'MAX_CONCURRENT_DEPLOYMENTS': str(data.get('max_concurrent_deployments', 3)),
            'GIT_CLONE_TIMEOUT': str(data.get('git_clone_timeout', 600)),
            'ENABLE_NOTIFICATIONS': str(data.get('notifications_enabled', False)).lower()
        }
        
        # Temporarily set environment variables
        original_env = {}
        for key, value in env_mapping.items():
            if value is not None:
                original_env[key] = os.environ.get(key)
                os.environ[key] = value
        
        try:
            config = cls()
            return config
        finally:
            # Restore original environment
            for key, original_value in original_env.items():
                if original_value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = original_value


# Thread-safe singleton pattern
_config_instance = None
_config_lock = threading.Lock()


def get_config() -> AppConfig:
    """Función helper thread-safe para obtener la configuración global"""
    global _config_instance
    
    if _config_instance is None:
        with _config_lock:
            if _config_instance is None:
                _config_instance = AppConfig()
    
    return _config_instance


def reset_config() -> None:
    """Reset configuración global (útil para testing)"""
    global _config_instance
    with _config_lock:
        _config_instance = None


if __name__ == '__main__':
    # Test de configuración
    config = get_config()
    print("Configuración de Python Deployer V4:")
    print(f"Web URL: {config.get_web_url()}")
    print(f"Base Directory: {config.BASE_DIR}")
    print(f"Logs Directory: {config.get_logs_path()}")
    print(f"Admin Required: {config.is_admin_required()}")
    print(f"Deployment Types: {config.get_deployment_types()}")
    print(f"Configuration Dict: {config.to_dict()}")
