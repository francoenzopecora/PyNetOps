#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WizardOrchestrator - Orquestador principal del sistema de wizard
Coordina UI, lógica y validación para ejecutar deployments completos
"""

import threading
import time
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass
from enum import Enum

from AppConfig import AppConfig
from UnifiedLogger import get_logger
from wizard.wizard_ui import WizardUI
from wizard.wizard_logic import WizardLogic, DeploymentPlan
from wizard.wizard_validator import WizardValidator


class DeploymentStatus(Enum):
    """Estados posibles de un deployment"""
    PENDING = "pending"
    VALIDATING = "validating"
    BUILDING = "building"
    DEPLOYING = "deploying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class DeploymentExecution:
    """Información de ejecución de deployment"""
    plan: DeploymentPlan
    status: DeploymentStatus
    progress: float = 0.0
    current_phase: str = ""
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    error_message: Optional[str] = None
    thread: Optional[threading.Thread] = None
    stop_flag: threading.Event = None
    
    def __post_init__(self):
        if self.stop_flag is None:
            self.stop_flag = threading.Event()


class WizardOrchestrator:
    """Orquestador principal que coordina todos los componentes del wizard"""
    
    def __init__(self):
        self.config = AppConfig()
        self.logger = get_logger("wizard_orchestrator")
        self.ui = WizardUI()
        self.logic = WizardLogic()
        self.validator = WizardValidator()
        
        # Estado de deployments activos
        self._active_deployments: Dict[str, DeploymentExecution] = {}
        self._deployment_lock = threading.Lock()
        
        # Callbacks para notificaciones
        self._progress_callbacks: Dict[str, Callable] = {}
    
    def start_interactive_wizard(self) -> Optional[str]:
        """Inicia el wizard interactivo completo"""
        self.logger.info("Starting interactive wizard")
        
        try:
            # Mostrar bienvenida
            self.ui.show_welcome()
            
            # Verificar requisitos del sistema
            system_check = self.validator.validate_system_requirements()
            if not system_check:
                self.ui.show_error("Requisitos del sistema", system_check.message, system_check.suggestions)
                return None
            
            # Mostrar menú principal
            while True:
                choice = self.ui.show_main_menu()
                
                if choice == '1':  # Nuevo deployment
                    deployment_id = self._handle_new_deployment()
                    if deployment_id:
                        return deployment_id
                        
                elif choice == '2':  # Cargar configuración
                    deployment_id = self._handle_load_configuration()
                    if deployment_id:
                        return deployment_id
                        
                elif choice == '3':  # Gestión IIS
                    self._handle_iis_management()
                    
                elif choice == '4':  # Estado del sistema
                    self._handle_system_status()
                    
                elif choice == '5':  # Configuraciones
                    self._handle_configuration_management()
                    
                elif choice == '0':  # Salir
                    self.ui.show_message("¡Hasta luego!")
                    return None
                    
                else:
                    self.ui.show_error("Opción inválida", "Por favor selecciona una opción válida")
                    
        except KeyboardInterrupt:
            self.ui.show_message("\nOperación cancelada por el usuario")
            return None
        except Exception as e:
            self.logger.error(f"Error in interactive wizard: {e}")
            self.ui.show_error("Error del sistema", str(e))
            return None
    
    def _handle_new_deployment(self) -> Optional[str]:
        """Maneja la creación de un nuevo deployment"""
        self.ui.show_section_header("Nuevo Deployment")
        
        # Seleccionar tipo de deployment
        deploy_type = self.ui.select_deployment_type()
        if not deploy_type:
            return None
        
        # Recopilar configuración según el tipo
        config = {'deploy_type': deploy_type}
        
        if deploy_type == 'local':
            config.update(self.ui.get_local_deployment_config())
        elif deploy_type == 'remote':
            config.update(self.ui.get_remote_deployment_config())
        elif deploy_type == 'github':
            config.update(self.ui.get_github_deployment_config())
        elif deploy_type == 'iis':
            config.update(self.ui.get_iis_deployment_config())
        
        if not config.get('repo'):
            self.ui.show_error("Configuración incompleta", "Origen no especificado")
            return None
        
        # Crear plan de deployment
        try:
            plan = self.logic.create_deployment_plan(config)
        except Exception as e:
            self.ui.show_error("Error creando plan", str(e))
            return None
        
        # Validar plan
        validation_results = self.logic.validate_deployment_plan(plan)
        
        # Mostrar resumen y validaciones
        summary = self.logic.generate_deployment_summary(plan)
        self.ui.show_deployment_summary(summary)
        
        # Verificar si hay errores críticos
        critical_errors = [name for name, result in validation_results.items() if not result.is_valid]
        if critical_errors:
            self.ui.show_validation_errors(validation_results)
            if not self.ui.confirm_action("¿Continuar a pesar de los errores?"):
                return None
        
        # Confirmar ejecución
        if not self.ui.confirm_deployment(plan):
            return None
        
        # Preguntar si guardar configuración
        if self.ui.confirm_action("¿Guardar esta configuración para uso futuro?"):
            config_name = self.ui.get_input("Nombre de la configuración")
            if config_name:
                try:
                    self.logic.save_deployment_config(plan, config_name)
                    self.ui.show_success(f"Configuración guardada como: {config_name}.json")
                except Exception as e:
                    self.ui.show_error("Error guardando configuración", str(e))
        
        # Ejecutar deployment
        return self.execute_deployment_plan(plan)
    
    def _handle_load_configuration(self) -> Optional[str]:
        """Maneja la carga de configuración existente"""
        self.ui.show_section_header("Cargar Configuración")
        
        # Listar configuraciones disponibles
        configs_path = self.config.get_configs_path()
        try:
            config_files = self.ui.list_configuration_files(configs_path)
            if not config_files:
                self.ui.show_message("No hay configuraciones guardadas")
                return None
            
            # Seleccionar configuración
            selected_config = self.ui.select_configuration_file(config_files)
            if not selected_config:
                return None
            
            # Cargar y crear plan
            plan = self.logic.load_deployment_config(selected_config)
            
            # Mostrar resumen
            summary = self.logic.generate_deployment_summary(plan)
            self.ui.show_deployment_summary(summary)
            
            # Confirmar ejecución
            if not self.ui.confirm_deployment(plan):
                return None
            
            # Ejecutar deployment
            return self.execute_deployment_plan(plan)
            
        except Exception as e:
            self.ui.show_error("Error cargando configuración", str(e))
            return None
    
    def _handle_iis_management(self):
        """Maneja la gestión de IIS"""
        self.ui.show_section_header("Gestión IIS")
        
        while True:
            choice = self.ui.show_iis_menu()
            
            if choice == '1':  # Listar sitios
                self._show_iis_sites()
            elif choice == '2':  # Gestionar sitio
                self._manage_iis_site()
            elif choice == '3':  # Rollback
                self._handle_iis_rollback()
            elif choice == '0':  # Volver
                break
            else:
                self.ui.show_error("Opción inválida", "Por favor selecciona una opción válida")
    
    def _show_iis_sites(self):
        """Muestra sitios IIS disponibles"""
        try:
            # Aquí se integraría con IISManager
            self.ui.show_message("Funcionalidad de listado IIS - Por implementar")
        except Exception as e:
            self.ui.show_error("Error listando sitios IIS", str(e))
    
    def _manage_iis_site(self):
        """Gestiona un sitio IIS específico"""
        site_name = self.ui.get_input("Nombre del sitio IIS")
        if not site_name:
            return
        
        try:
            # Aquí se integraría con IISManager
            self.ui.show_message(f"Gestión de sitio {site_name} - Por implementar")
        except Exception as e:
            self.ui.show_error("Error gestionando sitio IIS", str(e))
    
    def _handle_iis_rollback(self):
        """Maneja rollback de IIS"""
        try:
            # Aquí se integraría con IISManager para rollback
            self.ui.show_message("Funcionalidad de rollback IIS - Por implementar")
        except Exception as e:
            self.ui.show_error("Error en rollback IIS", str(e))
    
    def _handle_system_status(self):
        """Maneja la visualización del estado del sistema"""
        self.ui.show_section_header("Estado del Sistema")
        
        try:
            # Verificar herramientas disponibles
            tools_status = {}
            common_tools = ['dotnet', 'git', 'npm', 'msbuild']
            
            for tool in common_tools:
                result = self.validator.validate_build_tool(tool)
                tools_status[tool] = result
            
            # Mostrar estado
            self.ui.show_system_status(tools_status)
            
        except Exception as e:
            self.ui.show_error("Error verificando estado del sistema", str(e))
    
    def _handle_configuration_management(self):
        """Maneja la gestión de configuraciones"""
        self.ui.show_section_header("Gestión de Configuraciones")
        
        while True:
            choice = self.ui.show_configuration_menu()
            
            if choice == '1':  # Listar configuraciones
                self._list_configurations()
            elif choice == '2':  # Editar configuración
                self._edit_configuration()
            elif choice == '3':  # Eliminar configuración
                self._delete_configuration()
            elif choice == '0':  # Volver
                break
            else:
                self.ui.show_error("Opción inválida", "Por favor selecciona una opción válida")
    
    def _list_configurations(self):
        """Lista configuraciones disponibles"""
        try:
            configs_path = self.config.get_configs_path()
            config_files = self.ui.list_configuration_files(configs_path)
            
            if config_files:
                self.ui.show_configuration_list(config_files)
            else:
                self.ui.show_message("No hay configuraciones guardadas")
                
        except Exception as e:
            self.ui.show_error("Error listando configuraciones", str(e))
    
    def _edit_configuration(self):
        """Edita una configuración existente"""
        self.ui.show_message("Funcionalidad de edición - Por implementar")
    
    def _delete_configuration(self):
        """Elimina una configuración"""
        self.ui.show_message("Funcionalidad de eliminación - Por implementar")
    
    def execute_deployment_plan(self, plan: DeploymentPlan, 
                              progress_callback: Optional[Callable] = None) -> str:
        """Ejecuta un plan de deployment de forma asíncrona"""
        
        # Generar ID único para el deployment
        import uuid
        deployment_id = str(uuid.uuid4())
        
        # Crear ejecución
        execution = DeploymentExecution(
            plan=plan,
            status=DeploymentStatus.PENDING,
            start_time=time.time()
        )
        
        # Registrar callback si se proporciona
        if progress_callback:
            self._progress_callbacks[deployment_id] = progress_callback
        
        # Almacenar en deployments activos
        with self._deployment_lock:
            self._active_deployments[deployment_id] = execution
        
        # Crear y iniciar hilo de ejecución
        execution.thread = threading.Thread(
            target=self._execute_deployment_thread,
            args=(deployment_id, execution),
            daemon=True
        )
        execution.thread.start()
        
        self.logger.info(f"Started deployment {deployment_id}")
        return deployment_id
    
    def _execute_deployment_thread(self, deployment_id: str, execution: DeploymentExecution):
        """Hilo de ejecución del deployment"""
        try:
            self._update_deployment_status(deployment_id, DeploymentStatus.VALIDATING, 10, "Validando configuración")
            
            # Validar plan nuevamente
            validation_results = self.logic.validate_deployment_plan(execution.plan)
            critical_errors = [name for name, result in validation_results.items() if not result.is_valid]
            
            if critical_errors:
                raise Exception(f"Errores de validación: {', '.join(critical_errors)}")
            
            # Crear DeployConfig para integración con componentes existentes
            deploy_config = self.logic.create_deploy_config(execution.plan)
            
            self._update_deployment_status(deployment_id, DeploymentStatus.BUILDING, 30, "Preparando deployment")
            
            # Aquí se integraría con PyDeployer para ejecutar el deployment real
            # Por ahora simulamos el proceso
            self._simulate_deployment_process(deployment_id, execution)
            
            # Marcar como completado
            execution.end_time = time.time()
            self._update_deployment_status(deployment_id, DeploymentStatus.COMPLETED, 100, "Deployment completado")
            
            self.logger.info(f"Deployment {deployment_id} completed successfully")
            
        except Exception as e:
            execution.end_time = time.time()
            execution.error_message = str(e)
            self._update_deployment_status(deployment_id, DeploymentStatus.FAILED, execution.progress, f"Error: {str(e)}")
            self.logger.error(f"Deployment {deployment_id} failed: {e}")
    
    def _simulate_deployment_process(self, deployment_id: str, execution: DeploymentExecution):
        """Simula el proceso de deployment para testing"""
        phases = [
            (50, "Descargando código fuente"),
            (70, "Compilando proyecto"),
            (90, "Desplegando archivos"),
            (95, "Configurando servicios")
        ]
        
        for progress, phase in phases:
            if execution.stop_flag.is_set():
                raise Exception("Deployment cancelado por el usuario")
            
            self._update_deployment_status(deployment_id, DeploymentStatus.DEPLOYING, progress, phase)
            time.sleep(2)  # Simular trabajo
    
    def _update_deployment_status(self, deployment_id: str, status: DeploymentStatus, 
                                progress: float, phase: str):
        """Actualiza el estado de un deployment"""
        with self._deployment_lock:
            if deployment_id in self._active_deployments:
                execution = self._active_deployments[deployment_id]
                execution.status = status
                execution.progress = progress
                execution.current_phase = phase
                
                # Notificar callback si existe
                if deployment_id in self._progress_callbacks:
                    try:
                        self._progress_callbacks[deployment_id](deployment_id, execution)
                    except Exception as e:
                        self.logger.error(f"Error in progress callback: {e}")
    
    def get_deployment_status(self, deployment_id: str) -> Optional[DeploymentExecution]:
        """Obtiene el estado actual de un deployment"""
        with self._deployment_lock:
            return self._active_deployments.get(deployment_id)
    
    def stop_deployment(self, deployment_id: str) -> bool:
        """Detiene un deployment en ejecución"""
        with self._deployment_lock:
            if deployment_id in self._active_deployments:
                execution = self._active_deployments[deployment_id]
                execution.stop_flag.set()
                self._update_deployment_status(deployment_id, DeploymentStatus.CANCELLED, 
                                             execution.progress, "Cancelando deployment")
                self.logger.info(f"Stop requested for deployment {deployment_id}")
                return True
        return False
    
    def cleanup_completed_deployments(self):
        """Limpia deployments completados o fallidos"""
        with self._deployment_lock:
            completed_ids = [
                dep_id for dep_id, execution in self._active_deployments.items()
                if execution.status in [DeploymentStatus.COMPLETED, DeploymentStatus.FAILED, DeploymentStatus.CANCELLED]
            ]
            
            for dep_id in completed_ids:
                del self._active_deployments[dep_id]
                if dep_id in self._progress_callbacks:
                    del self._progress_callbacks[dep_id]
        
        self.logger.info(f"Cleaned up {len(completed_ids)} completed deployments")
    
    def get_active_deployments(self) -> Dict[str, DeploymentExecution]:
        """Obtiene todos los deployments activos"""
        with self._deployment_lock:
            return self._active_deployments.copy()
    
    def register_progress_callback(self, deployment_id: str, callback: Callable):
        """Registra callback para actualizaciones de progreso"""
        self._progress_callbacks[deployment_id] = callback
