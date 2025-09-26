#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WizardValidator - Validaciones para el sistema de wizard
Centraliza toda la lógica de validación separada de UI y lógica de negocio
"""

import os
import re
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Tuple, Optional
from urllib.parse import urlparse
from UnifiedLogger import get_logger


class ValidationResult:
    """Resultado de una validación"""
    
    def __init__(self, is_valid: bool, message: str = "", suggestions: List[str] = None):
        self.is_valid = is_valid
        self.message = message
        self.suggestions = suggestions or []
    
    def __bool__(self):
        return self.is_valid


class WizardValidator:
    """Validador centralizado para todas las operaciones del wizard"""
    
    def __init__(self):
        self.logger = get_logger("wizard_validator")
    
    def validate_path(self, path: str, must_exist: bool = True, 
                     must_be_directory: bool = False, must_be_file: bool = False) -> ValidationResult:
        """Valida un path del sistema de archivos"""
        if not path or not path.strip():
            return ValidationResult(False, "El path no puede estar vacío")
        
        path_obj = Path(path.strip())
        
        if must_exist and not path_obj.exists():
            return ValidationResult(
                False, 
                f"El path no existe: {path}",
                ["Verifica que el path sea correcto", "Asegúrate de tener permisos de acceso"]
            )
        
        if must_be_directory and path_obj.exists() and not path_obj.is_dir():
            return ValidationResult(False, f"El path debe ser un directorio: {path}")
        
        if must_be_file and path_obj.exists() and not path_obj.is_file():
            return ValidationResult(False, f"El path debe ser un archivo: {path}")
        
        return ValidationResult(True, "Path válido")
    
    def validate_url(self, url: str, allowed_schemes: List[str] = None) -> ValidationResult:
        """Valida una URL"""
        if not url or not url.strip():
            return ValidationResult(False, "La URL no puede estar vacía")
        
        if allowed_schemes is None:
            allowed_schemes = ['http', 'https', 'git', 'ssh']
        
        try:
            parsed = urlparse(url.strip())
            
            if not parsed.scheme:
                return ValidationResult(False, "URL debe incluir esquema (http://, https://, git://, etc.)")
            
            if parsed.scheme not in allowed_schemes:
                return ValidationResult(
                    False, 
                    f"Esquema no permitido: {parsed.scheme}",
                    [f"Esquemas permitidos: {', '.join(allowed_schemes)}"]
                )
            
            if not parsed.netloc:
                return ValidationResult(False, "URL debe incluir dominio/host")
            
            return ValidationResult(True, "URL válida")
            
        except Exception as e:
            return ValidationResult(False, f"URL malformada: {str(e)}")
    
    def validate_github_url(self, url: str) -> ValidationResult:
        """Valida específicamente URLs de GitHub"""
        url_result = self.validate_url(url, ['http', 'https', 'git', 'ssh'])
        if not url_result:
            return url_result
        
        parsed = urlparse(url.strip())
        
        # Verificar que sea GitHub
        if 'github.com' not in parsed.netloc:
            return ValidationResult(
                False, 
                "URL debe ser de GitHub",
                ["Ejemplo: https://github.com/usuario/repositorio.git"]
            )
        
        # Verificar formato de repositorio
        path_parts = parsed.path.strip('/').split('/')
        if len(path_parts) < 2:
            return ValidationResult(
                False, 
                "URL de GitHub debe incluir usuario y repositorio",
                ["Formato: https://github.com/usuario/repositorio"]
            )
        
        return ValidationResult(True, "URL de GitHub válida")
    
    def validate_port(self, port: str, min_port: int = 1, max_port: int = 65535) -> ValidationResult:
        """Valida un número de puerto"""
        if not port or not port.strip():
            return ValidationResult(False, "El puerto no puede estar vacío")
        
        try:
            port_num = int(port.strip())
            
            if port_num < min_port or port_num > max_port:
                return ValidationResult(
                    False, 
                    f"Puerto debe estar entre {min_port} y {max_port}",
                    [f"Puerto ingresado: {port_num}"]
                )
            
            # Verificar puertos reservados comunes
            reserved_ports = [22, 23, 25, 53, 80, 110, 143, 443, 993, 995]
            if port_num in reserved_ports:
                return ValidationResult(
                    False, 
                    f"Puerto {port_num} está reservado para servicios del sistema",
                    ["Usa un puerto mayor a 1024 para aplicaciones de usuario"]
                )
            
            return ValidationResult(True, "Puerto válido")
            
        except ValueError:
            return ValidationResult(False, f"Puerto debe ser un número: {port}")
    
    def validate_project_name(self, name: str) -> ValidationResult:
        """Valida nombre de proyecto"""
        if not name or not name.strip():
            return ValidationResult(False, "El nombre del proyecto no puede estar vacío")
        
        name = name.strip()
        
        # Verificar caracteres válidos
        if not re.match(r'^[a-zA-Z0-9_-]+$', name):
            return ValidationResult(
                False, 
                "Nombre solo puede contener letras, números, guiones y guiones bajos",
                ["Ejemplo: mi-proyecto_v1"]
            )
        
        # Verificar longitud
        if len(name) < 2:
            return ValidationResult(False, "Nombre debe tener al menos 2 caracteres")
        
        if len(name) > 50:
            return ValidationResult(False, "Nombre debe tener máximo 50 caracteres")
        
        return ValidationResult(True, "Nombre de proyecto válido")
    
    def validate_build_tool(self, tool: str) -> ValidationResult:
        """Valida que la herramienta de build esté disponible"""
        if not tool or not tool.strip():
            return ValidationResult(False, "Herramienta de build no especificada")
        
        tool = tool.strip().lower()
        
        # Mapeo de herramientas a comandos
        tool_commands = {
            'dotnet': ['dotnet', '--version'],
            'msbuild': ['msbuild', '-version'],
            'npm': ['npm', '--version'],
            'yarn': ['yarn', '--version'],
            'maven': ['mvn', '--version'],
            'gradle': ['gradle', '--version']
        }
        
        if tool not in tool_commands:
            return ValidationResult(
                False, 
                f"Herramienta no soportada: {tool}",
                [f"Herramientas soportadas: {', '.join(tool_commands.keys())}"]
            )
        
        # Verificar disponibilidad
        try:
            result = subprocess.run(
                tool_commands[tool],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                version = result.stdout.strip().split('\n')[0]
                return ValidationResult(True, f"Herramienta disponible: {tool} ({version})")
            else:
                return ValidationResult(
                    False, 
                    f"Herramienta no funciona correctamente: {tool}",
                    ["Verifica la instalación", "Asegúrate de que esté en el PATH"]
                )
                
        except subprocess.TimeoutExpired:
            return ValidationResult(False, f"Timeout verificando herramienta: {tool}")
        except FileNotFoundError:
            return ValidationResult(
                False, 
                f"Herramienta no encontrada: {tool}",
                [f"Instala {tool}", "Asegúrate de que esté en el PATH del sistema"]
            )
        except Exception as e:
            return ValidationResult(False, f"Error verificando {tool}: {str(e)}")
    
    def validate_configuration_file(self, config_path: str) -> ValidationResult:
        """Valida archivo de configuración JSON"""
        path_result = self.validate_path(config_path, must_exist=True, must_be_file=True)
        if not path_result:
            return path_result
        
        try:
            import json
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # Validar campos requeridos
            required_fields = ['deploy_type', 'repo']
            missing_fields = [field for field in required_fields if field not in config]
            
            if missing_fields:
                return ValidationResult(
                    False, 
                    f"Campos requeridos faltantes: {', '.join(missing_fields)}",
                    ["Verifica la estructura del archivo de configuración"]
                )
            
            return ValidationResult(True, "Archivo de configuración válido")
            
        except json.JSONDecodeError as e:
            return ValidationResult(False, f"JSON malformado: {str(e)}")
        except Exception as e:
            return ValidationResult(False, f"Error leyendo configuración: {str(e)}")
    
    def validate_deployment_config(self, config: Dict[str, Any]) -> ValidationResult:
        """Valida configuración completa de deployment"""
        errors = []
        warnings = []
        
        # Validar tipo de deployment
        if 'deploy_type' not in config:
            errors.append("Tipo de deployment no especificado")
        elif config['deploy_type'] not in ['local', 'remote', 'github', 'iis']:
            errors.append(f"Tipo de deployment inválido: {config['deploy_type']}")
        
        # Validar origen
        if 'repo' not in config:
            errors.append("Origen (repo) no especificado")
        else:
            repo = config['repo']
            if config.get('deploy_type') == 'github':
                url_result = self.validate_github_url(repo)
                if not url_result:
                    errors.append(f"URL GitHub inválida: {url_result.message}")
            elif config.get('deploy_type') == 'local':
                path_result = self.validate_path(repo, must_exist=True, must_be_directory=True)
                if not path_result:
                    errors.append(f"Path local inválido: {path_result.message}")
        
        # Validar configuración de build
        if 'build_config' in config:
            build_config = config['build_config']
            if 'tool' in build_config:
                tool_result = self.validate_build_tool(build_config['tool'])
                if not tool_result:
                    warnings.append(f"Herramienta de build: {tool_result.message}")
        
        # Validar destino
        if 'destino' in config:
            destino = config['destino']
            if isinstance(destino, str):
                path_result = self.validate_path(destino, must_exist=False)
                if not path_result:
                    errors.append(f"Destino inválido: {path_result.message}")
        
        if errors:
            return ValidationResult(
                False, 
                f"Errores de validación: {'; '.join(errors)}",
                warnings
            )
        
        if warnings:
            return ValidationResult(
                True, 
                "Configuración válida con advertencias",
                warnings
            )
        
        return ValidationResult(True, "Configuración de deployment válida")
    
    def validate_iis_site_name(self, site_name: str) -> ValidationResult:
        """Valida nombre de sitio IIS"""
        if not site_name or not site_name.strip():
            return ValidationResult(False, "Nombre de sitio IIS no puede estar vacío")
        
        site_name = site_name.strip()
        
        # Caracteres no permitidos en IIS
        invalid_chars = ['<', '>', ':', '"', '|', '?', '*', '\\', '/']
        found_invalid = [char for char in invalid_chars if char in site_name]
        
        if found_invalid:
            return ValidationResult(
                False, 
                f"Caracteres no permitidos en nombre IIS: {', '.join(found_invalid)}",
                ["Usa solo letras, números, espacios, guiones y puntos"]
            )
        
        return ValidationResult(True, "Nombre de sitio IIS válido")
    
    def validate_system_requirements(self) -> ValidationResult:
        """Valida que el sistema tenga los requisitos mínimos"""
        issues = []
        
        # Verificar Python
        import sys
        if sys.version_info < (3, 8):
            issues.append(f"Python 3.8+ requerido, encontrado: {sys.version}")
        
        # Verificar permisos de administrador en Windows
        if os.name == 'nt':
            try:
                import ctypes
                if not ctypes.windll.shell32.IsUserAnAdmin():
                    issues.append("Permisos de administrador requeridos para operaciones IIS")
            except Exception:
                issues.append("No se pudo verificar permisos de administrador")
        
        # Verificar espacio en disco
        try:
            import shutil
            free_space = shutil.disk_usage('.').free
            if free_space < 1024 * 1024 * 1024:  # 1GB
                issues.append(f"Poco espacio libre en disco: {free_space / (1024**3):.1f}GB")
        except Exception:
            issues.append("No se pudo verificar espacio en disco")
        
        if issues:
            return ValidationResult(
                False, 
                "Requisitos del sistema no cumplidos",
                issues
            )
        
        return ValidationResult(True, "Sistema cumple requisitos")
    
    def validate_batch(self, validations: List[Tuple[str, callable]]) -> Dict[str, ValidationResult]:
        """Ejecuta múltiples validaciones en lote"""
        results = {}
        
        for name, validation_func in validations:
            try:
                results[name] = validation_func()
            except Exception as e:
                results[name] = ValidationResult(False, f"Error en validación: {str(e)}")
                self.logger.error(f"Error validating {name}: {e}")
        
        return results
