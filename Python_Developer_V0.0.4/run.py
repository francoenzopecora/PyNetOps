
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Python Deployer Web Interface Launcher
Versión mejorada con debug completo y manejo de permisos de administrador
"""

import sys
import os
import ctypes
import subprocess
import time
import traceback
import logging
from pathlib import Path
import webbrowser
import threading

# Disable general file logs by default for this launcher. This prevents
# creation of logs/general_*.log when the web app initializes. You can
# override by setting PYDEPLOYER_GENERAL_FILE_LOGS=1 in the environment.
os.environ.setdefault('PYDEPLOYER_GENERAL_FILE_LOGS', '0')

# Configurar logging para debug
logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Set UTF-8 encoding for stdout to handle Unicode characters
if sys.platform.startswith('win'):
    os.system('chcp 65001 > nul')
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

def print_debug(message):
    """Print debug message with timestamp"""
    print(f"🔍 DEBUG [{time.strftime('%H:%M:%S')}]: {message}")

def print_info(message):
    """Print info message with emoji"""
    print(f"ℹ️  INFO: {message}")

def print_success(message):
    """Print success message with emoji"""
    print(f"✅ SUCCESS: {message}")

def print_warning(message):
    """Print warning message with emoji"""
    print(f"⚠️  WARNING: {message}")

def print_error(message):
    """Print error message with emoji"""
    print(f"❌ ERROR: {message}")

def open_browser_async(url: str, delay: float = 2.0) -> None:
    """Open the default system browser to the given URL after a short delay.

    Uses a background timer so it does not block server startup. This ensures
    the HTTP server has a moment to bind before the browser tries to connect.
    """
    def _open():
        try:
            webbrowser.open_new_tab(url)
            print_success(f"Navegador abierto: {url}")
        except Exception as e:
            print_warning(f"No se pudo abrir el navegador automáticamente: {e}")

    t = threading.Timer(delay, _open)
    t.daemon = True
    t.start()

def check_dependencies():
    """Check and report on required dependencies"""
    print_debug("Verificando dependencias...")
    
    dependencies = {
        'pyramid': 'Framework web principal',
        'waitress': 'Servidor WSGI',
        'requests': 'Cliente HTTP',
        'colorama': 'Colores en terminal'
    }
    
    missing = []
    for dep, desc in dependencies.items():
        try:
            __import__(dep)
            print_success(f"{dep} ({desc}) - OK")
        except ImportError:
            print_error(f"{dep} ({desc}) - FALTANTE")
            missing.append(dep)
    
    if missing:
        print_error(f"Dependencias faltantes: {', '.join(missing)}")
        print_info("Ejecuta: venv\\Scripts\\pip install " + " ".join(missing))
        return False
    
    return True

def check_admin_privileges():
    """Check if running as administrator and auto-elevate if needed"""
    print_debug("Verificando permisos de administrador...")
    
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            print_success("Ejecutándose con permisos de administrador")
            return True
        
        print_warning("Se requieren permisos de administrador para operaciones IIS")
        print_info("Intentando elevar permisos automáticamente...")
        
        # Get current script path and arguments
        script_path = os.path.abspath(sys.argv[0])
        # Strip our elevation marker if present
        orig_args = [a for a in sys.argv[1:] if a != '--elevated']
        args = ' '.join(f'"{arg}"' if ' ' in arg else arg for arg in orig_args)
        
        # Use the venv python executable
        venv_python = os.path.join(os.path.dirname(__file__), 'venv', 'Scripts', 'python.exe')
        if os.path.exists(venv_python):
            python_exe = venv_python
            print_debug(f"Usando Python del venv: {python_exe}")
        else:
            python_exe = sys.executable
            print_debug(f"Usando Python del sistema: {python_exe}")
        
        # Create PowerShell command to run as administrator
        # Add --elevated marker to avoid recursion in child
        if args:
            arg_list = f'\"{script_path}\" {args} --elevated'
        else:
            arg_list = f'\"{script_path}\" --elevated'

        ps_command = (
            f"Start-Process -FilePath '{python_exe}' "
            f"-ArgumentList '{arg_list}' "
            f"-Verb RunAs"
        )
        
        print_debug(f"Comando PowerShell: {ps_command}")
        
        # Execute elevation WITHOUT waiting; exit current process immediately
        try:
            result = subprocess.run(
                ['powershell', '-Command', ps_command],
                capture_output=True,
                text=True,
                timeout=10
            )
        except subprocess.TimeoutExpired:
            # Even if PowerShell times out, an elevation prompt might be open; advise and exit.
            print_info("Se solicitó elevación. Si aprobaste el UAC, la nueva ventana continuará.")
            sys.exit(0)

        if result.returncode == 0:
            print_success("Sesión elevada solicitada. Cierra esta ventana si no se cierra automáticamente.")
            sys.exit(0)
        else:
            print_error(f"Error en elevación: {result.stderr.strip() or 'UAC cancelado por el usuario'}")
            print_warning("Cerrando porque se requieren permisos de administrador.")
            sys.exit(1)
            
    except subprocess.TimeoutExpired:
        print_error("Timeout en elevación de permisos")
        print_warning("Cerrando porque se requieren permisos de administrador.")
        sys.exit(1)
    except Exception as e:
        print_error(f"Error durante elevación de permisos: {e}")
        print_warning("Cerrando porque se requieren permisos de administrador.")
        sys.exit(1)

def check_environment():
    """Check Python environment and paths"""
    print_debug("Verificando entorno Python...")
    print_debug(f"Python executable: {sys.executable}")
    print_debug(f"Python version: {sys.version}")
    print_debug(f"Working directory: {os.getcwd()}")
    print_debug(f"Script path: {os.path.abspath(__file__)}")
    
    # Check if we're in venv
    if hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix):
        print_success("Ejecutándose en entorno virtual")
    else:
        print_warning("Ejecutándose en Python del sistema")
    
    # Add current directory to Python path
    current_dir = os.path.dirname(os.path.abspath(__file__))
    if current_dir not in sys.path:
        sys.path.insert(0, current_dir)
        print_debug(f"Agregado al path: {current_dir}")

if __name__ == '__main__':
    print("🚀 Python Deployer Web Interface")
    print("=" * 50)
    
    try:
        # Environment checks
        check_environment()
        
        # Dependency checks
        if not check_dependencies():
            print_error("Faltan dependencias críticas")
            input("Presiona Enter para salir...")
            sys.exit(1)
        
        # Admin privilege check (Windows only)
        if sys.platform.startswith('win'):
            check_admin_privileges()
        
        print_info("Iniciando aplicación web...")
        print_debug("Importando módulos webapp...")
        
        # Import webapp
        try:
            from webapp import main
            print_success("Módulo webapp importado correctamente")
        except Exception as e:
            print_error(f"Error importando webapp: {e}")
            traceback.print_exc()
            raise
        
        # Create application
        print_debug("Creando aplicación Pyramid...")
        try:
            app = main({})
            print_success("Aplicación creada correctamente")
            print_debug(f"Tipo de aplicación: {type(app)}")
        except Exception as e:
            print_error(f"Error creando aplicación: {e}")
            traceback.print_exc()
            raise
        
        # Import Waitress
        print_debug("Importando servidor Waitress...")
        try:
            from waitress import serve
            print_success("Waitress importado correctamente")
        except Exception as e:
            print_error(f"Error importando Waitress: {e}")
            traceback.print_exc()
            raise
        
        # Start server
        print("🌐 Iniciando servidor HTTP...")
        print(f"🚀 Dashboard disponible en: http://127.0.0.1:42069")
        print("📋 Presiona Ctrl+C para detener el servidor")
        print("=" * 50)
        # Open default browser automatically shortly after announcing the URL
        open_browser_async("http://127.0.0.1:42069", delay=2.0)
        
        try:
            serve(
                app, 
                host='127.0.0.1', 
                port=42069, 
                threads=6,
                expose_tracebacks=True,
                connection_limit=100,
                cleanup_interval=30,
                channel_timeout=120
            )
        except Exception as e:
            print_error(f"Error iniciando servidor: {e}")
            traceback.print_exc()
            raise
        
    except KeyboardInterrupt:
        print("\n🛑 Servidor detenido por el usuario")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Error crítico:")
        print(f"   {str(e)}")
        print(f"\n📋 Stack trace completo:")
        traceback.print_exc()
        print(f"\n⚠️  Presiona Enter para cerrar...")
        input()
        sys.exit(1)

