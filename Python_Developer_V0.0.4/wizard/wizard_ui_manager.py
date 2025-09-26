#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Wizard UI Manager - Handles user interface and interaction logic
Extracted from monolithic WizardManager.py
"""

import os
import sys
import tempfile
import glob
import shutil
import subprocess
import platform
from pathlib import Path
from typing import Dict, Any, Optional, List
import colorama
from colorama import Fore, Style

from UnifiedLogger import get_logger


class WizardUIManager:
    """Manages user interface and interaction for the wizard system"""
    
    def __init__(self):
        self.logger = get_logger("wizard_ui_manager")
    
    def clear_screen(self):
        """Clear the console screen"""
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def print_header(self, title: str):
        """Print a formatted header"""
        print(f"\n{Fore.CYAN}{'='*60}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{title.center(60)}{Style.RESET_ALL}")
        print(f"{Fore.CYAN}{'='*60}{Style.RESET_ALL}\n")
    
    def wait_for_user(self):
        """Wait for user to press Enter"""
        input(f"\n{Fore.YELLOW}Presiona Enter para continuar...{Style.RESET_ALL}")
    
    def get_user_choice(self, prompt: str, options: Dict[str, str], allow_empty: bool = False) -> str:
        """Get user choice from a menu of options"""
        print(f"\n{Fore.CYAN}{prompt}{Style.RESET_ALL}")
        for key, value in options.items():
            print(f"  {key}: {value}")
        
        while True:
            choice = input(f"\n{Fore.YELLOW}Selecciona una opción: {Style.RESET_ALL}").strip()
            
            if allow_empty and not choice:
                return ""
            
            if choice in options:
                return choice
            
            print(f"{Fore.RED}❌ Opción inválida. Por favor selecciona una opción válida.{Style.RESET_ALL}")
    
    def get_input(self, prompt: str, default: str = "", allow_empty_exit: bool = False) -> str:
        """Get user input with optional default value"""
        if default:
            full_prompt = f"{Fore.YELLOW}{prompt} [{default}]: {Style.RESET_ALL}"
        else:
            full_prompt = f"{Fore.YELLOW}{prompt}: {Style.RESET_ALL}"
        
        user_input = input(full_prompt).strip()
        
        if not user_input and default:
            return default
        
        if not user_input and allow_empty_exit:
            return ""
        
        return user_input
    
    def confirm_action(self, message: str) -> bool:
        """Ask user for confirmation"""
        response = input(f"{Fore.YELLOW}{message} (s/N): {Style.RESET_ALL}").strip().lower()
        return response in ['s', 'si', 'sí', 'y', 'yes']
    
    def display_success(self, message: str):
        """Display success message"""
        print(f"{Fore.GREEN}✅ {message}{Style.RESET_ALL}")
    
    def display_error(self, message: str):
        """Display error message"""
        print(f"{Fore.RED}❌ {message}{Style.RESET_ALL}")
    
    def display_warning(self, message: str):
        """Display warning message"""
        print(f"{Fore.YELLOW}⚠️ {message}{Style.RESET_ALL}")
    
    def display_info(self, message: str):
        """Display info message"""
        print(f"{Fore.CYAN}ℹ️ {message}{Style.RESET_ALL}")
    
    def display_progress(self, message: str):
        """Display progress message"""
        print(f"{Fore.BLUE}🔄 {message}{Style.RESET_ALL}")
    
    def display_config_summary(self, config_data: Dict[str, Any]):
        """Display configuration summary"""
        self.print_header("📋 RESUMEN DE CONFIGURACIÓN")
        
        # Source configuration
        if 'repo' in config_data:
            print(f"{Fore.CYAN}📦 Repositorio:{Style.RESET_ALL} {config_data['repo']}")
            print(f"{Fore.CYAN}🌿 Rama:{Style.RESET_ALL} {config_data.get('branch', 'main')}")
        elif 'local_source_path' in config_data:
            print(f"{Fore.CYAN}📁 Fuente local:{Style.RESET_ALL} {config_data['local_source_path']}")
        
        # Build configuration
        build_tool = config_data.get('build_tool', 'dotnet')
        print(f"{Fore.CYAN}🔨 Herramienta de build:{Style.RESET_ALL} {build_tool}")
        print(f"{Fore.CYAN}⚙️ Configuración:{Style.RESET_ALL} {config_data.get('build_configuration', 'Release')}")
        
        # Destination configuration
        if 'deploy_target' in config_data:
            target = config_data['deploy_target']
            if target.get('tipo') == 'local':
                print(f"{Fore.CYAN}📂 Destino:{Style.RESET_ALL} {target.get('ruta', 'N/A')}")
            elif target.get('tipo') == 'remote':
                print(f"{Fore.CYAN}🌐 Destino remoto:{Style.RESET_ALL} {target.get('usuario')}@{target.get('host')}:{target.get('ruta')}")
            elif target.get('tipo') == 'iis':
                print(f"{Fore.CYAN}🌐 IIS Site:{Style.RESET_ALL} {target.get('site_name', 'N/A')}")
        
        print()
    
    def display_menu(self, title: str, options: Dict[str, str]) -> str:
        """Display a menu and get user selection"""
        self.clear_screen()
        self.print_header(title)
        
        return self.get_user_choice("Selecciona una opción:", options)
    
    def display_validation_results(self, results: List[Dict[str, Any]]):
        """Display validation results"""
        self.print_header("🔍 RESULTADOS DE VALIDACIÓN")
        
        for result in results:
            status = result.get('status', 'unknown')
            message = result.get('message', 'No message')
            
            if status == 'success':
                self.display_success(message)
            elif status == 'error':
                self.display_error(message)
            elif status == 'warning':
                self.display_warning(message)
            else:
                self.display_info(message)
    
    def format_size(self, size_bytes: int) -> str:
        """Format size in bytes to human readable format"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.1f} GB"
    
    def display_file_list(self, files: List[Path], title: str = "Archivos"):
        """Display a list of files with sizes"""
        self.print_header(f"📁 {title}")
        
        if not files:
            self.display_info("No se encontraron archivos")
            return
        
        total_size = 0
        for file_path in files:
            if file_path.exists():
                size = file_path.stat().st_size
                total_size += size
                print(f"  📄 {file_path.name} ({self.format_size(size)})")
            else:
                print(f"  ❓ {file_path.name} (no existe)")
        
        print(f"\n{Fore.CYAN}📊 Total: {len(files)} archivos, {self.format_size(total_size)}{Style.RESET_ALL}")
    
    def display_deployment_progress(self, step: str, current: int, total: int):
        """Display deployment progress"""
        percentage = (current / total) * 100 if total > 0 else 0
        progress_bar = "█" * int(percentage / 5) + "░" * (20 - int(percentage / 5))
        
        print(f"\r{Fore.BLUE}🔄 {step} [{progress_bar}] {percentage:.1f}% ({current}/{total}){Style.RESET_ALL}", end="", flush=True)
        
        if current == total:
            print()  # New line when complete
