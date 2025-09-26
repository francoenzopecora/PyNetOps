#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Wizard Configuration Manager - Handles configuration creation, editing, and validation
Extracted from monolithic WizardManager.py
"""

import os
import json
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple
import colorama
from colorama import Fore, Style

from UnifiedLogger import get_logger
from DeployConfig import DeployConfig


class WizardConfigManager:
    """Manages configuration creation, editing, and validation for the wizard system"""
    
    def __init__(self):
        self.logger = get_logger("wizard_config_manager")
    
    def create_deploy_config(self, source_config: Dict[str, Any], build_config: Dict[str, Any], 
                           dest_config: Dict[str, Any], config_name: str = None) -> DeployConfig:
        """Create a DeployConfig from wizard inputs"""
        
        # Generate config name if not provided
        if not config_name:
            build_tool = build_config.get('tool', 'dotnet')
            config_name = f"Wizard-{build_tool}-{int(time.time())}"
        
        # Create the configuration
        config = DeployConfig(
            name=config_name,
            deploy_type="auto-detect",
            build_config=build_config,
            deploy_target=dest_config,
            repo=source_config.get('repo', ''),
            branch=source_config.get('branch', 'main'),
            local_source_path=source_config.get('local_source_path'),
            sln_files=source_config.get('sln_files', []),
            exclude_patterns=source_config.get('exclude_patterns', ["*.pdb", "*.xml", "*.log"]),
            destino=dest_config
        )
        
        return config
    
    def create_iis_deploy_config(self, source_config: Dict[str, Any], build_tool: str, 
                               configuration: str, self_contained: bool) -> DeployConfig:
        """Create configuration for IIS deployment"""
        build_config = {
            'tool': build_tool,
            'command': 'publish',
            'configuration': configuration,
            'clean': True,
            'self_contained': self_contained,
            'publish_options': {
                'framework_dependent': not self_contained,
                'self_contained': self_contained,
                'single_file': False,
                'ready_to_run': True
            }
        }
        
        # IIS deployment target
        iis_config = {
            'tipo': 'iis',
            'site_name': source_config.get('project_name', 'DefaultSite'),
            'port': source_config.get('port', 8080),
            'version': source_config.get('version', '1.0'),
            'app_pool_name': f"{source_config.get('project_name', 'DefaultSite')}_Pool"
        }
        
        return DeployConfig(
            name=f"IIS-{source_config.get('project_name', 'Deploy')}-{configuration}",
            deploy_type="iis",
            build_config=build_config,
            deploy_target=iis_config,
            repo=source_config.get('repo', ''),
            branch=source_config.get('branch', 'main'),
            local_source_path=source_config.get('local_source_path'),
            sln_files=source_config.get('sln_files', []),
            exclude_patterns=["*.pdb", "*.xml", "*.log"],
            destino={'tipo': 'local', 'ruta': './temp_iis_deploy'}
        )
    
    def edit_source_config(self, config_data: Dict[str, Any], ui_manager) -> Dict[str, Any]:
        """Edit source configuration interactively"""
        if 'repo' in config_data:
            new_repo = ui_manager.get_input("Nueva URL del repositorio", 
                                           default=config_data['repo'], 
                                           allow_empty_exit=True)
            if new_repo:
                config_data['repo'] = new_repo
            new_branch = ui_manager.get_input("Nueva rama", 
                                            default=config_data.get('branch', 'main'))
            config_data['branch'] = new_branch
        elif 'local_source_path' in config_data:
            new_path = ui_manager.get_input("Nueva ruta local", 
                                          default=config_data['local_source_path'], 
                                          allow_empty_exit=True)
            if new_path:
                config_data['local_source_path'] = new_path
        
        return config_data
    
    def edit_build_config(self, config_data: Dict[str, Any], ui_manager) -> Dict[str, Any]:
        """Edit build configuration interactively"""
        current_tool = config_data.get('build_tool', 'dotnet')
        tool_choice = ui_manager.get_user_choice(
            f"Herramienta actual: {current_tool}. ¿Cambiar?",
            {
                "1": "⚙️ dotnet CLI",
                "2": "🔧 MSBuild",
                "0": "🔙 Mantener actual"
            }
        )
        
        if tool_choice == "1":
            config_data['build_tool'] = 'dotnet'
        elif tool_choice == "2":
            config_data['build_tool'] = 'msbuild'
        
        # Edit build configuration
        current_config = config_data.get('build_configuration', 'Release')
        config_choice = ui_manager.get_user_choice(
            f"Configuración actual: {current_config}. ¿Cambiar?",
            {
                "1": "🐛 Debug",
                "2": "🚀 Release",
                "0": "🔙 Mantener actual"
            }
        )
        
        if config_choice == "1":
            config_data['build_configuration'] = 'Debug'
        elif config_choice == "2":
            config_data['build_configuration'] = 'Release'
        
        return config_data
    
    def edit_destination_config(self, config_data: Dict[str, Any], ui_manager) -> Dict[str, Any]:
        """Edit destination configuration interactively"""
        if 'deploy_target' not in config_data:
            config_data['deploy_target'] = {'tipo': 'local', 'ruta': './deploy'}
        
        target = config_data['deploy_target']
        current_type = target.get('tipo', 'local')
        
        type_choice = ui_manager.get_user_choice(
            f"Tipo de destino actual: {current_type}. ¿Cambiar?",
            {
                "1": "📁 Local",
                "2": "🌐 Remoto (SSH)",
                "3": "🌐 IIS",
                "0": "🔙 Mantener actual"
            }
        )
        
        if type_choice == "1":
            target['tipo'] = 'local'
            new_path = ui_manager.get_input("Nueva ruta local", 
                                          default=target.get('ruta', './deploy'))
            target['ruta'] = new_path
        elif type_choice == "2":
            target['tipo'] = 'remote'
            target['host'] = ui_manager.get_input("Host remoto", 
                                                default=target.get('host', ''))
            target['usuario'] = ui_manager.get_input("Usuario", 
                                                   default=target.get('usuario', ''))
            target['ruta'] = ui_manager.get_input("Ruta remota", 
                                                default=target.get('ruta', '/var/www/html'))
        elif type_choice == "3":
            target['tipo'] = 'iis'
            target['site_name'] = ui_manager.get_input("Nombre del sitio IIS", 
                                                     default=target.get('site_name', 'DefaultSite'))
            target['port'] = int(ui_manager.get_input("Puerto", 
                                                    default=str(target.get('port', 8080))))
        
        config_data['deploy_target'] = target
        return config_data
    
    def save_config_to_file(self, config_data: Dict[str, Any], file_path: Path) -> bool:
        """Save configuration to JSON file"""
        try:
            # Ensure directory exists
            file_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Save with pretty formatting
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            
            self.logger.info(f"Configuration saved to {file_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"Error saving configuration to {file_path}: {e}")
            return False
    
    def load_config_from_file(self, file_path: Path) -> Optional[Dict[str, Any]]:
        """Load configuration from JSON file"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            self.logger.info(f"Configuration loaded from {file_path}")
            return config_data
            
        except Exception as e:
            self.logger.error(f"Error loading configuration from {file_path}: {e}")
            return None
    
    def validate_config_data(self, config_data: Dict[str, Any]) -> List[Dict[str, str]]:
        """Validate configuration data and return validation results"""
        results = []
        
        # Validate source configuration
        if 'repo' in config_data:
            if not config_data['repo']:
                results.append({
                    'status': 'error',
                    'message': 'Repository URL is required'
                })
            else:
                results.append({
                    'status': 'success',
                    'message': f'Repository: {config_data["repo"]}'
                })
        elif 'local_source_path' in config_data:
            if not config_data['local_source_path']:
                results.append({
                    'status': 'error',
                    'message': 'Local source path is required'
                })
            elif not Path(config_data['local_source_path']).exists():
                results.append({
                    'status': 'error',
                    'message': f'Local source path does not exist: {config_data["local_source_path"]}'
                })
            else:
                results.append({
                    'status': 'success',
                    'message': f'Local source: {config_data["local_source_path"]}'
                })
        else:
            results.append({
                'status': 'error',
                'message': 'No source configuration found (repo or local_source_path required)'
            })
        
        # Validate build configuration
        build_tool = config_data.get('build_tool', 'dotnet')
        if build_tool not in ['dotnet', 'msbuild', 'none']:
            results.append({
                'status': 'warning',
                'message': f'Unknown build tool: {build_tool}'
            })
        else:
            results.append({
                'status': 'success',
                'message': f'Build tool: {build_tool}'
            })
        
        # Validate destination configuration
        if 'deploy_target' in config_data:
            target = config_data['deploy_target']
            target_type = target.get('tipo', 'local')
            
            if target_type == 'local':
                if not target.get('ruta'):
                    results.append({
                        'status': 'error',
                        'message': 'Local deployment path is required'
                    })
                else:
                    results.append({
                        'status': 'success',
                        'message': f'Local destination: {target["ruta"]}'
                    })
            elif target_type == 'remote':
                if not all([target.get('host'), target.get('usuario'), target.get('ruta')]):
                    results.append({
                        'status': 'error',
                        'message': 'Remote deployment requires host, usuario, and ruta'
                    })
                else:
                    results.append({
                        'status': 'success',
                        'message': f'Remote destination: {target["usuario"]}@{target["host"]}:{target["ruta"]}'
                    })
            elif target_type == 'iis':
                if not target.get('site_name'):
                    results.append({
                        'status': 'error',
                        'message': 'IIS deployment requires site_name'
                    })
                else:
                    results.append({
                        'status': 'success',
                        'message': f'IIS destination: {target["site_name"]} (port {target.get("port", 8080)})'
                    })
        else:
            results.append({
                'status': 'error',
                'message': 'No deployment target configuration found'
            })
        
        return results
    
    def create_recovery_config(self, deploy_type: str, source_cfg: Dict[str, Any], 
                             build_cfg: Dict[str, Any], dest_cfg: Dict[str, Any]) -> DeployConfig:
        """Create a recovery configuration for failed deployments"""
        recovery_config = DeployConfig(
            name="Recovery Deploy",
            deploy_type="auto-detect",
            build_config={
                'tool': 'dotnet',
                'command': 'build',
                'configuration': 'Release',
                'clean': True
            },
            deploy_target=dest_cfg or {"tipo": "local", "ruta": "./deploy"},
            repo=source_cfg.get('repo', ''),
            branch=source_cfg.get('branch', 'main'),
            local_source_path=None,
            sln_files=source_cfg.get('sln_files', []),
            exclude_patterns=["*.pdb", "*.xml", "*.log"],
            destino=dest_cfg or {"tipo": "local", "ruta": "./deploy"}
        )
        
        return recovery_config
    
    def create_emergency_config(self, config_data: Dict[str, Any], config_name: str) -> DeployConfig:
        """Create an emergency configuration for JSON config recovery"""
        emergency_config = DeployConfig(
            name="Emergency Deploy",
            deploy_type="auto-detect",
            build_config={
                'tool': 'dotnet',
                'command': 'build',
                'configuration': 'Release',
                'clean': True
            },
            deploy_target={"tipo": "local", "ruta": "./deploy"},
            repo=config_data.get('repo', ''),
            branch=config_data.get('branch', 'main'),
            local_source_path=None,
            sln_files=config_data.get('sln_files', []),
            exclude_patterns=["*.pdb", "*.xml", "*.log"],
            destino={"tipo": "local", "ruta": "./deploy"}
        )
        
        return emergency_config
