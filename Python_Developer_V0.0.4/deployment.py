"""
Minimal deployment workflow and handlers to back DeployManager imports.
Implements Local, Remote (stub), and GitHub (treated as local copy) deployments.
"""
from __future__ import annotations
import os
import shutil
from dataclasses import dataclass, field
from typing import List, Dict, Callable, Optional, Any

@dataclass
class DeploymentResult:
    success: bool
    message: str = ""

@dataclass
class DeploymentContext:
    source_dirs: List[str]
    target_config: Dict[str, Any]
    exclude_patterns: List[str] = field(default_factory=list)
    deployment_details: Dict[str, Any] = field(default_factory=dict)
    stop_check_callback: Callable[[], bool] = lambda: False
    logger: Any = None

class BaseDeploymentHandler:
    type_name: str = "base"

    def can_handle(self, deploy_type: str) -> bool:
        return deploy_type.lower() == self.type_name

    def execute(self, context: DeploymentContext) -> DeploymentResult:
        raise NotImplementedError

    def get_info(self) -> Dict[str, Any]:
        return {"type": self.type_name}

class LocalDeploymentHandler(BaseDeploymentHandler):
    type_name = "local"

    def execute(self, context: DeploymentContext) -> DeploymentResult:
        logger = context.logger
        dest = (
            context.target_config.get("path")
            or context.target_config.get("ruta")
            or context.target_config.get("destination")
        )
        if not dest:
            return DeploymentResult(False, "Missing destination path for local deployment")
        try:
            os.makedirs(dest, exist_ok=True)
            for src in context.source_dirs:
                if context.stop_check_callback():
                    return DeploymentResult(False, "Deployment stopped by user")
                if not os.path.exists(src):
                    if logger: logger.error(f"Source not found: {src}")
                    continue
                self._copy_tree(src, dest, context.exclude_patterns, logger)
            return DeploymentResult(True, f"Copied to {dest}")
        except Exception as e:
            if logger: logger.error(f"Local deployment error: {e}")
            return DeploymentResult(False, str(e))

    def _copy_tree(self, src: str, dest: str, excludes: List[str], logger: Any):
        for root, dirs, files in os.walk(src):
            # Build relative path
            rel = os.path.relpath(root, src)
            out_dir = dest if rel == "." else os.path.join(dest, rel)
            os.makedirs(out_dir, exist_ok=True)

            for name in files:
                src_file = os.path.join(root, name)
                rel_file = os.path.relpath(src_file, src)
                if self._is_excluded(rel_file, excludes):
                    continue
                dst_file = os.path.join(out_dir, name)
                os.makedirs(os.path.dirname(dst_file), exist_ok=True)
                shutil.copy2(src_file, dst_file)
                if logger:
                    try:
                        logger.debug(f"Copied: {rel_file}")
                    except Exception:
                        pass

    def _is_excluded(self, path: str, excludes: List[str]) -> bool:
        import fnmatch
        for pattern in excludes or []:
            if fnmatch.fnmatch(path, pattern):
                return True
        return False

class RemoteDeploymentHandler(BaseDeploymentHandler):
    type_name = "remote"

    def execute(self, context: DeploymentContext) -> DeploymentResult:
        # Stub placeholder. Implement SSH/SCP here as needed.
        logger = context.logger
        if logger:
            logger.warning("RemoteDeploymentHandler is a stub; returning failure.")
        return DeploymentResult(False, "Remote deployment not implemented in this minimal module")

class GitHubDeploymentHandler(BaseDeploymentHandler):
    type_name = "github"

    def execute(self, context: DeploymentContext) -> DeploymentResult:
        # Treat like local copy to a given path, if present
        # Some pipelines publish artifacts from GitHub builds to a local target
        local_like = LocalDeploymentHandler()
        return local_like.execute(context)

class DeploymentWorkflow:
    def __init__(self):
        self.handlers: List[BaseDeploymentHandler] = []

    def register_handler(self, handler: BaseDeploymentHandler):
        self.handlers.append(handler)

    def get_supported_types(self) -> List[str]:
        return [h.type_name for h in self.handlers]

    def get_handler_info(self, deploy_type: str) -> Dict[str, Any]:
        for h in self.handlers:
            if h.can_handle(deploy_type):
                return h.get_info()
        return {"type": deploy_type, "available": False}

    def execute_deployment(self, deploy_type: str, context: DeploymentContext) -> DeploymentResult:
        deploy_type = (deploy_type or "").lower()
        for handler in self.handlers:
            if handler.can_handle(deploy_type):
                return handler.execute(context)
        # Fallback: if type not known but destination looks local, try local
        if (context.target_config.get("path") or context.target_config.get("ruta")):
            return LocalDeploymentHandler().execute(context)
        return DeploymentResult(False, f"Unsupported deployment type: {deploy_type}")

class InteractiveDeploymentWizard:
    def __init__(self, workflow: DeploymentWorkflow):
        self.workflow = workflow

    def run_interactive_deployment(self, output_dirs: List[str], config: Any,
                                   stop_check_callback: Callable[[], bool],
                                   deployment_details: Optional[Dict], logger: Any) -> bool:
        # Minimal behavior: infer type and target from config and execute
        deploy_type = getattr(config, 'deploy_type', 'local') or 'local'
        target_cfg = getattr(config, 'deploy_target', None) or getattr(config, 'destino', {}) or {}
        exclude = getattr(config, 'exclude_patterns', []) or []
        context = DeploymentContext(
            source_dirs=output_dirs,
            target_config=target_cfg,
            exclude_patterns=exclude,
            deployment_details=deployment_details or {},
            stop_check_callback=stop_check_callback,
            logger=logger
        )
        result = self.workflow.execute_deployment(deploy_type, context)
        return result.success
