#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Deployment Interface for breaking circular dependencies
Provides abstract interface for deployment operations
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, Callable, List
from pathlib import Path


class IDeploymentService(ABC):
    """Abstract interface for deployment services"""
    
    @abstractmethod
    def deploy_from_config(self, config: 'DeployConfig', stop_flag_path: Optional[str] = None, 
                          deployment_details: Optional[Dict] = None) -> bool:
        """Execute deployment from configuration"""
        pass
    
    @abstractmethod
    def add_notification_callback(self, callback: Callable[[str, Dict[str, Any]], None]):
        """Add notification callback for deployment events"""
        pass
    
    @abstractmethod
    def remove_notification_callback(self, callback: Callable[[str, Dict[str, Any]], None]):
        """Remove notification callback"""
        pass
    
    @abstractmethod
    def get_active_deployments(self) -> Dict[str, Dict[str, Any]]:
        """Get currently active deployments"""
        pass
    
    @abstractmethod
    def stop_deployment(self, deployment_id: str) -> bool:
        """Stop a running deployment"""
        pass


class IWizardService(ABC):
    """Abstract interface for wizard services"""
    
    @abstractmethod
    def run_interactive_wizard(self) -> bool:
        """Run the interactive deployment wizard"""
        pass
    
    @abstractmethod
    def deploy_with_existing_config(self) -> bool:
        """Deploy using existing configuration"""
        pass
    
    @abstractmethod
    def handle_deployment_notification(self, event_type: str, data: Dict[str, Any]):
        """Handle deployment notification events"""
        pass


class DeploymentServiceRegistry:
    """Registry for deployment services to avoid circular dependencies"""
    
    _instance = None
    _deployment_service: Optional[IDeploymentService] = None
    _wizard_service: Optional[IWizardService] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def register_deployment_service(self, service: IDeploymentService):
        """Register deployment service"""
        self._deployment_service = service
    
    def register_wizard_service(self, service: IWizardService):
        """Register wizard service"""
        self._wizard_service = service
    
    def get_deployment_service(self) -> Optional[IDeploymentService]:
        """Get registered deployment service"""
        return self._deployment_service
    
    def get_wizard_service(self) -> Optional[IWizardService]:
        """Get registered wizard service"""
        return self._wizard_service
    
    def clear(self):
        """Clear all registered services (useful for testing)"""
        self._deployment_service = None
        self._wizard_service = None


# Global registry instance
registry = DeploymentServiceRegistry()


def get_deployment_service() -> Optional[IDeploymentService]:
    """Get the registered deployment service"""
    return registry.get_deployment_service()


def get_wizard_service() -> Optional[IWizardService]:
    """Get the registered wizard service"""
    return registry.get_wizard_service()


def register_deployment_service(service: IDeploymentService):
    """Register a deployment service"""
    registry.register_deployment_service(service)


def register_wizard_service(service: IWizardService):
    """Register a wizard service"""
    registry.register_wizard_service(service)
