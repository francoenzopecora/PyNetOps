from pyramid.config import Configurator
from pyramid.response import Response
from pyramid.view import view_config
from pyramid.session import SignedCookieSessionFactory
import os
import json
import subprocess
import sys
from pathlib import Path
import logging
import threading
import time
import tempfile
import platform
import base64
import uuid
from datetime import datetime, timedelta
from pyramid.httpexceptions import HTTPBadRequest, HTTPNotFound
from typing import Any, Dict, List, Optional


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(BASE_DIR)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Diccionario global para almacenar procesos de despliegue activos
active_deployments = {}
_deploy_lock = threading.Lock()

# Global variables for system metrics and dashboard data
live_metrics = {
    'cpu_percent': 0.0,
    'mem_percent': 0.0,
    'disk_percent': 0.0,
    'timestamp': None
}

# Dashboard data cache
dashboard_cache = {
    'stats': None,
    'last_updated': None
}

# Recent activity storage
recent_activities = []
activity_lock = threading.Lock()

def create_default_dirs():
    """Crea los directorios necesarios si no existen"""
    dirs = [
        os.path.join(BASE_DIR, 'configs'),
        os.path.join(BASE_DIR, 'logs'),
        os.path.join(BASE_DIR, 'deploy'),
        os.path.join(BASE_DIR, 'temp_deploy_flags')
    ]
    for dir_path in dirs:
        os.makedirs(dir_path, exist_ok=True)

def get_dashboard_stats():
    """Get dashboard statistics including deployment counts, success rates, etc."""
    try:
        # Count configurations
        configs_dir = os.path.join(BASE_DIR, 'configs')
        config_count = 0
        if os.path.exists(configs_dir):
            config_files = [f for f in os.listdir(configs_dir) if f.endswith('.json')]
            config_count = len(config_files)
            if logger:
                logger.info(f"Found {config_count} config files in {configs_dir}")
        
        # Count active deployments
        active_count = len(active_deployments)
        
        # Count log files (as proxy for total deployments)
        logs_dir = os.path.join(BASE_DIR, 'logs')
        total_deployments = 0
        successful_deployments = 0
        
        if os.path.exists(logs_dir):
            log_files = [f for f in os.listdir(logs_dir) if f.startswith('deployment_')]
            total_deployments = len(log_files)
            if logger:
                logger.info(f"Found {total_deployments} deployment log files in {logs_dir}")
            
            # Count successful deployments by parsing log content
            for log_file in log_files:
                try:
                    log_path = os.path.join(logs_dir, log_file)
                    with open(log_path, 'r', encoding='utf-8') as f:
                        content = f.read().lower()
                        if any(token in content for token in ['exitosamente', 'exitoso', 'completado', 'completed successfully', 'success']):
                            successful_deployments += 1
                except Exception:
                    continue
        
        success_rate = (successful_deployments / total_deployments * 100) if total_deployments > 0 else 0
        
        return {
            'total_configs': config_count,
            'active_deployments': active_count,
            'total_deployments': total_deployments,
            'successful_deployments': successful_deployments,
            'success_rate': round(success_rate, 1),
            'last_updated': datetime.now().isoformat()
        }
    except Exception as e:
        if logger:
            logger.error(f"Error getting dashboard stats: {e}")
        return {
            'total_configs': 0,
            'active_deployments': 0,
            'total_deployments': 0,
            'successful_deployments': 0,
            'success_rate': 0,
            'last_updated': datetime.now().isoformat()
        }

