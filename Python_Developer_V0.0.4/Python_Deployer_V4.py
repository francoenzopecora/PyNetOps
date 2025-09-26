import os
import sys
import argparse
import json
import time
import tempfile
import shutil
import subprocess
import threading
import webbrowser
import logging
import fnmatch
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Callable, Any
import colorama
from colorama import Fore, Style
import zipfile
import tarfile
import stat
import platform
import hashlib
import re
import queue
import signal
import contextlib
import socket
import requests
import psutil
import ctypes
import datetime
from urllib.parse import urlparse

# Import modular classes
from DeployConfig import DeployConfig
from Logger import Logger
from RemoteSystem import RemoteSystem
from PyDeployer import PyDeployer
from LegacyDeployConfig import LegacyDeployConfig
from IISManager import IISManager
from GitManager import GitManager
from DeployManager import DeployManager
from ConfigManager import ConfigManager
from ColoredFormatter import ColoredFormatter
from BuildManager import BuildManager
from WizardManager import WizardManager
from WizardMenu import WizardMenu

# Initialize colorama
colorama.init()

# Global configuration
COLOR_ENABLED = True
VERSION = "4.2.0"

# Slack Webhook Configuration
SLACK_WEBHOOK_URL = "https://hooks.slack.com/services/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"
DESCRIPTION = "Python Deployer - Enhanced .NET Build & Deploy Tool"

try:
    import paramiko
    PARAMIKO_AVAILABLE = True
except ImportError:
    PARAMIKO_AVAILABLE = False


def main_wizard():
    """Main entry point for wizard mode"""
    import ctypes
    import subprocess
    import sys
    import os
    
    # ✅ VERIFICACIÓN INICIAL DEL SISTEMA DE LOGGING
    def verify_logging_setup():
        """Verifica que el sistema de logging esté configurado correctamente"""
        logs_dir = Path("logs")
        
        # Verificar que el directorio existe y tiene permisos
        if not logs_dir.exists():
            try:
                logs_dir.mkdir(exist_ok=True, mode=0o755)
                print(f"✅ Directorio logs creado: {logs_dir.absolute()}")
            except Exception as e:
                print(f"❌ Error creando directorio logs: {e}")
                return False
        
        # Verificar permisos de escritura
        try:
            test_file = logs_dir / "test_write.log"
            with open(test_file, 'w') as f:
                f.write("Test write permissions\n")
            test_file.unlink()  # Limpiar
            print("✅ Permisos de escritura verificados")
            return True
        except Exception as e:
            print(f"❌ Sin permisos de escritura en logs/: {e}")
            return False

    # Ejecutar verificación
    verify_logging_setup()

    # Check for admin privileges FIRST, before any initialization
    # Always require admin privileges, including for webapp mode
    webapp_mode = '--webapp-mode' in sys.argv
    
    if not ctypes.windll.shell32.IsUserAnAdmin():
        if webapp_mode:
            print(f"{Fore.YELLOW}🔐 Webapp requiere permisos de administrador para IIS...{Style.RESET_ALL}")
        else:
            print(f"{Fore.YELLOW}🔐 Elevando permisos de administrador...{Style.RESET_ALL}")
        
        # Get current script path and arguments
        script_path = os.path.abspath(sys.argv[0])
        args = ' '.join(f'"{arg}"' if ' ' in arg else arg for arg in sys.argv[1:])
        
        # For webapp mode, use a different approach to avoid hanging
        if webapp_mode:
            # Create a batch file to run with admin privileges and return result
            batch_content = f'''@echo off
python "{script_path}" {args}
echo WEBAPP_DEPLOYMENT_EXIT_CODE:%ERRORLEVEL%
'''
            temp_batch = os.path.join(tempfile.gettempdir(), f"webapp_deploy_{os.getpid()}.bat")
            with open(temp_batch, 'w') as f:
                f.write(batch_content)
            
            # Use runas with batch file for better control
            ps_command = f"Start-Process -FilePath '{temp_batch}' -Verb RunAs -Wait -WindowStyle Hidden"
        else:
            # Normal PowerShell elevation for interactive mode
            ps_command = f"Start-Process -FilePath 'python' -ArgumentList '\"{script_path}\" {args}' -Verb RunAs"
        
        try:
            # Execute elevation
            result = subprocess.run(
                ['powershell', '-Command', ps_command],
                capture_output=True,
                text=True,
                timeout=30 if webapp_mode else 10
            )
            
            if webapp_mode:
                # Clean up temp batch file
                try:
                    os.remove(temp_batch)
                except:
                    pass
            
            if result.returncode == 0:
                if webapp_mode:
                    print(f"{Fore.GREEN}✅ Webapp deployment ejecutado con permisos de administrador{Style.RESET_ALL}")
                else:
                    print(f"{Fore.GREEN}✅ Aplicación reiniciada con permisos de administrador{Style.RESET_ALL}")
                sys.exit(0)  # Exit current process since elevated version is running
            else:
                print(f"{Fore.RED}❌ Error al elevar permisos: {result.stderr}{Style.RESET_ALL}")
                return
        except Exception as e:
            print(f"{Fore.RED}❌ Error durante elevación de permisos: {e}{Style.RESET_ALL}")
            return
    
    # Only initialize after admin check passes
    try:
        deployer = PyDeployer()
        wizard = WizardManager(deployer)
        deployer.wizard_manager = wizard  # Set circular reference after initialization
        wizard.run()
    except KeyboardInterrupt:
        print("\n🛑 Deployment cancelado por el usuario")
    except Exception as e:
        print(f"❌ Error fatal: {e}")
        import traceback
        traceback.print_exc()

