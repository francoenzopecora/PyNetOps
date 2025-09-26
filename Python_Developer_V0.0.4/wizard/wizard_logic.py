#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WizardLogic - Lógica de negocio para el sistema de wizard
Contiene toda la lógica de procesamiento separada de UI y validación
"""

import os
import json
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from urllib.parse import urlparse

from AppConfig import AppConfig
from UnifiedLogger import get_logger
from DeployConfig import DeployConfig
from wizard.wizard_validator import WizardValidator, ValidationResult


@dataclass
class DeploymentPlan:
    """Plan de deployment con todos los detalles"""
    deploy_type: str
    source_path: str
    destination_path: str
    build_required: bool
    build_tool: Optional[str] = None
    build_config: Optional[Dict[str, Any]] = None
    remote_config: Optional[Dict[str, Any]] = None
    iis_config: Optional[Dict[str, Any]] = None
    logging_enabled: bool = False
    log_file: Optional[str] = None
    validation_results: Optional[Dict[str, ValidationResult]] = None


class WizardLogic:
    """Lógica de negocio centralizada para el wizard"""
    
    def __init__(self):
        self.config = AppConfig()
        self.logger = get_logger("wizard_logic")
        self.validator = WizardValidator()
        
    def analyze_source_path(self, source_path: str) -> Dict[str, Any]:
        """Analiza el path de origen y determina características"""
        analysis = {
            'path': source_path,
            'exists': False,
            'is_directory': False,
            'is_git_repo': False,
            'has_solution_files': False,
            'solution_files': [],
            'project_files': [],
            'build_tool_detected': None,
            'estimated_size': 0
        }
        
        try:
            path_obj = Path(source_path)
            
            if path_obj.exists():
                analysis['exists'] = True
                analysis['is_directory'] = path_obj.is_dir()
                
                if analysis['is_directory']:
                    # Verificar si es repositorio Git
                    git_path = path_obj / '.git'
                    analysis['is_git_repo'] = git_path.exists()
                    
                    # Buscar archivos de solución y proyecto
                    for file_path in path_obj.rglob('*'):
                        if file_path.suffix.lower() == '.sln':
                            analysis['solution_files'].append(str(file_path))
                            analysis['has_solution_files'] = True
                        elif file_path.suffix.lower() in ['.csproj', '.vbproj', '.fsproj']:
                            analysis['project_files'].append(str(file_path))
                    
                    # Detectar herramienta de build
                    if analysis['solution_files'] or analysis['project_files']:
                        analysis['build_tool_detected'] = 'dotnet'
                    elif (path_obj / 'package.json').exists():
                        analysis['build_tool_detected'] = 'npm'
                    elif (path_obj / 'pom.xml').exists():
                        analysis['build_tool_detected'] = 'maven'
                    elif (path_obj / 'build.gradle').exists():
                        analysis['build_tool_detected'] = 'gradle'
                    
                    # Calcular tamaño estimado
                    try:
                        total_size = sum(f.stat().st_size for f in path_obj.rglob('*') if f.is_file())
                        analysis['estimated_size'] = total_size
                    except Exception:
                        pass
                        
        except Exception as e:
            self.logger.error(f"Error analyzing source path {source_path}: {e}")
            
        return analysis
    
    def extract_project_name(self, source_path: str, deploy_type: str) -> str:
        """Extrae nombre del proyecto desde diferentes fuentes"""
        try:
            if deploy_type == 'github':
                # Extraer de URL de GitHub
                parsed = urlparse(source_path)
                if parsed.path:
                    path_parts = parsed.path.strip('/').split('/')
                    if len(path_parts) >= 2:
                        repo_name = path_parts[-1]
                        # Remover extensión .git si existe
                        if repo_name.endswith('.git'):
                            repo_name = repo_name[:-4]
                        return repo_name
            
            elif deploy_type in ['local', 'remote']:
                # Buscar archivos .sln
                path_obj = Path(source_path)
                if path_obj.exists() and path_obj.is_dir():
                    sln_files = list(path_obj.glob('*.sln'))
                    if sln_files:
                        return sln_files[0].stem
                    
                    # Si no hay .sln, usar nombre del directorio
                    return path_obj.name
            
            # Fallback: usar timestamp
            from datetime import datetime
            return f"proyecto_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
        except Exception as e:
            self.logger.error(f"Error extracting project name: {e}")
            return "proyecto_desconocido"
    
    def determine_build_requirements(self, source_analysis: Dict[str, Any]) -> Dict[str, Any]:
        """Determina requisitos de build basado en análisis del código fuente"""
        build_info = {
            'required': False,
            'tool': None,
            'commands': [],
            'output_path': None,
            'configuration': 'Release'
        }
        
        if source_analysis['build_tool_detected']:
            build_info['required'] = True
            build_info['tool'] = source_analysis['build_tool_detected']
            
            if build_info['tool'] == 'dotnet':
                build_info['commands'] = [
                    'dotnet restore',
                    'dotnet build --configuration Release',
                    'dotnet publish --configuration Release --output ./publish'
                ]
                build_info['output_path'] = './publish'
                
            elif build_info['tool'] == 'npm':
                build_info['commands'] = [
                    'npm install',
                    'npm run build'
                ]
                build_info['output_path'] = './dist'
                
            elif build_info['tool'] == 'maven':
                build_info['commands'] = [
                    'mvn clean compile',
                    'mvn package'
                ]
                build_info['output_path'] = './target'
                
            elif build_info['tool'] == 'gradle':
                build_info['commands'] = [
                    './gradlew clean build'
                ]
                build_info['output_path'] = './build'
        
        return build_info
    
    def calculate_deployment_paths(self, project_name: str, deploy_type: str, 
                                 destination_base: str = None) -> Dict[str, str]:
        """Calcula paths de deployment con versionado"""
        paths = {}
        
        if not destination_base:
            destination_base = self.config.get_deploy_base_path()
        
        # Path base del proyecto
        project_base = Path(destination_base) / project_name
        
        # Determinar siguiente versión
        next_version = self._get_next_version(project_base)
        
        # Paths finales
        paths['project_base'] = str(project_base)
        paths['version'] = next_version
        paths['versioned_path'] = str(project_base / f"V-{next_version}")
        paths['current_link'] = str(project_base / "current")
        
        return paths
    
    def _get_next_version(self, project_base: Path) -> str:
        """Obtiene la siguiente versión disponible"""
        if not project_base.exists():
            return "1.0"
        
        version_dirs = []
        for item in project_base.iterdir():
            if item.is_dir() and item.name.startswith('V-'):
                try:
                    version_str = item.name[2:]  # Remover 'V-'
                    major, minor = map(int, version_str.split('.'))
                    version_dirs.append((major, minor))
                except ValueError:
                    continue
        
        if not version_dirs:
            return "1.0"
        
        # Obtener la versión más alta e incrementar
        latest_major, latest_minor = max(version_dirs)
        return f"{latest_major}.{latest_minor + 1}"
    
    def create_deployment_plan(self, config: Dict[str, Any]) -> DeploymentPlan:
        """Crea un plan completo de deployment"""
        
        # Analizar origen
        source_analysis = self.analyze_source_path(config.get('repo', ''))
        
        # Extraer nombre del proyecto
        project_name = self.extract_project_name(
            config.get('repo', ''), 
            config.get('deploy_type', 'local')
        )
        
        # Determinar requisitos de build
        build_info = self.determine_build_requirements(source_analysis)
        
        # Calcular paths de deployment
        deployment_paths = self.calculate_deployment_paths(
            project_name, 
            config.get('deploy_type', 'local'),
            config.get('destino')
        )
        
        # Crear plan
        plan = DeploymentPlan(
            deploy_type=config.get('deploy_type', 'local'),
            source_path=config.get('repo', ''),
            destination_path=deployment_paths['versioned_path'],
            build_required=build_info['required'],
            build_tool=build_info['tool'],
            build_config=build_info if build_info['required'] else None,
            logging_enabled=config.get('enable_logging', False)
        )
        
        # Configuración específica por tipo
        if plan.deploy_type == 'remote':
            plan.remote_config = {
                'host': config.get('remote_host'),
                'username': config.get('remote_user'),
                'password': config.get('remote_password'),
                'key_file': config.get('remote_key'),
                'port': config.get('remote_port', 22)
            }
        
        elif plan.deploy_type == 'iis':
            plan.iis_config = {
                'site_name': config.get('iis_site_name', project_name),
                'port': config.get('iis_port', 8080),
                'app_pool': config.get('iis_app_pool', f"{project_name}_pool"),
                'version': config.get('iis_version', '1.0')
            }
        
        # Configurar logging si está habilitado
        if plan.logging_enabled:
            from datetime import datetime
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            plan.log_file = str(Path(self.config.get_logs_path()) / f"deployment_{timestamp}_{project_name}.log")
        
        return plan
    
    def validate_deployment_plan(self, plan: DeploymentPlan) -> Dict[str, ValidationResult]:
        """Valida un plan de deployment completo"""
        validations = []
        
        # Validación básica del plan
        validations.append(('source_path', lambda: self.validator.validate_path(plan.source_path, must_exist=True)))
        validations.append(('destination_path', lambda: self.validator.validate_path(plan.destination_path, must_exist=False)))
        
        # Validación específica por tipo
        if plan.deploy_type == 'github':
            validations.append(('github_url', lambda: self.validator.validate_github_url(plan.source_path)))
        
        if plan.deploy_type == 'remote' and plan.remote_config:
            validations.append(('remote_host', lambda: self.validator.validate_url(f"ssh://{plan.remote_config['host']}")))
            if plan.remote_config.get('port'):
                validations.append(('remote_port', lambda: self.validator.validate_port(str(plan.remote_config['port']))))
        
        if plan.deploy_type == 'iis' and plan.iis_config:
            validations.append(('iis_site_name', lambda: self.validator.validate_iis_site_name(plan.iis_config['site_name'])))
            validations.append(('iis_port', lambda: self.validator.validate_port(str(plan.iis_config['port']))))
        
        # Validación de herramientas de build
        if plan.build_required and plan.build_tool:
            validations.append(('build_tool', lambda: self.validator.validate_build_tool(plan.build_tool)))
        
        # Ejecutar todas las validaciones
        results = self.validator.validate_batch(validations)
        plan.validation_results = results
        
        return results
    
    def estimate_deployment_time(self, plan: DeploymentPlan) -> Dict[str, Any]:
        """Estima tiempo de deployment basado en el plan"""
        estimation = {
            'total_minutes': 0,
            'phases': {},
            'factors': []
        }
        
        # Fase de descarga/clonado
        if plan.deploy_type == 'github':
            estimation['phases']['clone'] = 2  # minutos base
            estimation['factors'].append('Tiempo de clonado depende de tamaño del repositorio')
        
        # Fase de build
        if plan.build_required:
            if plan.build_tool == 'dotnet':
                estimation['phases']['build'] = 5
            elif plan.build_tool == 'npm':
                estimation['phases']['build'] = 3
            else:
                estimation['phases']['build'] = 4
            estimation['factors'].append('Tiempo de build depende de complejidad del proyecto')
        
        # Fase de deployment
        if plan.deploy_type == 'local':
            estimation['phases']['deploy'] = 1
        elif plan.deploy_type == 'remote':
            estimation['phases']['deploy'] = 3
            estimation['factors'].append('Tiempo de transferencia depende de velocidad de red')
        elif plan.deploy_type == 'iis':
            estimation['phases']['deploy'] = 2
            estimation['factors'].append('Configuración IIS puede requerir tiempo adicional')
        
        # Calcular total
        estimation['total_minutes'] = sum(estimation['phases'].values())
        
        return estimation
    
    def generate_deployment_summary(self, plan: DeploymentPlan) -> Dict[str, Any]:
        """Genera resumen completo del deployment"""
        summary = {
            'plan': {
                'type': plan.deploy_type,
                'source': plan.source_path,
                'destination': plan.destination_path,
                'build_required': plan.build_required
            },
            'validation': {
                'passed': True,
                'issues': [],
                'warnings': []
            },
            'estimation': self.estimate_deployment_time(plan),
            'configuration': {}
        }
        
        # Agregar validaciones
        if plan.validation_results:
            for name, result in plan.validation_results.items():
                if not result.is_valid:
                    summary['validation']['passed'] = False
                    summary['validation']['issues'].append(f"{name}: {result.message}")
                elif result.suggestions:
                    summary['validation']['warnings'].extend(result.suggestions)
        
        # Agregar configuraciones específicas
        if plan.build_config:
            summary['configuration']['build'] = {
                'tool': plan.build_tool,
                'commands': plan.build_config.get('commands', [])
            }
        
        if plan.remote_config:
            summary['configuration']['remote'] = {
                'host': plan.remote_config['host'],
                'port': plan.remote_config.get('port', 22)
            }
        
        if plan.iis_config:
            summary['configuration']['iis'] = {
                'site_name': plan.iis_config['site_name'],
                'port': plan.iis_config['port'],
                'app_pool': plan.iis_config['app_pool']
            }
        
        return summary
    
    def create_deploy_config(self, plan: DeploymentPlan) -> DeployConfig:
        """Convierte un plan de deployment a DeployConfig"""
        config_data = {
            'deploy_type': plan.deploy_type,
            'repo': plan.source_path,
            'destino': plan.destination_path,
            'enable_logging': plan.logging_enabled
        }
        
        if plan.build_config:
            config_data['build_config'] = plan.build_config
        
        if plan.remote_config:
            config_data.update({
                'remote_host': plan.remote_config['host'],
                'remote_user': plan.remote_config['username'],
                'remote_password': plan.remote_config.get('password'),
                'remote_key': plan.remote_config.get('key_file'),
                'remote_port': plan.remote_config.get('port', 22)
            })
        
        if plan.iis_config:
            config_data.update({
                'iis_site_name': plan.iis_config['site_name'],
                'iis_port': plan.iis_config['port'],
                'iis_app_pool': plan.iis_config['app_pool'],
                'iis_version': plan.iis_config.get('version', '1.0')
            })
        
        return DeployConfig(**config_data)
    
    def save_deployment_config(self, plan: DeploymentPlan, config_name: str) -> str:
        """Guarda configuración de deployment como archivo JSON"""
        config_data = {
            'deploy_type': plan.deploy_type,
            'repo': plan.source_path,
            'destino': plan.destination_path,
            'enable_logging': plan.logging_enabled,
            'created_at': str(datetime.now()),
            'version': '1.0'
        }
        
        if plan.build_config:
            config_data['build_config'] = plan.build_config
        
        if plan.remote_config:
            config_data['remote_config'] = plan.remote_config
        
        if plan.iis_config:
            config_data['iis_config'] = plan.iis_config
        
        # Guardar archivo
        config_path = Path(self.config.get_configs_path()) / f"{config_name}.json"
        
        try:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"Configuration saved: {config_path}")
            return str(config_path)
            
        except Exception as e:
            self.logger.error(f"Error saving configuration: {e}")
            raise
    
    def load_deployment_config(self, config_path: str) -> DeploymentPlan:
        """Carga configuración desde archivo JSON y crea plan"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            return self.create_deployment_plan(config_data)
            
        except Exception as e:
            self.logger.error(f"Error loading configuration from {config_path}: {e}")
            raise
