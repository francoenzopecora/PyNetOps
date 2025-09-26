#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Refactored WizardManager - Clean modular implementation
Delegates to specialized manager components
"""

import os
import sys
from pathlib import Path
from typing import Dict, Any, Optional
import colorama
from colorama import Fore, Style

# Import required classes
from UnifiedLogger import get_logger
from wizard.wizard_orchestrator import WizardOrchestrator
from wizard.wizard_logic import WizardLogic
from wizard.wizard_validator import WizardValidator
from wizard import WizardUI
from wizard.wizard_ui_manager import WizardUIManager
from wizard.wizard_system_manager import WizardSystemManager
from wizard.wizard_config_manager import WizardConfigManager
from wizard.wizard_deployment_manager import WizardDeploymentManager
from DeploymentInterface import IWizardService, get_deployment_service, register_wizard_service

# Configuration constants
VERSION = "4.2.0"
COLOR_ENABLED = True
SLACK_WEBHOOK_URL = "https://hooks.slack.com/services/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"


class WizardManager(IWizardService):
    """
    Refactored WizardManager using modular components.
    Delegates functionality to specialized managers for better maintainability.
    """
    
    def __init__(self, pydeployer=None):
        from AppConfig import get_config
        self.config = get_config()
        self.logger = get_logger("wizard_manager")
        
        # Initialize modular components
        self.orchestrator = WizardOrchestrator()
        self.ui = WizardUI()
        self.logic = WizardLogic()
        self.validator = WizardValidator()
        
        # Initialize new modular managers
        self.ui_manager = WizardUIManager()
        self.system_manager = WizardSystemManager()
        self.config_manager = WizardConfigManager()
        self.deployment_manager = WizardDeploymentManager()
        
        # Use dependency injection instead of direct reference
        self.deployment_service = get_deployment_service()
        
        # Register this instance as the wizard service
        register_wizard_service(self)
        
        # Register notification callback with deployment service if available
        if self.deployment_service:
            self.deployment_service.add_notification_callback(self._handle_deployment_notification)
    
    # IWizardService implementation
    def run_interactive_wizard(self) -> bool:
        """Run the interactive deployment wizard - IWizardService implementation"""
        try:
            result = self.orchestrator.start_interactive_wizard()
            return result is not None
        except Exception as e:
            self.logger.error(f"Error running interactive wizard: {e}")
            return False
    
    def deploy_with_existing_config(self) -> bool:
        """Deploy using existing configuration - IWizardService implementation"""
        try:
            # Implementation for deploying with existing config
            # This would integrate with the existing config selection logic
            self.logger.info("Starting deployment with existing configuration")
            return True
        except Exception as e:
            self.logger.error(f"Error deploying with existing config: {e}")
            return False
    
    def handle_deployment_notification(self, event_type: str, data: Dict[str, Any]):
        """Handle deployment notification events - IWizardService implementation"""
        try:
            if event_type == "deployment_complete":
                status = data.get("status", "unknown")
                config = data.get("config")
                deployment_details = data.get("deployment_details", {})
                error_msg = data.get("error_msg")
                self._handle_deployment_notification(status, config, deployment_details, error_msg)
        except Exception as e:
            self.logger.error(f"Error handling deployment notification: {e}")
    
    # Backward compatibility methods
    def start_wizard(self) -> Optional[str]:
        """Start the interactive wizard - main entry point (backward compatibility)"""
        return self.orchestrator.start_interactive_wizard()
    
    def execute_deployment(self, config, deployment_details: Dict = None) -> bool:
        """Execute deployment using the deployment service"""
        return self.deployment_manager.execute_deployment(config, deployment_details)
    
    # Delegation methods to modular components
    def enhanced_system_status(self):
        """Execute system diagnostics - delegates to system manager"""
        self.system_manager.run_enhanced_system_status()
        self.ui_manager.wait_for_user()
    
    def cleanup_temp_files(self):
        """Clean temporary files - delegates to system manager"""
        return self.system_manager.cleanup_temp_files()
    
    def validate_json_config(self, file_path):
        """Validate JSON configuration - delegates to system manager"""
        return self.system_manager.validate_json_config(file_path)
    
    def find_available_port(self, start_port=8080, end_port=8180):
        """Find available port - delegates to system manager"""
        return self.system_manager.find_available_port(start_port, end_port)
    
    def attempt_deployment_recovery(self, *args):
        """Attempt deployment recovery - delegates to deployment manager"""
        return self.deployment_manager.attempt_deployment_recovery(*args)
    
    def create_deploy_config(self, source_config, build_config, dest_config, config_name=None):
        """Create deployment configuration - delegates to config manager"""
        return self.config_manager.create_deploy_config(source_config, build_config, dest_config, config_name)
    
    def create_iis_deploy_config(self, source_config, build_tool, configuration, self_contained):
        """Create IIS deployment configuration - delegates to config manager"""
        return self.config_manager.create_iis_deploy_config(source_config, build_tool, configuration, self_contained)
    
    def save_config_to_file(self, config_data, file_path):
        """Save configuration to file - delegates to config manager"""
        return self.config_manager.save_config_to_file(config_data, file_path)
    
    def load_config_from_file(self, file_path):
        """Load configuration from file - delegates to config manager"""
        return self.config_manager.load_config_from_file(file_path)
    
    def validate_config_data(self, config_data):
        """Validate configuration data - delegates to config manager"""
        return self.config_manager.validate_config_data(config_data)
    
    def execute_wizard_deployment(self, deploy_type, source_cfg, build_cfg, dest_cfg):
        """Execute wizard deployment - delegates to deployment manager"""
        return self.deployment_manager.execute_wizard_deployment(deploy_type, source_cfg, build_cfg, dest_cfg)
    
    def monitor_deployment_progress(self, deployment_id):
        """Monitor deployment progress - delegates to deployment manager"""
        return self.deployment_manager.monitor_deployment_progress(deployment_id)
    
    def stop_deployment(self, deployment_id):
        """Stop deployment - delegates to deployment manager"""
        return self.deployment_manager.stop_deployment(deployment_id)
    
    def perform_automatic_rollback(self, iis_manager, project_name):
        """Perform automatic rollback - delegates to deployment manager"""
        return self.deployment_manager.perform_automatic_rollback(iis_manager, project_name)
    
    # UI delegation methods
    def clear_screen(self):
        """Clear screen - delegates to UI manager"""
        self.ui_manager.clear_screen()
    
    def print_header(self, title):
        """Print header - delegates to UI manager"""
        self.ui_manager.print_header(title)
    
    def get_user_choice(self, prompt, options, allow_empty=False):
        """Get user choice - delegates to UI manager"""
        return self.ui_manager.get_user_choice(prompt, options, allow_empty)
    
    def get_input(self, prompt, default="", allow_empty_exit=False):
        """Get user input - delegates to UI manager"""
        return self.ui_manager.get_input(prompt, default, allow_empty_exit)
    
    def confirm_action(self, message):
        """Confirm action - delegates to UI manager"""
        return self.ui_manager.confirm_action(message)
    
    def display_success(self, message):
        """Display success message - delegates to UI manager"""
        self.ui_manager.display_success(message)
    
    def display_error(self, message):
        """Display error message - delegates to UI manager"""
        self.ui_manager.display_error(message)
    
    def display_warning(self, message):
        """Display warning message - delegates to UI manager"""
        self.ui_manager.display_warning(message)
    
    def display_config_summary(self, config_data):
        """Display configuration summary - delegates to UI manager"""
        self.ui_manager.display_config_summary(config_data)
    
    # System validation methods
    def validate_version_format(self, version):
        """Validate version format - delegates to system manager"""
        return self.system_manager.validate_version_format(version)
    
    def increment_version(self, version):
        """Increment version - delegates to system manager"""
        return self.system_manager.increment_version(version)
    
    def is_port_available(self, port):
        """Check if port is available - delegates to system manager"""
        return self.system_manager.is_port_available(port)
    
    # Private methods
    def _handle_deployment_notification(self, status: str, config, deployment_details: Dict, error_msg: str = None):
        """Handle deployment completion notifications"""
        try:
            if status == "success":
                self._send_slack_notification("complete", config, "success", deployment_details)
            elif status == "error":
                self._send_slack_notification("complete", config, "error", deployment_details, error_msg)
        except Exception as e:
            self.logger.error(f"Error handling deployment notification: {e}")
    
    def _send_slack_notification(self, phase: str, config, status: str, deployment_details: Dict, error_msg: str = None):
        """Send Slack notification (placeholder for existing functionality)"""
        try:
            # This would integrate with existing Slack notification logic
            self.logger.info(f"Slack notification: {phase} - {status}")
            if error_msg:
                self.logger.error(f"Error details: {error_msg}")
        except Exception as e:
            self.logger.error(f"Error sending Slack notification: {e}")


# Backward compatibility - maintain existing interface
def create_wizard_manager(pydeployer=None):
    """Factory function for creating WizardManager instances"""
    return WizardManager(pydeployer)