# Function definitions
def create_argument_parser() -> argparse.ArgumentParser:
    """Create command line argument parser with comprehensive build options"""
    parser = argparse.ArgumentParser(
        description='Python Deployer - Herramienta de deployment automatizado para proyectos .NET',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos de uso:

  # Build y deploy local con dotnet
  python Python_Deployer_V4.py --build-tool dotnet --build-command build --configuration Release --source ./MyProject --dest-path ./output
  
  # Publish self-contained con runtime específico
  python Python_Deployer_V4.py --build-tool dotnet --build-command publish --configuration Release --runtime win-x64 --self-contained --source ./MyProject --dest-path ./publish
  
  # Build con MSBuild
  python Python_Deployer_V4.py --build-tool msbuild --build-command build --configuration Release --platform "Any CPU" --source ./MyProject --dest-path ./output
  
  # Deploy desde repositorio GitHub
  python Python_Deployer_V4.py --build-tool dotnet --build-command build --repo https://github.com/user/repo.git --branch main --dest-path ./output
  
  # Usar configuración existente
  python Python_Deployer_V4.py --config Local_Deploy_1
  
  # Modo webapp con config
  python Python_Deployer_V4.py --webapp-mode --config Local_Deploy_1 --log path/to/log.log --stop-flag path/to/stop.tmp
  
  # Modo wizard interactivo
  python Python_Deployer_V4.py --wizard
"""
    )
    
    # Mode selection
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument('--wizard', '-wizard', action='store_true', help='Ejecutar en modo wizard interactivo')
    
    # Config and webapp mode (these can be used together)
    parser.add_argument('--config', type=str, help='Usar archivo de configuración existente')
    parser.add_argument('--webapp-mode', action='store_true', help='Ejecutar en modo webapp')
    parser.add_argument('--log', type=str, help='Ruta del archivo de log (requerido para modo webapp)')
    parser.add_argument('--stop-flag', type=str, help='Ruta del archivo de stop (requerido para modo webapp)')
    
    # Non-exclusive mode for config file
    
    # Build tool selection
    parser.add_argument('--build-tool', choices=['dotnet', 'msbuild', 'auto', 'none'], 
                       default='auto', help='Herramienta de build a usar (default: auto)')
    
    # dotnet CLI commands
    parser.add_argument('--build-command', 
                       choices=['build', 'publish', 'pack', 'test', 'restore', 'clean', 'rebuild'], 
                       default='build', help='Comando de build a ejecutar (default: build)')
    
    # Build configuration
    parser.add_argument('--configuration', '-c', choices=['Debug', 'Release'], 
                       default='Release', help='Configuración de build (default: Release)')
    
    parser.add_argument('--platform', '-p', default='Any CPU', 
                       help='Plataforma de build para MSBuild (default: Any CPU)')
    
    parser.add_argument('--clean', action='store_true', default=True, 
                       help='Limpiar antes de compilar (default: True)')
    
    parser.add_argument('--no-clean', dest='clean', action='store_false', 
                       help='No limpiar antes de compilar')
    
    # dotnet publish specific options
    parser.add_argument('--runtime', '-r', help='Runtime Identifier (ej: win-x64, linux-x64)')
    parser.add_argument('--self-contained', action='store_true', 
                       help='Crear publicación self-contained')
    parser.add_argument('--framework', '-f', help='Target framework')
    parser.add_argument('--output', '-o', help='Directorio de salida')
    
    # Source options
    source_group = parser.add_mutually_exclusive_group()
    source_group.add_argument('--source', '-s', help='Ruta local del proyecto')
    source_group.add_argument('--repo', help='URL del repositorio GitHub')
    
    parser.add_argument('--branch', '-b', default='main', help='Rama del repositorio (default: main)')
    parser.add_argument('--sln-files', nargs='*', help='Archivos .sln específicos a compilar')
    
    # Deploy options
    parser.add_argument('--deploy-type', choices=['local', 'remote', 'github'], 
                       default='local', help='Tipo de deployment (default: local)')
    
    parser.add_argument('--dest-path', '-d', help='Ruta de destino para deployment local')
    
    # Remote deployment options
    parser.add_argument('--host', help='Host del servidor remoto')
    parser.add_argument('--port', type=int, default=22, help='Puerto SSH (default: 22)')
    parser.add_argument('--user', '-u', help='Usuario para conexión remota')
    parser.add_argument('--password', help='Contraseña para conexión remota')
    
    # Additional options
    parser.add_argument('--exclude', nargs='*', default=["*.pdb", "*.xml", "*.log"], 
                       help='Patrones de archivos a excluir')
    
    parser.add_argument('--log-file', help='Archivo de log')
    parser.add_argument('--verbose', '-v', action='store_true', help='Salida detallada')
    
    return parser

def check_and_elevate_admin_privileges():
    """Check if running as administrator and auto-elevate if needed"""
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return True
            
        print(f"{Fore.YELLOW}🔐 Elevando permisos de administrador...{Style.RESET_ALL}")
        
        # Get current script path and arguments
        script_path = os.path.abspath(sys.argv[0])
        args = ' '.join(f'"{arg}"' if ' ' in arg else arg for arg in sys.argv[1:])
        
        # Create PowerShell command to run as administrator
        ps_command = f"Start-Process -FilePath 'python' -ArgumentList '\"{script_path}\" {args}' -Verb RunAs"
        
        # Execute elevation
        result = subprocess.run(
            ['powershell', '-Command', ps_command],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        if result.returncode == 0:
            print(f"{Fore.GREEN}✅ Aplicación reiniciada con permisos de administrador{Style.RESET_ALL}")
            sys.exit(0)  # Exit current process since elevated version is running
        else:
            print(f"{Fore.RED}❌ Error al elevar permisos: {result.stderr}{Style.RESET_ALL}")
            return False
            
    except Exception as e:
        print(f"{Fore.RED}❌ Error durante elevación de permisos: {e}{Style.RESET_ALL}")
        return False

def main():
    try:
        parser = create_argument_parser()
        args = parser.parse_args()
        
        # Check for IIS operations and auto-elevate if needed
        needs_admin = (
            getattr(args, 'wizard', False) or  # Wizard mode might use IIS
            getattr(args, 'deploy_type', '') == 'iis' or  # Direct IIS deployment
            any('iis' in str(arg).lower() for arg in sys.argv) or  # Any IIS-related argument
            args.webapp_mode  # Webapp mode always needs admin
        )
        
        if needs_admin and not ctypes.windll.shell32.IsUserAnAdmin():
            if not check_and_elevate_admin_privileges():
                print(f"{Fore.RED}❌ Se requieren permisos de administrador para operaciones IIS{Style.RESET_ALL}")
                print(f"{Fore.YELLOW}💡 Ejecuta como administrador para continuar{Style.RESET_ALL}")
                return 1
        
        # Initialize deployer
        deployer = PyDeployer(log_file=args.log_file)
        
        # Handle different modes
        if args.wizard:
            # Run interactive wizard
            wizard = WizardManager(deployer)
            wizard.run()
            return 0
        elif args.config or args.webapp_mode:
            # Use existing configuration file
            config_path = args.config
            if args.webapp_mode and '--config' in sys.argv:
                # Get the config path that follows --config in webapp mode
                try:
                    config_index = sys.argv.index('--config')
                    if config_index + 1 < len(sys.argv):
                        config_path = sys.argv[config_index + 1]
                except ValueError:
                    deployer.logger.error("No config file specified in webapp mode")
                    return 2
            
            config_data = deployer.config_manager.load_config(config_path)
            if not config_data:
                deployer.logger.error(f"Config '{config_path}' not found!")
                return 2
            
            # Adapt the loaded JSON to the DeployConfig dataclass structure
            # Mapear campos del JSON a la estructura esperada
            sln_files = config_data.get("sln_files", [])
            if not sln_files and "sln_file" in config_data:
                # Intentar con el campo alternativo "sln_file"
                sln_file = config_data["sln_file"]
                sln_files = [sln_file] if isinstance(sln_file, str) else sln_file
            
            # Normalizar destino del JSON: asegurar 'tipo'
            dest_norm = config_data.get("destino", {}) or {}
            if 'tipo' not in dest_norm:
                inferred = str(config_data.get('deploy_type', 'local')).lower()
                if inferred not in ('local', 'remote', 'github'):
                    inferred = 'local'
                dest_norm['tipo'] = inferred

            # Create a more comprehensive build config
            build_config = {
                'tool': config_data.get('build_tool', 'dotnet'),
                'command': config_data.get('build_command', 'build'),
                'configuration': config_data.get('build_configuration', 'Release'),
                'clean': config_data.get('clean_build', True),
                'platform': config_data.get('platform', 'Any CPU'),
                'runtime': config_data.get('runtime', None),
                'self_contained': config_data.get('self_contained', False),
                'framework': config_data.get('framework', None),
                'output': config_data.get('output', None)
            }

            config = DeployConfig(
                name=os.path.splitext(os.path.basename(config_path))[0],
                deploy_type=dest_norm.get('tipo', 'local'),
                build_config=build_config,
                deploy_target=dest_norm,
                repo=config_data.get("repo", ""),
                branch=config_data.get("branch", "main"),
                local_source_path=config_data.get("source", None),
                sln_files=sln_files,
                exclude_patterns=config_data.get("exclude_patterns", ["*.pdb", "*.xml", "*.log"]),
                destino=dest_norm  # Keep the original destino for compatibility
            )
        else:
            # Validate required arguments for CLI mode
            if not args.source and not args.repo:
                parser.error("Se requiere --source o --repo para especificar el código fuente")
            
            if args.deploy_type == 'local' and not args.dest_path:
                parser.error("Se requiere --dest-path para deployment local")
            
            if args.deploy_type == 'remote' and not all([args.host, args.user]):
                parser.error("Se requiere --host y --user para deployment remoto")
            
            # Create config from command line arguments
            config = DeployConfig.from_args(args)
        
        # Execute deployment
        deployer.logger.info(f"Iniciando deployment: {getattr(config, 'name', 'config-deployment')}")
        if args.verbose:
            deployer.logger.info(f"Configuración: {config}")
        
        success = deployer.deploy_from_config(config)
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Operación cancelada por el usuario.{Style.RESET_ALL}")
        return 1
    except Exception as e:
        print(f"{Fore.RED}\nSe ha producido un error fatal: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()
        return 1

# Main execution
if __name__ == "__main__":
    try:
        # Check if running in wizard mode (no arguments or --wizard)
        if len(sys.argv) == 1 or (len(sys.argv) == 2 and sys.argv[1] in ['--wizard', '-wizard']):
            main_wizard()
        else:
            ret = main()
            sys.exit(ret if ret is not None else 0)
    except Exception as e:
        print(f"{Fore.RED}Error fatal: {e}{Style.RESET_ALL}")
        import traceback
        traceback.print_exc()
        sys.exit(1)