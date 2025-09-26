#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Wizard Deployment Manager - Handles deployment execution and recovery
Extracted from monolithic WizardManager.py
"""

import os
import time
from pathlib import Path
from typing import Dict, Any, Optional, List
import colorama
from colorama import Fore, Style

from UnifiedLogger import get_logger
from DeploymentInterface import get_deployment_service
from DeployConfig import DeployConfig


class WizardDeploymentManager:
    """Manages deployment execution, recovery, and monitoring for the wizard system"""
    
    def __init__(self):
        self.logger = get_logger("wizard_deployment_manager")
        self.deployment_service = get_deployment_service()
    
    def execute_deployment(self, config: DeployConfig, deployment_details: Dict[str, Any] = None) -> bool:
        """Execute deployment using the deployment service"""
        if not self.deployment_service:
            self.logger.error("No deployment service available")
            return False
        
        try:
            return self.deployment_service.deploy_from_config(config, None, deployment_details)
        except Exception as e:
            self.logger.error(f"Error executing deployment: {e}")
            return False
    
    def execute_wizard_deployment(self, deploy_type: str, source_cfg: Dict[str, Any], 
                                 build_cfg: Dict[str, Any], dest_cfg: Dict[str, Any]) -> bool:
        """Execute deployment from wizard configuration"""
        try:
            # Create deployment configuration
            config = self._create_wizard_config(deploy_type, source_cfg, build_cfg, dest_cfg)
            
            # Create deployment details
            deployment_details = {
                "start_time": time.time(),
                "warnings": [],
                "files_copied": 0,
                "build_time": 0,
                "deploy_time": 0,
                "sln_files": source_cfg.get('sln_files', []),
                "repository_url": source_cfg.get('repo', ''),
                "config_name": config.name,
                "deployment_id": f"wizard_{int(time.time())}",
                "versioning_handled": True  # Prevent double versioning
            }
            
            # Execute deployment
            return self.execute_deployment(config, deployment_details)
            
        except Exception as e:
            self.logger.error(f"Error in wizard deployment: {e}")
            return False
    
    def attempt_deployment_recovery(self, *args) -> bool:
        """Attempt to recover from deployment failure"""
        try:
            if len(args) == 2:
                # Format: (config_data, config_name)
                config_data, config_name = args
                return self._attempt_json_config_recovery(config_data, config_name)
            elif len(args) == 4:
                # Format: (deploy_type, source_cfg, build_cfg, dest_cfg)
                deploy_type, source_cfg, build_cfg, dest_cfg = args
                return self._attempt_wizard_deployment_recovery(deploy_type, source_cfg, build_cfg, dest_cfg)
            else:
                raise ValueError(f"Incorrect parameters for deployment recovery: {args}")
        except Exception as e:
            self.logger.error(f"Error in deployment recovery: {e}")
            return False
    
    def perform_automatic_rollback(self, iis_manager, project_name: str):
        """Perform automatic rollback to previous version"""
        try:
            versions = iis_manager.get_project_versions(project_name)
            if len(versions) >= 2:
                # Get second-to-last version (previous version)
                previous_version = sorted(versions)[-2]
                
                self.logger.info(f"🔄 Realizando rollback automático a versión {previous_version}")
                success = iis_manager.rollback_to_version(project_name, previous_version)
                
                if success:
                    self.logger.info(f"✅ Rollback automático exitoso a versión {previous_version}")
                else:
                    self.logger.error(f"❌ Rollback automático falló")
            else:
                self.logger.warning("⚠️ No hay versiones anteriores disponibles para rollback")
                
        except Exception as e:
            self.logger.error(f"❌ Error en rollback automático: {e}")
    
    def _create_wizard_config(self, deploy_type: str, source_cfg: Dict[str, Any], 
                             build_cfg: Dict[str, Any], dest_cfg: Dict[str, Any]) -> DeployConfig:
        """Create DeployConfig from wizard inputs"""
        config_name = f"Wizard-{build_cfg.get('tool', 'dotnet')}-{int(time.time())}"
        
        return DeployConfig(
            name=config_name,
            deploy_type=deploy_type,
            build_config=build_cfg,
            deploy_target=dest_cfg,
            repo=source_cfg.get('repo', ''),
            branch=source_cfg.get('branch', 'main'),
            local_source_path=source_cfg.get('local_source_path'),
            sln_files=source_cfg.get('sln_files', []),
            exclude_patterns=source_cfg.get('exclude_patterns', ["*.pdb", "*.xml", "*.log"]),
            destino=dest_cfg
        )
    
    def _attempt_wizard_deployment_recovery(self, deploy_type: str, source_cfg: Dict[str, Any], 
                                          build_cfg: Dict[str, Any], dest_cfg: Dict[str, Any]) -> bool:
        """Recovery specific for wizard deployments"""
        # Create simplified recovery configuration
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
        
        return self._execute_recovery_config(recovery_config)
    
    def _attempt_json_config_recovery(self, config_data: Dict[str, Any], config_name: str) -> bool:
        """Recovery specific for JSON configurations"""
        # Create emergency simplified configuration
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
        
        return self._execute_recovery_config(emergency_config)
    
    def _execute_recovery_config(self, recovery_config: DeployConfig) -> bool:
        """Execute recovery configuration"""
        print(f"{Fore.YELLOW}🔄 Reintentando deployment con configuración simplificada...{Style.RESET_ALL}")
        
        try:
            if not self.deployment_service:
                print(f"{Fore.RED}❌ No hay servicio de deployment disponible{Style.RESET_ALL}")
                return False
            
            success = self.deployment_service.deploy_from_config(recovery_config)
            if success:
                print(f"{Fore.GREEN}✅ ¡Recuperación exitosa! Deployment completado{Style.RESET_ALL}")
                return True
            else:
                print(f"{Fore.RED}❌ Recuperación falló - deployment no exitoso{Style.RESET_ALL}")
                return False
        except Exception as e:
            print(f"{Fore.RED}❌ Error en recuperación: {e}{Style.RESET_ALL}")
            raise
    
    def monitor_deployment_progress(self, deployment_id: str) -> Dict[str, Any]:
        """Monitor deployment progress"""
        if not self.deployment_service:
            return {"status": "error", "message": "No deployment service available"}
        
        try:
            active_deployments = self.deployment_service.get_active_deployments()
            if deployment_id in active_deployments:
                return active_deployments[deployment_id]
            else:
                return {"status": "not_found", "message": f"Deployment {deployment_id} not found"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def stop_deployment(self, deployment_id: str) -> bool:
        """Stop a running deployment"""
        if not self.deployment_service:
            self.logger.error("No deployment service available")
            return False
        
        try:
            return self.deployment_service.stop_deployment(deployment_id)
        except Exception as e:
            self.logger.error(f"Error stopping deployment {deployment_id}: {e}")
            return False
    
    def get_deployment_history(self) -> List[Dict[str, Any]]:
        """Get deployment history"""
        # This would integrate with logging system to get deployment history
        # For now, return empty list as placeholder
        return []
    
    def cleanup_failed_deployment(self, deployment_id: str):
        """Clean up resources from failed deployment"""
        try:
            # Clean up temporary files, stop processes, etc.
            self.logger.info(f"Cleaning up failed deployment {deployment_id}")
            
            # This would implement actual cleanup logic
            # - Remove temporary directories
            # - Stop any running processes
            # - Clean up partial deployments
            # - Reset state
            
        except Exception as e:
            self.logger.error(f"Error cleaning up deployment {deployment_id}: {e}")