def get_deployment_summary_7d():
    """Get deployment summary for the last 7 days, aggregated per weekday for the chart."""
    try:
        logs_dir = os.path.join(BASE_DIR, 'logs')
        if not os.path.exists(logs_dir):
            return {'labels': ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'], 'successes': [0]*7, 'failures': [0]*7}

        now = datetime.now()
        seven_days_ago = now - timedelta(days=7)

        # Initialize counters by weekday (Mon=0 .. Sun=6). We will map to ES labels.
        success_by_wd = [0]*7
        fail_by_wd = [0]*7

        # Reuse status detection similar to history
        def detect_status(text_lower: str) -> str:
            strong_success = ['deployment completado exitosamente', 'resultado: ✅ éxito', 'resultado: exito', '✅ deployment completado exitosamente', 'deployment finalizado exitosamente', 'completed successfully', 'deployment succeeded']
            success_tokens = ['exitosamente','exitoso','completado','success','deployment finalizado','éxito','exito','✅']
            failure_tokens = ['❌','✖','falló','fallo','fallado','falla','error fatal','deployment failed','fallo crítico','failed','exception','traceback','error:','failed:','terminado con errores','abortado','cancelado']
            if any(t in text_lower for t in strong_success):
                return 'success'
            if any(t in text_lower for t in failure_tokens) and not any(t in text_lower for t in success_tokens):
                return 'failed'
            if any(t in text_lower for t in success_tokens):
                return 'success'
            return 'info'

        for log_file in os.listdir(logs_dir):
            if not log_file.startswith('deployment_'):
                continue
            log_path = os.path.join(logs_dir, log_file)
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(log_path))
                if mtime < seven_days_ago:
                    continue
                with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
                    raw = f.read()
                lower = raw.lower()
                # Prefer explicit Resultado: line
                status = None
                for ln in raw.splitlines():
                    ll = ln.lower()
                    if 'resultado:' in ll:
                        if 'éxito' in ll or 'exito' in ll:
                            status = 'success'
                        elif 'fallo' in ll or 'error' in ll or 'failed' in ll:
                            status = 'failed'
                        break
                if not status:
                    status = detect_status(lower)
                wd = mtime.weekday()  # Mon=0..Sun=6
                if status == 'success':
                    success_by_wd[wd] += 1
                elif status == 'failed':
                    fail_by_wd[wd] += 1
            except Exception:
                continue

        # Map weekday counts to labels starting Mon..Sun in ES
        labels = ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom']
        summary = {'labels': labels, 'successes': success_by_wd, 'failures': fail_by_wd}
        return summary
    except Exception as e:
        if logger:
            logger.error(f"Error getting deployment summary 7d: {e}")
        return {'labels': ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'], 'successes': [0]*7, 'failures': [0]*7}

def get_recent_activity():
    """Get recent activity from the activity log"""
    try:
        with activity_lock:
            # Get from memory
            memory_activities = recent_activities[-50:] if recent_activities else []
            
            # Also try to load from disk
            disk_activities = []
            try:
                activities_path = os.path.join(BASE_DIR, 'webapp', 'data', 'activities.json')
                if os.path.exists(activities_path):
                    with open(activities_path, 'r', encoding='utf-8') as f:
                        disk_activities = json.load(f) or []
            except Exception as e:
                if logger:
                    logger.warning(f"Could not load activities.json: {e}")
            
            # Merge and deduplicate by timestamp
            all_activities = {}
            for activity in memory_activities + disk_activities:
                if 'timestamp' in activity:
                    all_activities[activity['timestamp']] = activity
            
            # Sort by timestamp and return most recent 50
            sorted_activities = sorted(all_activities.values(), 
                                     key=lambda x: x.get('timestamp', ''), 
                                     reverse=True)[:50]
            
            return {
                'success': True,
                'activities': sorted_activities
            }
    except Exception as e:
        if logger:
            logger.error(f"Error getting recent activity: {e}")
        return {'success': False, 'activities': [], 'error': str(e)}

def add_activity(activity_type: str, message: str, details: Dict = None):
    """Add an activity to the recent activity log"""
    try:
        
        activity = {
            'type': activity_type,
            'message': message,
            'details': details or {},
            'timestamp': datetime.now().isoformat()
        }
        
        with activity_lock:
            recent_activities.append(activity)
            # Keep only the last 100 activities to prevent memory bloat
            if len(recent_activities) > 100:
                recent_activities.pop(0)
            # Also persist to disk for the dashboard's Recent Activity panel
            try:
                activities_path = os.path.join(BASE_DIR, 'webapp', 'data', 'activities.json')
                os.makedirs(os.path.dirname(activities_path), exist_ok=True)
                disk = []
                if os.path.exists(activities_path):
                    with open(activities_path, 'r', encoding='utf-8') as f:
                        try:
                            disk = json.load(f) or []
                        except Exception:
                            disk = []
                disk.append(activity)
                # Cap to last 100
                if len(disk) > 100:
                    disk = disk[-100:]
                with open(activities_path, 'w', encoding='utf-8') as f:
                    json.dump(disk, f, ensure_ascii=False, indent=2)
            except Exception as _e:
                if logger:
                    logger.warning(f"Could not persist activities.json: {_e}")
                
    except Exception as e:
        if logger:
            logger.error(f"Error adding activity: {e}")

def update_live_metrics():
    """Update live system metrics using psutil if available, fallback to PowerShell"""
    try:
        import psutil
        
        # Get CPU usage
        cpu_percent = psutil.cpu_percent(interval=1)
        
        # Get memory usage
        memory = psutil.virtual_memory()
        mem_percent = memory.percent
        
        # Get disk usage for the main drive
        disk = psutil.disk_usage('C:' if platform.system() == 'Windows' else '/')
        disk_percent = (disk.used / disk.total) * 100
        
        # Update global metrics
        live_metrics.update({
            'cpu_percent': round(cpu_percent, 1),
            'mem_percent': round(mem_percent, 1),
            'disk_percent': round(disk_percent, 1),
            'timestamp': datetime.now().isoformat()
        })
        
    except ImportError:
        # Fallback to PowerShell if psutil is not available
        try:
            
            # PowerShell command to get system metrics
            ps_cmd = '''
            $cpu = Get-Counter "\\Processor(_Total)\\% Processor Time" | Select-Object -ExpandProperty CounterSamples | Select-Object -ExpandProperty CookedValue
            $mem = Get-Counter "\\Memory\\% Committed Bytes In Use" | Select-Object -ExpandProperty CounterSamples | Select-Object -ExpandProperty CookedValue
            $disk = Get-Counter "\\LogicalDisk(C:)\\% Free Space" | Select-Object -ExpandProperty CounterSamples | Select-Object -ExpandProperty CookedValue
            Write-Output "$cpu,$mem,$(100-$disk)"
            '''
            
            result = subprocess.run(['powershell', '-Command', ps_cmd], 
                                  capture_output=True, text=True, timeout=10)
            
            if result.returncode == 0 and result.stdout.strip():
                values = result.stdout.strip().split(',')
                if len(values) >= 3:
                    live_metrics.update({
                        'cpu_percent': round(float(values[0]), 1),
                        'mem_percent': round(float(values[1]), 1),
                        'disk_percent': round(float(values[2]), 1),
                        'timestamp': datetime.now().isoformat()
                    })
            else:
                # Set default values if PowerShell fails
                live_metrics.update({
                    'cpu_percent': 0.0,
                    'mem_percent': 0.0,
                    'disk_percent': 0.0,
                    'timestamp': datetime.now().isoformat()
                })
                
        except Exception as e:
            if logger:
                logger.error(f"Error updating live metrics with PowerShell: {e}")
    except Exception as e:
        if logger:
            logger.error(f"Error updating live metrics: {e}")

# Background thread for updating metrics
def metrics_updater_thread():
    """Background thread to update system metrics every 5 seconds"""
    while True:
        try:
            update_live_metrics()
            time.sleep(5)  # Update every 5 seconds
        except Exception as e:
            if logger:
                logger.error(f"Error in metrics updater thread: {e}")
            time.sleep(10)  # Wait longer if there's an error

# Start the metrics updater thread
metrics_thread = threading.Thread(target=metrics_updater_thread, daemon=True)
metrics_thread.start()

# Add initial activity
add_activity('system', 'Python Deployer Web Interface started', {'version': 'V0.0.4', 'python_version': platform.python_version()})

# Create sample deployment activities for demo (guarded)
def create_sample_activities():
    """Create some sample activities for demonstration"""
    try:
        sample_activities = [
            ('deployment', 'Deployment completed successfully for IIS_Deploy_1', {'config': 'IIS_Deploy_1', 'status': 'success'}),
            ('deployment', 'Started deployment for Local_Deploy_2', {'config': 'Local_Deploy_2', 'status': 'started'}),
            ('config', 'Configuration IIS_Deploy_Advanced created', {'config': 'IIS_Deploy_Advanced'}),
            ('system', 'IIS site pp-grupo-gsam started', {'site': 'pp-grupo-gsam', 'action': 'start'}),
            ('deployment', 'Deployment failed for Remote_Deploy_1', {'config': 'Remote_Deploy_1', 'status': 'failed', 'error': 'Connection timeout'}),
            ('config', 'Configuration Test123 deleted', {'config': 'Test123'}),
        ]
        for activity_type, message, details in sample_activities:
            add_activity(activity_type, message, details)
    except Exception as e:
        if logger:
            logger.error(f"Error creating sample activities: {e}")

# Only seed demo activities when explicitly enabled and no existing file is present
try:
    if os.environ.get('PYDEPLOYER_DEMO_MODE', '0') == '1':
        activities_path = os.path.join(BASE_DIR, 'webapp', 'data', 'activities.json')
        if not os.path.exists(activities_path):
            create_sample_activities()
except Exception as e:
    if logger:
        logger.warning(f"Demo activities seeding skipped due to error: {e}")

# Simple IIS Manager class
class IISManager:
    """Simple IIS Manager for basic operations"""
    def __init__(self):
        self.available = True
    
    def is_available(self):
        return self.available

# Initialize IIS manager
iis_manager = IISManager()

def escape_html_python(text):
    """Escapes HTML characters in a string."""
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;').replace("'", '&#039;')
@view_config(route_name='get_configs', renderer='json')
def get_configs_view(request):
    """Get configurations from disk"""
    configs = []
    configs_dir = os.path.join(BASE_DIR, 'configs')
    logger.info(f"Intentando cargar configuraciones desde: {configs_dir}")

    try:
        if not os.path.exists(configs_dir):
            logger.warning(f"El directorio de configuraciones NO existe: {configs_dir}")
            return {'success': True, 'configs': []}
        
        if not os.path.isdir(configs_dir):
            logger.error(f"La ruta de configuraciones no es un directorio: {configs_dir}")
            return {'success': False, 'error': f"La ruta de configuraciones no es un directorio: {configs_dir}"}
        
        files_in_dir = os.listdir(configs_dir)
        logger.info(f"Archivos encontrados en {configs_dir}: {files_in_dir}")
        
        for fname in files_in_dir:
            if fname.lower().endswith('.json'):
                full_path = os.path.join(configs_dir, fname)
                try:
                    with open(full_path, 'r', encoding='utf-8') as fh:
                        config_data = json.load(fh)
                    configs.append({
                        'name': Path(full_path).stem,
                        'path': full_path,
                        'repo': config_data.get('repo', 'N/A'),
                        'tipo': config_data.get('destino', {}).get('tipo', 'local')
                    })
                    logger.debug(f"ConfiguraciÃ³n '{Path(full_path).stem}' cargada exitosamente.")
                except json.JSONDecodeError:
                    logger.warning(f"Archivo JSON invÃ¡lido (no se pudo parsear): {full_path}")
                except Exception as e:
                    logger.warning(f"Error leyendo {full_path}: {e}")
        
        logger.info(f"Se cargaron {len(configs)} configuraciones.")
        return {'success': True, 'configs': configs}
    except Exception as e:
        logger.error(f"Error en get_configs_view al procesar directorio: {e}", exc_info=True)
        return {'success': False, 'error': str(e)}

def get_system_status_ps() -> Dict[str, Any]:
    """Return CPU, memory and disk usage using PowerShell only.
    Designed to be polled by the dashboard at ~1.5s intervals.
    """
    try:
        cpu = mem = disk = 0.0
        # CPU: 1 sample of 1s (closer to Task Manager) using invariant output
        try:
            cpu_cmd = (
                "($v = (Get-Counter -Counter '\\Processor(_Total)\\% Processor Time' -SampleInterval 1 -MaxSamples 1).CounterSamples.CookedValue | "
                "Measure-Object -Average | Select -ExpandProperty Average); "
                "[string]::Format([System.Globalization.CultureInfo]::InvariantCulture, '{0:F1}', $v)"
            )
            r = subprocess.run(['powershell', '-NoProfile', '-Command', cpu_cmd], capture_output=True, text=True, timeout=5)
            out = (r.stdout or '').strip().replace(',', '.')
            cpu = float(out) if r.returncode == 0 and out else 0.0
        except Exception:
            cpu = 0.0

        try:
            mem_cmd = (
                "$os = Get-CimInstance Win32_OperatingSystem; "
                "$used = (1 - ($os.FreePhysicalMemory / $os.TotalVisibleMemorySize)) * 100; "
                "[string]::Format([System.Globalization.CultureInfo]::InvariantCulture, '{0:F1}', $used)"
            )
            r = subprocess.run(['powershell', '-NoProfile', '-Command', mem_cmd], capture_output=True, text=True, timeout=4)
            out = (r.stdout or '').strip().replace(',', '.')
            mem = float(out) if r.returncode == 0 and out else 0.0
        except Exception:
            mem = 0.0

        try:
            disk_cmd = (
                "$d = Get-CimInstance Win32_LogicalDisk -Filter \"DriveType=3 AND DeviceID='$env:SystemDrive'\"; "
                "$used = (1 - ($d.FreeSpace / $d.Size)) * 100; "
                "[string]::Format([System.Globalization.CultureInfo]::InvariantCulture, '{0:F1}', $used)"
            )
            r = subprocess.run(['powershell', '-NoProfile', '-Command', disk_cmd], capture_output=True, text=True, timeout=4)
            out = (r.stdout or '').strip().replace(',', '.')
            disk = float(out) if r.returncode == 0 and out else 0.0
        except Exception:
            disk = 0.0

        return {
            'success': True,
            'status': {
                'cpu_percent': max(0.0, min(100.0, float(cpu))),
                'mem_percent': max(0.0, min(100.0, float(mem))),
                'disk_percent': max(0.0, min(100.0, float(disk))),
                'timestamp': datetime.now().isoformat()
            }
        }
    except Exception as e:
        if logger:
            logger.error(f"âŒ Error en get_system_status_ps: {str(e)}")
        return {
            'success': True,
            'status': {
                'cpu_percent': 0.0,
                'mem_percent': 0.0,
                'disk_percent': 0.0,
                'timestamp': datetime.now().isoformat()
            }
        }

@view_config(route_name='api_system_live', renderer='json')
def api_system_live_view(request):
    """Return the latest cached metrics sampled by the background thread."""
    try:
        if logger:
            logger.info(f"ðŸ” Returning live metrics: {live_metrics}")
        
        # Always return data if we have any metrics (even if some are zero)
        has_real_data = (live_metrics.get('cpu_percent') is not None and 
                        live_metrics.get('mem_percent') is not None and 
                        live_metrics.get('disk_percent') is not None)
        
        if has_real_data:
            return { 'success': True, 'status': live_metrics }
        else:
            if logger:
                logger.warning("âš ï¸ No real system metrics available, returning failure")
            return { 'success': False, 'error': 'No real system data available' }
            
    except Exception as e:
        if logger:
            logger.error(f"âŒ Error in api_system_live: {e}")
        return { 'success': False, 'error': str(e) }

def get_iis_sites():
    """Get IIS sites information"""
    try:
        # 1) Skip IISManager for now and use PowerShell directly to debug
        sites_collected: List[Dict[str, Any]] = []
        logger.info("ðŸ” Skipping IISManager, using PowerShell directly for debugging")

        # 2) Always use PowerShell for debugging
        if True:  # Force PowerShell execution
            try:
                # Use the exact working PowerShell command from user
                ps_cmd = (
                    "Import-Module WebAdministration; "
                    "Get-Website | ForEach-Object { "
                    "  $bindingInfo = $_.Bindings.Collection.BindingInformation | Select-Object -First 1; "
                    "  $port = 80; "
                    "  if ($bindingInfo -and $bindingInfo -match ':(\\d+):') { "
                    "    $port = [int]$matches[1]; "
                    "  } "
                    "  [PSCustomObject]@{ "
                    "    Name = $_.Name; "
                    "    State = $_.State.ToString(); "
                    "    Port = $port; "
                    "    BindingInfo = $bindingInfo "
                    "  } "
                    "} | ConvertTo-Json"
                )
                logger.info(f"ðŸ” Executing PowerShell command: {ps_cmd}")
                r = subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], capture_output=True, text=True, timeout=8)
                logger.info(f"ðŸ” PowerShell return code: {r.returncode}")
                logger.info(f"ðŸ” PowerShell stdout: {r.stdout}")
                logger.info(f"ðŸ” PowerShell stderr: {r.stderr}")
                if r.returncode == 0 and r.stdout.strip():
                    data = json.loads(r.stdout)
                    logger.info(f"ðŸ” Parsed PowerShell data: {data}")
                    if isinstance(data, dict):
                        data = [data]
                    for i, s in enumerate(data or []):
                        logger.info(f"ðŸ” Processing site {i}: {s}")
                        
                        # Get basic info
                        site_name = s.get('Name', 'Unknown')
                        raw_state = str(s.get('State', 'unknown')).strip().lower()
                        port_raw = s.get('Port', 80)
                        binding_info = s.get('BindingInfo', '')
                        
                        logger.info(f"ðŸ” Site: {site_name}")
                        logger.info(f"ðŸ” Raw port: {port_raw} (type: {type(port_raw)})")
                        logger.info(f"ðŸ” Binding info: {binding_info}")
                        
                        # Ensure port is integer
                        try:
                            port = int(port_raw) if port_raw else 80
                        except (ValueError, TypeError):
                            logger.warning(f"ðŸ” Could not convert port '{port_raw}' to int, using 80")
                            port = 80
                        
                        # Map state
                        status_map = {
                            'started': 'running', 'running': 'running',
                            'stopped': 'stopped', 'stopping': 'stopping', 'starting': 'starting'
                        }
                        status = status_map.get(raw_state, 'unknown')
                            
                        site_data = {
                            'name': site_name,
                            'status': status,
                            'appPool': f"{site_name}Pool",
                            'version': 'v4.0',
                            'bindings': [binding_info] if binding_info else [f"*:{port}:"],
                            'port': port
                        }
                        logger.info(f"ðŸ” âœ… Final site data: {site_data}")
                        sites_collected.append(site_data)
            except Exception:
                pass

        # 2b) appcmd fallback if still empty
        if not sites_collected:
            try:
                appcmd = os.path.join(os.environ.get('windir', 'C:\\Windows'), 'System32', 'inetsrv', 'appcmd.exe')
                if os.path.exists(appcmd):
                    # Example output per site: "SITE \"Default Web Site\" (id:1,bindings:http/*:80:,state:Started)"
                    res = subprocess.run([appcmd, 'list', 'site'], capture_output=True, text=True, timeout=6)
                    if res.returncode == 0 and res.stdout:
                        lines = [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
                        for ln in lines:
                            try:
                                # name between quotes after SITE 
                                name = ln.split('"')[1]
                                state_part = ln.split('state:')[-1].split(')')[0].strip()
                                raw_state = state_part.lower()
                                status_map = {
                                    'started': 'running', 'running': 'running',
                                    'stopped': 'stopped', 'stopping': 'stopping', 'starting': 'starting'
                                }
                                # bindings portion contains host:port, we pick first port if present
                                port = '80'
                                if 'bindings:' in ln:
                                    bind_seg = ln.split('bindings:')[-1]
                                    # find first :port:
                                    try:
                                        port = bind_seg.split(':')[1]
                                    except Exception:
                                        port = '80'
                                sites_collected.append({
                                    'name': name,
                                    'status': status_map.get(raw_state, 'unknown'),
                                    'appPool': f"{name}Pool",
                                    'version': 'v4.0',
                                    'bindings': [f"*:{port}:"],
                                    'port': int(port) if port.isdigit() else 80
                                })
                            except Exception:
                                continue
            except Exception:
                pass

        # 3) Build counts and return (empty is acceptable)
        counts = {
            'running': sum(1 for s in sites_collected if (s.get('status') or '').lower() == 'running'),
            'stopped': sum(1 for s in sites_collected if (s.get('status') or '').lower() == 'stopped'),
            'starting': sum(1 for s in sites_collected if (s.get('status') or '').lower() == 'starting')
        }
        
        logger.info(f"ðŸ” Final sites_collected: {sites_collected}")
        logger.info(f"ðŸ” Final counts: {counts}")
        
        return { 'success': True, 'sites': sites_collected, 'counts': counts }
        
    except Exception as e:
        if logger:
            logger.error(f"âŒ Error en get_iis_sites: {str(e)}")
        return {
            'success': False,
            'error': str(e),
            'sites': []
        }

def detect_deployment_type(config_data: Dict[str, Any]) -> str:
    """Detect deployment type from configuration data using existing logic"""
    # Check destino.tipo first (current structure)
    if 'destino' in config_data and isinstance(config_data['destino'], dict):
        tipo = config_data['destino'].get('tipo', '').lower()
        if tipo in ['local', 'remoto', 'github', 'iis']:
            return tipo
    
    # Check for remote configuration
    if 'remoto' in config_data:
        return 'remoto'
    
    # Check for GitHub indicators
    if any(key in config_data for key in ['github_repo_url', 'repo_dest']):
        return 'github'
    
    # Check for IIS indicators
    if any(key in config_data for key in ['iis_site_name', 'app_pool_name']):
        return 'iis'
    
    # Check repo URL pattern
    repo = config_data.get('repo', '')
    if repo:
        if 'github.com' in repo or 'gitlab.com' in repo:
            return 'github'
    
    # Default to local
    return 'local'

def extract_repository_path(config_data: Dict[str, Any], deploy_type: str) -> str:
    """Extract repository/path information using existing DeployConfig logic"""
    try:
        if deploy_type == 'github':
            # GitHub: Extract from repo URL
            repo = config_data.get('repo', '')
            if repo:
                # Extract repo name from URL (e.g., 'owner/repo' from full URL)
                if 'github.com' in repo:
                    parts = repo.replace('.git', '').split('/')
                    if len(parts) >= 2:
                        return f"{parts[-2]}/{parts[-1]}"
                return repo
            
            # Check remoto.repo_dest for GitHub deploy
            if 'remoto' in config_data and 'repo_dest' in config_data['remoto']:
                repo_dest = config_data['remoto']['repo_dest']
                if 'github.com' in repo_dest:
                    parts = repo_dest.replace('.git', '').split('/')
                    if len(parts) >= 2:
                        return f"{parts[-2]}/{parts[-1]}"
                return repo_dest
        
        elif deploy_type == 'remoto':
            # Remote: Extract host and path
            if 'remoto' in config_data:
                remoto = config_data['remoto']
                host = remoto.get('host', 'N/A')
                ruta = remoto.get('ruta_destino', remoto.get('ruta', 'N/A'))
                return f"{host}:{ruta}"
        
        elif deploy_type == 'local':
            # Local: Extract destination path
            if 'destino' in config_data and 'ruta' in config_data['destino']:
                return config_data['destino']['ruta']
            
            # Fallback to local_destination_path
            return config_data.get('local_destination_path', 'N/A')
        
        elif deploy_type == 'iis':
            # IIS: Extract site name or project name
            site_name = config_data.get('iis_site_name', '')
            if site_name:
                return f"IIS: {site_name}"
            
            project_name = config_data.get('project_name', '')
            if project_name:
                return f"IIS: {project_name}"
        
        return 'N/A'
        
    except Exception as e:
        if logger:
            logger.warning(f"Error extracting repo/path: {e}")
        return 'N/A'

def get_configurations():
    """Get available deployment configurations with real data using existing ConfigManager logic"""
    try:
        configs_dir = Path('configs')
        configurations = []
        
        # Statistics counters
        stats = {'total': 0, 'local': 0, 'remoto': 0, 'github': 0, 'iis': 0, 'active': 0, 'inactive': 0}
        
        if configs_dir.exists():
            for config_file in configs_dir.glob('*.json'):
                try:
                    with open(config_file, 'r', encoding='utf-8') as f:
                        config_data = json.load(f)
                    
                    # Detect deployment type using existing logic
                    deploy_type = detect_deployment_type(config_data)
                    
                    # Extract repository/path using existing logic
                    repo_path = extract_repository_path(config_data, deploy_type)
                    
                    # Determine status based on recent usage (check logs)
                    last_modified = datetime.fromtimestamp(config_file.stat().st_mtime)
                    days_since_modified = (datetime.now() - last_modified).days
                    status = 'active' if days_since_modified <= 30 else 'inactive'
                    
                    configuration = {
                        'name': config_file.stem,
                        'type': deploy_type.upper(),
                        'repository_path': repo_path,
                        'lastModified': last_modified.strftime('%d/%m/%Y, %H:%M'),
                        'status': status,
                        'file_path': str(config_file)
                    }
                    
                    configurations.append(configuration)
                    
                    # Update statistics
                    stats['total'] += 1
                    stats[deploy_type] += 1
                    stats[status] += 1
                    
                except Exception as e:
                    if logger:
                        logger.warning(f"âš ï¸ Error leyendo config {config_file}: {e}")
        
        return {
            'success': True,
            'configurations': configurations,
            'statistics': stats
        }
        
    except Exception as e:
        if logger:
            logger.error(f"âŒ Error en get_configurations: {str(e)}")
        return {
            'success': False,
            'error': str(e),
            'configurations': [],
            'statistics': {'total': 0, 'local': 0, 'remoto': 0, 'github': 0, 'iis': 0, 'active': 0, 'inactive': 0}
        }

def get_deployment_history(query: str = '', status: str = '', page: int = 1, page_size: int = 10) -> Dict[str, Any]:
    """Build a list of deployments from logs with filtering and pagination.
    Args:
      query: free-text filter matched against id and config
      status: one of '', 'success', 'failed', 'info'
      page: 1-based page number
      page_size: items per page
    """
    try:
        logs_dir = Path(BASE_DIR) / 'logs'
        items: List[Dict[str, Any]] = []
        if logger:
            logger.info(f"Looking for deployment logs in: {logs_dir}")
        if logs_dir.exists():
            files = sorted(logs_dir.glob('deployment_*.log'), key=lambda p: p.stat().st_mtime, reverse=True)
            if logger:
                logger.info(f"Found {len(files)} deployment log files")
            for f in files:
                try:
                    stem = f.stem  # deployment_YYYYMMDD_HHMMSS_dep_<id>_<hash>
                    parts = stem.split('_')
                    if logger:
                        logger.info(f"Processing log file: {stem}, parts: {parts}")
                    
                    # Extract config name from log content
                    config_name = '-'  # Default to dash instead of 'unknown'
                    
                    # Parse date from filename
                    if len(parts) >= 3:
                        try:
                            # Try to parse date from filename
                            date_obj = datetime.strptime(parts[1] + '_' + parts[2], '%Y%m%d_%H%M%S')
                        except Exception:
                            date_obj = datetime.fromtimestamp(f.stat().st_mtime)
                    else:
                        date_obj = datetime.fromtimestamp(f.stat().st_mtime)

                    # Read log content
                    with open(f, 'r', encoding='utf-8') as fh:
                        content = fh.read()
                    
                    # Extract config name from log content with multiple strategies
                    lines = content.split('\n')
                    for line in lines:
                        line = line.strip()
                        if 'Nombre:' in line:
                            config_name = line.split('Nombre:')[-1].strip()
                            break
                        elif 'deployment:' in line.lower():
                            # Try to extract from deployment line
                            parts_line = line.split()
                            if len(parts_line) > 6:
                                config_name = parts_line[6]
                            break
                        elif 'Iniciando deployment:' in line:
                            # Extract from "Iniciando deployment: config_name"
                            config_name = line.split('Iniciando deployment:')[-1].strip()
                            break
                        elif 'Configuración de deployment' in line.lower():
                            # Look for config name in next few lines
                            continue
                    
                    # If still no config name found, try to extract from filename
                    if config_name == '-' and len(parts) >= 6:
                        # Sometimes config name might be in the filename parts
                        config_name = parts[0] if parts[0] != 'deployment' else '-'

                    # Try to extract GitHub repo slug from a line like:
                    # "Repositorio: https://github.com/high-quality-software/hqs-shazam-erp.git"
                    # We want to display only "hqs-shazam-erp" as the application name.
                    try:
                        repo_slug = None
                        for ln in lines:
                            if 'repositorio:' in ln.lower():
                                # Extract URL after the colon
                                after = ln.split(':', 1)[1].strip() if ':' in ln else ''
                                url = after.strip('<> "\'')
                                import re
                                # Support HTTPS and SSH git@github.com:org/repo.git
                                # 1) https://github.com/org/repo(.git)?
                                m = re.search(r"github\.com/[^/]+/([^/\s]+)", url)
                                # 2) git@github.com:org/repo(.git)?
                                if not m:
                                    m = re.search(r"git@github\.com:([^/]+)/([^/\s]+)", url)
                                    if m:
                                        slug = m.group(2)
                                    else:
                                        slug = None
                                else:
                                    slug = m.group(1)
                                if slug:
                                    if slug.endswith('.git'):
                                        slug = slug[:-4]
                                    repo_slug = slug
                                    break
                        if repo_slug:
                            config_name = repo_slug
                    except Exception:
                        pass
                    
                    content_lower = content.lower()
                    
                    # More specific success indicators (check these first)
                    strong_success_tokens = [
                        'deployment completado exitosamente',
                        'resultado: ✅ éxito',
                        'resultado: exito',
                        '✅ deployment completado exitosamente',
                        'deployment finalizado exitosamente',
                        'completed successfully',
                        'deployment succeeded',
                        'finalizado con éxito',
                        'finalizado con exito'
                    ]
                    
                    # General success tokens
                    success_tokens = [
                        'exitosamente', 'exitoso', 'completado', 'success',
                        'deployment finalizado', 'éxito', 'exito', '✅'
                    ]
                    
                    # Failure indicators (robust)
                    failure_tokens = [
                        '❌', '✖', 'falló', 'fallo', 'fallado', 'falla',
                        'error fatal', 'deployment failed', 'fallo crítico',
                        'failed', 'exception', 'traceback', 'error:', 'failed:',
                        'terminado con errores', 'abortado', 'cancelado'
                    ]
                    
                    # Check for indicators
                    has_strong_success = any(t in content_lower for t in strong_success_tokens)
                    has_success = any(t in content_lower for t in success_tokens)
                    has_failure = any(t in content_lower for t in failure_tokens)
                    
                    # Additionally, if there's an explicit "resultado:" line, parse it
                    st = 'info'
                    try:
                        for ln in lines:
                            if 'resultado:' in ln.lower():
                                val = ln.lower()
                                if 'éxito' in val or 'exito' in val:
                                    st = 'success'
                                elif 'fallo' in val or 'error' in val or 'failed' in val:
                                    st = 'failed'
                                break
                    except Exception:
                        pass
                    
                    if st == 'info':
                        if has_strong_success:
                            st = 'success'
                        elif has_failure and not has_success:
                            st = 'failed'
                        elif has_success:
                            st = 'success'
                        else:
                            st = 'info'

                    # Try to extract duration from log content
                    import re
                    duration_display = 'N/A'
                    try:
                        # Pattern 1: "Duración: 20.93s" (with ó or o)
                        m = re.search(r"duraci[oó]n:\s*([0-9]+(?:\.[0-9]+)?)\s*s", content_lower)
                        if m:
                            duration_display = f"{m.group(1)}s"
                        else:
                            # Pattern 2: "completada en 0.16 segundos"
                            m2 = re.search(r"completad[ao] en\s*([0-9]+(?:\.[0-9]+)?)\s*segundos?", content_lower)
                            if m2:
                                duration_display = f"{m2.group(1)}s"
                            else:
                                # Pattern 3: compute from first/last timestamps in lines (YYYY-MM-DD HH:MM:SS)
                                time_re = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
                                times = []
                                for ln in lines:
                                    mt = time_re.search(ln)
                                    if mt:
                                        times.append(mt.group(1))
                                if len(times) >= 2:
                                    from datetime import datetime as _dt
                                    t0 = _dt.strptime(times[0], '%Y-%m-%d %H:%M:%S')
                                    t1 = _dt.strptime(times[-1], '%Y-%m-%d %H:%M:%S')
                                    secs = max(0.0, (t1 - t0).total_seconds())
                                    duration_display = f"{secs:.2f}s"
                    except Exception:
                        duration_display = 'N/A'

                    item = {
                        'id': stem,
                        'aplicacion': config_name,
                        # Keep legacy string format for backward compatibility
                        'fecha': date_obj.strftime('%Y-%m-%d %H:%M:%S'),
                        # Add robust ISO field for the frontend to parse safely
                        'fecha_iso': date_obj.isoformat(timespec='seconds'),
                        'resultado': st,
                        'duracion': duration_display,
                        'path': str(f),
                        'log_filename': f"{stem}.log"
                    }

                    if (not query or query.lower() in stem.lower()) and (not status or st == status):
                        items.append(item)
                except Exception:
                    continue

        # Pagination
        total = len(items)
        start = max(0, (page - 1) * page_size)
        end = start + page_size
        page_items = items[start:end]

        return {
            'success': True,
            'items': page_items,
            'total': total,
            'page': page,
            'page_size': page_size
        }
    except Exception as e:
        logger.error(f"Error en get_deployment_history: {e}", exc_info=True)
        return {'success': False, 'error': str(e), 'items': [], 'total': 0, 'page': page, 'page_size': page_size}

@view_config(route_name='get_logs', renderer='json')
def get_logs_view(request):
    logs = []
    try:
        logs_dir = os.path.join(BASE_DIR, 'logs')
        if os.path.exists(logs_dir):
            for file in os.listdir(logs_dir):
                if file.endswith('.log'):
                    logs.append(file)
            logs.sort(reverse=True)
    except Exception as e:
        logger.error(f"Error en get_logs_view: {e}", exc_info=True)
        return {'success': False, 'error': str(e)}
    return {'success': True, 'logs': logs}

@view_config(route_name='load_config', renderer='json')
def load_config_view(request):
    config_path = request.params.get('config_path')
    if not config_path:
        return HTTPBadRequest({'success': False, 'error': 'config_path is required'})
    
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        return {'success': True, 'config': config_data}
    except FileNotFoundError:
        return {'success': False, 'error': 'Configuration file not found'}
    except json.JSONDecodeError:
        return {'success': False, 'error': 'Invalid JSON in configuration file'}
    except Exception as e:
        logger.error(f"Error en load_config_view: {e}", exc_info=True)
        return {'success': False, 'error': str(e)}

@view_config(route_name='deploy', renderer='json')
def deploy_view(request):
    config_path = request.json_body.get('config_path')
    enable_logging = request.json_body.get('enable_logging', False)
    log_file_name = request.json_body.get('log_file_name', None)
    config_name = request.json_body.get('config_name')

    if not config_path:
        return HTTPBadRequest({'success': False, 'error': 'config_path is required'})

    if not config_name:
        config_name = Path(config_path).stem

    with _deploy_lock:
        if config_name in active_deployments and active_deployments[config_name]['process'].poll() is None:
            logger.warning(f"Despliegue para {config_name} ya en progreso.")
            return {'success': False, 'error': f"Despliegue para {config_name} ya en progreso."}

    logger.info(f"Iniciando despliegue de {config_name}...")
    add_activity('deployment', f'Started deployment for {config_name}', {'config_path': config_path})

    stop_file_path = Path(BASE_DIR) / 'temp_deploy_flags' / f"{config_name}_stop.tmp"
    
    if stop_file_path.exists():
        os.remove(stop_file_path)

    try:
        cmd = [sys.executable, str(Path(BASE_DIR) / 'Python_Deployer_V4.py'), config_path]
        
        current_log_path = None
        if enable_logging and log_file_name:
            log_dir = os.path.join(BASE_DIR, 'logs')
            os.makedirs(log_dir, exist_ok=True)
            current_log_path = os.path.join(log_dir, log_file_name)
            cmd.extend(['--log', current_log_path])
        
        cmd.extend(['--stop-flag', str(stop_file_path)])

        logger.debug(f"Comando de despliegue: {cmd}")
        
        process = subprocess.Popen(cmd, 
                                   stdout=subprocess.PIPE, # Capture stdout
                                   stderr=subprocess.STDOUT, # Redirect stderr to stdout
                                   text=False, # IMPORTANT: Changed to False for binary mode
                                   cwd=str(BASE_DIR)) # Set current working directory
        
        with _deploy_lock:
            active_deployments[config_name] = {
                'process': process,
                'stop_file': stop_file_path,
                'log_path': current_log_path,
                'status': 'running',
                'message': 'Despliegue en curso...',
                'stdout_pipe': process.stdout, # Store stdout pipe
                'output_buffer': [] # Buffer to accumulate output
            }

        logger.info(f"Despliegue de {config_name} iniciado en segundo plano. PID: {process.pid}")
        return {'success': True, 'message': f"Despliegue de {config_name} iniciado en segundo plano."}

    except Exception as e:
        logger.error(f"Error al iniciar despliegue para {config_name}: {e}", exc_info=True)
        add_activity('error', f'Failed to start deployment for {config_name}', {'error': str(e)})
        with _deploy_lock:
            active_deployments.pop(config_name, None)
        return {'success': False, 'error': f"Error al iniciar despliegue: {e}"}

@view_config(route_name='deploy_status', renderer='json')
def deploy_status_view(request):
    """Endpoint para consultar el estado de un despliegue en curso."""
    config_name = None # Initialize config_name to None
    try:
        # Debugging: Print raw JSON body and extracted config_name
        logger.debug(f"deploy_status_view received JSON body: {request.json_body}")
        
        config_name = request.json_body.get('config_name')
        logger.debug(f"deploy_status_view extracted config_name: {config_name}")

        if not config_name:
            logger.error("deploy_status_view: 'config_name' no proporcionado o es vacÃ­o en los parÃ¡metros de la solicitud.")
            return HTTPBadRequest({'success': False, 'error': 'config_name is required'})

        with _deploy_lock:
            deploy_info = active_deployments.get(config_name)
            logger.debug(f"active_deployments for '{config_name}': {deploy_info}")
            
            if deploy_info:
                process = deploy_info['process']
                stop_file_path = deploy_info['stop_file']
                stdout_pipe = deploy_info['stdout_pipe']
                
                new_output_chunk = ""
                # Read any available output from the pipe non-blocking
                if stdout_pipe:
                    try:
                        while True: # Read all available data
                            output_bytes = stdout_pipe.read1(4096) 
                            if not output_bytes:
                                break
                            # Decode from bytes to string with error handling
                            decoded_chunk = output_bytes.decode('utf-8', errors='replace')
                            new_output_chunk += decoded_chunk
                            deploy_info['output_buffer'].append(decoded_chunk)
                        if new_output_chunk:
                            logger.debug(f"Read new output chunk for '{config_name}': {len(new_output_chunk)} chars.")
                    except ValueError: # Pipe might be closed if process just terminated
                        logger.debug(f"Pipe for '{config_name}' already closed (ValueError).")
                    except Exception as pipe_e:
                        logger.warning(f"Error reading from pipe for '{config_name}': {pipe_e}")

                poll_result = process.poll()
                logger.debug(f"process.poll() result for '{config_name}': {poll_result}")

                if poll_result is None: # The process is still running
                    return {
                        'success': True,
                        'status': 'running',
                        'message': 'Despliegue en curso...',
                        'pid': process.pid,
                        'new_output': new_output_chunk # Send new output chunk to frontend
                    }
                else: # The process has terminated
                    logger.debug(f"Process for '{config_name}' terminated. Poll result: {poll_result}")
                    logger.debug(f"Checking stop_file_path.exists(): {stop_file_path.exists()}")

                    # Read any remaining output from the pipe before concluding
                    remaining_output = ""
                    if stdout_pipe and not stdout_pipe.closed:
                        try:
                            # Read all remaining data, then decode
                            output_bytes = stdout_pipe.read() 
                            if output_bytes:
                                decoded_remaining = output_bytes.decode('utf-8', errors='replace')
                                deploy_info['output_buffer'].append(decoded_remaining)
                                new_output_chunk += decoded_remaining # Also add to last chunk for this response
                                logger.debug(f"Read remaining output after poll for '{config_name}': {len(decoded_remaining)} chars.")
                        except Exception as rem_e:
                            logger.warning(f"Error reading remaining from pipe for '{config_name}': {rem_e}")

                    full_output = "".join(deploy_info['output_buffer'])

                    if stop_file_path.exists(): # If stop file exists, it was likely stopped by user
                        status = 'stopped'
                        message = f'Despliegue {config_name} fue detenido.'
                    elif poll_result == 0: # Success
                        status = 'completed'
                        message = 'Despliegue completado con Ã©xito.'
                    else: # Failure
                        status = 'failed'
                        message = f'Despliegue fallido con cÃ³digo de salida {poll_result}.'
                    
                    # Always include the last new output chunk in the message if it exists
                    # and the full output at the end for debugging
                    if new_output_chunk:
                         message += f"\nÃšltima salida: {new_output_chunk[-500:]}" # Last 500 chars of recent output


                    # Clean up the stop file and remove the process from active_deployments
                    if stop_file_path.exists():
                        try:
                            stop_file_path.unlink()
                            logger.debug(f"Archivo de stop '{stop_file_path}' eliminado.")
                        except Exception as e:
                            logger.warning(f"No se pudo eliminar el archivo de stop '{stop_file_path}': {e}")

                    active_deployments.pop(config_name, None)
                    logger.debug(f"'{config_name}' removed from active_deployments.")
                    logger.info(f"Despliegue para {config_name} finalizado con estado: {status}")
                    return {
                        'success': True,
                        'status': status,
                        'message': message,
                        'final_output': full_output # Send full output on final status
                    }
            else:
                # If not in active_deployments, check if a stop file exists to infer 'stopped' status
                stop_file_path = Path(BASE_DIR) / 'temp_deploy_flags' / f"{config_name}_stop.tmp"
                logger.debug(f"Deploy info for '{config_name}' not found in active_deployments. Checking if stop_file_path exists: {stop_file_path.exists()}")

                if stop_file_path.exists():
                    try:
                        stop_file_path.unlink()
                        logger.debug(f"Archivo de stop '{stop_file_path}' eliminado en estado 'unknown' check.")
                    except Exception as e:
                        logger.warning(f"No se pudo eliminar el archivo de stop '{stop_file_path}' en estado 'unknown' check: {e}")
                    return {'success': True, 'status': 'stopped', 'message': f'Despliegue {config_name} fue detenido.'}
                
                logger.warning(f"Solicitud de estado para despliegue no activo y sin flag de stop: {config_name}. Asumiendo que ya finalizÃ³.")
                return {'success': True, 'status': 'unknown_finished', 'message': f'El despliegue {config_name} ha finalizado o nunca estuvo activo.'}
    except Exception as e:
        logger.error(f"Error inesperado en deploy_status_view para config_name '{config_name}': {e}", exc_info=True)
        return {'success': False, 'error': f"Error interno del servidor al verificar el estado: {e}"}

@view_config(route_name='stop_deploy', renderer='json')
def stop_deploy_view(request):
    config_name = request.json_body.get('config_name')

    if not config_name:
        return HTTPBadRequest({'success': False, 'error': 'config_name is required'})

    with _deploy_lock:
        if config_name in active_deployments:
            deploy_info = active_deployments[config_name]
            process = deploy_info['process']
            stop_file = deploy_info['stop_file']

            if process.poll() is None:  # If the process is still running
                logger.info(f"Intentando detener despliegue para {config_name} (PID: {process.pid})...")
                
                try:
                    stop_file.touch()
                    logger.info(f"Archivo de seÃ±al de stop creado: {stop_file}")
                except Exception as e:
                    logger.error(f"Error al crear archivo de seÃ±al de stop: {e}")

                # Attempt to terminate the process gracefully
                try:
                    process.terminate()
                    logger.info(f"Enviada seÃ±al de TERMINATE a PID {process.pid} para {config_name}.")
                except ProcessLookupError:
                    logger.warning(f"Proceso con PID {process.pid} ya no existe para {config_name} (terminate).")
                except Exception as e:
                    logger.error(f"Error al intentar terminar proceso {process.pid} para {config_name}: {e}")
                    # Fallback to kill if terminate fails or doesn't work
                    try:
                        process.kill()
                        logger.info(f"Enviada seÃ±al de KILL a PID {process.pid} para {config_name} como fallback.")
                    except ProcessLookupError:
                        logger.warning(f"Proceso con PID {process.pid} ya no existe para {config_name} (kill fallback).")
                    except Exception as e_kill:
                        logger.error(f"Error al intentar matar proceso {process.pid} para {config_name}: {e_kill}")

                deploy_info['status'] = 'stopped_requested'
                deploy_info['message'] = 'Solicitud de detenciÃ³n enviada...'

                logger.info(f"Comando de stop para {config_name} enviado.")
                return {'success': True, 'message': f"Comando de stop enviado para {config_name}."}
            else:
                logger.warning(f"Despliegue para {config_name} (PID: {process.pid}) ya habÃ­a terminado.")
                active_deployments.pop(config_name, None)
                # Clean up the stop file if the process has already ended and the file was still there
                if stop_file.exists():
                    try:
                        stop_file.unlink()
                    except Exception as e:
                        logger.warning(f"No se pudo eliminar el archivo de stop '{stop_file}': {e}")
                return {'success': False, 'error': f"Despliegue para {config_name} ya habÃ­a terminado."}
        else:
            logger.warning(f"No hay despliegue activo para {config_name}.")
            # Even if not active, try to clean up any persistent stop_file
            stop_file_path = Path(BASE_DIR) / 'temp_deploy_flags' / f"{config_name}_stop.tmp"
            if stop_file_path.exists():
                try:
                    stop_file_path.unlink()
                    logger.debug(f"Archivo de stop '{stop_file_path}' eliminado en stop_deploy (no activo).")
                except Exception as e:
                    logger.warning(f"No se pudo eliminar el archivo de stop '{stop_file_path}' en stop_deploy (no activo): {e}")

            return {'success': False, 'error': f"No hay despliegue activo para {config_name}."}

@view_config(route_name='create_config', renderer='json')
def create_config_view(request):
    try:
        data = request.json_body
        config_name = data.get('config_name')
        if not config_name:
            return HTTPBadRequest({'success': False, 'error': 'Configuration name is required'})
        
        config_data = {
            "repo": data.get('repo'),
            "sln_file": data.get('sln'),
            "branch": data.get('branch'),
            "build_tool": data.get('build_tool'),
            "clean_build": data.get('clean_build'),
            "timeout": data.get('timeout'),
            "destino": data.get('destino'),
            "remoto": data.get('remoto', {}),
            "exclude_patterns": data.get('exclude_patterns')
        }
        
        config_dir = os.path.join(BASE_DIR, 'configs')
        os.makedirs(config_dir, exist_ok=True)
        config_path = os.path.join(config_dir, f"{config_name}.json")
        
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"ConfiguraciÃ³n '{config_name}' creada exitosamente.")
        return {'success': True, 'message': f"ConfiguraciÃ³n '{config_name}' creada."}
    except Exception as e:
        logger.error(f"Error creating config: {e}", exc_info=True)
        return {'success': False, 'error': f"Error creating config: {e}"}

