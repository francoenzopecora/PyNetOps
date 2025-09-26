"""
Python Deployer - Herramienta de deployment automatizado para proyectos .NET
Versión mejorada con mejor arquitectura, logging y validaciones
"""

import argparse
import json
import logging
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from getpass import getpass
from pathlib import Path
from typing import Dict, List, Optional, Union
import time

try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init()
    COLOR_ENABLED = True
except ImportError:
    COLOR_ENABLED = False

try:
    import paramiko
    PARAMIKO_AVAILABLE = True
except ImportError:
    PARAMIKO_AVAILABLE = False


@dataclass
class DeployConfig:
    """Configuración de deployment"""
    repo: str
    sln_file: str
    build_tool: Optional[str] = None
    branch: str = "main"
    clean_build: bool = True
    timeout: int = 300
    destino: Dict = field(default_factory=dict)
    remoto: Dict = field(default_factory=dict)
    exclude_patterns: List[str] = field(default_factory=lambda: ["*.pdb", "*.xml", "*.log"])
    
    def __post_init__(self):
        if not self.repo or not self.sln_file:
            raise ValueError("repo y sln_file son campos obligatorios")


class Logger:
    """Sistema de logging mejorado con colores"""
    
    def __init__(self, name: str = "PyDeployer", log_file: Optional[str] = None):
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)
        
        # Formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(logging.INFO)
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)
        
        # File handler
        if log_file:
            file_handler = logging.FileHandler(log_file, encoding='utf-8')
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(formatter)
            self.logger.addHandler(file_handler)
    
    def info(self, msg: str, color: str = Fore.CYAN):
        self._print_colored(msg, color)
        self.logger.info(msg)
    
    def success(self, msg: str):
        self._print_colored(msg, Fore.GREEN)
        self.logger.info(msg)
    
    def warning(self, msg: str):
        self._print_colored(msg, Fore.YELLOW)
        self.logger.warning(msg)
    
    def error(self, msg: str):
        self._print_colored(msg, Fore.RED)
        self.logger.error(msg)
    
    def debug(self, msg: str):
        self.logger.debug(msg)
    
    def _print_colored(self, msg: str, color: str):
        if COLOR_ENABLED:
            print(f"{color}{msg}{Style.RESET_ALL}")
        else:
            print(msg)




class GitManager:
    def __init__(self, logger=None):
        self.logger = logger or logging.getLogger(__name__)

    def get_default_branch(self, repo_url):
        """Detecta el branch por defecto desde la API de GitHub."""
        try:
            if repo_url.startswith("https://github.com/"):
                parts = repo_url.rstrip(".git").split("/")
                owner, repo = parts[-2], parts[-1]
                api_url = f"https://api.github.com/repos/{owner}/{repo}"
                r = requests.get(api_url, timeout=10)
                if r.status_code == 200:
                    return r.json().get("default_branch", "main")
        except Exception as e:
            self.logger.warning(f"⚠️ No se pudo obtener el branch por defecto: {e}")
        return "main"

    def clone_repo(self, repo_url, branch, dest_dir):
        """
        Clona un repositorio Git en una carpeta destino.
        - Corrige si los parámetros están invertidos.
        - Si no hay branch, detecta el branch por defecto.
        """
        # Autocorrección de parámetros
        if os.path.exists(branch) and not os.path.exists(dest_dir):
            self.logger.warning(f"⚠️ Detectado posible intercambio de parámetros: '{branch}' es ruta.")
            branch, dest_dir = dest_dir, branch

        # Si no se especifica rama o parece inválida, obtener por defecto
        if not branch or os.path.exists(branch):
            branch = self.get_default_branch(repo_url)
            self.logger.info(f"ℹ️ Usando branch por defecto: {branch}")

        self.logger.info(f"Clonando repositorio: {repo_url} (rama: {branch}) en {dest_dir}")

        try:
            cmd = ["git", "clone", "--branch", branch, repo_url, dest_dir]
            subprocess.run(cmd, check=True)
            self.logger.info("✅ Repositorio clonado con éxito")
            return True
        except subprocess.CalledProcessError as e:
            self.logger.error(f"❌ Error al clonar: {e}")
            return False


