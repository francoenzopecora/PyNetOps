"""
DeployManager - Modular deployment orchestrator for Python Deployer V4
Uses specialized handlers for different deployment types with unified workflow
"""
import os
import re
import shutil
import fnmatch
from pathlib import Path
from typing import List, Dict, Callable, Optional, Any
from Logger import Logger
from GitManager import GitManager
from BuildManager import BuildManager
from IISManager import IISManager
from deployment import (
    DeploymentWorkflow, LocalDeploymentHandler, RemoteDeploymentHandler,
    GitHubDeploymentHandler, InteractiveDeploymentWizard, DeploymentContext
)


class DeployManager:
    """Modular deployment manager using specialized handlers"""
    
    def __init__(self, logger: Logger, git_manager: GitManager, build_manager: BuildManager):
        self.logger = logger
        self.git_manager = git_manager
        self.build_manager = build_manager
        
        # Initialize IIS manager
        self.iis_manager = IISManager(logger)
        
        # Initialize deployment workflow and handlers
        self.workflow = DeploymentWorkflow()
        self._register_handlers()
        
        # Initialize interactive wizard
        self.interactive_wizard = InteractiveDeploymentWizard(self.workflow)
    
    def _register_handlers(self):
        """Register all deployment handlers with the workflow"""
        # Register local deployment handler
        local_handler = LocalDeploymentHandler()
        self.workflow.register_handler(local_handler)
        
        # Register remote deployment handler
        remote_handler = RemoteDeploymentHandler()
        self.workflow.register_handler(remote_handler)
        
        # Register GitHub deployment handler
        github_handler = GitHubDeploymentHandler()
        self.workflow.register_handler(github_handler)

    def deploy(self, output_dirs: List[str], config: 'DeployConfig', 
           stop_check_callback: Callable[[], bool], 
           deployment_details: Dict = None,
           operation_logger: Logger = None) -> bool:
        """Deploy built output to target destination using modular handlers"""
        logger = operation_logger or self.logger
        
        try:
            # Check if config has complete deployment information
            if self._has_complete_config(config):
                # Execute direct deployment using workflow
                return self._execute_direct_deployment(output_dirs, config, stop_check_callback, deployment_details, logger)
            else:
                # Use interactive wizard for incomplete configs
                return self.interactive_deploy(output_dirs, config, stop_check_callback, deployment_details, logger)
                
        except Exception as e:
            logger.error(f"❌ Deployment failed: {e}")
            return False

    def interactive_deploy(self, output_dirs: List[str], config: 'DeployConfig', 
                          stop_check_callback: Callable[[], bool], 
                          deployment_details: Dict = None,
                          operation_logger: Logger = None) -> bool:
        """Interactive deployment using the wizard"""
        logger = operation_logger or self.logger
        
        try:
            return self.interactive_wizard.run_interactive_deployment(
                output_dirs, config, stop_check_callback, deployment_details, logger
            )
        except Exception as e:
            logger.error(f"❌ Interactive deployment failed: {e}")
            return False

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
        """Execute deployment directly using legacy methods with versioning"""
        logger = operation_logger or self.logger
        
        try:
            # Extract deployment type from config
            deploy_type = getattr(config, 'deploy_type', 'local')
            logger.info(f"🔄 Detected deployment type: {deploy_type}")
            
            # Extract destination configuration
            destination_config = getattr(config, 'deploy_target', None) or getattr(config, 'destino', {})
            logger.info(f"📍 Destination config: {destination_config}")
            
            # Add config reference to deployment_details for versioning
            if not deployment_details:
                deployment_details = {}
            deployment_details['config'] = config
            
            # Route to appropriate legacy method with versioning support
            if deploy_type == 'local':
                # Extract local path
                if isinstance(destination_config, dict):
                    dest_path = destination_config.get('ruta') or destination_config.get('path', './deploy')
                else:
                    dest_path = str(destination_config) if destination_config else './deploy'
                
                logger.info(f"🔄 Using versioned local deployment to: {dest_path}")
                return self._deploy_local(
                    output_dirs, dest_path, 
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback, deployment_details, logger
                )
            
            elif deploy_type in ['remote', 'remoto']:
                logger.info("🔄 Using SSH remote deployment")
                return self._deploy_remote(
                    output_dirs, destination_config,
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback, deployment_details, logger
                )
            
            elif deploy_type == 'github':
                logger.info("🔄 Using GitHub deployment")
                return self._deploy_github(
                    output_dirs, destination_config,
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback, deployment_details, logger
                )
            
            elif deploy_type == 'iis':
                logger.info("🔄 Using IIS deployment")
                return self._deploy_iis(
                    output_dirs, destination_config,
                    getattr(config, 'exclude_patterns', []),
                    stop_check_callback, deployment_details, logger
                )
            
            else:
                # Fallback to workflow for unknown types
                logger.warning(f"⚠️ Unknown deployment type '{deploy_type}', using workflow")
                context = DeploymentContext(
                    source_dirs=output_dirs,
                    target_config=destination_config,
                    exclude_patterns=getattr(config, 'exclude_patterns', []),
                    deployment_details=deployment_details,
                    stop_check_callback=stop_check_callback,
                    logger=logger
                )
                
                result = self.workflow.execute_deployment(deploy_type, context)
                return result.success
            
        except Exception as e:
            logger.error(f"❌ Direct deployment failed: {e}")
            return False

    # Legacy method compatibility - delegates to modular handlers
    def _deploy_local(self, src_dirs: List[str], dest_path: str, exclude_patterns: List[str], 
                     stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                     operation_logger: Logger = None) -> bool:
        """Legacy method with direct versioning support"""
        logger = operation_logger or self.logger
        
        try:
            # Check if we have config information for versioning
            config = deployment_details.get('config') if deployment_details else None
            
            if config and hasattr(config, 'deploy_type') and config.deploy_type == 'local':
                # Use direct versioning for local deployments (no project subfolder)
                logger.info("🔄 Using direct versioned deployment for local target")
                return self._create_versioned_deployment(
                    src_dirs, dest_path, exclude_patterns, config, 
                    deployment_details, logger
                )
            else:
                # Fallback to modular handler for non-versioned deployments
                context = DeploymentContext(
                    source_dirs=src_dirs,
                    target_config={'path': dest_path},
                    exclude_patterns=exclude_patterns,
                    deployment_details=deployment_details or {},
                    stop_check_callback=stop_check_callback,
                    logger=logger
                )
                
                # Use workflow to execute local deployment
                result = self.workflow.execute_deployment('local', context)
                return result.success
            
        except Exception as e:
            logger.error(f"❌ Local deployment failed: {e}")
            return False

    def _deploy_remote(self, src_dirs: List[str], target_config: dict, exclude_patterns: List[str], 
                      stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                      operation_logger: Logger = None) -> bool:
        """SSH remote deployment using Paramiko"""
        logger = operation_logger or self.logger
        
        try:
            # Extract SSH connection details
            host = target_config.get('host')
            port = target_config.get('puerto', 22)
            username = target_config.get('usuario')
            password = target_config.get('password')
            remote_path = target_config.get('ruta', '/tmp/deploy')
            
            if not all([host, username, password]):
                logger.error("❌ Missing SSH connection details (host, usuario, password)")
                return False
            
            logger.info(f"🔗 Connecting to SSH server: {username}@{host}:{port}")
            logger.info(f"📁 Remote destination: {remote_path}")
            
            # Import Paramiko
            try:
                import paramiko
            except ImportError:
                logger.error("❌ Paramiko not installed. Install with: pip install paramiko")
                return False
            
            # Create SSH client
            ssh_client = paramiko.SSHClient()
            ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            
            try:
                # Connect to SSH server
                ssh_client.connect(
                    hostname=host,
                    port=port,
                    username=username,
                    password=password,
                    timeout=30
                )
                logger.info("✅ SSH connection established")
                
                # Create SFTP client for file transfers
                sftp_client = ssh_client.open_sftp()
                
                # Extract project name from source repository for versioning
                config = deployment_details.get('config') if deployment_details else None
                original_config = deployment_details.get('original_config', {}) if deployment_details else {}
                source_repo = original_config.get('source_repo') or (config.repo if config else '')
                
                project_name = self._extract_project_name_from_github_url(source_repo) if source_repo else 'deployment'
                logger.info(f"📁 Project name extracted: {project_name}")
                
                # Create base remote directory
                self._create_remote_directory(sftp_client, remote_path, logger)
                
                # Get next version number by checking existing versions on remote server
                next_version = self._get_next_version_remote(sftp_client, remote_path, project_name, logger)
                logger.info(f"🔢 Next version: {next_version}")
                
                # Create versioned directory structure: remote_path/project_name/V-x.x/
                versioned_remote_path = f"{remote_path}/{project_name}/{next_version}".replace('\\', '/')
                logger.info(f"📁 Creating versioned remote directory: {versioned_remote_path}")
                self._create_remote_directory(sftp_client, versioned_remote_path, logger)
                
                # Transfer files to versioned directory
                total_files = 0
                for src_dir in src_dirs:
                    if os.path.exists(src_dir):
                        files_transferred = self._transfer_files_ssh(
                            sftp_client, src_dir, versioned_remote_path, exclude_patterns, logger
                        )
                        total_files += files_transferred
                        logger.info(f"📂 Transferred {files_transferred} files from {src_dir} to {project_name}/{next_version}")
                
                if total_files == 0:
                    logger.warning("⚠️ No files to transfer")
                    return False
                
                # Close connections
                sftp_client.close()
                ssh_client.close()
                
                logger.success(f"✅ SSH remote deployment completed: {total_files} files transferred to {username}@{host}:{versioned_remote_path}")
                return True
                
            except Exception as e:
                logger.error(f"❌ SSH connection failed: {e}")
                ssh_client.close()
                return False
            
        except Exception as e:
            logger.error(f"❌ Remote deployment failed: {e}")
            return False

    def _deploy_github(self, src_dirs: List[str], target_config: dict, exclude_patterns: List[str], 
                      stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                      operation_logger: Logger = None) -> bool:
        """GitHub deployment - Push compiled files to remote Git repository"""
        logger = operation_logger or self.logger
        
        try:
            # DEBUG: Log deployment_details content
            logger.info(f"🔍 DEBUG: deployment_details keys: {list(deployment_details.keys()) if deployment_details else 'None'}")
            if deployment_details:
                logger.info(f"🔍 DEBUG: deployment_details content: {deployment_details}")
            
            # Get remote repository configuration
            remoto_config = deployment_details.get('remoto', {}) if deployment_details else {}
            logger.info(f"🔍 DEBUG: remoto_config: {remoto_config}")
            
            repo_dest = remoto_config.get('repo_dest')
            branch_dest = remoto_config.get('branch_dest', 'main')
            
            if not repo_dest:
                logger.error("❌ No se encontró configuración de repositorio destino (remoto.repo_dest)")
                logger.error(f"❌ DEBUG: deployment_details = {deployment_details}")
                logger.error(f"❌ DEBUG: remoto_config = {remoto_config}")
                return False
            
            logger.info(f"🚀 GitHub deployment to repository: {repo_dest}")
            logger.info(f"🌿 Target branch: {branch_dest}")
            
            # Create temporary directory for Git operations
            import tempfile
            with tempfile.TemporaryDirectory(prefix='git_deploy_') as temp_git_dir:
                logger.info(f"📁 Created temporary Git directory: {temp_git_dir}")
                
                # Clone or initialize the destination repository
                if not self._setup_git_repository(temp_git_dir, repo_dest, branch_dest, logger):
                    return False
                
                # Extract project name from source repository
                config = deployment_details.get('config') if deployment_details else None
                original_config = deployment_details.get('original_config', {}) if deployment_details else {}
                source_repo = original_config.get('source_repo') or (config.repo if config else '')
                
                project_name = self._extract_project_name_from_github_url(source_repo) if source_repo else 'deployment'
                logger.info(f"📁 Project name extracted: {project_name}")
                
                # Get next version number
                next_version = self._get_next_version(temp_git_dir, project_name)
                logger.info(f"🔢 Next version: {next_version}")
                
                # Create versioned directory structure: project_name/V-x.x/
                versioned_path = Path(temp_git_dir) / project_name / next_version
                versioned_path.mkdir(parents=True, exist_ok=True)
                logger.info(f"📁 Created versioned directory: {versioned_path}")
                
                # Copy compiled files to versioned directory
                total_files = 0
                for src_dir in src_dirs:
                    if os.path.exists(src_dir):
                        files_copied = self._copy_files_to_versioned_dir(
                            src_dir, str(versioned_path), exclude_patterns, logger
                        )
                        total_files += files_copied
                        logger.info(f"📂 Copied {files_copied} files from {src_dir} to {project_name}/{next_version}")
                
                if total_files == 0:
                    logger.warning("⚠️ No files to deploy")
                    return False
                
                # Commit and push changes
                if not self._commit_and_push_changes(temp_git_dir, branch_dest, total_files, logger):
                    return False
                
                logger.success(f"✅ GitHub deployment completed: {total_files} files pushed to {repo_dest}:{branch_dest}")
                return True
            
        except Exception as e:
            logger.error(f"❌ GitHub deployment failed: {e}")
            import traceback
            logger.error(f"📋 Traceback: {traceback.format_exc()}")
            return False

    def _deploy_iis(self, src_dirs: List[str], target_config: dict, exclude_patterns: List[str], 
                   stop_check_callback: Callable[[], bool], deployment_details: Dict = None,
                   operation_logger: Logger = None) -> bool:
        """IIS deployment with versioning to C:\inetpub\wwwroot"""
        logger = operation_logger or self.logger
        
        try:
            # Extract project name from source repository
            config = deployment_details.get('config') if deployment_details else None
            original_config = deployment_details.get('original_config', {}) if deployment_details else {}
            source_repo = original_config.get('source_repo') or (config.repo if config else '')
            
            project_name = self._extract_project_name_from_github_url(source_repo) if source_repo else 'deployment'
            logger.info(f"📁 IIS Project name extracted: {project_name}")
            
            # Get IIS configuration from deployment details
            iis_site_name = original_config.get('iis_site_name', project_name)
            iis_port = original_config.get('iis_port', 8080)
            iis_version = original_config.get('iis_version', '1.0')
            
            logger.info(f"🌐 IIS Site: {iis_site_name}")
            logger.info(f"🔌 IIS Port: {iis_port}")
            logger.info(f"🔢 IIS Version: {iis_version}")
            
            # Deploy each source directory to IIS
            total_deployments = 0
            for src_dir in src_dirs:
                if os.path.exists(src_dir):
                    logger.info(f"🚀 Deploying {src_dir} to IIS...")
                    
                    # Use IISManager to deploy with versioning
                    result = self.iis_manager.deploy_to_iis(
                        project_name=project_name,
                        source_path=Path(src_dir),
                        version=iis_version
                    )
                    
                    if result.get('success', False):
                        total_deployments += 1
                        logger.info(f"✅ Successfully deployed {src_dir} to IIS")
                        logger.info(f"📁 Deployed to: {result.get('deployment_path', 'N/A')}")
                        logger.info(f"🌐 Site URL: {result.get('site_url', 'N/A')}")
                    else:
                        error_msg = result.get('error', 'Unknown error')
                        logger.error(f"❌ Failed to deploy {src_dir} to IIS: {error_msg}")
                        return False
            
            if total_deployments == 0:
                logger.warning("⚠️ No directories deployed to IIS")
                return False
            
            logger.success(f"✅ IIS deployment completed: {total_deployments} directories deployed to {project_name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ IIS deployment failed: {e}")
            import traceback
            logger.error(f"📋 Traceback: {traceback.format_exc()}")
            return False

    # Utility methods for backward compatibility
    def get_supported_deployment_types(self) -> List[str]:
        """Get list of supported deployment types"""
        return self.workflow.get_supported_types()
    
    # ===== VERSIONING SYSTEM =====
    
    def _extract_project_name(self, config: 'DeployConfig', deployment_details: Dict = None) -> str:
        """Extract project name from configuration or deployment details"""
        # Try to get from deployment details first
        if deployment_details:
            config_name = deployment_details.get('config_name', '')
            if config_name:
                return config_name
            
            # Try to extract from repository URL
            repo_url = deployment_details.get('repository_url', '')
            if repo_url:
                return self._extract_project_name_from_github_url(repo_url)
        
        # Try to get from config
        if hasattr(config, 'name') and config.name:
            return config.name
        
        # Try to get from repo URL in config
        if hasattr(config, 'repo') and config.repo:
            return self._extract_project_name_from_github_url(config.repo)
        
        # Fallback to generic name
        return "deployment"
    
    def _extract_project_name_from_github_url(self, github_url: str) -> str:
        """Extract project name from GitHub URL"""
        try:
            # Handle different GitHub URL formats
            # git@github.com:user/repo.git -> repo
            # https://github.com/user/repo.git -> repo
            # https://github.com/user/repo -> repo
            
            if '@github.com:' in github_url:
                # SSH format: git@github.com:user/repo.git
                repo_part = github_url.split('@github.com:')[1]
            elif 'github.com/' in github_url:
                # HTTPS format: https://github.com/user/repo.git
                repo_part = github_url.split('github.com/')[1]
            else:
                return "deployment"
            
            # Remove .git extension if present
            if repo_part.endswith('.git'):
                repo_part = repo_part[:-4]
            
            # Extract repository name (last part after /)
            if '/' in repo_part:
                return repo_part.split('/')[-1]
            
            return repo_part
        except Exception:
            return "deployment"
    
    def _get_next_version_remote(self, sftp_client, remote_base_path: str, project_name: str, logger: Logger) -> str:
        """Get next version number for remote deployment by checking existing versions via SFTP"""
        try:
            project_remote_path = f"{remote_base_path}/{project_name}".replace('\\', '/')
            
            # Check if project directory exists on remote server
            try:
                file_list = sftp_client.listdir(project_remote_path)
            except FileNotFoundError:
                # Project directory doesn't exist, start with V-1.0
                logger.info(f"📁 Project directory doesn't exist on remote server, starting with V-1.0")
                return "V-1.0"
            
            # Find existing version directories
            version_dirs = []
            version_pattern = re.compile(r'^V-(\d+)\.(\d+)$')
            
            for item in file_list:
                match = version_pattern.match(item)
                if match:
                    major = int(match.group(1))
                    minor = int(match.group(2))
                    version_dirs.append((major, minor, item))
            
            if not version_dirs:
                logger.info(f"📁 No version directories found on remote server, starting with V-1.0")
                return "V-1.0"
            
            # Sort versions and get the highest
            version_dirs.sort(key=lambda x: (x[0], x[1]))
            highest_major, highest_minor, _ = version_dirs[-1]
            
            # Increment minor version
            next_version = f"V-{highest_major}.{highest_minor + 1}"
            logger.info(f"📈 Found existing versions on remote server, next version: {next_version}")
            return next_version
            
        except Exception as e:
            logger.warning(f"⚠️ Error checking remote versions: {e}, defaulting to V-1.0")
            return "V-1.0"
    
    def _get_next_version(self, base_path: str, project_name: str) -> str:
        """Get next version number for deployment"""
        project_path = Path(base_path) / project_name
        
        if not project_path.exists():
            return "V-1.0"
        
        # Find existing version directories
        version_dirs = []
        for item in project_path.iterdir():
            if item.is_dir() and item.name.startswith('V-'):
                # Extract version number (e.g., V-1.2 -> 1.2)
                version_match = re.match(r'V-(\d+)\.(\d+)', item.name)
                if version_match:
                    major, minor = int(version_match.group(1)), int(version_match.group(2))
                    version_dirs.append((major, minor, item.name))
        
        if not version_dirs:
            return "V-1.0"
        
        # Sort versions and get the latest
        version_dirs.sort()
        latest_major, latest_minor, _ = version_dirs[-1]
        
        # Increment minor version
        next_version = f"V-{latest_major}.{latest_minor + 1}"
        return next_version
    
    def _get_next_version_direct(self, base_path: str) -> str:
        """Get next version number directly in base path"""
        try:
            # Ensure base path exists
            base_path_obj = Path(base_path)
            if not base_path_obj.exists():
                return "1.0"
            
            # Find existing version directories
            version_dirs = []
            for item in base_path_obj.iterdir():
                if item.is_dir():
                    # Check for version patterns: 1.0, 1.1, V-1.0, etc.
                    version_match = re.match(r'(?:V-)?(\d+)\.(\d+)', item.name)
                    if version_match:
                        major, minor = int(version_match.group(1)), int(version_match.group(2))
                        version_dirs.append((major, minor, item.name))
            
            if not version_dirs:
                return "1.0"
            
            # Sort versions and get the latest
            version_dirs.sort()
            latest_major, latest_minor, _ = version_dirs[-1]
            
            # Increment minor version
            next_version = f"{latest_major}.{latest_minor + 1}"
            return next_version
            
        except Exception as e:
            # Fallback to default version
            return "1.0"
    
    def _create_versioned_deployment_path(self, base_path: str, config: 'DeployConfig', 
                                        deployment_details: Dict = None, 
                                        operation_logger: Logger = None) -> str:
        """Create versioned deployment directory structure"""
        logger = operation_logger or self.logger
        
        # Extract project name
        project_name = self._extract_project_name(config, deployment_details)
        
        # Get next version
        next_version = self._get_next_version(base_path, project_name)
        
        # Create full versioned path
        versioned_path = Path(base_path) / project_name / next_version
        
        # Create directory structure
        try:
            versioned_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"📁 Created versioned deployment directory: {versioned_path}")
            return str(versioned_path)
        except Exception as e:
            logger.error(f"❌ Failed to create versioned directory: {e}")
            # Fallback to original path
            return base_path
    
    def _create_versioned_deployment(self, src_dirs: List[str], base_path: str, 
                                   exclude_patterns: List[str], config: 'DeployConfig',
                                   deployment_details: Dict = None, operation_logger: Logger = None) -> bool:
        """Create versioned deployment structure directly in base path"""
        logger = operation_logger or self.logger
        
        # Get next version directly in base path (no project subfolder)
        next_version = self._get_next_version_direct(base_path)
        
        # Create versioned directory structure directly in base path
        versioned_path = os.path.join(base_path, next_version)
        
        try:
            os.makedirs(versioned_path, exist_ok=True)
            logger.info(f"📁 Created versioned deployment directory: {versioned_path}")
            
            # Copy files to versioned directory
            total_files = 0
            for src_dir in src_dirs:
                if os.path.exists(src_dir):
                    files_copied = self._copy_files_with_versioning(
                        src_dir, versioned_path, exclude_patterns, logger
                    )
                    total_files += files_copied
                    logger.info(f"📂 Copied {files_copied} files from {src_dir}")
            
            logger.success(f"✅ Versioned deployment completed: {total_files} files in {versioned_path}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to create versioned deployment: {e}")
            return False
    
    def _copy_files_with_versioning(self, src_dir: str, dest_dir: str, exclude_patterns: List[str], logger: Logger) -> int:
        """Copy files from source to destination with exclusion patterns"""
        files_copied = 0
        
        try:
            src_path = Path(src_dir)
            dest_path = Path(dest_dir)
            
            # Ensure destination exists
            dest_path.mkdir(parents=True, exist_ok=True)
            
            # Copy all files and directories
            for item in src_path.rglob('*'):
                if item.is_file():
                    # Check if file should be excluded
                    relative_path = item.relative_to(src_path)
                    should_exclude = False
                    
                    for pattern in exclude_patterns:
                        if fnmatch.fnmatch(item.name, pattern) or fnmatch.fnmatch(str(relative_path), pattern):
                            should_exclude = True
                            break
                    
                    if not should_exclude:
                        # Create destination file path
                        dest_file = dest_path / relative_path
                        dest_file.parent.mkdir(parents=True, exist_ok=True)
                        
                        # Copy file
                        shutil.copy2(item, dest_file)
                        files_copied += 1
            
            return files_copied
            
        except Exception as e:
            logger.error(f"❌ Error copying files: {e}")
            return 0
    
    def _setup_git_repository(self, temp_dir: str, repo_url: str, branch: str, logger: Logger) -> bool:
        """Setup Git repository for deployment"""
        try:
            import subprocess
            
            # Clone the repository
            logger.info(f"📥 Cloning repository: {repo_url}")
            result = subprocess.run([
                'git', 'clone', '--depth', '1', '--branch', branch, repo_url, temp_dir
            ], capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0:
                logger.info(f"✅ Repository cloned successfully to branch {branch}")
                return True
            
            # If branch doesn't exist, clone main/master and create new branch
            logger.info(f"⚠️ Branch {branch} doesn't exist, trying to clone default branch")
            
            # Try cloning without specific branch
            result = subprocess.run([
                'git', 'clone', '--depth', '1', repo_url, temp_dir
            ], capture_output=True, text=True, timeout=60)
            
            if result.returncode != 0:
                logger.error(f"❌ Failed to clone repository: {result.stderr}")
                return False
            
            # Create and checkout new branch
            logger.info(f"🌿 Creating new branch: {branch}")
            subprocess.run(['git', 'checkout', '-b', branch], cwd=temp_dir, capture_output=True)
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Git setup failed: {e}")
            return False
    
    def _copy_files_to_versioned_dir(self, src_dir: str, dest_dir: str, exclude_patterns: List[str], logger: Logger) -> int:
        """Copy files to versioned directory without clearing the entire repository"""
        files_copied = 0
        
        try:
            src_path = Path(src_dir)
            dest_path = Path(dest_dir)
            
            # Ensure destination directory exists
            dest_path.mkdir(parents=True, exist_ok=True)
            
            # Clear existing files in this version directory only
            for item in dest_path.iterdir():
                if item.is_dir():
                    shutil.rmtree(item)
                else:
                    item.unlink()
            
            # Copy all files from source
            for item in src_path.rglob('*'):
                if item.is_file():
                    # Check if file should be excluded
                    relative_path = item.relative_to(src_path)
                    should_exclude = False
                    
                    for pattern in exclude_patterns:
                        if fnmatch.fnmatch(item.name, pattern) or fnmatch.fnmatch(str(relative_path), pattern):
                            should_exclude = True
                            break
                    
                    if not should_exclude:
                        # Create destination file path
                        dest_file = dest_path / relative_path
                        dest_file.parent.mkdir(parents=True, exist_ok=True)
                        
                        # Copy file
                        shutil.copy2(item, dest_file)
                        files_copied += 1
            
            return files_copied
            
        except Exception as e:
            logger.error(f"❌ Error copying files to versioned directory: {e}")
            return 0

    def _create_remote_directory(self, sftp_client, remote_path: str, logger: Logger) -> bool:
        """Create remote directory structure using SFTP"""
        try:
            # Try to create the directory (and parent directories)
            dirs_to_create = []
            current_path = remote_path
            
            # Build list of directories to create (from deepest to shallowest)
            while current_path and current_path != '/':
                try:
                    sftp_client.stat(current_path)
                    break  # Directory exists, stop here
                except FileNotFoundError:
                    dirs_to_create.append(current_path)
                    current_path = str(Path(current_path).parent)
            
            # Create directories from shallowest to deepest
            for dir_path in reversed(dirs_to_create):
                try:
                    sftp_client.mkdir(dir_path)
                    logger.info(f"📁 Created remote directory: {dir_path}")
                except Exception as e:
                    logger.warning(f"⚠️ Could not create directory {dir_path}: {e}")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Error creating remote directory: {e}")
            return False

    def _transfer_files_ssh(self, sftp_client, src_dir: str, remote_base_path: str, exclude_patterns: List[str], logger: Logger) -> int:
        """Transfer files via SFTP with exclusion patterns"""
        files_transferred = 0
        
        try:
            src_path = Path(src_dir)
            
            # Walk through all files in source directory
            for item in src_path.rglob('*'):
                if item.is_file():
                    # Check if file should be excluded
                    relative_path = item.relative_to(src_path)
                    should_exclude = False
                    
                    for pattern in exclude_patterns:
                        if fnmatch.fnmatch(item.name, pattern) or fnmatch.fnmatch(str(relative_path), pattern):
                            should_exclude = True
                            break
                    
                    if not should_exclude:
                        # Calculate remote file path
                        remote_file_path = str(Path(remote_base_path) / relative_path).replace('\\', '/')
                        
                        # Create remote parent directories if needed
                        remote_parent = str(Path(remote_file_path).parent).replace('\\', '/')
                        if remote_parent != remote_base_path:
                            self._create_remote_directory(sftp_client, remote_parent, logger)
                        
                        # Transfer file
                        try:
                            sftp_client.put(str(item), remote_file_path)
                            files_transferred += 1
                            if files_transferred % 10 == 0:  # Log every 10 files
                                logger.info(f"📤 Transferred {files_transferred} files...")
                        except Exception as e:
                            logger.warning(f"⚠️ Failed to transfer {item.name}: {e}")
            
            return files_transferred
            
        except Exception as e:
            logger.error(f"❌ Error transferring files via SSH: {e}")
            return 0

    def _copy_files_to_git_repo(self, src_dir: str, git_dir: str, exclude_patterns: List[str], logger: Logger) -> int:
        """Copy files to Git repository directory"""
        files_copied = 0
        
        try:
            src_path = Path(src_dir)
            git_path = Path(git_dir)
            
            # Clear existing files (except .git)
            for item in git_path.iterdir():
                if item.name != '.git':
                    if item.is_dir():
                        shutil.rmtree(item)
                    else:
                        item.unlink()
            
            # Copy all files from source
            for item in src_path.rglob('*'):
                if item.is_file():
                    # Check if file should be excluded
                    relative_path = item.relative_to(src_path)
                    should_exclude = False
                    
                    for pattern in exclude_patterns:
                        if fnmatch.fnmatch(item.name, pattern) or fnmatch.fnmatch(str(relative_path), pattern):
                            should_exclude = True
                            break
                    
                    if not should_exclude:
                        # Create destination file path
                        dest_file = git_path / relative_path
                        dest_file.parent.mkdir(parents=True, exist_ok=True)
                        
                        # Copy file
                        shutil.copy2(item, dest_file)
                        files_copied += 1
            
            return files_copied
            
        except Exception as e:
            logger.error(f"❌ Error copying files to Git repo: {e}")
            return 0
    
    def _commit_and_push_changes(self, git_dir: str, branch: str, file_count: int, logger: Logger) -> bool:
        """Commit and push changes to Git repository"""
        try:
            import subprocess
            from datetime import datetime
            
            # Configure Git user (if not already configured)
            subprocess.run(['git', 'config', 'user.name', 'Python Deployer'], cwd=git_dir, capture_output=True)
            subprocess.run(['git', 'config', 'user.email', 'deployer@python-deployer.local'], cwd=git_dir, capture_output=True)
            
            # Add all files
            logger.info("📝 Adding files to Git...")
            result = subprocess.run(['git', 'add', '.'], cwd=git_dir, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"❌ Git add failed: {result.stderr}")
                return False
            
            # Check if there are changes to commit
            result = subprocess.run(['git', 'diff', '--cached', '--quiet'], cwd=git_dir, capture_output=True)
            if result.returncode == 0:
                logger.info("ℹ️ No changes to commit")
                return True
            
            # Commit changes
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            commit_message = f"Deploy: {file_count} files updated - {timestamp}"
            
            logger.info(f"💾 Committing changes: {commit_message}")
            result = subprocess.run(['git', 'commit', '-m', commit_message], cwd=git_dir, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"❌ Git commit failed: {result.stderr}")
                return False
            
            # Push changes
            logger.info(f"🚀 Pushing to remote branch: {branch}")
            result = subprocess.run(['git', 'push', 'origin', branch], cwd=git_dir, capture_output=True, text=True)
            if result.returncode != 0:
                logger.error(f"❌ Git push failed: {result.stderr}")
                return False
            
            logger.success(f"✅ Successfully pushed {file_count} files to {branch}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Git commit/push failed: {e}")
            return False
    
    def _copy_with_versioning(self, src_dirs: List[str], dest_path: str, 
                            exclude_patterns: List[str], config: 'DeployConfig',
                            deployment_details: Dict = None,
                            operation_logger: Logger = None) -> bool:
        """Copy files to versioned destination"""
        logger = operation_logger or self.logger
        
        try:
            # Create versioned deployment path
            versioned_dest = self._create_versioned_deployment_path(
                dest_path, config, deployment_details, logger
            )
            
            # Copy files to versioned destination
            total_files = 0
            for src_dir in src_dirs:
                if os.path.exists(src_dir):
                    files_copied = self._copy_files_with_versioning(
                        src_dir, versioned_dest, exclude_patterns, logger
                    )
                    total_files += files_copied
                    logger.info(f"📂 Copied {files_copied} files from {src_dir}")
                if not os.path.exists(src_dir):
                    logger.warning(f"⚠️ Source directory not found: {src_dir}")
                    continue
                
                logger.info(f"📂 Copying from: {src_dir}")
                logger.info(f"📍 To versioned path: {versioned_dest}")
                
                files_copied = self._copy_directory_contents(
                    src_dir, versioned_dest, exclude_patterns, logger
                )
                total_files += files_copied
            
            if deployment_details:
                deployment_details["files_copied"] = total_files
                deployment_details["versioned_path"] = versioned_dest
            
            logger.success(f"✅ Successfully copied {total_files} files to versioned deployment")
            return True
            
        except Exception as e:
            logger.error(f"❌ Versioned copy failed: {e}")
            return False
    
    def _copy_directory_contents(self, src_dir: str, dest_dir: str, 
                               exclude_patterns: List[str], 
                               operation_logger: Logger = None) -> int:
        """Copy directory contents with exclusion patterns"""
        logger = operation_logger or self.logger
        files_copied = 0
        
        try:
            src_path = Path(src_dir)
            dest_path = Path(dest_dir)
            
            for item in src_path.rglob('*'):
                if item.is_file():
                    # Check if file should be excluded
                    if self._should_exclude_file(item, exclude_patterns):
                        continue
                    
                    # Calculate relative path and destination
                    rel_path = item.relative_to(src_path)
                    dest_file = dest_path / rel_path
                    
                    # Create parent directories if needed
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    
                    # Copy file
                    shutil.copy2(item, dest_file)
                    files_copied += 1
            
            return files_copied
            
        except Exception as e:
            logger.error(f"❌ Error copying directory contents: {e}")
            return 0
    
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
    def get_deployment_info(self, deployment_type: str) -> Dict[str, Any]:
        """Get information about a specific deployment type"""
        return self.workflow.get_handler_info(deployment_type)
