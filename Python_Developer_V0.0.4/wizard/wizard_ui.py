#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WizardUI - Interfaz de usuario para el sistema de wizard
Separado de la lógica de negocio para mejorar mantenibilidad
"""

import os
import sys
from typing import Dict, Any, List, Optional
from colorama import Fore, Style
from UnifiedLogger import get_logger


class WizardUI:
    """Maneja toda la interacción con el usuario del wizard"""
    
    def __init__(self):
        self.logger = get_logger("wizard_ui")
    
    def clear_screen(self):
        """Limpia la pantalla según el sistema operativo"""
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def print_header(self, title: str):
        """Imprime un encabezado con formato"""
        separator = "=" * 60
        print(f"\n{Fore.CYAN}{separator}")
        print(f"{title:^60}")
        print(f"{separator}{Style.RESET_ALL}\n")
    
    def print_separator(self):
        """Imprime un separador visual"""
        print(f"{Fore.BLUE}{'-' * 60}{Style.RESET_ALL}")
    
    def wait_for_user(self, message: str = "Presiona Enter para continuar..."):
        """Pausa y espera entrada del usuario"""
        print(f"\n{Fore.YELLOW}{message}{Style.RESET_ALL}")
        input()
    
    def show_menu(self, title: str, options: List[Dict[str, str]], 
                  show_exit: bool = True) -> str:
        """Muestra un menú genérico y retorna la opción seleccionada"""
        while True:
            self.clear_screen()
            self.print_header(title)
            
            # Mostrar opciones
            for i, option in enumerate(options, 1):
                icon = option.get('icon', '📋')
                name = option.get('name', f'Opción {i}')
                desc = option.get('description', '')
                
                print(f"  {Fore.GREEN}{i}.{Style.RESET_ALL} {icon} {name}")
                if desc:
                    print(f"     {Fore.LIGHTBLACK_EX}{desc}{Style.RESET_ALL}")
                print()
            
            if show_exit:
                print(f"  {Fore.RED}0.{Style.RESET_ALL} 🚪 Salir")
            
            print(f"\n{Fore.YELLOW}Selecciona una opción:{Style.RESET_ALL} ", end="")
            
            try:
                choice = input().strip()
                
                if choice == '0' and show_exit:
                    return 'exit'
                
                choice_num = int(choice)
                if 1 <= choice_num <= len(options):
                    return options[choice_num - 1].get('value', str(choice_num))
                
                print(f"\n{Fore.RED}❌ Opción inválida. Selecciona entre 1-{len(options)}.{Style.RESET_ALL}")
                self.wait_for_user()
                
            except (ValueError, KeyboardInterrupt):
                if show_exit:
                    print(f"\n\n{Fore.YELLOW}Operación cancelada por el usuario.{Style.RESET_ALL}")
                    return 'exit'
                else:
                    print(f"\n{Fore.RED}❌ Entrada inválida.{Style.RESET_ALL}")
                    self.wait_for_user()
    
    def get_input(self, prompt: str, default: str = "", required: bool = True) -> str:
        """Obtiene entrada del usuario con validación"""
        while True:
            if default:
                display_prompt = f"{prompt} [{default}]: "
            else:
                display_prompt = f"{prompt}: "
            
            try:
                value = input(f"{Fore.YELLOW}{display_prompt}{Style.RESET_ALL}").strip()
                
                if not value and default:
                    return default
                
                if not value and required:
                    print(f"{Fore.RED}❌ Este campo es requerido.{Style.RESET_ALL}")
                    continue
                
                return value
                
            except KeyboardInterrupt:
                print(f"\n{Fore.YELLOW}Operación cancelada.{Style.RESET_ALL}")
                return ""
    
    def get_yes_no(self, prompt: str, default: bool = None) -> bool:
        """Obtiene respuesta sí/no del usuario"""
        while True:
            if default is not None:
                suffix = " [S/n]" if default else " [s/N]"
            else:
                suffix = " [s/n]"
            
            try:
                response = input(f"{Fore.YELLOW}{prompt}{suffix}:{Style.RESET_ALL} ").strip().lower()
                
                if not response and default is not None:
                    return default
                
                if response in ['s', 'si', 'sí', 'y', 'yes']:
                    return True
                elif response in ['n', 'no']:
                    return False
                
                print(f"{Fore.RED}❌ Responde 's' para sí o 'n' para no.{Style.RESET_ALL}")
                
            except KeyboardInterrupt:
                print(f"\n{Fore.YELLOW}Operación cancelada.{Style.RESET_ALL}")
                return False
    
    def get_choice(self, prompt: str, choices: List[str], default: str = None) -> str:
        """Obtiene una elección de una lista de opciones"""
        while True:
            print(f"\n{Fore.GREEN}{prompt}{Style.RESET_ALL}")
            
            for i, choice in enumerate(choices, 1):
                marker = " (default)" if choice == default else ""
                print(f"  {i}. {choice}{marker}")
            
            try:
                response = input(f"{Fore.YELLOW}Selecciona (1-{len(choices)}): {Style.RESET_ALL}").strip()
                
                if not response and default:
                    return default
                
                choice_num = int(response)
                if 1 <= choice_num <= len(choices):
                    return choices[choice_num - 1]
                
                print(f"{Fore.RED}❌ Selecciona un número entre 1 y {len(choices)}.{Style.RESET_ALL}")
                
            except (ValueError, KeyboardInterrupt):
                if default:
                    return default
                print(f"{Fore.RED}❌ Entrada inválida.{Style.RESET_ALL}")
    
    def show_progress(self, message: str, step: int, total: int):
        """Muestra progreso de una operación"""
        percentage = (step / total) * 100
        bar_length = 40
        filled_length = int(bar_length * step // total)
        
        bar = '█' * filled_length + '-' * (bar_length - filled_length)
        
        print(f"\r{Fore.CYAN}[{bar}] {percentage:.1f}% - {message}{Style.RESET_ALL}", end='', flush=True)
        
        if step == total:
            print()  # Nueva línea al completar
    
    def show_config_summary(self, config: Dict[str, Any]):
        """Muestra resumen de configuración antes de ejecutar"""
        self.print_separator()
        print(f"{Fore.CYAN}📋 RESUMEN DE CONFIGURACIÓN{Style.RESET_ALL}")
        self.print_separator()
        
        for key, value in config.items():
            if isinstance(value, dict):
                print(f"{Fore.GREEN}{key}:{Style.RESET_ALL}")
                for sub_key, sub_value in value.items():
                    print(f"  {sub_key}: {sub_value}")
            else:
                print(f"{Fore.GREEN}{key}:{Style.RESET_ALL} {value}")
        
        self.print_separator()
    
    def show_error(self, message: str, details: str = None):
        """Muestra mensaje de error formateado"""
        print(f"\n{Fore.RED}❌ ERROR: {message}{Style.RESET_ALL}")
        if details:
            print(f"{Fore.LIGHTRED_EX}Detalles: {details}{Style.RESET_ALL}")
    
    def show_success(self, message: str):
        """Muestra mensaje de éxito formateado"""
        print(f"\n{Fore.GREEN}✅ {message}{Style.RESET_ALL}")
    
    def show_warning(self, message: str):
        """Muestra mensaje de advertencia formateado"""
        print(f"\n{Fore.YELLOW}⚠️  {message}{Style.RESET_ALL}")
    
    def show_info(self, message: str):
        """Muestra mensaje informativo formateado"""
        print(f"\n{Fore.BLUE}ℹ️  {message}{Style.RESET_ALL}")
    
    def confirm_action(self, action: str, details: Dict[str, Any] = None) -> bool:
        """Solicita confirmación para una acción crítica"""
        self.print_separator()
        print(f"{Fore.YELLOW}⚠️  CONFIRMACIÓN REQUERIDA{Style.RESET_ALL}")
        print(f"Acción: {Fore.CYAN}{action}{Style.RESET_ALL}")
        
        if details:
            print("\nDetalles:")
            for key, value in details.items():
                print(f"  • {key}: {value}")
        
        print(f"\n{Fore.RED}Esta acción no se puede deshacer.{Style.RESET_ALL}")
        return self.get_yes_no("¿Deseas continuar?", default=False)
    
    def show_deployment_progress(self, stage: str, progress: float, message: str = ""):
        """Muestra progreso específico de deployment"""
        stages = ["Preparación", "Descarga/Clonado", "Build", "Deploy", "Validación"]
        current_stage_idx = stages.index(stage) if stage in stages else 0
        
        # Progreso general por etapas
        stage_progress = (current_stage_idx / len(stages)) * 100
        
        # Combinar con progreso específico de la etapa
        total_progress = stage_progress + (progress / len(stages))
        
        bar_length = 50
        filled_length = int(bar_length * total_progress // 100)
        bar = '█' * filled_length + '░' * (bar_length - filled_length)
        
        status_line = f"{Fore.CYAN}[{bar}] {total_progress:.1f}%{Style.RESET_ALL}"
        stage_line = f"{Fore.GREEN}Etapa: {stage}{Style.RESET_ALL}"
        
        if message:
            message_line = f"{Fore.LIGHTBLUE_EX}{message}{Style.RESET_ALL}"
            print(f"\r{status_line} | {stage_line} | {message_line}", end='', flush=True)
        else:
            print(f"\r{status_line} | {stage_line}", end='', flush=True)