class BuildManager:
    """Gestor de compilación .NET"""
    
    def __init__(self, logger: Logger):
        self.logger = logger
    
    def detect_build_tool(self, sln_path: str) -> str:
        """Detecta la herramienta de build más adecuada"""
        self.logger.debug(f"Detectando herramienta de build para: {sln_path}")
        
        # Verificar disponibilidad de dotnet
        try:
            subprocess.run(["dotnet", "--version"], capture_output=True, check=True)
            dotnet_available = True
        except (subprocess.CalledProcessError, FileNotFoundError):
            dotnet_available = False
        
        if not dotnet_available:
            self.logger.warning("dotnet CLI no disponible, intentando con MSBuild")
            return "msbuild"
        
        try:
            # Analizar contenido del .sln
            with open(sln_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Buscar proyectos y analizar sus tipos
            sln_dir = Path(sln_path).parent
            modern_project = False
            
            for line in content.splitlines():
                if '.csproj"' in line:
                    # Extraer ruta del proyecto
                    parts = line.split('=')
                    if len(parts) > 1:
                        proj_path = parts[-1].strip().split(',')[0].replace('"', '').strip()
                        proj_full = sln_dir / proj_path
                        
                        if proj_full.exists():
                            with open(proj_full, 'r', encoding='utf-8') as pf:
                                proj_content = pf.read()
                                if '<TargetFramework>' in proj_content or 'Sdk="Microsoft.NET.Sdk' in proj_content:
                                    modern_project = True
                                    break
            
            return "dotnet" if modern_project else "msbuild"
            
        except Exception as e:
            self.logger.debug(f"Error detectando build tool: {e}")
            return "dotnet"  # Default seguro
    
    def build_solution(self, sln_path: str, build_tool: str, clean: bool = True) -> bool:
        """Compila la solución"""
        self.logger.info(f"Compilando con {build_tool}: {Path(sln_path).name}")
        
        try:
            # Clean si es necesario
            if clean:
                self._clean_solution(sln_path, build_tool)
            
            # Build command
            if build_tool == "dotnet":
                cmd = ["dotnet", "build", sln_path, "-c", "Release", "--no-restore"]
                # Restore primero
                restore_cmd = ["dotnet", "restore", sln_path]
                self.logger.info("Restaurando paquetes NuGet...")
                restore_result = subprocess.run(restore_cmd, capture_output=True, text=True, timeout=120)
                if restore_result.returncode != 0:
                    self.logger.warning(f"Advertencia en restore: {restore_result.stderr}")
            else:
                cmd = ["msbuild", sln_path, "/p:Configuration=Release", "/p:Platform=Any CPU"]
            
            self.logger.debug(f"Ejecutando: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            
            if result.returncode != 0:
                self.logger.error(f"Error en compilación:\n{result.stderr}")
                self.logger.debug(f"Stdout: {result.stdout}")
                return False
            
            self.logger.success("Compilación exitosa")
            return True
            
        except subprocess.TimeoutExpired:
            self.logger.error("Timeout en compilación")
            return False
        except Exception as e:
            self.logger.error(f"Error inesperado en compilación: {e}")
            return False
    
    def _clean_solution(self, sln_path: str, build_tool: str):
        """Limpia la solución antes de compilar"""
        try:
            if build_tool == "dotnet":
                cmd = ["dotnet", "clean", sln_path]
            else:
                cmd = ["msbuild", sln_path, "/t:Clean"]
            
            subprocess.run(cmd, capture_output=True, timeout=60)
            self.logger.debug("Limpieza completada")
        except Exception as e:
            self.logger.debug(f"Error en limpieza: {e}")
    
    def find_output_directories(self, root_dir: str) -> List[str]:
        """Encuentra todos los directorios de salida (bin/Release)"""
        output_dirs = []
        root_path = Path(root_dir)
        
        for bin_dir in root_path.rglob("bin"):
            release_dir = bin_dir / "Release"
            if release_dir.exists() and release_dir.is_dir():
                # Verificar que contenga archivos ejecutables o DLLs
                has_binaries = any(
                    f.suffix.lower() in ['.exe', '.dll'] 
                    for f in release_dir.rglob("*") 
                    if f.is_file()
                )
                if has_binaries:
                    output_dirs.append(str(release_dir))
        
        return output_dirs


class DeployManager:
    """Gestor de deployment"""
    
    def __init__(self, logger: Logger):
        self.logger = logger
    
    def deploy_local(self, src_dirs: List[str], dst: str, exclude_patterns: List[str] = None) -> bool:
        """Deploy local con soporte para múltiples directorios fuente"""
        self.logger.info(f"Desplegando localmente en: {dst}")
        
        try:
            dst_path = Path(dst)
            dst_path.mkdir(parents=True, exist_ok=True)
            
            total_files = 0
            for src_dir in src_dirs:
                src_path = Path(src_dir)
                if not src_path.exists():
                    self.logger.warning(f"Directorio fuente no existe: {src_dir}")
                    continue
                
                files_copied = self._copy_directory(src_path, dst_path, exclude_patterns)
                total_files += files_copied
                self.logger.info(f"Copiados {files_copied} archivos de {src_path.name}")
            
            self.logger.success(f"Deploy local completado. Total: {total_files} archivos")
            return True
            
        except Exception as e:
            self.logger.error(f"Error en deploy local: {e}")
            return False
    
    def deploy_remote_ssh(self, src_dirs: List[str], config: Dict, exclude_patterns: List[str] = None) -> bool:
        """Deploy remoto usando SSH/SCP"""
        if PARAMIKO_AVAILABLE:
            return self._deploy_with_paramiko(src_dirs, config, exclude_patterns)
        else:
            return self._deploy_with_scp(src_dirs, config, exclude_patterns)
    
    def _deploy_with_paramiko(self, src_dirs: List[str], config: Dict, exclude_patterns: List[str] = None) -> bool:
        """Deploy usando paramiko (más robusto)"""
        host = config.get("host")
        user = config.get("usuario")
        password = config.get("password") or getpass(f"Contraseña para {user}@{host}: ")
        port = int(config.get("puerto", 22))
        remote_path = config.get("ruta_destino")
        
        self.logger.info(f"Conectando via SSH a {user}@{host}:{port}")
        
        try:
            # Conexión SSH
            ssh = paramiko.SSHClient()
            ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            ssh.connect(hostname=host, port=port, username=user, password=password, timeout=30)
            
            # Crear directorio remoto
            ssh.exec_command(f"mkdir -p {remote_path}")
            
            # SFTP para transferir archivos
            sftp = ssh.open_sftp()
            
            total_files = 0
            for src_dir in src_dirs:
                src_path = Path(src_dir)
                if not src_path.exists():
                    continue
                
                files_transferred = self._transfer_directory_sftp(sftp, src_path, remote_path, exclude_patterns)
                total_files += files_transferred
                self.logger.info(f"Transferidos {files_transferred} archivos de {src_path.name}")
            
            sftp.close()
            ssh.close()
            
            self.logger.success(f"Deploy remoto completado. Total: {total_files} archivos")
            return True
            
        except Exception as e:
            self.logger.error(f"Error en deploy remoto: {e}")
            return False
    
    def _deploy_with_scp(self, src_dirs: List[str], config: Dict, exclude_patterns: List[str] = None) -> bool:
        """Deploy usando scp/pscp (fallback)"""
        self.logger.warning("Usando SCP (funcionalidad limitada). Instala paramiko para mejor soporte.")
        # Implementación básica con scp...
        return False
    
    def _copy_directory(self, src: Path, dst: Path, exclude_patterns: List[str] = None) -> int:
        """Copia directorio con exclusiones"""
        exclude_patterns = exclude_patterns or []
        files_copied = 0
        
        for item in src.rglob("*"):
            if item.is_file():
                # Verificar exclusiones
                if any(item.match(pattern) for pattern in exclude_patterns):
                    continue
                
                rel_path = item.relative_to(src)
                dst_file = dst / rel_path
                dst_file.parent.mkdir(parents=True, exist_ok=True)
                
                shutil.copy2(item, dst_file)
                files_copied += 1
        
        return files_copied
    
    def _transfer_directory_sftp(self, sftp, src: Path, remote_base: str, exclude_patterns: List[str] = None) -> int:
        """Transfiere directorio via SFTP"""
        exclude_patterns = exclude_patterns or []
        files_transferred = 0
        
        for item in src.rglob("*"):
            if item.is_file():
                if any(item.match(pattern) for pattern in exclude_patterns):
                    continue
                
                rel_path = item.relative_to(src)
                remote_file = f"{remote_base.rstrip('/')}/{rel_path.as_posix()}"
                
                # Crear directorios remotos
                remote_dir = "/".join(remote_file.split("/")[:-1])
                try:
                    sftp.mkdir(remote_dir)
                except:
                    pass  # El directorio ya existe
                
                sftp.put(str(item), remote_file)
                files_transferred += 1
        
        return files_transferred


class PyDeployer:
    """Clase principal del deployer"""
    
    def __init__(self, log_file: Optional[str] = None):
        self.logger = Logger("PyDeployer", log_file)
        self.git_manager = GitManager(self.logger)
        self.build_manager = BuildManager(self.logger)
        self.deploy_manager = DeployManager(self.logger)
    
    def deploy_from_config(self, config_path: str) -> bool:
        """Ejecuta deployment desde archivo de configuración"""
        self.logger.info(f"\n{'='*60}")
        self.logger.info(f"Procesando: {config_path}")
        self.logger.info(f"{'='*60}")
        
        try:
            # Cargar configuración
            with open(config_path, 'r', encoding='utf-8') as f:
                config_data = json.load(f)
            
            config = DeployConfig(**config_data)
            
            # Directorio temporal
            temp_dir = tempfile.mkdtemp(prefix="pydeploy_")
            self.logger.debug(f"Directorio temporal: {temp_dir}")
            
            try:
                return self._execute_deployment(config, temp_dir)
            finally:
                self._cleanup_temp(temp_dir)
                
        except Exception as e:
            self.logger.error(f"Error procesando configuración: {e}")
            return False
    
    def _execute_deployment(self, config: DeployConfig, temp_dir: str) -> bool:
        """Ejecuta el proceso completo de deployment"""
        start_time = time.time()
        
        # 1. Clonar repositorio
        if not self.git_manager.clone_repo(config.repo, temp_dir, config.branch):
            return False
        
        # 2. Verificar archivo .sln
        sln_path = os.path.join(temp_dir, config.sln_file)
        if not os.path.isfile(sln_path):
            self.logger.error(f"Archivo .sln no encontrado: {config.sln_file}")
            return False
        
        # 3. Detectar/usar herramienta de build
        build_tool = config.build_tool or self.build_manager.detect_build_tool(sln_path)
        self.logger.info(f"Herramienta de build: {build_tool}")
        
        # 4. Compilar
        if not self.build_manager.build_solution(sln_path, build_tool, config.clean_build):
            return False
        
        # 5. Encontrar binarios
        output_dirs = self.build_manager.find_output_directories(temp_dir)
        if not output_dirs:
            self.logger.error("No se encontraron directorios de salida con binarios")
            return False
        
        self.logger.info(f"Encontrados {len(output_dirs)} directorios de salida")
        
        # 6. Deploy
        destino_tipo = config.destino.get("tipo", "local")
        success = False
        
        if destino_tipo == "local":
            dst = config.destino.get("ruta")
            if not dst:
                self.logger.error("No se especificó ruta de destino local")
                return False
            success = self.deploy_manager.deploy_local(output_dirs, dst, config.exclude_patterns)
            
        elif destino_tipo == "remoto":
            success = self.deploy_manager.deploy_remote_ssh(output_dirs, config.remoto, config.exclude_patterns)
        else:
            self.logger.error(f"Tipo de destino desconocido: {destino_tipo}")
            return False
        
        # Estadísticas finales
        elapsed_time = time.time() - start_time
        if success:
            self.logger.success(f"Deployment completado en {elapsed_time:.1f}s")
        else:
            self.logger.error(f"Deployment falló después de {elapsed_time:.1f}s")
        
        return success
    
    def _cleanup_temp(self, temp_dir: str):
        """Limpia directorio temporal con manejo robusto de archivos bloqueados"""
        if not os.path.exists(temp_dir):
            return
            
        try:
            # Intentar eliminar archivos de Git primero para liberar bloqueos
            git_dir = os.path.join(temp_dir, '.git')
            if os.path.exists(git_dir):
                self._cleanup_git_files(git_dir)
            
            # Pequeña pausa para permitir que el sistema libere los archivos
            time.sleep(0.5)
            
            # Intentar eliminación normal
            shutil.rmtree(temp_dir)
            self.logger.debug("Directorio temporal eliminado")
            
        except PermissionError as e:
            # Si falla por permisos, intentar con método alternativo
            self.logger.debug("Permisos denegados, intentando método alternativo...")
            try:
                self._force_remove_directory(temp_dir)
                self.logger.debug("Directorio temporal eliminado (método alternativo)")
            except FileNotFoundError:
                # El directorio ya fue eliminado, no es un error
                self.logger.debug("Directorio temporal ya eliminado")
            except Exception as e2:
                self.logger.warning(f"Error eliminando directorio temporal (método alternativo): {e2}")
        except Exception as e:
            self.logger.warning(f"Error eliminando directorio temporal: {e}")
    
    def _cleanup_git_files(self, git_dir: str):
        """Limpia archivos de Git que pueden estar bloqueados"""
        try:
            # Eliminar archivos de índice de paquetes que suelen estar bloqueados
            pack_dir = os.path.join(git_dir, 'objects', 'pack')
            if os.path.exists(pack_dir):
                for file in os.listdir(pack_dir):
                    if file.endswith('.idx') or file.endswith('.pack'):
                        try:
                            os.remove(os.path.join(pack_dir, file))
                        except:
                            pass  # Ignorar errores individuales
            
            # Eliminar archivos de índice
            index_file = os.path.join(git_dir, 'index')
            if os.path.exists(index_file):
                try:
                    os.remove(index_file)
                except:
                    pass
                    
        except Exception as e:
            self.logger.debug(f"Error limpiando archivos Git: {e}")
    
    def _force_remove_directory(self, path: str):
        """Fuerza la eliminación de un directorio usando comandos del sistema"""
        try:
            if platform.system() == "Windows":
                # En Windows, usar rmdir /s /q
                subprocess.run(['rmdir', '/s', '/q', path], 
                             capture_output=True, timeout=10)
            else:
                # En Unix/Linux, usar rm -rf
                subprocess.run(['rm', '-rf', path], 
                             capture_output=True, timeout=10)
        except Exception as e:
            self.logger.debug(f"Error en eliminación forzada: {e}")
            raise


def create_sample_config(filename: str = "sample_config.json"):
    """Crea un archivo de configuración de ejemplo"""
    sample = {
  "repo": "https://github.com/cake-build/example.git",
  "sln_file": "src/Example.sln",
  "branch": "master",
  "build_tool": "dotnet",
  "clean_build": "true",
  "timeout": 300,
  "destino": {
    "tipo": "remoto"
  },
  "remoto": {
    "usuario": "Carla",
    "host": "192.168.0.92",
    "puerto": 22,
    "ruta_destino": "C:/Users/Carla/Remote_Deploy"
  },
  "exclude_patterns": ["*.pdb", "*.xml", "appsettings.Development.json"]
}
    
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(sample, f, indent=2, ensure_ascii=False)
    
    print(f"Archivo de configuración de ejemplo creado: {filename}")


def parse_key_value_args(arg_list):
    """Parsea argumentos tipo clave=valor en cualquier orden"""
    args_dict = {}
    for arg in arg_list:
        if "=" in arg:
            k, v = arg.split("=", 1)
            args_dict[k.strip().lower()] = v.strip()
    return args_dict


def build_config_from_args(kv_args):
    """Construye un dict de configuración desde argumentos clave=valor"""
    branch = kv_args.get("branch", None)
    tipo = kv_args.get("tipo", "local").lower()

    missing = []
    if "repo" not in kv_args:
        missing.append("repo")
    if "sln" not in kv_args:
        missing.append("sln")
    if tipo == "local":
        if "ruta" not in kv_args:
            missing.append("ruta")
    elif tipo == "remoto":
        for req in ["ruta", "puerto", "host", "user"]:
            if req not in kv_args:
                missing.append(req)

    if missing:
        print("\nFALTAN ARGUMENTOS OBLIGATORIOS:", ", ".join(missing))
        print("\nEjemplo local:")
        print("  python Python_Deployer.py repo=https://github.com/cake-build/example.git "
              "sln=src/Example.sln branch=master tipo=local ruta=./deploy/cake-example")
        print("\nEjemplo remoto:")
        print("  python Python_Deployer.py repo=https://github.com/cake-build/example.git "
              "sln=src/Example.sln branch=master tipo=remoto ruta=C:/Users/Axum/Remote_Deploy "
              "puerto=22 host=192.168.0.92 user=Axum")
        sys.exit(1)

    config = {
        "repo": kv_args["repo"],
        "sln_file": kv_args["sln"],
        "branch": branch or "master",
        "clean_build": True,
        "timeout": 300,
        "destino": {"tipo": tipo},
        "exclude_patterns": ["*.pdb", "*.xml", "*.log", "bin/*", "obj/*"]
    }

    if tipo == "local":
        config["destino"]["ruta"] = kv_args["ruta"]
    else:
        config["remoto"] = {
            "usuario": kv_args["user"],
            "host": kv_args["host"],
            "puerto": int(kv_args["puerto"]),
            "ruta_destino": kv_args["ruta"]
        }
    if "password" in kv_args:
        config["remoto"]["password"] = kv_args["password"]
    return config


def main():
    parser = argparse.ArgumentParser(
        description="Python Deployer - Herramienta de deployment automatizado para .NET",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Ejemplos de uso:

  # Usando archivo(s) JSON
  python Python_Deployer.py config.json
  python Python_Deployer.py config1.json config2.json --log deployment.log

  # Crear archivo de configuración de ejemplo
  python Python_Deployer.py --create-sample

  # Usando argumentos directos (deploy local)
  python Python_Deployer.py repo=https://github.com/cake-build/example.git \\
                            sln=src/Example.sln \\
                            tipo=local \\
                            ruta=./deploy/cake-example

  # Usando argumentos directos (deploy remoto)
  python Python_Deployer.py repo=https://github.com/cake-build/example.git \\
                            sln=src/Example.sln \\
                            tipo=remoto \\
                            ruta=C:/Users/Carla/Remote_Deploy \\
                            puerto=22 \\
                            host=192.168.0.92 \\
                            user=Carla

Notas:
  - Los argumentos pueden ir en cualquier orden.
  - 'branch' y 'tipo' son opcionales:
        * Si no se especifica branch → intenta con 'master' y luego 'main'.
        * Si no se especifica tipo   → se asume 'local'.
"""
    )

    parser.add_argument("inputs", nargs="+",
                        help="Archivos de configuración JSON o argumentos clave=valor")
    parser.add_argument("--log", help="Archivo de log (opcional)")
    parser.add_argument("--create-sample", action="store_true", help="Crear archivo de configuración de ejemplo")
    args = parser.parse_args()

    if args.create_sample:
        create_sample_config()
        return 0

    deployer = PyDeployer(args.log)
    success_count = 0
    total_count = 0

    if all("=" not in inp for inp in args.inputs):
        total_count = len(args.inputs)
        for config_path in args.inputs:
            if not os.path.isfile(config_path):
                deployer.logger.error(f"Archivo no encontrado: {config_path}")
                continue
            if deployer.deploy_from_config(config_path):
                success_count += 1
    else:
        kv_args = parse_key_value_args(args.inputs)
        config = build_config_from_args(kv_args)

        if kv_args.get("branch") is None:
            if not deployer.git_manager.clone_repo(config["repo"], tempfile.mkdtemp(), "master"):
                deployer.logger.warning("No se encontró rama 'master', probando con 'main'")
                config["branch"] = "main"

        temp_config_file = tempfile.mktemp(suffix=".json")
        with open(temp_config_file, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)

        total_count = 1
        if deployer.deploy_from_config(temp_config_file):
            success_count += 1

    deployer.logger.info(f"\n{'=' * 60}")
    deployer.logger.info(f"RESUMEN: {success_count}/{total_count} deployments exitosos")
    deployer.logger.info(f"{'=' * 60}")

    return 0 if success_count == total_count else 1

if __name__ == "__main__":
    sys.exit(main())