@view_config(route_name='save_config', renderer='json')
def save_config_view(request):
    """Guarda una configuraciÃ³n de despliegue."""
    try:
        data = request.json_body
        config_path = data.get('config_path')
        key_to_update = data.get('key')
        new_value = data.get('value')
        
        if not config_path or not key_to_update:
            return HTTPBadRequest({'success': False, 'error': 'config_path and key are required.'})

        # Leer el archivo JSON existente
        if not os.path.exists(config_path):
            return {'success': False, 'error': f'El archivo {config_path} no existe.'}

        with open(config_path, 'r', encoding='utf-8') as f:
            existing_config = json.load(f)

        # Actualizar el campo especÃ­fico usando la clave (puede ser anidada)
        keys = key_to_update.split('.')
        current_level = existing_config
        for i, key in enumerate(keys):
            if i == len(keys) - 1:
                current_level[key] = new_value
            else:
                if key not in current_level:
                    current_level[key] = {}
                current_level = current_level[key]

        # Guardar el archivo JSON actualizado
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(existing_config, f, indent=4, ensure_ascii=False)
            
        logger.info(f"ConfiguraciÃ³n guardada para: {config_path}. Campo '{key_to_update}' actualizado.")
        return {'success': True, 'message': 'ConfiguraciÃ³n guardada exitosamente.'}

    except Exception as e:
        logger.error(f"Error al guardar la configuraciÃ³n: {e}", exc_info=True)
        return {'success': False, 'error': str(e)}


