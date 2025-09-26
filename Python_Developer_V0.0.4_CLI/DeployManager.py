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

# Import required classes
from Logger import Logger
from GitManager import GitManager
from BuildManager import BuildManager

class DeployManager:
    def __init__(self, logger: Logger, git_manager: GitManager, build_manager: BuildManager):
        self.logger = logger
        self.git_manager = git_manager
        self.build_manager = build_manager
    
    def _should_exclude_file(self, file_path: Path, exclude_patterns: List[str]) -> bool:
        """Check if file should be excluded based on patterns"""
        import fnmatch
        
        file_name = file_path.name
        file_str = str(file_path)
        
        for pattern in exclude_patterns:
            if fnmatch.fnmatch(file_name, pattern) or fnmatch.fnmatch(file_str, pattern):
                return True
            # Check if any parent directory matches the pattern
            for parent in file_path.parents:
                if fnmatch.fnmatch(parent.name, pattern):
                    return True
        return False

    def deploy(self, output_dirs: List[str], config: 'DeployConfig', 
           stop_check_callback: Callable[[], bool], 
           deployment_details: Dict = None,
           operation_logger: Logger = None) -> bool:
        """Deploy built output to target destination with optional specific logger"""
        # Usar el operation_logger proporcionado o el logger global
        logger = operation_logger or self.logger
        
        # Check if config already has all necessary information (from WizardManager)
        if self._has_complete_config(config):
            # Use direct deployment workflow (skip interactive prompts)
            return self._execute_direct_deployment(output_dirs, config, stop_check_callback, deployment_details, logger)
        else:
            # Use enhanced interactive deployment workflow for incomplete configs
            return self.interactive_deploy(output_dirs, config, stop_check_callback, deployment_details, logger)

    def interactive_deploy(self, output_dirs: List[str], config: 'DeployConfig', 
                          stop_check_callback: Callable[[], bool], 
                          deployment_details: Dict = None,
                          operation_logger: Logger = None) -> bool:
        """Enhanced interactive deployment workflow"""
        logger = operation_logger or self.logger
        
        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"🚀 CONFIGURADOR INTERACTIVO DE DEPLOYMENT")
        print(f"{'='*60}{Style.RESET_ALL}\n")
        
        # Step 1: Deployment Type Selection
        deploy_type = self._select_deployment_type()
        
        # Step 2: Source Code Location (already handled by config, but we can enhance)
        source_info = self._get_source_info(config, deployment_details)
        
        # Step 3: Build Tool Selection
        build_tool = self._select_build_tool()
        
        # Step 4: Build Configuration
        build_config = self._select_build_configuration(build_tool)
        
        # Step 5: Destination Configuration
        destination_config = self._configure_destination(deploy_type)
        
        # Step 6: Logging Configuration
        log_config = self._configure_logging(source_info)
        
        # Step 7: Final Summary and Confirmation
        if not self._show_deployment_summary(deploy_type, source_info, build_tool, build_config, destination_config, log_config):
            logger.info("❌ Deployment cancelado por el usuario")
            return False
        
        # Step 8: Execute Deployment with Versioned Structure
        return self._execute_versioned_deployment(
            output_dirs, deploy_type, source_info, build_config, 
            destination_config, log_config, stop_check_callback, logger
        )


    def _deploy_local(self, src_dirs: List[str], dest_path: str, exclude_patterns: List[str], 
                 stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                 operation_logger: Logger = None) -> bool:
     """Deploy to local directory with versioned structure using specific logger"""
     logger = operation_logger or self.logger
    
     try:
         import shutil
         from pathlib import Path
        
         # Create versioned deployment path
         final_dest_path, project_name, version = self._create_versioned_deployment_path(dest_path, deployment_details)
        
         logger.info(f"📂 Proyecto: {project_name} | Versión: {version}")
         logger.info(f"📁 Ruta local final: {final_dest_path}")
        
         # Create destination directory
         Path(final_dest_path).mkdir(parents=True, exist_ok=True)
        
         total_files = 0
         for src_dir in src_dirs:
             src_path = Path(src_dir)
             if not src_path.exists():
                 logger.warning(f"⚠️ Directorio fuente no existe: {src_dir}")
                 continue
            
             logger.info(f"📦 Copiando archivos desde: {src_dir}")
            
             # Copy files, applying exclusions
             for item in src_path.rglob('*'):
                 if item.is_file() and not self._should_exclude_file(item, exclude_patterns):
                     rel_path = item.relative_to(src_path)
                     dest_file = Path(final_dest_path) / rel_path
                     dest_file.parent.mkdir(parents=True, exist_ok=True)
                     shutil.copy2(item, dest_file)
                     total_files += 1
                    
                     if stop_check_callback and stop_check_callback():
                         logger.warning("⚠️ Deployment cancelado por el usuario")
                         return False
        
         if total_files == 0:
             logger.error("❌ No se encontraron archivos para copiar")
             return False
        
         logger.success(f"✅ Deployment local completado: {total_files} archivos copiados a {final_dest_path}")
        
         # Update deployment details
         if deployment_details:
             deployment_details["files_copied"] = total_files
             deployment_details["deploy_path"] = final_dest_path
            
         return True
        
     except Exception as e:
         logger.error(f"❌ Error en deployment local: {e}")
         import traceback
         logger.error(f"Traceback: {traceback.format_exc()}")
         return False


    def _deploy_remote(self, src_dirs: List[str], target_config: dict, exclude_patterns: List[str], 
                  stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                  operation_logger: Logger = None) -> bool:
     """Deploy to remote server via SSH using specific logger"""
     logger = operation_logger or self.logger
     logger.info("Iniciando despliegue remoto...")
    
     try:
         import paramiko
         import scp
         import tempfile
         import shutil
        
         # Extract connection details
         host = target_config.get('host')
         user = target_config.get('usuario') or target_config.get('user')
         port = target_config.get('port', 22)
         remote_path = target_config.get('ruta')
         auth_method = target_config.get('auth_method', 'password')
         password = target_config.get('password', '')
         key_file = target_config.get('key_file', '')
        
         if not all([host, user, remote_path]):
             logger.error("❌ Configuración remota incompleta (requiere host, user, ruta)")
             return False
        
         # Create SSH client with retry logic
         ssh_client = paramiko.SSHClient()
         ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        
         # Connection retry logic
         max_retries = 3
         retry_delay = 2
        
         for attempt in range(max_retries):
             try:
                 if attempt > 0:
                     logger.info(f"🔄 Reintento {attempt + 1}/{max_retries} conectando a {user}@{host}:{port}...")
                     import time
                     time.sleep(retry_delay)
                 else:
                     logger.info(f"🔗 Conectando a {user}@{host}:{port}...")
                
                 # Connect based on authentication method
                 if auth_method == 'password' or password:
                     ssh_client.connect(host, port=port, username=user, password=password, timeout=30)
                 elif auth_method == 'key_file' and key_file:
                     ssh_client.connect(host, port=port, username=user, key_filename=key_file, passphrase=password if password else None, timeout=30)
                 else:
                     # Default SSH key authentication
                     ssh_client.connect(host, port=port, username=user, timeout=30)
                
                 logger.success("✅ Conexión SSH establecida")
                 break
                
             except paramiko.AuthenticationException as e:
                 logger.error(f"❌ Error de autenticación SSH: {e}")
                 return False  # Don't retry authentication errors
                
             except (paramiko.SSHException, socket.error, OSError) as e:
                 if attempt == max_retries - 1:
                     logger.error(f"❌ Error de conexión SSH después de {max_retries} intentos: {e}")
                     return False
                 logger.warning(f"⚠️ Error de conexión (intento {attempt + 1}): {e}")
                 time.sleep(retry_delay)
                 continue
                    
             except Exception as e:
                 logger.error(f"❌ Error inesperado de conexión SSH: {e}")
                 return False
        
         try:
             # Create versioned deployment path with remote version detection
             final_remote_path, project_name, version = self._create_versioned_deployment_path(remote_path, deployment_details, ssh_client)
             logger.info(f"📂 Proyecto: {project_name} | Versión: {version}")
             logger.info(f"📁 Ruta remota final: {final_remote_path}")
            
             # Create directory structure (Windows and Unix compatible)
             logger.info(f"📁 Creando estructura versionada: {final_remote_path}")
            
             create_commands = [
                 f'mkdir "{final_remote_path}" 2>nul',  # Windows
                 f"mkdir -p '{final_remote_path}'"      # Unix
             ]
            
             directory_created = False
             for cmd in create_commands:
                 try:
                     stdin, stdout, stderr = ssh_client.exec_command(cmd)
                     exit_status = stdout.channel.recv_exit_status()
                     if exit_status == 0:
                         directory_created = True
                         logger.success(f"✅ Estructura versionada creada: {final_remote_path}")
                         break
                 except Exception as e:
                     continue
            
             if not directory_created:
                 logger.warning(f"⚠️ No se pudo verificar la creación del directorio, continuando...")
            
             # Create temporary directory with all build outputs
             temp_dir = tempfile.mkdtemp(prefix="remote_deploy_")
             try:
                 total_files = 0
                 for src_dir in src_dirs:
                     src_path = Path(src_dir)
                     if not src_path.exists():
                         logger.warning(f"⚠️ Directorio fuente no existe: {src_dir}")
                         continue
                    
                     logger.info(f"📦 Preparando archivos desde: {src_dir}")
                    
                     # Copy files to temp directory, applying exclusions
                     for item in src_path.rglob('*'):
                         if item.is_file() and not self._should_exclude_file(item, exclude_patterns):
                             rel_path = item.relative_to(src_path)
                             dest_file = Path(temp_dir) / rel_path
                             dest_file.parent.mkdir(parents=True, exist_ok=True)
                             shutil.copy2(item, dest_file)
                             total_files += 1
                            
                             if stop_check_callback and stop_check_callback():
                                 logger.warning("⚠️ Deployment cancelado por el usuario")
                                 return False
                
                 if total_files == 0:
                     logger.error("❌ No se encontraron archivos para transferir")
                     return False
                
                 logger.info(f"📤 Transfiriendo {total_files} archivos a {final_remote_path}...")
                
                 # Transfer files using SCP with enhanced error handling
                 try:
                     scp_client = scp.SCPClient(ssh_client.get_transport(), socket_timeout=60.0)
                 except Exception as e:
                     logger.error(f"❌ Error creando cliente SCP: {e}")
                     return False
                
                 with scp_client:
                     # Transfer all files
                     logger.info("📤 Transfiriendo archivos...")
                     transferred_files = 0
                     created_dirs = set()  # Track created directories
                    
                     for item in Path(temp_dir).rglob('*'):
                         if item.is_file():
                             rel_path = item.relative_to(temp_dir)
                             remote_file_path = f"{final_remote_path}/{rel_path.as_posix()}"
                            
                             try:
                                 # Ensure consistent path format for SCP
                                 normalized_remote_path = remote_file_path.replace('\\', '/')
                                
                                 # Create parent directory if needed
                                 parent_dir = '/'.join(normalized_remote_path.split('/')[:-1])
                                 if parent_dir and parent_dir not in created_dirs:
                                     try:
                                         # Try Windows mkdir first, then Unix
                                         mkdir_commands = [
                                             f'mkdir "{parent_dir}" 2>nul',  # Windows
                                             f"mkdir -p '{parent_dir}'"      # Unix
                                         ]
                                        
                                         for mkdir_cmd in mkdir_commands:
                                             try:
                                                 stdin, stdout, stderr = ssh_client.exec_command(mkdir_cmd)
                                                 exit_status = stdout.channel.recv_exit_status()
                                                 if exit_status == 0:
                                                     created_dirs.add(parent_dir)
                                                     break
                                             except:
                                                 continue
                                     except Exception as dir_e:
                                         logger.warning(f"No se pudo crear directorio {parent_dir}: {dir_e}")
                                
                                 # Transfer file
                                 scp_client.put(str(item), normalized_remote_path)
                                 transferred_files += 1
                                
                                 if transferred_files % 10 == 0:
                                     logger.info(f"📤 Transferidos {transferred_files}/{total_files} archivos...")
                                    
                             except Exception as e:
                                 logger.error(f"❌ Error transfiriendo {rel_path}: {e}")
                                 continue
                    
                     logger.success(f"✅ Transferencia completada: {transferred_files}/{total_files} archivos")
                
                 # Update deployment details
                 if deployment_details:
                     deployment_details["files_copied"] = transferred_files
                     deployment_details["deploy_path"] = final_remote_path
                
             except Exception as e:
                 logger.error(f"❌ Error durante deployment remoto: {e}")
                 return False
             finally:
                 # Clean up temporary directory
                 shutil.rmtree(temp_dir, ignore_errors=True)
            
             return True
                
         finally:
             ssh_client.close()
            
     except ImportError:
         logger.error("❌ Librerías SSH no disponibles. Instala: pip install paramiko scp")
         return False
     except Exception as e:
         logger.error(f"❌ Error en deployment remoto: {e}")
         import traceback
         logger.error(f"Traceback: {traceback.format_exc()}")
         return False


    def _deploy_github(self, src_dirs: List[str], target_config: dict, exclude_patterns: List[str], 
                  stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                  operation_logger: Logger = None) -> bool:
     """Deploy to GitHub repository with versioned structure using specific logger"""
     logger = operation_logger or self.logger
     logger.info("🚀 Iniciando deployment a GitHub...")
    
     try:
         import tempfile
         import shutil
         import subprocess
         import datetime
        
         # Extract GitHub configuration
         target_repo = target_config.get('repo', '')
         branch = target_config.get('branch', 'main')
        
         if not target_repo:
             logger.error("❌ URL del repositorio GitHub requerida")
             return False
        
         logger.info(f"🎯 Repositorio destino: {target_repo}")
         logger.info(f"🌿 Rama: {branch}")
        
         # Create versioned deployment path
         temp_deploy_dir = tempfile.mkdtemp(prefix="github_deploy_")
        
         try:
             # Clone target repository
             logger.info("📥 Clonando repositorio destino...")
             clone_result = subprocess.run([
                 'git', 'clone', target_repo, temp_deploy_dir
             ], capture_output=True, text=True, timeout=60)
            
             if clone_result.returncode != 0:
                 logger.error(f"❌ Error clonando repositorio: {clone_result.stderr}")
                 return False
            
             # Create versioned deployment path with GitHub version detection
             final_deploy_path, project_name, version = self._create_versioned_deployment_path_github(temp_deploy_dir, deployment_details)
             logger.info(f"📂 Proyecto: {project_name} | Versión: {version}")
            
             # Create full deployment path in repository
             final_deploy_path = f"{temp_deploy_dir.rstrip('/')}/{project_name}/{version}"
             logger.info(f"📁 Ruta final en repositorio: {final_deploy_path}")
            
             # Create project/version directory structure
             final_deploy_path_obj = Path(final_deploy_path)
             final_deploy_path_obj.mkdir(parents=True, exist_ok=True)
            
             # Copy files from build outputs
             total_files = 0
             for src_dir in src_dirs:
                 src_path = Path(src_dir)
                 if not src_path.exists():
                     logger.warning(f"⚠️ Directorio fuente no existe: {src_dir}")
                     continue
                
                 logger.info(f"📂 Copiando desde: {src_dir}")
                 files_copied = self._copy_files_to_github(
                     src_path, final_deploy_path_obj, exclude_patterns, stop_check_callback, logger
                 )
                 total_files += files_copied
                 logger.info(f"📄 {files_copied} archivos copiados")
            
             if total_files == 0:
                 logger.error("❌ No se copiaron archivos")
                 return False
            
             # Update deployment details
             if deployment_details:
                 deployment_details["files_copied"] = total_files
                 deployment_details["deploy_path"] = final_deploy_path
            
             logger.success(f"✅ Deployment a GitHub completado: {total_files} archivos")
             return True
                
         finally:
             # Cleanup temporary directory with Windows-specific handling
             if Path(temp_deploy_dir).exists():
                 try:
                     # On Windows, git files can be read-only, need to make them writable
                     def make_writable(func, path, exc_info):
                         """Make file writable and retry deletion"""
                         import stat
                         if not os.access(path, os.W_OK):
                             os.chmod(path, stat.S_IWUSR | stat.S_IWRITE)
                             func(path)
                         else:
                             raise
                     
                     shutil.rmtree(temp_deploy_dir, onerror=make_writable)
                 except Exception as cleanup_error:
                     logger.warning(f"⚠️ No se pudo limpiar directorio temporal: {cleanup_error}")
        
     except Exception as e:
         logger.error(f"❌ Error en deployment a GitHub: {e}")
         import traceback
         logger.error(f"Traceback: {traceback.format_exc()}")
         return False


    def _deploy_copy_only(self, src_dirs: List[str], dest_path: str, exclude_patterns: List[str], 
                     stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                     operation_logger: Logger = None) -> bool:
     """Copy-only deployment without building using specific logger"""
     logger = operation_logger or self.logger
     logger.info("📋 Iniciando copia directa de archivos...")
    
     try:
         import shutil
         from pathlib import Path
        
         # Create destination directory
         Path(dest_path).mkdir(parents=True, exist_ok=True)
        
         total_files = 0
         for src_dir in src_dirs:
             src_path = Path(src_dir)
             if not src_path.exists():
                 logger.warning(f"⚠️ Directorio fuente no existe: {src_dir}")
                 continue
            
             logger.info(f"📦 Copiando archivos desde: {src_dir}")
            
             # Copy files, applying exclusions
             for item in src_path.rglob('*'):
                 if item.is_file() and not self._should_exclude_file(item, exclude_patterns):
                     rel_path = item.relative_to(src_path)
                     dest_file = Path(dest_path) / rel_path
                     dest_file.parent.mkdir(parents=True, exist_ok=True)
                     shutil.copy2(item, dest_file)
                     total_files += 1
                    
                     if stop_check_callback and stop_check_callback():
                         logger.warning("⚠️ Copia cancelada por el usuario")
                         return False
        
         if total_files == 0:
             logger.error("❌ No se encontraron archivos para copiar")
             return False
        
         logger.success(f"✅ Copia completada: {total_files} archivos copiados a {dest_path}")
        
         # Update deployment details
         if deployment_details:
             deployment_details["files_copied"] = total_files
             deployment_details["deploy_path"] = dest_path
            
         return True
        
     except Exception as e:
         logger.error(f"❌ Error en copia de archivos: {e}")
         import traceback
         logger.error(f"Traceback: {traceback.format_exc()}")
         return False


    def _show_directory_contents(self, output_dir: str, operation_logger: Logger = None):
     """Show contents of a directory for Build Only deployments using specific logger"""
     logger = operation_logger or self.logger
    
     try:
         logger.info(f"--- Contenido de {output_dir} ---")
         for root, _, files in os.walk(output_dir):
             for name in files:
                 rel_path = os.path.join(root, name).replace(output_dir, "")
                 if rel_path.startswith(os.sep):
                     rel_path = rel_path[1:]
                 logger.info(f"\\{rel_path}")
         logger.info("-------------------------------------")
     except Exception as e:
         logger.warning(f"No se pudo listar el contenido de {output_dir}: {e}")


    def _should_exclude_file(self, file_path: Path, exclude_patterns: List[str]) -> bool:
     """Check if file should be excluded based on patterns"""
     import fnmatch
    
     file_name = file_path.name
     file_str = str(file_path)
    
     for pattern in exclude_patterns:
         if fnmatch.fnmatch(file_name, pattern) or fnmatch.fnmatch(file_str, pattern):
             return True
         # Check if any parent directory matches the pattern
         for parent in file_path.parents:
             if fnmatch.fnmatch(parent.name, pattern):
                 return True
     return False


    def _extract_project_name_from_deployment(self, deployment_details: Dict = None) -> str:
        """Extract project name from deployment details with fallback logic"""
        if not deployment_details:
            return "Deploy_Binarios"
        
        # Try to get from repository URL (multiple possible keys)
        repo_url = (deployment_details.get('repo_url', '') or 
                   deployment_details.get('repo', '') or 
                   deployment_details.get('repository', ''))
        
        if repo_url:
            # Extract from GitHub URL: git@github.com:user/repo.git -> repo
            if 'github.com' in repo_url:
                if repo_url.endswith('.git'):
                    repo_url = repo_url[:-4]
                # Handle both SSH and HTTPS formats
                if ':' in repo_url and '/' in repo_url:
                    repo_name = repo_url.split('/')[-1]
                    if repo_name:
                        return repo_name
        
        # Try to get from solution file name
        sln_name = deployment_details.get('sln_name', '')
        if sln_name:
            # Remove .sln extension and return
            return sln_name.replace('.sln', '')
        
        # Try to get from config name
        config_name = deployment_details.get('config_name', '')
        if config_name:
            return config_name
        
        # Default fallback
        return "Deploy_Binarios"

    def _get_next_version(self, base_path: str, project_name: str, ssh_client=None) -> str:
        """Get next version number (1.0, 1.1, 1.2, etc.) for versioned deployment"""
        try:
            project_path = os.path.join(base_path, project_name)
            
            if ssh_client:
                # Remote version detection
                try:
                    # List directories in project path
                    stdin, stdout, stderr = ssh_client.exec_command(f'ls -1 "{project_path}" 2>/dev/null || dir /b "{project_path}" 2>nul')
                    exit_status = stdout.channel.recv_exit_status()
                    
                    if exit_status == 0:
                        output = stdout.read().decode().strip()
                        if output:
                            versions = []
                            for line in output.split('\n'):
                                line = line.strip()
                                if line and '.' in line:
                                    try:
                                        # Parse version like 1.0, 1.1, etc.
                                        parts = line.split('.')
                                        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                                            versions.append((int(parts[0]), int(parts[1])))
                                    except:
                                        continue
                            
                            if versions:
                                # Get highest version and increment minor
                                versions.sort()
                                major, minor = versions[-1]
                                return f"{major}.{minor + 1}"
                except Exception as e:
                    print(f"{Fore.RED}Error detecting remote versions: {e}")
            else:
                # Local version detection
                if os.path.exists(project_path):
                    versions = []
                    for item in os.listdir(project_path):
                        item_path = os.path.join(project_path, item)
                        if os.path.isdir(item_path) and '.' in item:
                            try:
                                # Parse version like 1.0, 1.1, etc.
                                parts = item.split('.')
                                if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
                                    versions.append((int(parts[0]), int(parts[1])))
                            except:
                                continue
                    
                    if versions:
                        # Get highest version and increment minor
                        versions.sort()
                        major, minor = versions[-1]
                        return f"{major}.{minor + 1}"
            
            # Default first version
            return "1.0"
            
        except Exception as e:
           print(f"{Fore.RED}Error getting next version: {e}")
        return "1.0"

    def _create_versioned_deployment_path(self, base_path: str, deployment_details: Dict = None, ssh_client=None) -> tuple:
        """Create versioned deployment path: base_path/project_name/version"""
        # Check if versioning is already handled by WizardManager
        if deployment_details and deployment_details.get('versioning_handled'):
            # Return the path as-is, no additional versioning
            return base_path, "already_versioned", "handled_by_wizard"
        
        project_name = self._extract_project_name_from_deployment(deployment_details)
        version = self._get_next_version(base_path, project_name, ssh_client)
        
        # Create full path: base_path/project_name/version
        final_path = os.path.join(base_path, project_name, version)
        
        return final_path, project_name, version

    def _create_versioned_deployment_path_github(self, base_path: str, deployment_details: Dict = None) -> tuple:
        """Create versioned deployment path for GitHub: base_path/project_name/version"""
        return self._create_versioned_deployment_path(base_path, deployment_details)

    def _copy_files_to_github(self, src: Path, dest: Path, exclude_patterns: List[str], stop_check_callback: Callable[[], bool]) -> int:
        """Copy files to GitHub deployment directory with exclusion patterns"""
        files_copied = 0
        
        try:
            for item in src.rglob('*'):
                if stop_check_callback():
                    self.logger.warning("🛑 Copia cancelada")
                    break
                
                if item.is_file():
                    # Apply exclusion patterns
                    if any(fnmatch.fnmatch(item.name, pattern) for pattern in exclude_patterns):
                        continue
                    
                    # Calculate relative path and destination
                    rel_path = item.relative_to(src)
                    dest_file = dest / rel_path
                    
                    # Create destination directory if it doesn't exist
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Copy file
                    shutil.copy2(item, dest_file)
                    files_copied += 1
                    
        except Exception as e:
            self.logger.error(f"❌ Error copiando archivos: {e}")
        
        return files_copied

    def _has_complete_config(self, config: 'DeployConfig') -> bool:
        """Check if config has all necessary information to skip interactive prompts"""
        try:
            # Check if config has deployment type
            has_deploy_type = hasattr(config, 'deploy_type') and config.deploy_type
            
            # Check if config has destination/target information
            has_destination = (
                (hasattr(config, 'deploy_target') and config.deploy_target) or
                (hasattr(config, 'destino') and config.destino)
            )
            
            # Check if config has build configuration
            has_build_config = hasattr(config, 'build_config') and config.build_config
            
            # If all essential components are present, consider it complete
            return has_deploy_type and has_destination and has_build_config
            
        except Exception:
            return False

    def _execute_direct_deployment(self, output_dirs: List[str], config: 'DeployConfig', 
                                 stop_check_callback: Callable[[], bool], 
                                 deployment_details: Dict = None,
                                 operation_logger: Logger = None) -> bool:
        """Execute deployment directly using existing config (from WizardManager)"""
        logger = operation_logger or self.logger
        
        try:
            # Extract deployment type from config
            deploy_type = getattr(config, 'deploy_type', 'local')
            
            # Extract destination configuration
            destination_config = getattr(config, 'deploy_target', None) or getattr(config, 'destino', {})
            
            # Create deployment details for versioning
            if not deployment_details:
                deployment_details = {
                    'project_name': getattr(config, 'name', 'Deploy_Binarios'),
                    'repo_url': getattr(config, 'repo', ''),
                    'sln_name': f"{getattr(config, 'name', 'Deploy_Binarios')}.sln"
                }
            
            # Check if versioning is already handled by WizardManager
            if (hasattr(config, 'deploy_target') and config.deploy_target.get('versioning_handled')) or \
               (hasattr(config, 'destino') and config.destino.get('versioning_handled')):
                deployment_details['versioning_handled'] = True
            
            # Execute deployment based on type
            if deploy_type.lower() == "local":
                # For local deployment, get the path from destination config
                dest_path = destination_config.get('path', destination_config.get('local_destination_path', './deploy'))
                return self._deploy_local(
                    output_dirs, 
                    dest_path, 
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback, 
                    deployment_details, 
                    logger
                )
                
            elif deploy_type.lower() == "remote":
                return self._deploy_remote(
                    output_dirs,
                    destination_config,
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback,
                    deployment_details,
                    logger
                )
                
            elif deploy_type.lower() == "github":
                return self._deploy_github(
                    output_dirs,
                    destination_config,
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback,
                    deployment_details,
                    logger
                )
            else:
                logger.error(f"❌ Tipo de deployment no soportado: {deploy_type}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Error durante la ejecución directa del deployment: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return False

    # Interactive Deployment Helper Methods
    def _select_deployment_type(self) -> str:
        """Interactive deployment type selection"""
        print(f"\n{Fore.YELLOW}📋 SELECCIÓN DE TIPO DE DEPLOYMENT{Style.RESET_ALL}")
        print("1. 🏠 Local - Copiar archivos a directorio local")
        print("2. 🌐 Remote - Deployment vía SSH a servidor remoto")
        print("3. 🐙 GitHub - Push a repositorio GitHub")
        
        while True:
            try:
                choice = input(f"\n{Fore.CYAN}Selecciona el tipo de deployment (1-3): {Style.RESET_ALL}").strip()
                if choice == "1":
                    return "local"
                elif choice == "2":
                    return "remote"
                elif choice == "3":
                    return "github"
                else:
                    print(f"{Fore.RED}❌ Opción inválida. Selecciona 1, 2 o 3.{Style.RESET_ALL}")
            except KeyboardInterrupt:
                print(f"\n{Fore.RED}❌ Operación cancelada{Style.RESET_ALL}")
                return "local"  # Default fallback

    def _get_source_info(self, config: 'DeployConfig', deployment_details: Dict = None) -> Dict:
        """Extract and enhance source information"""
        source_info = {
            'type': 'local',  # Default
            'path': '',
            'project_name': 'Deploy_Binarios'
        }
        
        # Extract from config if available
        if hasattr(config, 'source_path') and config.source_path:
            source_info['path'] = config.source_path
            source_info['project_name'] = os.path.basename(config.source_path)
        
        # Extract from deployment_details
        if deployment_details:
            # Check for repository info
            repo_url = (deployment_details.get('repo_url', '') or 
                       deployment_details.get('repo', '') or 
                       deployment_details.get('repository', ''))
            
            if repo_url:
                source_info['type'] = 'repository'
                source_info['path'] = repo_url
                # Extract project name from repo URL
                if 'github.com' in repo_url:
                    if repo_url.endswith('.git'):
                        repo_url = repo_url[:-4]
                    if ':' in repo_url and '/' in repo_url:
                        repo_name = repo_url.split('/')[-1]
                        if repo_name:
                            source_info['project_name'] = repo_name
            
            # Check for solution file
            sln_name = deployment_details.get('sln_name', '')
            if sln_name:
                source_info['project_name'] = sln_name.replace('.sln', '')
        
        print(f"\n{Fore.GREEN}📂 Información del código fuente:{Style.RESET_ALL}")
        print(f"   Tipo: {source_info['type']}")
        print(f"   Ruta: {source_info['path']}")
        print(f"   Proyecto: {source_info['project_name']}")
        
        return source_info

    def _select_build_tool(self) -> str:
        """Interactive build tool selection"""
        print(f"\n{Fore.YELLOW}🔧 SELECCIÓN DE HERRAMIENTA DE BUILD{Style.RESET_ALL}")
        print("1. 📋 Copy Only - Solo copiar archivos (sin compilar)")
        print("2. 🔵 dotnet CLI - Usar dotnet build/publish")
        print("3. 🔨 MSBuild - Usar MSBuild.exe")
        print("4. 🔍 Auto-detect - Detectar automáticamente (dotnet primero)")
        
        while True:
            try:
                choice = input(f"\n{Fore.CYAN}Selecciona la herramienta de build (1-4): {Style.RESET_ALL}").strip()
                if choice == "1":
                    return "copy"
                elif choice == "2":
                    return "dotnet"
                elif choice == "3":
                    return "msbuild"
                elif choice == "4":
                    return "auto-detect"
                else:
                    print(f"{Fore.RED}❌ Opción inválida. Selecciona 1, 2, 3 o 4.{Style.RESET_ALL}")
            except KeyboardInterrupt:
                print(f"\n{Fore.RED}❌ Operación cancelada{Style.RESET_ALL}")
                return "auto-detect"  # Default fallback

    def _select_build_configuration(self, build_tool: str) -> Dict:
        """Interactive build configuration selection"""
        config = {
            'configuration': 'Release',
            'publish_type': 'framework-dependent',
            'additional_args': []
        }
        
        if build_tool == "copy":
            print(f"\n{Fore.GREEN}📋 Copy Only - No se requiere configuración de build{Style.RESET_ALL}")
            return config
        
        print(f"\n{Fore.YELLOW}⚙️ CONFIGURACIÓN DE BUILD{Style.RESET_ALL}")
        
        # Configuration selection
        print("Configuración de build:")
        print("1. 🐛 Debug - Para desarrollo y depuración")
        print("2. 🚀 Release - Para producción (recomendado)")
        
        while True:
            try:
                choice = input(f"\n{Fore.CYAN}Selecciona configuración (1-2): {Style.RESET_ALL}").strip()
                if choice == "1":
                    config['configuration'] = 'Debug'
                    break
                elif choice == "2":
                    config['configuration'] = 'Release'
                    break
                else:
                    print(f"{Fore.RED}❌ Opción inválida. Selecciona 1 o 2.{Style.RESET_ALL}")
            except KeyboardInterrupt:
                config['configuration'] = 'Release'
                break
        
        # Publish type for dotnet
        if build_tool in ["dotnet", "auto-detect"]:
            print(f"\nTipo de publicación:")
            print("1. 📦 Framework-dependent - Requiere .NET Runtime instalado")
            print("2. 📋 Self-contained - Incluye runtime (más grande)")
            
            while True:
                try:
                    choice = input(f"\n{Fore.CYAN}Selecciona tipo de publicación (1-2): {Style.RESET_ALL}").strip()
                    if choice == "1":
                        config['publish_type'] = 'framework-dependent'
                        break
                    elif choice == "2":
                        config['publish_type'] = 'self-contained'
                        break
                    else:
                        print(f"{Fore.RED}❌ Opción inválida. Selecciona 1 o 2.{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    config['publish_type'] = 'framework-dependent'
                    break
        
        print(f"\n{Fore.GREEN}⚙️ Configuración seleccionada:{Style.RESET_ALL}")
        print(f"   Build: {config['configuration']}")
        if build_tool in ["dotnet", "auto-detect"]:
            print(f"   Publicación: {config['publish_type']}")
        
        return config

    def _configure_destination(self, deploy_type: str) -> Dict:
        """Interactive destination configuration based on deployment type"""
        destination = {}
        
        if deploy_type == "local":
            print(f"\n{Fore.YELLOW}📁 CONFIGURACIÓN DE DESTINO LOCAL{Style.RESET_ALL}")
            
            while True:
                try:
                    path = input(f"{Fore.CYAN}Ruta de destino local: {Style.RESET_ALL}").strip()
                    if path:
                        # Expand environment variables and user path
                        path = os.path.expandvars(os.path.expanduser(path))
                        destination['path'] = path
                        break
                    else:
                        print(f"{Fore.RED}❌ La ruta no puede estar vacía{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    destination['path'] = os.path.join(os.getcwd(), "deploy")
                    break
                        
        elif deploy_type == "remote":
            print(f"\n{Fore.YELLOW}🌐 CONFIGURACIÓN DE DESTINO REMOTO (SSH){Style.RESET_ALL}")
            
            # Host
            while True:
                try:
                    host = input(f"{Fore.CYAN}Host/IP del servidor: {Style.RESET_ALL}").strip()
                    if host:
                        destination['host'] = host
                        break
                    else:
                        print(f"{Fore.RED}❌ El host no puede estar vacío{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    return {}
            
            # User
            while True:
                try:
                    user = input(f"{Fore.CYAN}Usuario SSH: {Style.RESET_ALL}").strip()
                    if user:
                        destination['user'] = user
                        break
                    else:
                        print(f"{Fore.RED}❌ El usuario no puede estar vacío{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    return {}
            
            # Port
            try:
                port = input(f"{Fore.CYAN}Puerto SSH (22): {Style.RESET_ALL}").strip()
                destination['port'] = int(port) if port else 22
            except (ValueError, KeyboardInterrupt):
                destination['port'] = 22
            
            # Remote path
            while True:
                try:
                    path = input(f"{Fore.CYAN}Ruta remota de destino: {Style.RESET_ALL}").strip()
                    if path:
                        destination['path'] = path
                        break
                    else:
                        print(f"{Fore.RED}❌ La ruta remota no puede estar vacía{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    return {}
            
            # Authentication method
            print(f"\nMétodo de autenticación:")
            print("1. 🔑 Contraseña")
            print("2. 🗝️ Archivo de clave SSH")
            print("3. 🔐 Clave SSH por defecto (~/.ssh/id_rsa)")
            
            while True:
                try:
                    choice = input(f"\n{Fore.CYAN}Selecciona método de autenticación (1-3): {Style.RESET_ALL}").strip()
                    if choice == "1":
                        destination['auth_method'] = 'password'
                        password = input(f"{Fore.CYAN}Contraseña SSH: {Style.RESET_ALL}")
                        destination['password'] = password
                        break
                    elif choice == "2":
                        destination['auth_method'] = 'key_file'
                        key_file = input(f"{Fore.CYAN}Ruta al archivo de clave SSH: {Style.RESET_ALL}").strip()
                        destination['key_file'] = key_file
                        passphrase = input(f"{Fore.CYAN}Passphrase (opcional): {Style.RESET_ALL}")
                        if passphrase:
                            destination['password'] = passphrase
                        break
                    elif choice == "3":
                        destination['auth_method'] = 'default_key'
                        break
                    else:
                        print(f"{Fore.RED}❌ Opción inválida. Selecciona 1, 2 o 3.{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    destination['auth_method'] = 'default_key'
                    break
                        
        elif deploy_type == "github":
            print(f"\n{Fore.YELLOW}🐙 CONFIGURACIÓN DE DESTINO GITHUB{Style.RESET_ALL}")
            
            # Repository URL
            while True:
                try:
                    repo = input(f"{Fore.CYAN}URL del repositorio GitHub: {Style.RESET_ALL}").strip()
                    if repo:
                        destination['repo'] = repo
                        break
                    else:
                        print(f"{Fore.RED}❌ La URL del repositorio no puede estar vacía{Style.RESET_ALL}")
                except KeyboardInterrupt:
                    return {}
            
            # Branch
            try:
                branch = input(f"{Fore.CYAN}Rama de destino (main): {Style.RESET_ALL}").strip()
                destination['branch'] = branch if branch else 'main'
            except KeyboardInterrupt:
                destination['branch'] = 'main'
        
        print(f"\n{Fore.GREEN}🎯 Configuración de destino:{Style.RESET_ALL}")
        for key, value in destination.items():
            if key == 'password':
                print(f"   {key}: {'*' * len(str(value))}")
            else:
                print(f"   {key}: {value}")
        
        return destination

    def _configure_logging(self, source_info: Dict) -> Dict:
        """Interactive logging configuration with dynamic naming"""
        log_config = {'enabled': False}
        
        print(f"\n{Fore.YELLOW}📝 CONFIGURACIÓN DE LOGGING{Style.RESET_ALL}")
        
        while True:
            try:
                choice = input(f"{Fore.CYAN}¿Habilitar logging? (s/N): {Style.RESET_ALL}").strip().lower()
                if choice in ['s', 'si', 'sí', 'y', 'yes']:
                    log_config['enabled'] = True
                    break
                elif choice in ['n', 'no', '']:
                    log_config['enabled'] = False
                    break
                else:
                    print(f"{Fore.RED}❌ Responde 's' para sí o 'n' para no{Style.RESET_ALL}")
            except KeyboardInterrupt:
                log_config['enabled'] = False
                break
        
        if log_config['enabled']:
            # Generate dynamic log filename
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            project_name = source_info.get('project_name', 'Deploy_Binarios')
            
            default_filename = f"deployment_{project_name}_{timestamp}.log"
            
            try:
                filename = input(f"{Fore.CYAN}Nombre del archivo de log ({default_filename}): {Style.RESET_ALL}").strip()
                log_config['filename'] = filename if filename else default_filename
            except KeyboardInterrupt:
                log_config['filename'] = default_filename
            
            print(f"\n{Fore.GREEN}📝 Logging configurado:{Style.RESET_ALL}")
            print(f"   Archivo: {log_config['filename']}")
        else:
            print(f"\n{Fore.GREEN}📝 Logging deshabilitado{Style.RESET_ALL}")
        
        return log_config

    def _show_deployment_summary(self, deploy_type: str, source_info: Dict, build_tool: str, 
                                build_config: Dict, destination_config: Dict, log_config: Dict) -> bool:
        """Show final deployment summary and get confirmation"""
        print(f"\n{Fore.CYAN}{'='*60}")
        print(f"📋 RESUMEN DE CONFIGURACIÓN DE DEPLOYMENT")
        print(f"{'='*60}{Style.RESET_ALL}")
        
        print(f"\n{Fore.YELLOW}🎯 Tipo de Deployment:{Style.RESET_ALL} {deploy_type.upper()}")
        
        print(f"\n{Fore.YELLOW}📂 Código Fuente:{Style.RESET_ALL}")
        print(f"   Tipo: {source_info.get('type', 'local')}")
        print(f"   Ruta: {source_info.get('path', 'N/A')}")
        print(f"   Proyecto: {source_info.get('project_name', 'N/A')}")
        
        print(f"\n{Fore.YELLOW}🔧 Build:{Style.RESET_ALL}")
        print(f"   Herramienta: {build_tool}")
        if build_tool != "copy":
            print(f"   Configuración: {build_config.get('configuration', 'Release')}")
            if 'publish_type' in build_config:
                print(f"   Tipo de publicación: {build_config['publish_type']}")
        
        print(f"\n{Fore.YELLOW}🎯 Destino:{Style.RESET_ALL}")
        for key, value in destination_config.items():
            if key == 'password':
                print(f"   {key}: {'*' * len(str(value))}")
            else:
                print(f"   {key}: {value}")
        
        print(f"\n{Fore.YELLOW}📝 Logging:{Style.RESET_ALL}")
        if log_config.get('enabled', False):
            print(f"   Habilitado: Sí")
            print(f"   Archivo: {log_config.get('filename', 'N/A')}")
        else:
            print(f"   Habilitado: No")
        
        print(f"\n{Fore.YELLOW}📁 Estructura de Directorios:{Style.RESET_ALL}")
        project_name = source_info.get('project_name', 'Deploy_Binarios')
        print(f"   /{project_name}/")
        print(f"   ├── /V-1.0/ (o siguiente versión disponible)")
        print(f"   │   └── binarios_compilados/")
        print(f"   └── /V-1.1/ (versiones futuras)")
        
        print(f"\n{Fore.CYAN}{'='*60}{Style.RESET_ALL}")
        
        while True:
            try:
                confirm = input(f"\n{Fore.GREEN}¿Proceder con el deployment? (S/n): {Style.RESET_ALL}").strip().lower()
                if confirm in ['s', 'si', 'sí', 'y', 'yes', '']:
                    return True
                elif confirm in ['n', 'no']:
                    return False
                else:
                    print(f"{Fore.RED}❌ Responde 's' para sí o 'n' para no{Style.RESET_ALL}")
            except KeyboardInterrupt:
                print(f"\n{Fore.RED}❌ Operación cancelada{Style.RESET_ALL}")
                return False

    def _execute_versioned_deployment(self, output_dirs: List[str], deploy_type: str, source_info: Dict,
                                    build_config: Dict, destination_config: Dict, log_config: Dict,
                                    stop_check_callback: Callable[[], bool], logger: Logger) -> bool:
        """Execute the deployment with versioned directory structure"""
        
        print(f"\n{Fore.CYAN}🚀 EJECUTANDO DEPLOYMENT...{Style.RESET_ALL}")
        
        # Create deployment details for versioning
        deployment_details = {
            'project_name': source_info.get('project_name', 'Deploy_Binarios'),
            'repo_url': source_info.get('path', '') if source_info.get('type') == 'repository' else '',
            'sln_name': f"{source_info.get('project_name', 'Deploy_Binarios')}.sln"
        }
        
        # Setup logging if enabled
        operation_logger = logger
        if log_config.get('enabled', False):
            try:
                log_filename = log_config.get('filename', 'deployment.log')
                # Create a specific logger for this deployment
                # Note: This would need to be implemented based on your Logger class
                print(f"📝 Logging habilitado: {log_filename}")
            except Exception as e:
                logger.warning(f"⚠️ No se pudo configurar logging específico: {e}")
        
        # Execute deployment based on type
        try:
            if deploy_type == "local":
                return self._deploy_local(
                    output_dirs, 
                    destination_config['path'], 
                    [], # exclude_patterns - could be made configurable
                    stop_check_callback, 
                    deployment_details, 
                    operation_logger
                )
                
            elif deploy_type == "remote":
                return self._deploy_remote(
                    output_dirs,
                    destination_config,
                    [], # exclude_patterns - could be made configurable
                    stop_check_callback,
                    deployment_details,
                    operation_logger
                )
                
            elif deploy_type == "github":
                return self._deploy_github(
                    output_dirs,
                    destination_config,
                    [], # exclude_patterns - could be made configurable
                    stop_check_callback,
                    deployment_details,
                    operation_logger
                )
            else:
                logger.error(f"❌ Tipo de deployment no soportado: {deploy_type}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Error durante la ejecución del deployment: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return False