@view_config(route_name='delete_config', renderer='json')
def delete_config_view(request):
    config_path = request.json_body.get('config_path')
    if not config_path:
        return HTTPBadRequest({'success': False, 'error': 'config_path is required'})
    
    try:
        os.remove(config_path)
        logger.info(f"ConfiguraciÃ³n eliminada: {config_path}")
        return {'success': True, 'message': 'Configuration deleted.'}
    except FileNotFoundError:
        return {'success': False, 'error': 'Configuration file not found.'}
    except Exception as e:
        logger.error(f"Error deleting config: {e}", exc_info=True)
        return {'success': False, 'error': f"Error deleting config: {e}"}

@view_config(route_name='open_folder', renderer='json')
def open_folder_view(request):
    """Abre una carpeta en el explorador de archivos del sistema."""
    folder_name = request.json_body.get('folder_path')
    if not folder_name:
        return HTTPBadRequest({'success': False, 'error': 'folder_path is required'})
    
    full_path = os.path.join(BASE_DIR, folder_name)

    if not os.path.isdir(full_path):
        logger.warning(f"La carpeta no existe: {full_path}")
        return {'success': False, 'error': f"La carpeta '{folder_name}' no existe."}

    try:
        if platform.system() == "Windows":
            subprocess.Popen(['explorer', str(full_path)], shell=True)
        elif platform.system() == "Darwin":
            subprocess.Popen(['open', str(full_path)])
        else:
            subprocess.Popen(['xdg-open', str(full_path)])
        logger.info(f"Carpeta abierta: {full_path}")
        return {'success': True, 'message': f"Carpeta '{folder_name}' abierta exitosamente."}
    except Exception as e:
        logger.error(f"Error al abrir la carpeta {full_path}: {e}", exc_info=True)
        return {'success': False, 'error': f"Error al abrir la carpeta: {e}"}

@view_config(route_name='open_console', renderer='json')
def open_console_view(request):
    """Abre una consola/terminal en el directorio base de la aplicaciÃ³n."""
    try:
        full_path = BASE_DIR

        if platform.system() == "Windows":
            subprocess.Popen(['start', 'cmd'], cwd=full_path, shell=True)
        elif platform.system() == "Darwin":
            subprocess.Popen(['open', '-a', 'Terminal', full_path])
        else:
            terminal_commands = ['x-terminal-emulator', 'gnome-terminal', 'konsole', 'xterm']
            found_terminal = False
            for cmd in terminal_commands:
                try:
                    subprocess.Popen([cmd], cwd=full_path)
                    found_terminal = True
                    break
                except FileNotFoundError:
                    continue
            if not found_terminal:
                raise FileNotFoundError("No se encontrÃ³ un emulador de terminal compatible.")

        logger.info(f"Consola abierta en: {full_path}")
        return {'success': True, 'message': f"Consola abierta en el directorio base."}
    except Exception as e:
        logger.error(f"Error al abrir la consola en {full_path}: {e}", exc_info=True)
        return {'success': False, 'error': f"Error al abrir la consola: {e}"}

@view_config(route_name='edit_config', renderer='json')
def edit_config_view(request):
    """Abre el archivo de configuraciÃ³n con el editor de texto predeterminado del sistema."""
    config_path = request.json_body.get('config_path')
    if not config_path:
        return HTTPBadRequest({'success': False, 'error': 'config_path is required'})
    
    if not os.path.isfile(config_path):
        logger.warning(f"El archivo de configuraciÃ³n no existe: {config_path}")
        return {'success': False, 'error': f"El archivo '{Path(config_path).name}' no existe."}

    try:
        if platform.system() == "Windows":
            subprocess.Popen(['start', str(config_path)], shell=True)
        elif platform.system() == "Darwin":
            subprocess.Popen(['open', str(config_path)])
        else:
            subprocess.Popen(['xdg-open', str(config_path)])
        logger.info(f"Archivo de configuraciÃ³n abierto para ediciÃ³n: {config_path}")
        return {'success': True, 'message': f"ConfiguraciÃ³n '{Path(config_path).name}' abierta para ediciÃ³n."}
    except Exception as e:
        logger.error(f"Error al abrir la configuraciÃ³n {config_path} para ediciÃ³n: {e}", exc_info=True)
        return {'success': False, 'error': f"Error al abrir la configuraciÃ³n para ediciÃ³n: {e}"}


def main(global_config, **settings):
    create_default_dirs()
    config = Configurator(
        settings={
            **settings,
            'pyramid.reload_templates': False,
            'pyramid.debug_all': False
        }
    )
    config.include('pyramid_chameleon')
    # La ruta estÃ¡tica es relativa al directorio que contiene __init__.py ('webapp')
    config.add_static_view('static', 'static') 
    
    config.set_session_factory(SignedCookieSessionFactory('your_very_secure_key_123!'))
    routes = [
        ('home', '/'),
        ('get_configs', '/get_configs'),
        # Removed legacy duplicates to avoid route name conflicts:
        # ('get_logs', '/get_logs'),
        ('load_config', '/load_config'),
        ('deploy', '/deploy'),
        ('stop_deploy', '/stop_deploy'), 
        ('deploy_status', '/deploy_status'),
        ('create_config', '/create_config'),
        ('delete_config', '/delete_config'),
        ('open_folder', '/open_folder'),
        ('open_console', '/open_console'),
        ('edit_config', '/edit_config'),
        # ('view_log', '/view_log'),
        ('save_config', '/save_config'), # Nueva ruta para guardar configuraciones
        ('api_dashboard_stats', '/api/dashboard/stats'),
        ('api_delete_config', '/api/delete/config'),
        ('api_delete_deployment_log', '/api/deployment/log/delete'),
        ('api_deployment_start', '/api/deployment/start'),
        ('api_deploy_start', '/api/deploy/start'),
        ('api_iis_site_port_set', '/api/iis/site/port/set'),
        ('api_save_config', '/api/config/save'),
        ('api_deployment_history', '/api/deployment/history'),
        ('api_edit_config', '/api/config/edit'),
        ('api_recent_activity_clear', '/api/recent/activity/clear'),
        ('api_iis_action', '/api/iis/action'),
        ('api_system_status_ps', '/api/system/status_ps'),
        ('api_system_live', '/api/system/live'),
        ('api_deployment_summary7d', '/api/deployment/summary7d'),
        ('api_recent_activity', '/api/recent/activity'),
        ('api_stop_deployment', '/api/deployment/stop'),
        ('api_iis_site_version_set', '/api/iis/site/version/set'),
        ('api_open_folder', '/api/open-folder'),
        ('api_deployments', '/api/deployments'),
        ('api_duplicate_config', '/api/config/duplicate'),
        ('api_system_status', '/api/system/status'),
        ('api_iis_site_versions', '/api/iis/site/versions'),
        ('api_load_config', '/api/config/load'),
        ('api_iis_upgrade', '/api/iis/upgrade'),
        ('api_new_deployment', '/api/deployment/new'),
        ('api_get_configs', '/api/configs'),
        ('api_deployment_status', '/api/deployment/status'),
        ('api_iis_site_details', '/api/iis/site/details'),
        ('api_iis_sites', '/api/iis/sites'),
        ('api_delete_log', '/api/logs/delete/{deployment_id}'),
        ('api_deployment_status_id', '/api/deployment/status/{deployment_id}'),
        ('api_deployment_stop_id', '/api/deployment/stop/{deployment_id}'),
        ('api_metrics_rebuild', '/api/metrics/rebuild'),
        ('api_metrics_inspect', '/api/metrics/inspect'),
        ('dashboard', '/dashboard'),
        # Logging routes required before scanning views
        ('get_logs', '/logs'),
        ('view_log', '/logs/{filename}'),
        ('view_log_by_id', '/logs/by-id/{id}'),
        # IMPORTANT: keep catch-all config route LAST to avoid shadowing specific '/api/config/<action>'
        ('api_config_by_name', '/api/config/{config_name}')
    ]
    for name, pattern in routes:
        config.add_route(name, pattern)
    config.scan('.') # Scan the current package for views and other Pyramid configurations
    return config.make_wsgi_app()

def configure_routes(config):
    """Configure all application routes."""
    # Core routes
    config.add_route('home', '/')
    config.add_route('dashboard', '/dashboard')
    
    # Config Management routes
    config.add_route('api_get_configs', '/api/configs')
    config.add_route('api_save_config', '/api/config/save')
    config.add_route('api_load_config', '/api/config/load')
    config.add_route('api_delete_config', '/api/config/delete')
    config.add_route('api_duplicate_config', '/api/config/duplicate')
    config.add_route('api_edit_config', '/api/config/edit')
    
    # Deployment routes
    config.add_route('api_new_deployment', '/api/deployment/new')
    config.add_route('api_deployment_status', '/api/deployment/status')
    config.add_route('api_stop_deployment', '/api/deployment/stop')
    config.add_route('api_deployments', '/api/deployments')
    
    # IIS routes
    config.add_route('api_iis_sites', '/api/iis/sites')
    config.add_route('api_iis_action', '/api/iis/action')
    config.add_route('api_iis_upgrade', '/api/iis/upgrade')
    
    # Dashboard API routes
    config.add_route('api_dashboard_stats', '/api/dashboard/stats')
    config.add_route('api_recent_activity', '/api/recent/activity')
    config.add_route('api_recent_activity_clear', '/api/recent/activity/clear')
    config.add_route('api_deployment_history', '/api/deployment/history')
    config.add_route('api_deployment_summary7d', '/api/deployment/summary7d')
    config.add_route('api_system_status', '/api/system/status')
    # PowerShell-forced system status (CPU/Mem/Disk) with 1.5s sampling interval
    config.add_route('api_system_status_ps', '/api/system/status_ps')
    # Cached live metrics from background sampler
    config.add_route('api_system_live', '/api/system/live')
    
    # Log management routes
    config.add_route('api_delete_log', '/api/logs/delete/{deployment_id}')
    config.add_route('api_delete_deployment_log', '/api/deployment/log/delete')
    
    # Deployment execution routes
    config.add_route('api_deployment_start', '/api/deployment/start')
    config.add_route('api_deploy_start', '/api/deploy/start')  # New unified deployment endpoint
    config.add_route('api_deployment_status_id', '/api/deployment/status/{deployment_id}')
    config.add_route('api_deployment_stop_id', '/api/deployment/stop/{deployment_id}')
    
    # Configuration routes
    config.add_route('api_config_by_name', '/api/config/{config_name}')
    
    # Logging and Utilities routes
    # get_logs / view_log / view_log_by_id are registered in main() before scan to avoid conflicts
    config.add_route('api_open_folder', '/api/open-folder')
    
    # IIS Versioning routes
    config.add_route('api_iis_site_versions', '/api/iis/site/versions')
    config.add_route('api_iis_site_version_set', '/api/iis/site/version/set')
    # IIS Site config routes
    config.add_route('api_iis_site_port_set', '/api/iis/site/port/set')
    config.add_route('api_iis_site_details', '/api/iis/site/details')
    
    # Metrics maintenance (admin/simple)
    config.add_route('api_metrics_rebuild', '/api/metrics/rebuild')
    config.add_route('api_metrics_inspect', '/api/metrics/inspect')

def configure_static_assets(config):
    """Configure static asset serving."""
    config.add_static_view('static', 'static/', cache_max_age=0)  # No cache for development

# View functions
from pyramid.view import view_config
from pyramid.response import Response
from pyramid.httpexceptions import HTTPFound
import json

@view_config(route_name='home')
def home_view(request):
    """Home page - redirect to dashboard."""
    return HTTPFound(location=request.route_url('dashboard'))

@view_config(route_name='view_log', renderer='string')
def view_log_file_view(request):
    """Serve log files securely."""
    try:
        filename = request.matchdict.get('filename', '')
        logger.info(f"Log viewer request for filename: '{filename}'")
        
        if not filename:
            logger.error("Log viewer: No filename provided")
            raise HTTPNotFound('Log file not specified')
        
        # Security: only allow .log files and specific prefixes
        if not filename.endswith('.log'):
            logger.error(f"Log viewer: Invalid file type: '{filename}'")
            raise HTTPNotFound('Invalid file type')
        
        if not (filename.startswith('deployment_') or filename.startswith('general_')):
            logger.error(f"Log viewer: Invalid log file prefix: '{filename}'")
            raise HTTPNotFound('Invalid log file')
        
        logs_dir = os.path.join(BASE_DIR, 'logs')
        log_path = os.path.join(logs_dir, filename)
        logger.info(f"Log viewer: Attempting to read from path: '{log_path}' (BASE_DIR='{BASE_DIR}')")
        
        if not os.path.exists(log_path):
            logger.warning(f"Log viewer: Exact file not found. Trying case-insensitive match in '{logs_dir}' for '{filename}'")
            try:
                target = filename.lower()
                candidates = [f for f in os.listdir(logs_dir) if f.lower() == target]
                if len(candidates) == 1:
                    log_path = os.path.join(logs_dir, candidates[0])
                    logger.info(f"Log viewer: Found case-insensitive match: '{candidates[0]}'")
                else:
                    # Try by stem match if it looks like an ID without .log
                    stem = filename[:-4] if filename.lower().endswith('.log') else filename
                    alt = [f for f in os.listdir(logs_dir) if f.startswith(stem) and f.endswith('.log')]
                    if len(alt) == 1:
                        log_path = os.path.join(logs_dir, alt[0])
                        logger.info(f"Log viewer: Found stem-based match: '{alt[0]}' for stem '{stem}'")
                    else:
                        logger.error(f"Log viewer: No unique match for '{filename}'. Candidates(lower)=={candidates}, StemMatches=={alt}")
                        raise HTTPNotFound('Log file not found')
            except Exception as _e:
                logger.error(f"Log viewer: Error searching alternatives for '{filename}': {_e}")
                raise HTTPNotFound('Log file not found')
        
        # Read and return the log content
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        logger.info(f"Log viewer: Successfully read {len(content)} characters from '{filename}'")
        
        response = Response(content)
        response.content_type = 'text/plain; charset=utf-8'
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        
        return response
        
    except Exception as e:
        print(f"Error serving log: {e}")
        raise HTTPNotFound('Log file not accessible')

@view_config(route_name='view_log_by_id', renderer='string')
def view_log_by_id_view(request):
    """Serve log content by deployment log stem (ID without .log). Chooses the most recent match if multiple."""
    try:
        stem = request.matchdict.get('id', '')
        logger.info(f"Log viewer by-id request for stem: '{stem}'")
        if not stem:
            raise HTTPNotFound('Log id not specified')
        
        # Only allow deployment_* ids
        if not stem.startswith('deployment_'):
            raise HTTPNotFound('Invalid log id')
        
        logs_dir = os.path.join(BASE_DIR, 'logs')
        if not os.path.isdir(logs_dir):
            raise HTTPNotFound('Logs directory not found')
        
        # Find candidates starting with stem
        candidates = []
        for f in os.listdir(logs_dir):
            if f.startswith(stem) and f.endswith('.log'):
                p = os.path.join(logs_dir, f)
                try:
                    mtime = os.path.getmtime(p)
                except Exception:
                    mtime = 0
                candidates.append((mtime, p))
        
        if not candidates:
            logger.error(f"Log viewer by-id: No files found for stem '{stem}' in '{logs_dir}'")
            raise HTTPNotFound('Log file not found')
        
        # Pick the most recent
        candidates.sort(key=lambda x: x[0], reverse=True)
        log_path = candidates[0][1]
        logger.info(f"Log viewer by-id: Serving '{log_path}' for stem '{stem}'")
        
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()
        
        response = Response(content)
        response.content_type = 'text/plain; charset=utf-8'
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
        return response
    except Exception as e:
        logger.error(f"Log viewer by-id error: {e}")
        raise HTTPNotFound('Log file not accessible')

@view_config(route_name='api_delete_log', renderer='json', request_method='DELETE')
def api_delete_log(request):
    """Delete a deployment log file."""
    try:
        deployment_id = request.matchdict.get('deployment_id', '')
        if not deployment_id:
            return {'success': False, 'message': 'ID de deployment no especificado'}
        
        filename = f"{deployment_id}.log"
        
        # Security: validate filename format
        if not filename.startswith('deployment_') or not filename.endswith('.log'):
            return {'success': False, 'message': 'Formato de archivo invÃ¡lido'}
        
        log_path = os.path.join('logs', filename)
        
        if not os.path.exists(log_path):
            return {'success': False, 'message': f'El archivo {filename} no existe'}
        
        # Delete the log file
        os.remove(log_path)
        
        return {
            'success': True, 
            'message': f'Log {filename} eliminado exitosamente',
            'filename': filename
        }
        
    except PermissionError:
        return {'success': False, 'message': 'Sin permisos para eliminar el archivo'}
    except Exception as e:
        print(f"Error deleting log: {e}")
        return {'success': False, 'message': f'Error eliminando el log: {str(e)}'}

@view_config(route_name='dashboard') # REMOVED renderer='templates/dashboard.pt'
def dashboard_view(request):
    """Main dashboard view - serve static HTML file.
    This view now manually reads 'dashboard.html' and returns it as a Response,
    bypassing the template rendering system entirely to fix FileNotFoundError.
    """
    template_path = os.path.join(os.path.dirname(__file__), 'templates', 'dashboard.html')
    try:
        with open(template_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
        return Response(html_content, content_type='text/html', charset='utf-8')
    except FileNotFoundError:
        return Response('<h1>Error: Dashboard Template Not Found</h1><p>Could not find dashboard.html.</p>', 
                        status=404, content_type='text/html')
    
@view_config(route_name='api_system_status_ps', renderer='json')
def api_system_status_ps_view(request):
    """Force PowerShell-based system metrics with ~1.5s sampling cadence."""
    try:
        return get_system_status_ps()
    except Exception as e:
        if logger:
            logger.error(f"Error in api_system_status_ps: {e}")
        return {
            'success': True,
            'status': {
                'cpu_percent': 0.0,
                'mem_percent': 0.0,
                'disk_percent': 0.0,
                'timestamp': datetime.now().isoformat()
            }
        }

@view_config(route_name='api_get_configs', renderer='json')
def api_get_configs_view(request):
    """Get all configuration files with real data and statistics."""
    try:
        result = get_configurations()
        return result
    except Exception as e:
        if logger:
            logger.error(f"Error in api_get_configs: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_save_config', renderer='json', request_method='POST')
def api_save_config_view(request):
    """Save a new configuration file."""
    try:
        try:
            data = request.json_body
        except Exception:
            # fallback to form fields
            data = dict(request.POST or {})
        config_name = data.get('name', '').strip()
        config_data = data.get('config', {})
        # Accept JSON string for config
        if isinstance(config_data, str):
            try:
                config_data = json.loads(config_data)
            except Exception:
                return {'success': False, 'error': 'Invalid config JSON string'}
        
        if not config_name:
            return {'success': False, 'error': 'Configuration name is required'}
        
        if not config_data:
            return {'success': False, 'error': 'Configuration data is required'}
        
        # Save under project BASE_DIR/configs to avoid cwd issues
        configs_dir = Path(BASE_DIR) / 'configs'
        configs_dir.mkdir(exist_ok=True)
        
        config_file = configs_dir / f"{config_name}.json"
        
        # Check if file already exists
        if config_file.exists():
            return {'success': False, 'error': f'Configuration "{config_name}" already exists'}
        
        # Save configuration
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=4, ensure_ascii=False)
        
        if logger:
            logger.info(f"âœ… Configuration saved: {config_name}")
        try:
            add_activity('config', f'Configuración creada: {config_name}', {'name': config_name, 'file': str(config_file)})
        except Exception:
            pass
        
        return {
            'success': True,
            'message': f'Configuration "{config_name}" saved successfully',
            'file_path': str(config_file)
        }
        
    except Exception as e:
        if logger:
            logger.error(f"Error saving config: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_load_config', renderer='json')
def api_load_config_view(request):
    """Load a specific configuration file."""
    try:
        config_name = request.params.get('name', '').strip()
        
        if not config_name:
            return {'success': False, 'error': 'Configuration name is required'}
        
        configs_dir = Path('configs')
        config_file = configs_dir / f"{config_name}.json"
        
        if not config_file.exists():
            return {'success': False, 'error': f'Configuration "{config_name}" not found'}
        
        with open(config_file, 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        
        return {
            'success': True,
            'config': config_data,
            'name': config_name,
            'file_path': str(config_file)
        }
        
    except Exception as e:
        if logger:
            logger.error(f"Error loading config: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_delete_config', renderer='json', request_method='DELETE')
def api_delete_config_view(request):
    """Delete a configuration file."""
    try:
        config_name = request.params.get('name', '').strip()
        
        if not config_name:
            return {'success': False, 'error': 'Configuration name is required'}
        
        configs_dir = Path('configs')
        config_file = configs_dir / f"{config_name}.json"
        
        if not config_file.exists():
            return {'success': False, 'error': f'Configuration "{config_name}" not found'}
        
        # Delete the file
        config_file.unlink()
        
        if logger:
            logger.info(f"ðŸ—‘ï¸ Configuration deleted: {config_name}")
        
        return {
            'success': True,
            'message': f'Configuration "{config_name}" deleted successfully'
        }
        
    except Exception as e:
        if logger:
            logger.error(f"Error deleting config: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_duplicate_config', renderer='json', request_method='POST')
def api_duplicate_config_view(request):
    """Duplicate an existing configuration file."""
    try:
        data = request.json_body
        source_name = data.get('source_name', '').strip()
        new_name = data.get('new_name', '').strip()
        
        if not source_name or not new_name:
            return {'success': False, 'error': 'Both source and new configuration names are required'}
        
        configs_dir = Path('configs')
        source_file = configs_dir / f"{source_name}.json"
        new_file = configs_dir / f"{new_name}.json"
        
        if not source_file.exists():
            return {'success': False, 'error': f'Source configuration "{source_name}" not found'}
        
        if new_file.exists():
            return {'success': False, 'error': f'Configuration "{new_name}" already exists'}
        
        # Load source configuration
        with open(source_file, 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        
        # Save as new configuration
        with open(new_file, 'w', encoding='utf-8') as f:
            json.dump(config_data, f, indent=4, ensure_ascii=False)
        
        if logger:
            logger.info(f"ðŸ“‹ Configuration duplicated: {source_name} -> {new_name}")
        
        return {
            'success': True,
            'message': f'Configuration duplicated as "{new_name}"',
            'file_path': str(new_file)
        }
        
    except Exception as e:
        if logger:
            logger.error(f"Error duplicating config: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_edit_config', renderer='json', request_method=('PUT','POST'))
def api_edit_config_view(request):
    """Edit an existing configuration file - BULLETPROOF VERSION."""
    try:
        # Incoming request debug
        try:
            print(f"🔥 BULLETPROOF: Incoming {request.method} {getattr(request, 'path', '')} -> api_edit_config")
            # Log a safe subset of headers (avoid dumping cookies)
            hdrs = {k: v for k, v in (getattr(request, 'headers', {}) or {}).items() if k.lower() in ['content-type','content-length','user-agent','referer']}
            print(f"🔥 BULLETPROOF: Headers: {hdrs}")
        except Exception as _e:
            print(f"🔥 BULLETPROOF: Could not log request meta: {_e}")

        # Get data from request
        try:
            data = request.json_body
        except Exception:
            data = dict(request.POST or {})
        
        print(f"🔥 BULLETPROOF: Received data: {data}")
        
        config_name = data.get('name', '').strip()
        config_data = data.get('config', {})
        
        print(f"🔥 BULLETPROOF: config_name='{config_name}', config_data keys: {list(config_data.keys()) if config_data else 'None'}")
        
        if not config_name:
            print("🔥 BULLETPROOF: No config name provided")
            return {'success': False, 'error': 'Configuration name is required'}
        
        if not config_data:
            print("🔥 BULLETPROOF: No config data provided")
            return {'success': False, 'error': 'Configuration data is required'}
        
        # FORCE create configs directory if it doesn't exist
        print(f"🔥 BULLETPROOF: BASE_DIR: {BASE_DIR}")
        configs_dir = Path(BASE_DIR) / 'configs'
        print(f"🔥 BULLETPROOF: configs_dir: {configs_dir}")
        configs_dir.mkdir(exist_ok=True)
        config_file = configs_dir / f"{config_name}.json"
        
        print(f"🔥 BULLETPROOF: Target file: {config_file}")
        print(f"🔥 BULLETPROOF: File exists before: {config_file.exists()}")
        
        # ALWAYS SAVE - create file if it doesn't exist
        try:
            with open(config_file, 'w', encoding='utf-8') as f:
                json.dump(config_data, f, indent=2, ensure_ascii=False)
            print(f"🔥 BULLETPROOF: File written successfully")
        except Exception as write_error:
            print(f"🔥 BULLETPROOF: Write error: {write_error}")
            return {'success': False, 'error': f'Could not write file: {write_error}'}
        
        print(f"🔥 BULLETPROOF: File exists after: {config_file.exists()}")
        
        # Log activity
        try:
            add_activity('config', f'Configuración guardada: {config_name}', {'name': config_name, 'file': str(config_file)})
        except Exception as activity_error:
            print(f"🔥 BULLETPROOF: Activity log error (ignored): {activity_error}")
        
        return {
            'success': True,
            'message': f'Configuration "{config_name}" saved successfully',
            'file_path': str(config_file),
            'received': {
                'name': config_name,
                'config_keys': list(config_data.keys())
            },
            'debug_info': {
                'file_exists': config_file.exists(),
                'file_size': config_file.stat().st_size if config_file.exists() else 0
            }
        }
        
    except Exception as e:
        print(f"🔥 BULLETPROOF: Fatal error: {e}")
        import traceback
        traceback.print_exc()
        return {'success': False, 'error': f'Fatal error: {str(e)}'}

@view_config(route_name='api_metrics_rebuild', renderer='json')
def api_metrics_rebuild_view(request):
    """Rebuild metrics.json and activities.json from logs folder."""
    try:
        backfill_metrics_from_logs()
        # Return fresh dashboard snapshot
        stats = get_dashboard_stats().get('stats', {})
        summary = get_deployment_summary_7d().get('summary', {})
        activities = get_recent_activity().get("activities", [])
        return {
            'success': True,
            'message': 'Metrics rebuilt from logs',
            'stats': stats,
            'summary': summary,
            'recent': activities
        }
    except Exception as e:
        if logger:
            logger.error(f"Error rebuilding metrics: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_metrics_inspect', renderer='json')
def api_metrics_inspect_view(request):
    """Return raw metrics.json and a peek of activities for debugging UI numbers."""
    try:
        metrics_data = {}
        if os.path.join(BASE_DIR, "webapp", "data", "metrics.json").exists():
            with open(os.path.join(BASE_DIR, "webapp", "data", "metrics.json"), 'r', encoding='utf-8') as f:
                metrics_data = json.load(f)
        activities = get_recent_activity().get("activities", [])
        return {'success': True, 'metrics': metrics_data, 'activities': activities}
    except Exception as e:
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployment_summary7d', renderer='json')
def api_deployment_summary7d_view(request):
    """Get last-7-day aggregated deployment summary for chart."""
    try:
        summary = get_deployment_summary_7d()
        return {'success': True, 'summary': summary}
    except Exception as e:
        if logger:
            logger.error(f"Error getting deployment summary 7d: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_system_status', renderer='json')
def api_system_status_view(request):
    """Get CPU/Memory/Disk usage."""
    try:
        result = get_system_status()
        return result
    except Exception as e:
        if logger:
            logger.error(f"Error getting system status: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_iis_sites', renderer='json')
def api_iis_sites_view(request):
    """Get IIS sites information."""
    try:
        result = get_iis_sites()
        return result
    except Exception as e:
        if logger:
            logger.error(f"Error getting IIS sites: {e}")
        return {'success': False, 'error': str(e)}

# ----------------------------------------------------------------------------
# IIS VERSIONING ENDPOINTS
# ----------------------------------------------------------------------------

@view_config(route_name='api_iis_site_versions', renderer='json')
def api_iis_site_versions_view(request):
    """List available versions in C:\\inetpub\\wwwroot\\<project>\\V-x.y for a given site name."""
    try:
        site_name = request.params.get('name') or request.GET.get('name')
        if not site_name:
            return {'success': False, 'error': 'Missing site name'}
        # Use the same cleaning used for sites list (strip -"x.y")
        import re
        base = site_name
        m = re.match(r'^(.+?)-"?([0-9]+\.[0-9]+)"?$', base)
        if m:
            base = m.group(1).strip()
        base = base.replace('"', '')
        root = os.path.join('C:\\inetpub\\wwwroot', base)
        versions = []
        if os.path.isdir(root):
            for entry in os.listdir(root):
                # Expect numeric semantic like 1.0, 1.1, 2.0
                try:
                    if re.match(r'^\d+\.\d+$', entry):
                        versions.append(entry)
                except Exception:
                    continue
        versions = sorted(versions, key=lambda v: [int(x) for x in v.split('.')])
        return {'success': True, 'project': base, 'versions': versions}
    except Exception as e:
        if logger:
            logger.error(f"Error listing IIS versions: {e}")
        return {'success': False, 'error': str(e), 'versions': []}

@view_config(route_name='api_iis_site_details', renderer='json')
def api_iis_site_details_view(request):
    """Return exact site name and its bindings, plus detected HTTP ports.
    Query param or GET 'name' provides base or exact site name.
    """
    try:
        site_name = request.params.get('name') or request.GET.get('name') or (
            request.json_body.get('name') if getattr(request, 'json_body', None) else None
        )
        if not site_name:
            return {'success': False, 'error': 'Missing name'}

        base_ps = (
            "$ErrorActionPreference='Stop'; $ConfirmPreference='None'; "
            "try { Import-Module WebAdministration -ErrorAction Stop } catch { } ; "
            "try { Import-Module IISAdministration -ErrorAction Stop } catch { } ; "
        )
        ps = base_ps + (
            f"$n='{site_name}'; "
            "$s = Get-Website | Where-Object { $_.Name -eq $n -or $_.Name -like (\"$n-*\") } | Sort-Object Name -Descending | Select-Object -First 1; "
            "if (-not $s) { throw \"Site not found: $n\" } "
            "$binds = @(); foreach ($b in $s.Bindings.Collection) { $binds += @{ protocol=$b.protocol; info=$b.bindingInformation } } "
            "$httpPorts = @(); foreach ($bb in $binds) { if ($bb.protocol -eq 'http') { $p = ($bb.info -split ':')[1]; if ($p) { $httpPorts += [int]$p } } } "
            "Write-Output (ConvertTo-Json @{ ok=$true; site=$s.Name; bindings=$binds; httpPorts=$httpPorts } -Depth 3)"
        )
        r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, timeout=40)
        if r.returncode != 0:
            return {'success': False, 'error': (r.stderr or r.stdout or '').strip()}
        data = json.loads((r.stdout or '').strip())
        return {'success': True, 'site': data.get('site'), 'bindings': data.get('bindings', []), 'httpPorts': data.get('httpPorts', [])}
    except Exception as e:
        if logger:
            logger.error(f"Error in api_iis_site_details: {e}")
        return {'success': False, 'error': str(e)}
@view_config(route_name='api_iis_site_port_set', renderer='json', request_method='POST')
def api_iis_site_port_set_view(request):
    """Change the HTTP port of a site, preserving IP and host for each http binding.
    It resolves the exact site name from a base name and applies the new port to http bindings only.
    """
    try:
        data = request.json_body
        site_name = data.get('site_name')
        new_port = str(data.get('port') or '').strip()
        if not site_name or not new_port.isdigit():
            return {'success': False, 'error': 'Missing site_name or invalid port'}

        confirm = bool(data.get('confirm', False))
        if not confirm:
            return {
                'success': False,
                'requires_confirmation': True,
                'prompt': (
                    'Confirmar\n'
                    f'Cambiar puerto HTTP de "{site_name}" a {new_port}.\n'
                    '[S] SÃ­  [O] SÃ­ a todo  [N] No  [T] No a todo  [U] Suspender  [?] Ayuda (el valor predeterminado es "S"): '
                )
            }

        base_ps = (
            "$ErrorActionPreference='Stop'; $ConfirmPreference='None'; "
            "try { Import-Module WebAdministration -ErrorAction Stop } catch { } ; "
            "try { Import-Module IISAdministration -ErrorAction Stop } catch { } ; "
        )

        # PowerShell: resolve exact site, edit http bindings to new port, restart site and ensure app pool is started
        ps = base_ps + (
            f"$n='{site_name}'; "
            "$s = Get-Website | Where-Object { $_.Name -eq $n -or $_.Name -like (\"$n-*\") } | Sort-Object Name -Descending | Select-Object -First 1; "
            "if (-not $s) { throw \\\"Site not found: $n\\\" } "
            f"$np = {int(new_port)}; "
            # Enumerate current bindings and rebuild http ones with new port
            "$b = @(); foreach ($x in $s.Bindings.Collection) { $b += @{ protocol=$x.protocol; info=$x.bindingInformation } } "
            "Stop-Website -Name $s.Name; "
            "# Remove existing http bindings\n"
            "foreach ($bx in $b) { if ($bx.protocol -eq 'http') { $parts = $bx.info.Split(':'); $ip = if ($parts.Count -ge 1) { $parts[0] } else { '*' }; $hostHeader = if ($parts.Count -ge 3) { $parts[2] } else { '' }; Remove-WebBinding -Name $s.Name -Protocol 'http' -IPAddress $ip -Port ([int]$parts[1]) -HostHeader $hostHeader -ErrorAction SilentlyContinue } } "
            "# Add http bindings with new port\n"
            "foreach ($bx in $b) { if ($bx.protocol -eq 'http') { $parts = $bx.info.Split(':'); $ip = if ($parts.Count -ge 1) { $parts[0] } else { '*' }; $hostHeader = if ($parts.Count -ge 3) { $parts[2] } else { '' }; New-WebBinding -Name $s.Name -Protocol 'http' -IPAddress $ip -Port $np -HostHeader $hostHeader } } "
            "# Ensure app pool is started before starting the site\n"
            "$poolName = $null; try { $app = Get-WebApplication -Site $s.Name -Name '/'; if ($app -ne $null) { $poolName = $app.applicationPool } } catch {}\n"
            "if (-not $poolName) { try { $poolName = (Get-Item \"IIS:\\Sites\\$($s.Name)\").applicationPool } catch {} }\n"
            "if ($poolName) { try { Start-WebAppPool -Name $poolName } catch {} }\n"
            "# Start site with fallback to appcmd if needed\n"
            "try { Start-Website -Name $s.Name } catch { & $env:windir\\System32\\inetsrv\\appcmd.exe start site /site.name:\"$($s.Name)\" } "
            "$state = (Get-Website -Name $s.Name).State; if ($state -ne 'Started') { throw \\\"Site failed to start: $state\\\" } "
            "Write-Output (ConvertTo-Json @{ ok=$true; site=$s.Name; port=$np })"
        )

        r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return {'success': False, 'error': (r.stderr or r.stdout or '').strip()}
        try:
            info = json.loads((r.stdout or '').strip())
        except Exception:
            info = {'raw': (r.stdout or '').strip()}
        try:
            add_activity('iis', f"Puerto cambiado: {info.get('site', site_name)} -> {info.get('port', new_port)}", 'success')
        except Exception:
            pass
        try:
            add_activity('iis', f"Puerto cambiado: {info.get('site', site_name)} -> {info.get('port', new_port)}", {'site': info.get('site', site_name), 'port': info.get('port', new_port)})
        except Exception:
            if logger:
                logger.warning('Could not add activity to activities.json for port change')
        return {'success': True, 'message': f"Puerto HTTP del sitio actualizado a {new_port}", 'details': info}
    except subprocess.TimeoutExpired:
        return {'success': False, 'error': 'Operation timed out'}
    except Exception as e:
        if logger:
            logger.error(f"Error setting site port: {e}")
        return {'success': False, 'error': str(e)}
@view_config(route_name='api_iis_site_version_set', renderer='json', request_method='POST')
def api_iis_site_version_set_view(request):
    """Upgrade/Downgrade to target version by recreating Site + AppPool with versioned names.
    Convention:
      - Site name: <project>-<x.y>
      - App Pool name: <project>-<x.y>
      - Physical path: C:\\inetpub\\wwwroot\\<project>\\<x.y>
    We preserve bindings and do NOT touch filesystem folders (master and versions remain).
    """
    try:
        data = request.json_body
        site_name = data.get('site_name')
        target_version = (data.get('version') or '').strip()  # plain x.y
        if not site_name or not target_version:
            return {'success': False, 'error': 'Missing site_name or version'}

        import re
        base = site_name
        m = re.match(r'^(.+?)-"?([0-9]+\.[0-9]+)"?$', base)
        if m:
            base = m.group(1).strip()
        base = base.replace('"', '')

        root = os.path.join('C:\\inetpub\\wwwroot', base)
        target_path = os.path.join(root, target_version)
        if not os.path.isdir(target_path):
            return {'success': False, 'error': f'Version path not found: {target_path}'}

        # Ask UI to confirm before destructive site/pool replace
        if not bool(data.get('confirm', False)):
            return {
                'success': False,
                'requires_confirmation': True,
                'prompt': (
                    'Confirmar\n'
                    f'Cambiar {base} a versiÃ³n v{target_version}.\n'
                    'Se detendrÃ¡ y reemplazarÃ¡ el sitio y el AppPool con nombres versionados, '
                    f'manteniendo los mismos bindings y apuntando a {target_path}.\n'
                    '[S] SÃ­  [O] SÃ­ a todo  [N] No  [T] No a todo  [U] Suspender  [?] Ayuda (el valor predeterminado es "S"): '
                )
            }

        # Build PowerShell script to: resolve exact current site, capture bindings + pool, stop & remove, recreate with new names, start and verify
        ps_script = r"""
        $ErrorActionPreference='Stop'; $ConfirmPreference='None'
        try { Import-Module WebAdministration -ErrorAction Stop } catch {}
        try { Import-Module IISAdministration -ErrorAction Stop } catch {}

        function Resolve-SiteName([string]$Base) {
            $s = Get-Website | Where-Object { $_.Name -eq $Base -or $_.Name -like ("$Base-*") } | Sort-Object Name -Descending | Select-Object -First 1
            if ($s) { return $s.Name } else { return $Base }
        }

        $base = '%BASE%'
        $targetVersion = '%TARGET_VERSION%'
        $targetPath = '%TARGET_PATH%'

        $currentSiteName = Resolve-SiteName -Base $base
        $site = Get-Website -Name $currentSiteName -ErrorAction SilentlyContinue
        if (-not $site) { throw "Site not found: $currentSiteName" }

        # Detect current version (best-effort from name)
        $curVer = ''
        if ($currentSiteName -match '^(.+?)-([0-9]+\.[0-9]+)$') { $curVer = $Matches[2] }
        if ($curVer -eq $targetVersion) {
            Write-Output (ConvertTo-Json @{ ok=$true; same=$true; current=$curVer; base=$base; site=$currentSiteName })
            exit 0
        }

        # Capture bindings and current app pool
        $bindings = @()
        foreach ($b in $site.Bindings.Collection) {
            $bindings += @{ protocol=$b.protocol; info=$b.bindingInformation }
        }
        # Try to get the pool from the root application
        $poolName = $null
        try {
            $app = Get-WebApplication -Site $currentSiteName -Name '/'
            if ($app -ne $null -and $app.applicationPool -ne $null) { $poolName = $app.applicationPool }
        } catch {}
        if (-not $poolName) {
            # Fallback: many setups use pool same as site
            $poolName = $currentSiteName
        }

        # Stop site and pool (ignore failures)
        try { Stop-Website -Name $currentSiteName } catch {}
        try { Stop-WebAppPool -Name $poolName } catch {}

        # Remove old site and pool (ignore failures)
        try { Remove-Website -Name $currentSiteName -Confirm:$false } catch {}
        try { Remove-WebAppPool -Name $poolName -Confirm:$false } catch {
            try { & $env:windir\System32\inetsrv\appcmd.exe delete apppool "$poolName" } catch {}
        }

        # New names (versioned)
        $newSiteName = "$base-$targetVersion"
        $newPoolName = $newSiteName

        # Create new pool
        New-WebAppPool -Name $newPoolName | Out-Null

        # Create new site with first binding, then add the rest
        if ($bindings.Count -eq 0) {
            # Default binding to preserve port 80
            New-Website -Name $newSiteName -Port 80 -PhysicalPath $targetPath -ApplicationPool $newPoolName | Out-Null
        } else {
            # Use first binding to create
            $b0 = $bindings[0]
            $parts = $b0.info.Split(':')
            $ip = if ($parts.Count -ge 1) { $parts[0] } else { '*' }
            $port = if ($parts.Count -ge 2) { [int]$parts[1] } else { 80 }
            # NOTE: $host is a reserved PS variable; use $hostHeader instead
            $hostHeader = if ($parts.Count -ge 3) { $parts[2] } else { '' }
            New-Website -Name $newSiteName -PhysicalPath $targetPath -ApplicationPool $newPoolName -IPAddress $ip -Port $port -HostHeader $hostHeader | Out-Null
            # Add remaining bindings
            if ($bindings.Count -gt 1) {
                for ($i=1; $i -lt $bindings.Count; $i++) {
                    $bi = $bindings[$i]
                    $pp = $bi.info.Split(':')
                    $ip2 = if ($pp.Count -ge 1) { $pp[0] } else { '*' }
                    $port2 = if ($pp.Count -ge 2) { [int]$pp[1] } else { 80 }
                    $hostHeader2 = if ($pp.Count -ge 3) { $pp[2] } else { '' }
                    New-WebBinding -Name $newSiteName -Protocol $bi.protocol -IPAddress $ip2 -Port $port2 -HostHeader $hostHeader2 | Out-Null
                }
            }
        }

        # Start pool and site
        try { Start-WebAppPool -Name $newPoolName } catch {}
        Start-Website -Name $newSiteName

        # Verify
        $state = (Get-Website -Name $newSiteName).State
        if ($state -ne 'Started') { throw "Site failed to start: $state" }

        Write-Output (ConvertTo-Json @{ ok=$true; base=$base; from=$currentSiteName; to=$newSiteName; version=$targetVersion })
        exit 0
        """

        ps_script = ps_script.replace('%BASE%', base.replace("'", "''")) \
                             .replace('%TARGET_VERSION%', target_version.replace("'", "''")) \
                             .replace('%TARGET_PATH%', target_path.replace("'", "''"))

        result = subprocess.run(['powershell', '-NoProfile', '-Command', ps_script], capture_output=True, text=True, timeout=90)
        stdout = (result.stdout or '').strip()
        stderr = (result.stderr or '').strip()
        if result.returncode != 0:
            return {'success': False, 'error': stderr or stdout or 'PowerShell error'}

        # Parse JSON-ish output if present
        try:
            info = json.loads(stdout)
        except Exception:
            info = {'raw': stdout}

        # Update activity feed
        try:
            if info and info.get('ok'):
                add_activity('iis', f"VersiÃ³n aplicada: {base} -> v{target_version}", 'success')
            elif info and info.get('same'):
                add_activity('iis', f"Sin cambios: {base} ya estÃ¡ en v{info.get('current')}", 'info')
        except Exception:
            pass

        if info and info.get('same'):
            return {'success': True, 'message': f'{base} ya estÃ¡ en v{info.get("current")}', 'unchanged': True}
        return {'success': True, 'message': f'{base} cambiado a v{target_version}', 'details': info}
    except subprocess.TimeoutExpired:
        return {'success': False, 'error': 'Operation timed out'}
    except Exception as e:
        if logger:
            logger.error(f"Error setting site version: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_iis_action', renderer='json', request_method='POST')
def api_iis_action_view(request):
    """Handle IIS site actions (start, stop, restart)."""
    try:
        data = request.json_body
        action = data.get('action')
        target = (data.get('target') or 'site').lower()
        site_name = data.get('site_name')
        pool_name = data.get('pool_name')
        
        if not action:
            return {'success': False, 'error': 'Missing action'}
        if target == 'site' and not site_name:
            return {'success': False, 'error': 'Missing site_name for site action'}
        if target == 'pool' and not pool_name:
            return {'success': False, 'error': 'Missing pool_name for pool action'}
        # Optional web-driven confirmation
        confirm = bool(data.get('confirm', False))
        if not confirm:
            # Build a friendly PowerShell-like confirmation message for the UI
            if target == 'pool':
                op_map = { 'start': 'Start-WebAppPool', 'stop': 'Stop-WebAppPool', 'restart': 'Restart-WebAppPool', 'recycle': 'Recycle Application Pool' }
                res_name = pool_name
            else:
                op_map = { 'start': 'Start-IISSite', 'stop': 'Stop-IISSite', 'restart': 'Restart-IISSite' }
                res_name = site_name
            op = op_map.get(action, action)
            prompt_lines = [
                'Confirmar',
                'Â¿EstÃ¡ seguro de que desea realizar esta acciÃ³n?',
                f'Se estÃ¡ realizando la operaciÃ³n "{op}" en el destino "{res_name}".',
                '[S] SÃ­  [O] SÃ­ a todo  [N] No  [T] No a todo  [U] Suspender  [?] Ayuda (el valor predeterminado es "S"): '
            ]
            return {
                'success': False,
                'requires_confirmation': True,
                'prompt': "\n".join(prompt_lines)
            }

        if not iis_manager:
            return {'success': False, 'error': 'IIS Manager not available'}
        
        # Execute IIS action using PowerShell commands
        success = False
        message = f'Action {action} on {target} {(pool_name if target=="pool" else site_name)}'
        
        try:
            # Ensure IIS modules are available and suppress interactive confirmations
            base_ps = (
                "$ErrorActionPreference='Stop'; $ConfirmPreference='None'; "
                "try { Import-Module WebAdministration -ErrorAction Stop } catch { } ; "
                "try { Import-Module IISAdministration -ErrorAction Stop } catch { } ; "
            )

            # Resolve exact IIS site name if a base name was provided (e.g., 'pp-grupo-gsam' -> 'pp-grupo-gsam-1.1')
            def resolve_site_name(name: str) -> str:
                try:
                    ps = (
                        base_ps +
                        f"$n='{site_name}'; "
                        "$s = Get-Website | Where-Object { $_.Name -eq $n -or $_.Name -like (\"$n-*\") } | Sort-Object Name -Descending | Select-Object -First 1; "
                        "if ($s) { $s.Name } else { $n }"
                    )
                    r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, timeout=20)
                    n = (r.stdout or '').strip()
                    return n or name
                except Exception:
                    return name

            site_name = resolve_site_name(site_name)
            if target == 'pool':
                # Pool actions
                if action == 'start':
                    cmd = base_ps + f"Start-WebAppPool -Name '{pool_name}'"
                elif action == 'stop':
                    cmd = base_ps + f"Stop-WebAppPool -Name '{pool_name}'"
                elif action in ('restart','recycle'):
                    # Prefer Restart-WebAppPool, fallback to Stop+Start, and last to appcmd recycle
                    cmd = base_ps + (
                        f"if (Get-Command Restart-WebAppPool -ErrorAction SilentlyContinue) {{ "
                        f"    Restart-WebAppPool -Name '{pool_name}' "
                        f"}} else {{ "
                        f"    try {{ Stop-WebAppPool -Name '{pool_name}'; Start-WebAppPool -Name '{pool_name}' }} "
                        f"    catch {{ & $env:windir\\System32\\inetsrv\\appcmd.exe recycle apppool '{pool_name}' }} "
                        f"}}"
                    )
                else:
                    return {'success': False, 'error': f'Unknown pool action: {action}'}
                result = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], capture_output=True, text=True, timeout=30)
                success = result.returncode == 0
                if not success and 'appcmd.exe' not in (cmd or ''):
                    message = f'Failed to {action} pool: {result.stderr or result.stdout}'
                else:
                    message = f'Pool {pool_name} {action} executed successfully' if success else f'Pool {pool_name} {action} may have failed'
            elif action == 'start':
                # Prefer WebAdministration Start-Website to avoid prompts; fallback to IISAdministration
                cmd = base_ps + (
                    f"if (Get-Command Start-Website -ErrorAction SilentlyContinue) {{ Start-Website -Name '{site_name}' }} "
                    f"elseif (Get-Command Start-IISSite -ErrorAction SilentlyContinue) {{ Start-IISSite -Name '{site_name}' }} "
                    f"else {{ & $env:windir\\System32\\inetsrv\\appcmd.exe start site /site.name:\"{site_name}\" }}"
                )
                result = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], 
                                      capture_output=True, text=True, timeout=30)
                # Verify real state after action
                check_cmd = (
                    base_ps + f"$s=(Get-Website -Name '{site_name}').State; if(!$s){{$s='unknown'}}; Write-Output $s"
                )
                check = subprocess.run(['powershell', '-NoProfile', '-Command', check_cmd], capture_output=True, text=True, timeout=20)
                state = (check.stdout or '').strip().lower()
                success = state == 'started'
                message = f"Site {site_name} started successfully" if success else f"Failed to start site: {(result.stderr or result.stdout or state) }"
                
            elif action == 'stop':
                cmd = base_ps + (
                    f"if (Get-Command Stop-Website -ErrorAction SilentlyContinue) {{ Stop-Website -Name '{site_name}' }} "
                    f"elseif (Get-Command Stop-IISSite -ErrorAction SilentlyContinue) {{ Stop-IISSite -Name '{site_name}' }} "
                    f"else {{ & $env:windir\\System32\\inetsrv\\appcmd.exe stop site /site.name:\"{site_name}\" }}"
                )
                result = subprocess.run(['powershell', '-NoProfile', '-Command', cmd], 
                                      capture_output=True, text=True, timeout=30)
                # Verify real state after action
                check_cmd = (
                    base_ps + f"$s=(Get-Website -Name '{site_name}').State; if(!$s){{$s='unknown'}}; Write-Output $s"
                )
                check = subprocess.run(['powershell', '-NoProfile', '-Command', check_cmd], capture_output=True, text=True, timeout=20)
                state = (check.stdout or '').strip().lower()
                success = state == 'stopped'
                message = f"Site {site_name} stopped successfully" if success else f"Failed to stop site: {(result.stderr or result.stdout or state) }"
                
            elif action == 'restart':
                # Stop then start
                stop_cmd = base_ps + (
                    f"if (Get-Command Stop-Website -ErrorAction SilentlyContinue) {{ Stop-Website -Name '{site_name}' }} "
                    f"elseif (Get-Command Stop-IISSite -ErrorAction SilentlyContinue) {{ Stop-IISSite -Name '{site_name}' }} "
                    f"else {{ & $env:windir\\System32\\inetsrv\\appcmd.exe stop site /site.name:\"{site_name}\" }}"
                )
                start_cmd = base_ps + (
                    f"if (Get-Command Start-Website -ErrorAction SilentlyContinue) {{ Start-Website -Name '{site_name}' }} "
                    f"elseif (Get-Command Start-IISSite -ErrorAction SilentlyContinue) {{ Start-IISSite -Name '{site_name}' }} "
                    f"else {{ & $env:windir\\System32\\inetsrv\\appcmd.exe start site /site.name:\"{site_name}\" }}"
                )
                
                stop_result = subprocess.run(['powershell', '-NoProfile', '-Command', stop_cmd], 
                                           capture_output=True, text=True, timeout=30)
                if stop_result.returncode == 0:
                    import time
                    time.sleep(2)  # Wait 2 seconds
                    start_result = subprocess.run(['powershell', '-NoProfile', '-Command', start_cmd], 
                                                capture_output=True, text=True, timeout=30)
                    # Verify real state
                    check_cmd = (
                        base_ps + f"$s=(Get-Website -Name '{site_name}').State; if(!$s){{$s='unknown'}}; Write-Output $s"
                    )
                    check = subprocess.run(['powershell', '-NoProfile', '-Command', check_cmd], capture_output=True, text=True, timeout=20)
                    state = (check.stdout or '').strip().lower()
                    success = state == 'started'
                    message = f"Site {site_name} restarted successfully" if success else f"Failed to restart site: {(start_result.stderr or start_result.stdout or state)}"
                else:
                    success = False
                    message = f'Failed to stop site before restart: {stop_result.stderr or stop_result.stdout}'
            else:
                return {'success': False, 'error': f'Unknown action: {action}'}
                
        except subprocess.TimeoutExpired:
            success = False
            message = f'Timeout executing {action} on {site_name}'
        except Exception as e:
            success = False
            message = f'Error executing {action}: {str(e)}'
        
        if logger:
            if success:
                logger.info(message)
            else:
                logger.error(message)
        
        return {'success': success, 'message': message}
        
    except Exception as e:
        if logger:
            logger.error(f"Error in IIS action: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployments', renderer='json')
def api_deployments_view(request):
    """Get deployment history."""
    try:
        result = get_deployment_history()
        return result
    except Exception as e:
        if logger:
            logger.error(f"Error getting deployments: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_open_folder', renderer='json', request_method='POST')
def api_open_folder_view(request):
    """Open folder in file explorer."""
    try:
        data = request.json_body
        folder_type = data.get('folder')
        
        folder_paths = {
            'terminal': os.getcwd(),
            'logs': './logs',
            'configs': './configs',
            'deploys': './deploy'
        }
        
        folder_path = folder_paths.get(folder_type)
        if not folder_path:
            return {'success': False, 'error': f'Unknown folder type: {folder_type}'}
        
        # Open folder in Windows Explorer
        if os.path.exists(folder_path):
            os.startfile(os.path.abspath(folder_path))
            return {'success': True, 'message': f'Opened {folder_type} folder'}
        else:
            return {'success': False, 'error': f'Folder does not exist: {folder_path}'}
            
    except Exception as e:
        logger.error(f"Error opening folder: {e}")
        return {'success': False, 'error': str(e)}

# ============================================================================
# NEW API ENDPOINTS FOR DASHBOARD FUNCTIONALITY
# ============================================================================

@view_config(route_name='api_dashboard_stats', renderer='json')
def api_dashboard_stats_view(request):
    """Get dashboard statistics."""
    try:
        result = get_dashboard_stats()
        if logger:
            logger.info(f"Dashboard stats result: {result}")
        return result
    except Exception as e:
        if logger:
            logger.error(f"Error getting dashboard stats: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_recent_activity', renderer='json')
def api_recent_activity_view(request):
    """Get recent activity items."""
    try:
        result = get_recent_activity()
        return result
    except Exception as e:
        if logger:
            logger.error(f" Error en api_recent_activity_view: {str(e)}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_recent_activity_clear', renderer='json', request_method='POST')
def api_recent_activity_clear_view(request):
    """Clear all recent activity items."""
    try:
        # Clear memory activities
        with activity_lock:
            recent_activities.clear()
        
        # Clear disk activities
        activities_path = os.path.join(BASE_DIR, 'webapp', 'data', 'activities.json')
        if os.path.exists(activities_path):
            with open(activities_path, 'w', encoding='utf-8') as f:
                json.dump([], f)
        if logger:
            logger.info(" Activities cleared successfully")
        return {
            'success': True,
            'message': 'Actividad reciente limpiada correctamente'
        }
    except Exception as e:
        if logger:
            logger.error(f" Error clearing activities: {str(e)}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployment_history', renderer='json')
def api_deployment_history_view(request):
    """Get deployment history."""
    try:
        q = request.params.get('q', '')
        status = request.params.get('status', '')
        page = request.params.get('page', '1')
        page_size = request.params.get('page_size', '10')
        if logger:
            logger.info(f"Deployment history request: q={q}, status={status}, page={page}, page_size={page_size}")
        result = get_deployment_history(q, status, int(page or 1), int(page_size or 10))
        if logger:
            logger.info(f"Deployment history result: {result}")
        return result
    except Exception as e:
        if logger:
            logger.error(f"Error getting deployment history: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployment_start', renderer='json', request_method='POST')
def api_deployment_start_view(request):
    """Start a new deployment."""
    try:
        # Get form data
        deployment_type = request.POST.get('deployment_type')
        enable_logging = request.POST.get('enable_logging') == 'true'
        
        if not deployment_type:
            return {'success': False, 'error': 'Deployment type is required'}
        
        # Generate deployment ID
        deployment_id = f"deploy_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        
        # Create deployment configuration
        config_data = {
            'deployment_type': deployment_type,
            'enable_logging': enable_logging,
            'timestamp': datetime.now().isoformat()
        }
        
        # Add type-specific parameters
        if deployment_type == 'local':
            config_data.update({
                'source_path': request.POST.get('source_path'),
                'destination_path': request.POST.get('destination_path')
            })
        elif deployment_type == 'remote':
            config_data.update({
                'source_path': request.POST.get('source_path'),
                'remote_host': request.POST.get('remote_host'),
                'remote_user': request.POST.get('remote_user'),
                'remote_path': request.POST.get('remote_path'),
                'ssh_key': request.POST.get('ssh_key')
            })
        elif deployment_type == 'github':
            config_data.update({
                'github_url': request.POST.get('github_url'),
                'github_token': request.POST.get('github_token'),
                'branch': request.POST.get('branch', 'main'),
                'destination_path': request.POST.get('destination_path')
            })
        elif deployment_type == 'iis':
            config_data.update({
                'source_path': request.POST.get('source_path'),
                'site_name': request.POST.get('site_name'),
                'port': request.POST.get('port', '8080'),
                'app_pool': request.POST.get('app_pool', 'DefaultAppPool')
            })
        
        # Store deployment in active deployments
        with _deploy_lock:
            active_deployments[deployment_id] = {
                'id': deployment_id,
                'status': 'starting',
                'progress': 0,
                'title': 'Iniciando despliegue...',
                'message': 'Preparando configuraciÃ³n...',
                'logs': ['Deployment iniciado'],
                'config': config_data,
                'start_time': datetime.now().isoformat()
            }
        # Record activity: deployment started
        try:
            add_activity('deployment', f'Despliegue iniciado: {deployment_id}', 'info')
        except Exception:
            pass
        
        # Start deployment in background thread
        def run_deployment():
            try:
                # Simulate deployment process
                stages = [
                    (10, 'Validando configuraciÃ³n...', 'ConfiguraciÃ³n validada'),
                    (25, 'Preparando archivos...', 'Archivos preparados'),
                    (50, 'Ejecutando deployment...', 'Deployment en progreso'),
                    (75, 'Verificando resultado...', 'VerificaciÃ³n completada'),
                    (100, 'Deployment completado', 'Deployment exitoso')
                ]
                
                for progress, title, log_msg in stages:
                    import time
                    time.sleep(2)  # Simulate work
                    
                    with _deploy_lock:
                        if deployment_id in active_deployments:
                            active_deployments[deployment_id].update({
                                'progress': progress,
                                'title': title,
                                'message': log_msg
                            })
                            active_deployments[deployment_id]['logs'].append(log_msg)
                
                # Mark as completed
                with _deploy_lock:
                    if deployment_id in active_deployments:
                        active_deployments[deployment_id].update({
                            'status': 'completed',
                            'success': True,
                            'end_time': datetime.now().isoformat()
                        })
                # Update metrics
                try:
                    pass  # metrics_store.increment_total removed
                    pass  # metrics_store.increment_daily removed.strftime('%Y-%m-%d'), 'success')
                    add_activity('deployment', f'Despliegue finalizado: {deployment_id}', 'success')
                except Exception:
                    pass
                        
                # Write to log file if logging enabled
                if enable_logging:
                    log_file = Path('logs') / f'deployment_{deployment_id}.log'
                    with open(log_file, 'w', encoding='utf-8') as f:
                        f.write(f"Deployment ID: {deployment_id}\\n")
                        f.write(f"Type: {deployment_type}\\n")
                        f.write(f"Start: {config_data['timestamp']}\\n")
                        f.write(f"Status: Completed successfully\\n")
                        f.write("\\nLogs:\\n")
                        for log_entry in active_deployments[deployment_id]['logs']:
                            f.write(f"- {log_entry}\\n")
                        
            except Exception as e:
                with _deploy_lock:
                    if deployment_id in active_deployments:
                        active_deployments[deployment_id].update({
                            'status': 'completed',
                            'success': False,
                            'error': str(e),
                            'end_time': datetime.now().isoformat()
                        })
                try:
                    pass  # metrics_store.increment_total removed
                    pass  # metrics_store.increment_daily removed.strftime('%Y-%m-%d'), 'failure')
                    add_activity('deployment', f'Despliegue fallido: {deployment_id}', 'error')
                except Exception:
                    pass
        
        # Start deployment thread
        deployment_thread = threading.Thread(target=run_deployment)
        deployment_thread.daemon = True
        deployment_thread.start()
        
        return {
            'success': True,
            'deployment_id': deployment_id,
            'message': 'Deployment started successfully'
        }
        
    except Exception as e:
        if logger:
            logger.error(f"Error starting deployment: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployment_status_id', renderer='json')
def api_deployment_status_view(request):
    """Get deployment status by ID."""
    try:
        deployment_id = request.matchdict['deployment_id']
        
        with _deploy_lock:
            if deployment_id in active_deployments:
                deployment = active_deployments[deployment_id].copy()
                return {'success': True, **deployment}
            else:
                return {'success': False, 'error': 'Deployment not found'}
                
    except Exception as e:
        if logger:
            logger.error(f"Error getting deployment status: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployment_stop_id', renderer='json', request_method='POST')
def api_deployment_stop_view(request):
    """Stop deployment by ID."""
    try:
        deployment_id = request.matchdict['deployment_id']
        
        with _deploy_lock:
            if deployment_id in active_deployments:
                active_deployments[deployment_id].update({
                    'status': 'completed',
                    'success': False,
                    'message': 'Deployment stopped by user',
                    'end_time': datetime.now().isoformat()
                })
                return {'success': True, 'message': 'Deployment stopped successfully'}
            else:
                return {'success': False, 'error': 'Deployment not found'}
                
    except Exception as e:
        if logger:
            logger.error(f"Error stopping deployment: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_config_by_name', renderer='json')
def api_config_by_name_view(request):
    """Handle configuration actions based on the action in the URL."""
    try:
        action = request.matchdict['config_name']  # This is actually the action (load, delete, duplicate, etc.)
        
        if action == 'load':
            return api_load_config_view(request)
        elif action == 'delete':
            return api_delete_config_view(request)
        elif action == 'duplicate':
            return api_duplicate_config_view(request)
        else:
            # If it's not a known action, treat it as a config name
            config_file = Path(BASE_DIR) / 'configs' / f'{action}.json'
            
            if config_file.exists():
                with open(config_file, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                return {'success': True, 'config': config_data}
            else:
                return {'success': False, 'error': 'Configuration not found'}
            
    except Exception as e:
        if logger:
            logger.error(f"Error in config action: {e}")
        return {'success': False, 'error': str(e)}

# ============================================================================
# ENHANCED UTILITY FUNCTIONS
# ============================================================================

def get_real_iis_sites():
    """Get real IIS sites using PowerShell."""
    try:
        # Use WebAdministration with Get-Website and extract BindingInformation reliably
        ps_script = r"""
        $ErrorActionPreference='SilentlyContinue'
        try { Import-Module WebAdministration -ErrorAction Stop } catch {}
        $results = @()
        Get-Website | ForEach-Object {
            $name = $_.Name
            $state = $_.State.ToString()
            $bindingInfo = $null
            try { $bindingInfo = ($_.Bindings.Collection.BindingInformation | Select-Object -First 1) } catch { $bindingInfo = $null }
            $port = 80
            if ($bindingInfo -and ($bindingInfo -match ':(\d+):')) { $port = [int]$matches[1] }
            # AppPool best-effort: default to Name + 'Pool'
            $appPool = ($name + 'Pool')
            $results += [PSCustomObject]@{
                Name        = $name
                State       = $state
                AppPool     = $appPool
                Version     = 'v4.0'
                Port        = $port
                BindingInfo = $bindingInfo
            }
        }
        $results | ConvertTo-Json -Depth 5
        """
        result = subprocess.run(['powershell', '-NoProfile', '-Command', ps_script],
                                 capture_output=True, text=True, timeout=30)
        
        if result.returncode == 0 and result.stdout.strip():
            sites_data = json.loads(result.stdout)
            
            # Handle single site (not array)
            if isinstance(sites_data, dict):
                sites_data = [sites_data]
            
            # Format for frontend
            sites = []
            import re
            name_ver_re = re.compile(r'^(.+?)-"?([0-9]+\.[0-9]+)"?$', re.IGNORECASE)
            for site in sites_data:
                # Normalize state in a robust, case-insensitive way
                raw_state = str(site.get('State', 'Unknown')).strip().lower()
                status_map = {
                    # English
                    'started': 'running', 'running': 'running',
                    'stopped': 'stopped', 'stopping': 'stopping', 'starting': 'starting',
                    # Spanish variants observed in some locales
                    'iniciado': 'running', 'en ejecuciÃ³n': 'running',
                    'detenido': 'stopped', 'deteniendo': 'stopping', 'iniciando': 'starting'
                }
                # Prefer AppPool returned from PS if available
                raw_name = site.get('Name', 'Unknown') or 'Unknown'
                # Extract version from Site Name like: project-"1.0" -> version=1.0
                version_val = (site.get('Version', 'v4.0') or 'v4.0')
                m = name_ver_re.match(raw_name)
                clean_name = raw_name
                if m:
                    clean_name = m.group(1).strip()
                    ver = m.group(2).strip()
                    if ver:
                        version_val = f"v{ver}"
                app_pool = site.get('AppPool') or f"{raw_name}Pool"
                # Also sanitize app pool name by removing trailing -"x.y" if present
                m2 = name_ver_re.match(app_pool)
                if m2:
                    app_pool = m2.group(1).strip()
                # Remove any stray quotes from app pool
                app_pool = app_pool.replace('"', '')
                port_val = str(site.get('Port', '80'))
                binding_info = site.get('BindingInfo') or f"*:{port_val}:"
                sites.append({
                    'name': clean_name,
                    'status': status_map.get(raw_state, 'unknown'),
                    'appPool': app_pool,
                    'version': version_val,
                    'bindings': [binding_info],
                    'port': int(port_val) if port_val.isdigit() else 80
                })
            
            # If data quality looks suspicious, use appcmd.exe to refine status and ports
            try:
                run_appcmd = False
                if sites:
                    # Heuristic: if more than half of the sites have port 80 and there are >1 sites, verify with appcmd
                    ports = [int(s.get('port', 0) or 0) for s in sites]
                    same80 = sum(1 for p in ports if p == 80)
                    if len(sites) > 1 and (same80 >= max(1, len(sites)//2)):
                        run_appcmd = True
                if run_appcmd:
                    appcmd = os.path.join(os.environ.get('windir', 'C:\\Windows'), 'System32', 'inetsrv', 'appcmd.exe')
                    if os.path.exists(appcmd):
                        res = subprocess.run([appcmd, 'list', 'site'], capture_output=True, text=True, timeout=8)
                        if res.returncode == 0 and res.stdout:
                            name_to_state: dict = {}
                            name_to_port: dict = {}
                            for ln in res.stdout.splitlines():
                                ln = ln.strip()
                                if not ln:
                                    continue
                                # Example: SITE "jbl-mantenimiento-1.0" (id:3,bindings:http/*:8089:,state:Started)
                                try:
                                    nm = ln.split('"')[1]
                                    inner = ln.split('(')[-1].split(')')[0]
                                    # state
                                    if 'state:' in inner:
                                        st = inner.split('state:')[-1].split(',')[0].strip().lower()
                                        name_to_state[nm] = 'running' if st in ('started','running') else (
                                            'stopped' if st == 'stopped' else 'starting')
                                    # port
                                    if 'bindings:' in inner:
                                        bind_seg = inner.split('bindings:')[-1]
                                        # Try to extract first :port:
                                        try:
                                            prt = int(bind_seg.split(':')[1])
                                            name_to_port[nm] = prt
                                        except Exception:
                                            pass
                                except Exception:
                                    continue
                            # Merge corrections by matching original site name (with or without version suffix)
                            for s in sites:
                                nm = s.get('name')
                                # Try exact match first; if not, try to find a key that startswith nm
                                match_key = None
                                if nm in name_to_port or nm in name_to_state:
                                    match_key = nm
                                else:
                                    for k in name_to_port.keys():
                                        if str(k).lower().startswith(str(nm).lower()):
                                            match_key = k
                                            break
                                if match_key:
                                    if match_key in name_to_port:
                                        prt = name_to_port[match_key]
                                        s['port'] = prt
                                        s['bindings'] = [f"*:{prt}:"]
                                    if match_key in name_to_state:
                                        s['status'] = name_to_state[match_key]
            except Exception:
                pass

            return sites
        else:
            # Return fallback data if PowerShell fails
            return [
                {
                    'name': 'Default Web Site',
                    'status': 'running',
                    'appPool': 'DefaultAppPool',
                    'version': 'v4.0',
                    'bindings': ['*:80:']
                },
                {
                    'name': 'WebApp',
                    'status': 'running',
                    'appPool': 'WebAppPool',
                    'version': 'v4.0',
                    'bindings': ['*:8080:']
                }
            ]
            
    except Exception as e:
        if logger:
            logger.warning(f"Error getting real IIS sites: {e}")
        # Return fallback data
        return [
            {
                'name': 'Default Web Site',
                'status': 'running',
                'appPool': 'DefaultAppPool',
                'version': 'v4.0',
                'bindings': ['*:80:']
            }
        ]

def get_iis_pools() -> List[Dict[str, Any]]:
    """Collect IIS application pools with state, runtime version, mode and attached sites count."""
    try:
        ps_script = r"""
        $ErrorActionPreference='SilentlyContinue'
        try { Import-Module IISAdministration -ErrorAction Stop } catch {
            try { Import-Module WebAdministration -ErrorAction Stop } catch { }
        }
        $pools = Get-IISAppPool
        $sites = Get-IISSite
        $results = @()
        foreach ($p in $pools) {
            $count = 0
            try {
                foreach ($s in $sites) {
                    try {
                        $app = ($s.Applications | Select-Object -First 1)
                        if ($app -ne $null -and $app.ApplicationPoolName -eq $p.Name) { $count += 1 }
                    } catch { }
                }
            } catch { $count = 0 }
            $mode = try { $p.managedPipelineMode } catch { 'Integrated' }
            $ver  = try { $p.managedRuntimeVersion } catch { 'v4.0' }
            $state = try { (Get-WebAppPoolState -Name $p.Name).Value } catch { try { $p.state } catch { 'Unknown' } }
            $results += [PSCustomObject]@{
                Name   = $p.Name
                State  = $state
                Mode   = $mode
                NetVer = $ver
                Sites  = $count
            }
        }
        $results | ConvertTo-Json -Depth 5
        """
        r = subprocess.run(['powershell', '-NoProfile', '-Command', ps_script], capture_output=True, text=True, timeout=30)
        pools: List[Dict[str, Any]] = []
        if r.returncode == 0 and r.stdout.strip():
            data = json.loads(r.stdout)
            if isinstance(data, dict):
                data = [data]
            for p in data or []:
                raw_state = str(p.get('State','Unknown')).strip().lower()
                status_map = {
                    # English
                    'started':'running','running':'running',
                    'stopped':'stopped','stopping':'stopping','starting':'starting',
                    # Spanish
                    'iniciado':'running','en ejecuciÃ³n':'running',
                    'detenido':'stopped','deteniendo':'stopping','iniciando':'starting'
                }
                # Clean pool name of trailing -"x.y"
                nm = p.get('Name','Unknown') or 'Unknown'
                try:
                    import re
                    m = re.match(r'^(.+?)-"?([0-9]+\.[0-9]+)"?$', nm)
                    if m:
                        nm = m.group(1).strip()
                except Exception:
                    pass
                nm = nm.replace('"','')
                pools.append({
                    'name': nm,
                    'status': status_map.get(raw_state,'unknown'),
                    'version': p.get('NetVer','v4.0') or 'v4.0',
                    'mode': str(p.get('Mode','Integrated') or 'Integrated'),
                    'sites': int(p.get('Sites',0) or 0)
                })
        # If many pools are not clearly running/stopped, try appcmd fallback
        try:
            if pools:
                unknown_cnt = sum(1 for x in pools if (x.get('status') or '').lower() not in ('running','stopped','starting','stopping'))
                if unknown_cnt == len(pools) or unknown_cnt >= max(1, len(pools)//2):
                    appcmd = os.path.join(os.environ.get('windir', 'C:\\Windows'), 'System32', 'inetsrv', 'appcmd.exe')
                    if os.path.exists(appcmd):
                        res = subprocess.run([appcmd, 'list', 'apppool'], capture_output=True, text=True, timeout=6)
                        if res.returncode == 0 and res.stdout:
                            name_to_state = {}
                            for ln in res.stdout.splitlines():
                                ln = ln.strip()
                                if not ln:
                                    continue
                                # Example: APPPOOL "DefaultAppPool" (MgdVersion:v4.0,MgdMode:Integrated,state:Started)
                                try:
                                    name = ln.split('"')[1]
                                    inner = ln.split('(')[-1].split(')')[0]
                                    if 'state:' in inner:
                                        st = inner.split('state:')[-1].split(',')[0].strip().lower()
                                        name_to_state[name] = 'running' if st in ('started','running') else ('stopped' if st == 'stopped' else 'starting')
                                except Exception:
                                    continue
                            for x in pools:
                                if x.get('name') in name_to_state:
                                    x['status'] = name_to_state[x['name']]
        except Exception:
            pass

        return pools
    except Exception as e:
        if logger:
            logger.warning(f"âš ï¸ Error getting IIS pools: {e}")
        return []

# Update get_iis_sites to use real data and include pools for frontend table
def get_iis_sites():
    """Get IIS sites information with real data and matching pools list."""
    try:
        sites = get_real_iis_sites()
        # Normalize: ensure each site has a 'port' and consistent bindings
        import re
        norm_sites = []
        for s in sites or []:
            port = s.get('port')
            bindings = s.get('bindings') or []
            # Try to derive port from bindings if missing or falsy
            if not port:
                for b in bindings:
                    try:
                        if isinstance(b, str):
                            m = re.search(r":(\d{1,5}):", b)
                            if m:
                                port = int(m.group(1))
                                break
                        elif isinstance(b, dict):
                            if 'port' in b and str(b['port']).isdigit():
                                port = int(b['port'])
                                break
                            bi = b.get('bindingInformation') or b.get('info')
                            if isinstance(bi, str):
                                m = re.search(r":(\d{1,5}):", bi)
                                if m:
                                    port = int(m.group(1))
                                    break
                    except Exception:
                        continue
            # As a last resort, default to 80
            if not port:
                port = 80
            # Ensure bindings has a string with *:port:
            if not bindings or (isinstance(bindings, list) and all(not (isinstance(x, str) and f":{port}:" in x) for x in bindings)):
                bindings = [f"*:{port}:"]
            s['port'] = port
            s['bindings'] = bindings
            norm_sites.append(s)
        sites = norm_sites
        pools = get_iis_pools()
        return {
            'success': True,
            'sites': sites,
            'pools': pools
        }
    except Exception as e:
        if logger:
            logger.error(f"âŒ Error en get_iis_sites: {str(e)}")
        return {
            'success': False,
            'error': str(e),
            'sites': [],
            'pools': []
        }

@view_config(route_name='api_delete_deployment_log', renderer='json', request_method='DELETE')
def api_delete_deployment_log_view(request):
    """Delete a deployment log file."""
    try:
        # Get deployment ID from request body
        data = request.json_body if hasattr(request, 'json_body') else {}
        deployment_id = data.get('deployment_id', '').strip()
        
        if not deployment_id:
            return {'success': False, 'error': 'Deployment ID is required'}
        
        # Look for log files in the logs directory
        logs_dir = Path('logs')
        if not logs_dir.exists():
            return {'success': False, 'error': 'Logs directory not found'}
        
        # Find log files that match the deployment ID
        log_files = []
        for log_file in logs_dir.glob('*.log'):
            if deployment_id in log_file.name:
                log_files.append(log_file)
        
        if not log_files:
            return {'success': False, 'error': f'No log files found for deployment ID: {deployment_id}'}
        
        # Delete the log files
        deleted_files = []
        for log_file in log_files:
            try:
                log_file.unlink()  # Delete the file
                deleted_files.append(log_file.name)
                if logger:
                    logger.info(f"ðŸ—‘ï¸ Deleted log file: {log_file.name}")
            except Exception as e:
                if logger:
                    logger.error(f"âŒ Error deleting log file {log_file.name}: {e}")
                return {'success': False, 'error': f'Error deleting log file: {e}'}
        
        return {
            'success': True,
            'message': f'Successfully deleted {len(deleted_files)} log file(s)',
            'deleted_files': deleted_files
        }
        
    except Exception as e:
        if logger:
            logger.error(f" Error deleting deployment log: {e}")
        return { 'success': False, 'error': str(e) }

@view_config(route_name='api_deploy_start', renderer='json', request_method='POST')
def api_deploy_start_view(request):
    """Start a new deployment using Python_Deployer_V4.py modular system"""
    try:
        import json
        from datetime import datetime
        import threading
        import uuid
        
        # Parse request data
        data = request.json_body if hasattr(request, 'json_body') else {}
        
        if logger:
            logger.info(f" Starting deployment with data: {data}")
        
        # Generate deployment ID
        deployment_id = f"deploy_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{str(uuid.uuid4())[:8]}"
        
        # Validate required fields
        if not data.get('type'):
            return {'success': False, 'error': 'Deployment type is required'}
        
        # Create deployment configuration
        deploy_config = {
            'deployment_id': deployment_id,
            'type': data.get('type'),
            'config_name': data.get('config_name', 'web_deployment'),
            'source_repo': data.get('source_repo'),
            'branch': data.get('branch', 'main'),
            'sln_file': data.get('sln_file'),
            'build_tool': data.get('build_tool', 'dotnet'),
            'clean_build': data.get('clean_build', False),
            'timeout': data.get('timeout', 300),
            'exclude_patterns': data.get('exclude_patterns', []),
            'destination': data.get('destination', {}),
            'remoto': data.get('remoto', {}),
            'ssh': data.get('ssh', {}),
            'enable_logging': data.get('enable_logging', True),
            'timestamp': datetime.now().isoformat()
        }
        
        # Store deployment in active deployments
        with _deploy_lock:
            active_deployments[deployment_id] = {
                'id': deployment_id,
                'status': 'starting',
                'config': deploy_config,
                'start_time': datetime.now().isoformat(),
                'progress': 0
            }
        
        # Start deployment in background thread
        def run_deployment():
            try:
                # Import the modular Python Deployer
                import sys
                import os
                
                # Add the project root to Python path
                project_root = os.path.dirname(os.path.dirname(__file__))
                if project_root not in sys.path:
                    sys.path.insert(0, project_root)
                
                # Import PyDeployer from existing system
                from PyDeployer import PyDeployer
                from DeployConfig import DeployConfig
                
                # Update status
                with _deploy_lock:
                    if deployment_id in active_deployments:
                        active_deployments[deployment_id]['status'] = 'running'
                        active_deployments[deployment_id]['progress'] = 10
                
                # Create DeployConfig object using correct structure
                build_config = {
                    'tool': deploy_config.get('build_tool', 'dotnet'),
                    'command': 'publish',
                    'configuration': 'Release',
                    'clean': deploy_config.get('clean_build', False),
                    'platform': 'Any CPU',
                    'runtime': None,
                    'self_contained': False,
                    'framework': None,
                    'output': None
                }
                
                # Build deploy_target based on deployment type
                if deploy_config['type'] == 'github':
                    # GitHub deployment - use destination config
                    deploy_target = {
                        'tipo': 'github',
                        'project_name': deploy_config.get('destination', {}).get('project_name', 'github_deployment'),
                        'add_timestamp': deploy_config.get('destination', {}).get('add_timestamp', False),
                        'ruta': '',
                        'host': None,
                        'puerto': 22,
                        'usuario': None,
                        'password': None
                    }
                elif deploy_config['type'] == 'remoto':
                    # SSH remote deployment - use remoto config
                    remoto_config = deploy_config.get('remoto', {})
                    deploy_target = {
                        'tipo': 'remoto',
                        'ruta': remoto_config.get('ruta_destino', ''),
                        'host': remoto_config.get('host', None),
                        'puerto': remoto_config.get('puerto', 22),
                        'usuario': remoto_config.get('usuario', None),
                        'password': remoto_config.get('password', None)
                    }
                else:
                    # Default/local deployment
                    deploy_target = {
                        'tipo': deploy_config['type'],
                        'ruta': deploy_config.get('destination', {}).get('ruta', ''),
                        'host': deploy_config.get('ssh', {}).get('host', None),
                        'puerto': deploy_config.get('ssh', {}).get('port', 22),
                        'usuario': deploy_config.get('ssh', {}).get('user', None),
                        'password': deploy_config.get('ssh', {}).get('password', None)
                    }
                
                config = DeployConfig(
                    name=deploy_config.get('config_name', 'Web Deployment'),
                    deploy_type=deploy_config['type'],
                    build_config=build_config,
                    deploy_target=deploy_target,
                    repo=deploy_config.get('source_repo'),
                    branch=deploy_config.get('branch', 'main'),
                    local_source_path=deploy_config.get('source_repo') if deploy_config['type'] == 'local' else None,
                    sln_files=[deploy_config.get('sln_file')] if deploy_config.get('sln_file') else [],
                    exclude_patterns=deploy_config.get('exclude_patterns', ["*.pdb", "*.xml", "*.log"]),
                    destino=deploy_target
                )
                
                # Create PyDeployer instance (disable signal handlers for thread execution)
                deployer = PyDeployer()
                # Disable signal handlers since we're in a thread
                deployer._signal_handlers_enabled = False
                
                # Update progress
                with _deploy_lock:
                    if deployment_id in active_deployments:
                        active_deployments[deployment_id]['progress'] = 50
                
                # Execute deployment
                if logger:
                    logger.info(f"ðŸš€ Executing deployment with config: {config.name}")
                    logger.info(f"ðŸ“‚ Deploy type: {config.deploy_type}")
                    logger.info(f"ðŸ”§ Build tool: {config.build_config.get('tool')}")
                    logger.info(f"ðŸ“ Target: {config.deploy_target}")
                
                # Create comprehensive deployment details including original config
                deployment_details = {
                    'deployment_id': deployment_id,
                    'config': config,
                    'original_config': deploy_config
                }
                
                # Add remoto configuration if present for GitHub deployments
                if deploy_config['type'] == 'github' and 'remoto' in deploy_config:
                    deployment_details['remoto'] = deploy_config['remoto']
                
                result = deployer.deploy_from_config(config, deployment_details=deployment_details)
                
                # Update final status
                with _deploy_lock:
                    if deployment_id in active_deployments:
                        active_deployments[deployment_id]['status'] = 'completed' if result else 'failed'
                        active_deployments[deployment_id]['progress'] = 100
                        active_deployments[deployment_id]['end_time'] = datetime.now().isoformat()
                        active_deployments[deployment_id]['result'] = result
                
                if logger:
                    logger.info(f" Deployment {deployment_id} completed with result: {result}")
                    
            except Exception as e:
                import traceback
                error_msg = str(e)
                full_traceback = traceback.format_exc()
                
                if logger:
                    logger.error(f"âŒ Deployment {deployment_id} failed: {error_msg}")
                    logger.error(f"ðŸ“‹ Full traceback: {full_traceback}")
                
                with _deploy_lock:
                    if deployment_id in active_deployments:
                        active_deployments[deployment_id]['status'] = 'failed'
                        active_deployments[deployment_id]['progress'] = 100
                        active_deployments[deployment_id]['error'] = error_msg
                        active_deployments[deployment_id]['traceback'] = full_traceback
                        active_deployments[deployment_id]['end_time'] = datetime.now().isoformat()
        
        # Start deployment thread
        deployment_thread = threading.Thread(target=run_deployment, name=f'deployment-{deployment_id}')
        deployment_thread.daemon = True
        deployment_thread.start()
        
        return {
            'success': True,
            'deployment_id': deployment_id,
            'message': f'Deployment {deployment_id} started successfully'
        }
        
    except Exception as e:
        if logger:
            logger.error(f" Error starting deployment: {e}")
        return {'success': False, 'error': str(e)}

@view_config(route_name='api_deployment_status_id', renderer='json')
def api_deployment_status_view(request):
    """Get deployment status by ID"""
    try:
        deployment_id = request.matchdict.get('deployment_id')
        
        if not deployment_id:
            return {'success': False, 'error': 'Deployment ID is required'}
        
        with _deploy_lock:
            if deployment_id in active_deployments:
                deployment = active_deployments[deployment_id]
                return {
                    'success': True,
                    'deployment': {
                        'id': deployment['id'],
                        'status': deployment['status'],
                        'progress': deployment.get('progress', 0),
                        'start_time': deployment.get('start_time'),
                        'end_time': deployment.get('end_time'),
                        'error': deployment.get('error'),
                        'traceback': deployment.get('traceback'),
                        'result': deployment.get('result'),
                        'logs': []  # TODO: Implement real logs
                    }
                }
            else:
                return {'success': False, 'error': 'Deployment not found'}
                
    except Exception as e:
        if logger:
            logger.error(f"âŒ Error getting deployment status: {e}")
        return {'success': False, 'error': str(e)}

# Initialize webapp when module is imported
