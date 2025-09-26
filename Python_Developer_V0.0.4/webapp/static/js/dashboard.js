/**
 * Python Deployer Dashboard JavaScript
 * Comprehensive frontend functionality for deployment management
 */

// Global delegation for "Ver Log" that works regardless of load order
try {
    document.addEventListener('click', (e) => {
        const el = e.target.closest('[data-action="view-log"]');
        if (!el) return;
        const id = el.getAttribute('data-log-id');
        if (window.__DEBUG_LOG) console.log('[LogViewer] global click for', { id, tag: el.tagName });
        // Always open in-page viewer and prevent default so it doesn't navigate away
        e.preventDefault();
        if (id) viewDeploymentLog(id);
    }, true);
} catch(_) {}

// Renderizador unificado (usa lista filtrada o completa) con paginado
function renderConfigurationsCurrentPage() {
    const tbody = document.getElementById('configurationsTable');
    if (!tbody) return;
    const list = configurationsFiltered || allConfigurations;
    configurationsTotal = list.length;
    configurationsPages = Math.max(1, Math.ceil(configurationsTotal / configurationsPageSize));
    if (configurationsPage > configurationsPages) configurationsPage = configurationsPages;
    if (configurationsPage < 1) configurationsPage = 1;

    tbody.innerHTML = '';
    if (configurationsTotal === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-slate-500">No se encontraron configuraciones</td></tr>';
        updateConfigurationsPagination();
        return;
    }

    const startIndex = (configurationsPage - 1) * configurationsPageSize;
    const endIndex = Math.min(startIndex + configurationsPageSize, configurationsTotal);
    const pageItems = list.slice(startIndex, endIndex);

    const typeColors = { 'IIS': 'blue', 'LOCAL': 'slate', 'GITHUB': 'green', 'REMOTO': 'purple' };
    pageItems.forEach(config => {
        const color = typeColors[config.type] || 'slate';
        const tr = document.createElement('tr');
        tr.className = 'table-row bg-white border-b hover:bg-slate-50';
        tr.innerHTML = `
            <td class="px-6 py-4 font-medium text-slate-900">
                <div class="flex items-center gap-2">
                    <i class="fas fa-file-code text-${color}-600"></i>
                    ${config.name}
                </div>
            </td>
            <td class="px-6 py-4">
                <span class="px-2 py-1 text-xs font-medium rounded-full bg-${color}-100 text-${color}-800 uppercase">${config.type}</span>
            </td>
            <td class="px-6 py-4 font-mono text-xs truncate max-w-xs" title="${config.repository_path}">${config.repository_path}</td>
            <td class="px-6 py-4 text-sm">${config.lastModified}</td>
            <td class="px-6 py-4 text-right">
                <div class="flex justify-end gap-2">
                    <button class="text-blue-600 hover:text-blue-800 p-1" onclick="editConfiguration('${config.name}')" title="Editar"><i class="fas fa-edit"></i></button>
                    <button class="text-green-600 hover:text-green-800 p-1" onclick="duplicateConfiguration('${config.name}')" title="Duplicar"><i class="fas fa-copy"></i></button>
                    <button class="text-purple-600 hover:text-purple-800 p-1" onclick="executeConfiguration('${config.name}')" title="Ejecutar"><i class="fas fa-play"></i></button>
                    <button class="text-red-600 hover:text-red-800 p-1" onclick="deleteConfiguration('${config.name}')" title="Eliminar"><i class="fas fa-trash"></i></button>
                </div>
            </td>`;
        tbody.appendChild(tr);
    });
    updateConfigurationsPagination();
}

// ======================================
// Fingerprint helpers (IIS data snapshot)
// ======================================
function fingerprintIisSites(arr) {
    try {
        if (!Array.isArray(arr)) return '';
        return arr.map(s => {
            const name = s?.name || '';
            const st = (s?.status || '').toLowerCase();
            const ap = s?.appPool || '';
            const ver = s?.version || '';
            const p = extractHttpPortFromSite(s) || '';
            return `${name}|${st}|${ap}|${ver}|${p}`;
        }).join(';');
    } catch (_) { return ''; }
}

function fingerprintIisPools(arr) {
    try {
        if (!Array.isArray(arr)) return '';
        return arr.map(p => {
            const name = p?.name || '';
            const st = (p?.status || '').toLowerCase();
            const ver = p?.version || '';
            const mode = p?.mode || '';
            const sites = String(p?.sites ?? '');
            return `${name}|${st}|${ver}|${mode}|${sites}`;
        }).join(';');
    } catch (_) { return ''; }
}

// Global state
let deploymentStates = {};
let currentSection = 'dashboard';
let refreshInterval = null;
let dashboardStats = {};
let deploymentsHistory = [];
let deploymentsHistoryTotal = 0;
let deploymentsHistoryPage = 1;
let deploymentsHistoryPages = 1;
let deploymentsHistoryPageSize = 10;
let deploymentsHistoryQuery = '';
let deploymentsHistoryStatus = '';
let allConfigurations = [];
let configurationsPage = 1;
let configurationsPageSize = 5;
let configurationsTotal = 0;
let configurationsPages = 1;
let configurationsFiltered = null; // lista filtrada activa (null = todas)
let recentActivity = [];
let iisSites = [];
let configurations = [];
let deploymentsChartInstance = null;
let iisStatusChartInstance = null;
let resourceChartInstance = null;
let resourceHistory = { labels: [], cpu: [], mem: [], disk: [] };
let sysStatusInFlight = false;
let pollInterval = null;
let lastIisStatusCounts = null; // Cache to avoid unnecessary chart refreshes
let lastIisSitesFingerprint = null; // Cache to avoid unnecessary table rerenders
let lastIisPoolsFingerprint = null;

// ============================================================================
// CHART FUNCTIONS
// ============================================================================

// (renderDeploymentsChart is defined later; helpers placed here intentionally)

// Helper: obtain current HTTP port from cached sites or via API synchronously-ish (best-effort)
function parsePortFromBinding(binding) {
    try {
        if (!binding) return null;
        if (typeof binding === 'string') {
            const parts = binding.split(':');
            if (parts.length >= 2) return parseInt(parts[1], 10) || null;
        } else if (typeof binding === 'object') {
            const info = binding.info || binding.bindingInformation || '';
            const parts = String(info).split(':');
            if (parts.length >= 2) return parseInt(parts[1], 10) || null;
            if (typeof binding.port !== 'undefined') return parseInt(binding.port, 10) || null;
        }
    } catch(_) { }
    return null;
}

function extractHttpPortFromSite(site) {
    try {
        if (!site) {
            console.warn(`[Port Detection] Site is null or undefined`);
            return null;
        }
        
        console.log(`[Port Detection] Processing site: ${site.name}`);
        
        // First check if site has direct port property (NEW - from backend fix)
        if (site.port) {
            const p = parseInt(site.port, 10);
            if (!isNaN(p) && p > 0) {
                console.log(`[Port Detection] ✅ Found direct port: ${p}`);
                return p;
            }
        }
        
        // Fallback: Check bindings array
        const bindings = site.bindings || [];
        if (Array.isArray(bindings) && bindings.length > 0) {
            for (const binding of bindings) {
                if (typeof binding === 'string') {
                    // Handle string format like "*:8082:" or "http/*:8082:"
                    const portMatch = binding.match(/:(\d{1,5}):/);
                    if (portMatch) {
                        const port = parseInt(portMatch[1], 10);
                        if (!isNaN(port) && port > 0) {
                            console.log(`[Port Detection] ✅ Found port in binding: ${port}`);
                            return port;
                        }
                    }
                } else if (typeof binding === 'object' && binding !== null) {
                    // Handle object format
                    if (binding.port) {
                        const p = parseInt(binding.port, 10);
                        if (!isNaN(p) && p > 0) {
                            console.log(`[Port Detection] ✅ Found port in object: ${p}`);
                            return p;
                        }
                    }
                    if (binding.bindingInformation) {
                        const portMatch = binding.bindingInformation.match(/:(\d{1,5}):/);
                        if (portMatch) {
                            const port = parseInt(portMatch[1], 10);
                            if (!isNaN(port) && port > 0) {
                                console.log(`[Port Detection] ✅ Found port in bindingInfo: ${port}`);
                                return port;
                            }
                        }
                    }
                }
            }
        }
        
        console.warn(`[Port Detection] ❌ No port found for ${site.name}`);
        return null;
    } catch(error) { 
        console.error(`[Port Detection] Error for ${site?.name}:`, error);
        return null;
    }
}

function getCurrentHttpPortForSite(siteName) {
    // Try cached list first
    try {
        if (Array.isArray(iisSites) && iisSites.length) {
            const site = iisSites.find(s => (s.name || '').toLowerCase() === siteName.toLowerCase());
            const p = extractHttpPortFromSite(site);
            if (p) return p;
        }
    } catch(_) {}
    // Fallback: synchronous feeling via XMLHTTPRequest is bad; instead, best-effort using last table row text
    try {
        const row = Array.from(document.querySelectorAll('#iisSitesTable tr')).find(r => r.textContent.includes(siteName));
        if (row) {
            const portLike = row.textContent.match(/:(\d{1,5})/);
            if (portLike) return parseInt(portLike[1], 10);
        }
    } catch(_) {}
    return null;
}

/**
 * Opens an IIS site in a new browser tab for inspection
 * @param {string} siteName - Name of the IIS site
 */
async function inspectIISSite(siteName) {
    try {
        console.log(`[IIS Inspector] Opening site: ${siteName}`);
        
        // Find the specific site
        const site = iisSites.find(s => (s.name || '').toLowerCase() === siteName.toLowerCase());
        
        if (!site) {
            console.warn(`[IIS Inspector] Site ${siteName} not found`);
            showToast(`Sitio ${siteName} no encontrado`, 'warning');
            return;
        }
        
        // 1) Try cached direct port
        let port = null;
        if (typeof site.port !== 'undefined' && site.port !== null) {
            const p = parseInt(site.port, 10);
            if (!isNaN(p) && p > 0) port = p;
        }
        // 2) Fallback: parse from bindings
        if (!port) {
            port = extractHttpPortFromSite(site);
        }
        // 3) Final fallback: query backend for precise details
        if (!port || port <= 0) {
            try {
                console.log(`[IIS Inspector] Fallback to /api/iis/site/details for ${siteName}`);
                const details = await apiCall(`/api/iis/site/details?name=${encodeURIComponent(siteName)}`);
                if (details && details.success) {
                    const httpPorts = Array.isArray(details.httpPorts) ? details.httpPorts : [];
                    if (httpPorts.length) {
                        const p = parseInt(httpPorts[0], 10);
                        if (!isNaN(p) && p > 0) port = p;
                    }
                }
            } catch (e) {
                console.warn('[IIS Inspector] Details fallback error:', e);
            }
        }
        
        if (port && port > 0) {
            const url = `http://localhost:${port}`;
            console.log(`[IIS Inspector] ✅ Opening ${siteName} at ${url}`);
            showToast(`Abriendo ${siteName} en puerto ${port}...`, 'info');
            window.open(url, '_blank');
        } else {
            console.error(`[IIS Inspector] ❌ No se pudo determinar el puerto para ${siteName}`);
            console.error(`[IIS Inspector] Site data:`, site);
            showToast(`❌ No se pudo determinar el puerto para ${siteName}`, 'error');
        }
    } catch (error) {
        console.error(`[IIS Inspector] Error al abrir ${siteName}:`, error);
        showToast(`Error al abrir ${siteName}: ${error.message}`, 'error');
    }
}

// ============================================================================
// CHART FUNCTIONS
// ============================================================================

// Attach to window to ensure global availability and allow dynamic updates
window.renderDeploymentsChart = function renderDeploymentsChart(summary) {
    const ctx = document.getElementById('deploymentsChart');
    if (!ctx) return;
    const labels = (summary && summary.labels) || ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'];
    const succ = (summary && summary.successes) || [0,0,0,0,0,0,0];
    const fail = (summary && summary.failures) || [0,0,0,0,0,0,0];
    const data = {
        labels,
        datasets: [
            { label: 'Éxitos', data: succ, backgroundColor: '#16a34a', borderRadius: 4, barPercentage: 0.6 },
            { label: 'Fallos', data: fail, backgroundColor: '#dc2626', borderRadius: 4, barPercentage: 0.6 }
        ]
    };
    const options = {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
            y: { beginAtZero: true, grid: { color: '#e2e8f0' } },
            x: { grid: { display: false } }
        },
        plugins: { legend: { position: 'top', labels: { usePointStyle: true, padding: 20 } } }
    };
    if (deploymentsChartInstance) {
        deploymentsChartInstance.data = data;
        deploymentsChartInstance.update();
    } else {
        deploymentsChartInstance = new Chart(ctx.getContext('2d'), { type: 'bar', data, options });
    }
}

// Fetch 7-day deployment summary and render chart
async function fetchDeploymentSummary7d() {
    try {
        const response = await apiCall('/api/deployment/summary7d');
        if (response.success) {
            const summary = response.summary || { labels: [], successes: [], failures: [] };
            window.renderDeploymentsChart(summary);
            const sumSucc = (summary.successes || []).reduce((a,b)=>a+b,0);
            const sumFail = (summary.failures || []).reduce((a,b)=>a+b,0);
            const hist = window.__deploymentsHistory || [];
            if ((sumSucc + sumFail) === 0 && hist.length > 0 && !window.__triedRebuildOnce) {
                console.warn('Summary is all zeros but history exists; triggering metrics rebuild...');
                window.__triedRebuildOnce = true;
                try {
                    const rebuild = await apiCall('/api/metrics/rebuild');
                    if (rebuild && rebuild.success) {
                        await fetchDashboardStats();
                        const refreshed = await apiCall('/api/deployment/summary7d');
                        if (refreshed.success) {
                            window.renderDeploymentsChart(refreshed.summary);
                        }
                    }
                } catch (e) {
                    console.error('Metrics rebuild failed:', e);
                }
            }
        }
    } catch (error) {
        console.error('Error fetching 7d summary:', error);
    }
}
window.fetchDeploymentSummary7d = fetchDeploymentSummary7d;
// Attach to window to ensure global availability even if scope changes
window.renderIisStatusChart = function renderIisStatusChart(counts) {
    const ctx = document.getElementById('iisStatusChart');
    if (!ctx) return;
    const running = counts?.running ?? iisSites.filter(s => s.status?.toLowerCase() === 'running').length;
    const stopped = counts?.stopped ?? iisSites.filter(s => s.status?.toLowerCase() === 'stopped').length;
    const starting = counts?.starting ?? iisSites.filter(s => s.status?.toLowerCase() === 'starting').length;
    const data = {
        labels: ['Activos', 'Detenidos', 'Iniciando'],
        datasets: [{ data: [running, stopped, starting], backgroundColor: ['#16a34a', '#dc2626', '#d97706'], borderColor: '#ffffff', borderWidth: 3, hoverOffset: 10 }]
    };
    const options = { responsive: true, maintainAspectRatio: false, cutout: '70%', plugins: { legend: { display: true, position: 'bottom', labels: { padding: 15, usePointStyle: true, pointStyle: 'circle' } } } };
    if (iisStatusChartInstance) {
        iisStatusChartInstance.data = data;
        iisStatusChartInstance.update();
    } else {
        iisStatusChartInstance = new Chart(ctx.getContext('2d'), { type: 'doughnut', data, options });
    }
}

function showSection(sectionId) {
    try {
        console.log(`🧭 Navigating to section: ${sectionId}`);
        // Hide all sections
        document.querySelectorAll('.page-content').forEach(section => {
            section.classList.remove('active');
            section.style.display = 'none';
        });
        
        // Show selected section
        const targetSection = document.getElementById(sectionId);
        if (targetSection) {
            targetSection.classList.add('active');
            targetSection.style.display = 'block';
        } else {
            console.warn(`Section not found: #${sectionId}`);
        }
        
        // Update sidebar active state
        document.querySelectorAll('.sidebar-link').forEach(link => {
            link.classList.remove('active');
        });
        
        const activeLink = document.querySelector(`[data-page="${sectionId}"]`);
        if (activeLink) {
            activeLink.classList.add('active');
        }
        
        // Load section-specific data
        if (sectionId === 'dashboard') {
            // Refresh dashboard data when navigating to it
            fetchDashboardStats();
            fetchDeploymentHistory();
            fetchRecentActivity();
            fetchIisSites();
        } else if (sectionId === 'configurations') {
            populateConfigurations();
        } else if (sectionId === 'iis') {
            loadIISSites();
        } else if (sectionId === 'deployments') {
            // Always fetch fresh data to keep table and pagination in sync
            fetchDeploymentHistory();
        }
        
        currentSection = sectionId;
    } catch (e) {
        console.error('Error in showSection:', e);
    }
}

// Initialize dashboard when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    console.log('🚀 Dashboard JavaScript loaded');
    
    initializeDashboard();
    setupEventListeners();
    startAutoRefresh();
    
    // Show Dashboard by default
    showSection('dashboard');
    // Delegate clicks for "Ver Log" controls by data attribute
    try {
        document.body.addEventListener('click', (e) => {
            const el = e.target.closest('[data-action="view-log"][data-log-id]');
            if (!el) return;
            const id = el.getAttribute('data-log-id');
            // If it's a button or anchor and ProLogViewer is available, open modal and prevent default.
            if (window.ProLogViewer && typeof window.ProLogViewer.open === 'function') {
                e.preventDefault();
                if (id) viewDeploymentLog(id);
                return;
            }
            // Otherwise: only intercept buttons; anchors open in new tab naturally as a reliable fallback
            if (el.tagName === 'BUTTON') {
                e.preventDefault();
                if (id) viewDeploymentLog(id);
            }
        }, true);
    } catch(_) {}
});

// Fallback: event delegation for sidebar navigation to ensure reliability
document.addEventListener('click', function(e) {
    const link = e.target.closest('.sidebar-link');
    if (link) {
        e.preventDefault();
        const section = link.dataset.page;
        if (section) {
            showSection(section);
        }
    }
});

// ============================================================================
// INITIALIZATION
// ============================================================================

function initializeDashboard() {
    console.log('📊 Inicializando Python Deployer Dashboard...');
    
    // Load initial data
    fetchDashboardStats();
    fetchDeploymentHistory();
    // Call safely in case of race/hoisting issues
    if (typeof window.fetchDeploymentSummary7d === 'function') {
        window.fetchDeploymentSummary7d();
    } else if (typeof fetchDeploymentSummary7d === 'function') {
        fetchDeploymentSummary7d();
    } else {
        console.warn('fetchDeploymentSummary7d not ready yet, will retry after charts init');
        setTimeout(() => {
            if (typeof window.fetchDeploymentSummary7d === 'function') window.fetchDeploymentSummary7d();
            else if (typeof fetchDeploymentSummary7d === 'function') fetchDeploymentSummary7d();
        }, 150);
    }
    fetchRecentActivity();
    fetchIisSites();
    // Initial fetch of dashboard stats to avoid 0/10 display
    fetchDashboardStats();
    // fetchConfigurations removed - now handled by showSection('configurations')
    // Safe call to avoid race/ordering issues
    if (typeof window.fetchSystemStatus === 'function') {
        window.fetchSystemStatus();
    } else if (typeof fetchSystemStatus === 'function') {
        fetchSystemStatus();
    } else {
        console.warn('fetchSystemStatus not ready yet, will retry after charts init');
        setTimeout(() => {
            if (typeof window.fetchSystemStatus === 'function') window.fetchSystemStatus();
            else if (typeof fetchSystemStatus === 'function') fetchSystemStatus();
        }, 150);
    }
    
    // Show dashboard section by default
    showSection('dashboard');
    
    // Initialize charts safely with retry to avoid ReferenceError
    const tryInitCharts = (attempt = 1) => {
        const hasDeployChart = typeof window.renderDeploymentsChart === 'function';
        const hasIisChart = typeof window.renderIisStatusChart === 'function';
        if (hasDeployChart && hasIisChart) {
            try {
                // First render with empty data; will update when APIs respond
                window.renderDeploymentsChart({ labels: ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom'], successes: [0,0,0,0,0,0,0], failures: [0,0,0,0,0,0,0] });
                window.renderIisStatusChart({ running: 0, stopped: 0, starting: 0 });
                console.log('📈 Charts initialized');
            } catch (err) {
                console.error('❌ Chart init error:', err);
            }
            return;
        }
        if (attempt <= 5) {
            console.warn(`⏳ Chart functions not ready (attempt ${attempt}) - retrying...`);
            setTimeout(() => tryInitCharts(attempt + 1), 100);
        } else {
            console.error('❌ Chart functions not available after retries');
        }
    };
    tryInitCharts();
}

// --- API FUNCTIONS ---

function setupEventListeners() {
    // Navigation - Updated for sidebar links
    document.querySelectorAll('.sidebar-link').forEach(link => {
        link.addEventListener('click', function(e) {
            e.preventDefault();
            const section = this.dataset.page;
            showSection(section);
        });
    });
    
    // Refresh button
    document.getElementById('refresh-btn').addEventListener('click', function() {
        refreshAllData();
    });
    
    // Deployment form type change
    const deploymentType = document.getElementById('deployment-type');
    if (deploymentType) {
        deploymentType.addEventListener('change', updateDeploymentForm);
    }
}

function startAutoRefresh() {
    // Refresh heavier data every 5 seconds (IIS)
    if (refreshInterval) clearInterval(refreshInterval);
    refreshInterval = setInterval(() => {
        if (currentSection === 'dashboard') {
            fetchIisSites();
        } else if (currentSection === 'iis') {
            fetchIisSites();
        }
    }, 5000);
    // Refresh lighter data every 1.5 seconds (PowerShell metrics)
    if (pollInterval) clearInterval(pollInterval);
    pollInterval = setInterval(() => {
        if (currentSection === 'dashboard') {
            fetchSystemStatus();
        }
    }, 1500);
}

// Ensure resource chart initializes on page load
document.addEventListener('DOMContentLoaded', () => {
    try { initResourceChart(); } catch (e) { /* ignore */ }
});

// NOTE: Navigation is handled by the earlier showSection(sectionId) which toggles '.page-content'.

// ============================================================================
// API COMMUNICATION
// ============================================================================

async function apiCall(url, options = {}) {
    try {
        console.log(`🔄 API Call: ${url}`);
        
        const response = await fetch(url, {
            headers: {
                'Content-Type': 'application/json',
                ...options.headers
            },
            ...options
        });
        
        console.log(`📡 Response status: ${response.status}`);
        
        if (!response.ok) {
            const errorText = await response.text();
            console.error(`❌ API Error Response: ${errorText}`);
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        const data = await response.json();
        console.log(`✅ API Response:`, data);
        return data;
    } catch (error) {
        console.error(`❌ Error en API call ${url}:`, error);
        showToast('Error de API', `Error al comunicarse con el servidor: ${error.message}`, 'error');
        throw error;
    }
}

// Updated API calls to match new backend endpoints
async function fetchDashboardStats() {
    try {
        const response = await apiCall('/api/dashboard/stats');
        // Backend returns stats directly, not wrapped in success/stats
        if (response && response.total_configs !== undefined) {
            updateDashboardStats(response);
        }
    } catch (error) {
        console.error('Error fetching dashboard stats:', error);
    }
}

async function fetchDeploymentHistory(opts = {}) {
    try {
        if (opts.query !== undefined) deploymentsHistoryQuery = String(opts.query || '').trim();
        if (opts.status !== undefined) deploymentsHistoryStatus = String(opts.status || '').trim();
        if (opts.page !== undefined) deploymentsHistoryPage = Number(opts.page) || 1;
        if (opts.pageSize !== undefined) deploymentsHistoryPageSize = Number(opts.pageSize) || 10;

        const url = new URL(window.location.origin + '/api/deployment/history');
        if (deploymentsHistoryQuery) url.searchParams.set('q', deploymentsHistoryQuery);
        if (deploymentsHistoryStatus) url.searchParams.set('status', deploymentsHistoryStatus);
        url.searchParams.set('page', String(deploymentsHistoryPage));
        url.searchParams.set('page_size', String(deploymentsHistoryPageSize));

        const response = await apiCall(url.pathname + '?' + url.searchParams.toString());
        if (response.success) {
            // Backend returns 'items' not 'deployments'
            deploymentsHistory = Array.isArray(response.items) ? response.items : [];
            deploymentsHistoryTotal = Number(response.total || deploymentsHistory.length);
            deploymentsHistoryPage = Number(response.page || 1);
            deploymentsHistoryPages = Math.ceil(deploymentsHistoryTotal / (response.page_size || 10));
            deploymentsHistoryPageSize = Number(response.page_size || 10);
            updateDeploymentsHistory(deploymentsHistory);
            updateDeploymentsHistoryFooter();
            renderDeploymentsPagination();
            // Keep a copy globally for 7d summary heuristic
            try { window.__deploymentsHistory = deploymentsHistory || []; } catch(e) {}
        }
    } catch (error) {
        console.error('Error fetching deployment history:', error);
    }
}

async function fetchRecentActivity() {
    try {
        console.log('🔄 fetchRecentActivity: calling /api/recent/activity');
        const response = await apiCall('/api/recent/activity');
        console.log('📊 fetchRecentActivity response:', response);
        if (response && response.success) {
            console.log('📊 Activities received:', response.activities);
            updateRecentActivity(response.activities);
        } else {
            console.warn('❌ fetchRecentActivity: no success or no response', response);
            updateRecentActivity([]);
        }
    } catch (error) {
        console.error('❌ Error fetching recent activity:', error);
        updateRecentActivity([]);
    }
}

async function fetchIisSites() {
    try {
        const response = await apiCall('/api/iis/sites');
        if (response.success) {
            console.log(`🔍 [Backend Data] Received sites:`, response.sites);
            // Log each site individually
            response.sites.forEach((site, index) => {
                console.log(`🔍 [Backend Data] Site ${index}:`, {
                    name: site.name,
                    port: site.port,
                    bindings: site.bindings,
                    status: site.status
                });
            });
            try { 
                iisSites = Array.isArray(response.sites) ? response.sites : []; 
                // expose as window for other widgets
                try { window.iisSites = iisSites; } catch(_) {}
            } catch(_) {}

            // Fingerprint to detect actual changes and avoid pagination resets/flicker
            const fpSites = fingerprintIisSites(iisSites);
            if (fpSites !== lastIisSitesFingerprint) {
                lastIisSitesFingerprint = fpSites;
                updateIISSites(response.sites);
            }
            if (Array.isArray(response.pools)) {
                const fpPools = fingerprintIisPools(response.pools);
                if (fpPools !== lastIisPoolsFingerprint) {
                    lastIisPoolsFingerprint = fpPools;
                    updateIISPools(response.pools);
                }
            }
            // Compute counts
            const running = response.sites.filter(s => (s.status || '').toLowerCase() === 'running').length;
            const stopped = response.sites.filter(s => (s.status || '').toLowerCase() === 'stopped').length;
            const starting = response.sites.filter(s => (s.status || '').toLowerCase() === 'starting').length;
            const counts = { running, stopped, starting };

            // Only update chart and widgets if values changed
            const changed = !lastIisStatusCounts ||
                            lastIisStatusCounts.running !== counts.running ||
                            lastIisStatusCounts.stopped !== counts.stopped ||
                            lastIisStatusCounts.starting !== counts.starting;

            if (changed) {
                lastIisStatusCounts = counts;
                const total = response.sites.length || 1;
                const activePct = Math.round((running / total) * 100);
                const setText = (id, value) => { const el = document.getElementById(id); if (el) el.textContent = String(value); };
                const setWidth = (id, value) => { const el = document.getElementById(id); if (el) el.style.width = `${value}%`; };
                setText('iisActiveCount', running);
                setText('iisStoppedCount', stopped);
                setText('iisStartingCount', starting);
                setWidth('iisCapacityBar', activePct);
                setText('iisCapacityText', `${activePct}% de capacidad`);
                window.renderIisStatusChart(counts);
            }
            
            // Always update the top stat card "Sitios IIS Activos" with running/total
            try {
                const statCards = document.querySelectorAll('.stat-card');
                if (statCards.length >= 4) {
                    const iisElement = statCards[3].querySelector('.text-3xl');
                    if (iisElement) iisElement.textContent = `${running} / ${response.sites.length}`;
                }
            } catch(_) {}
        }
    } catch (error) {
        console.error('Error fetching IIS sites:', error);
    }
}

// Removed deprecated fetchConfigurations - now using populateConfigurations()

// ============================================================================
// SYSTEM STATUS
// ============================================================================

async function fetchSystemStatus() {
    try {
        if (sysStatusInFlight) return;
        sysStatusInFlight = true;
        
        // Try to get REAL system data from API
        const response = await apiCall('/api/system/live');
        
        if (response.success && response.status) {
            // Validate that we have real data (not all zeros)
            const hasRealData = response.status.cpu_percent !== undefined && 
                               response.status.mem_percent !== undefined && 
                               response.status.disk_percent !== undefined;
            
            if (hasRealData) {
                updateSystemStatusUI(response.status);
                pushResourceSample(response.status);
                showSystemDataAccessible(true);
            } else {
                showSystemDataAccessible(false);
            }
        } else {
            // API failed or returned no data
            showSystemDataAccessible(false);
        }
        
    } catch (error) {
        console.error('❌ Error cargando estado del sistema:', error);
        showSystemDataAccessible(false);
    } finally { 
        sysStatusInFlight = false; 
    }
}

function updateSystemStatusUI(status) {
    // Expected keys: cpu_percent, mem_percent, disk_percent
    const cpu = Math.max(0, Math.min(100, Number(status.cpu_percent || 0)));
    const mem = Math.max(0, Math.min(100, Number(status.mem_percent || 0)));
    const disk = Math.max(0, Math.min(100, Number(status.disk_percent || 0)));

    const setText = (id, value) => { const el = document.getElementById(id); if (el) el.textContent = `${value}%`; };
    const setWidth = (id, value) => {
        const el = document.getElementById(id);
        if (el) {
            // Smooth width animation
            el.style.transition = 'width 450ms ease-in-out';
            el.style.width = `${value}%`;
        }
    };

    setText('cpuPercentText', cpu.toFixed(0));
    setWidth('cpuBar', cpu.toFixed(0));

    setText('memPercentText', mem.toFixed(0));
    setWidth('memBar', mem.toFixed(0));

    setText('diskPercentText', disk.toFixed(0));
    setWidth('diskBar', disk.toFixed(0));
}

function showSystemDataAccessible(accessible) {
    const resourceContainer = document.querySelector('#resourceUsageContainer');
    const inaccessibleMessage = document.querySelector('#resourceInaccessibleMessage');
    
    if (!resourceContainer) return;
    
    if (accessible) {
        // Show real data, hide message
        resourceContainer.style.display = 'block';
        if (inaccessibleMessage) {
            inaccessibleMessage.style.display = 'none';
        }
    } else {
        // Hide real data, show inaccessible message
        resourceContainer.style.display = 'none';
        if (inaccessibleMessage) {
            inaccessibleMessage.style.display = 'block';
        } else {
            // Create the inaccessible message if it doesn't exist
            const parentContainer = resourceContainer.parentElement;
            const messageDiv = document.createElement('div');
            messageDiv.id = 'resourceInaccessibleMessage';
            messageDiv.className = 'flex items-center justify-center h-32 text-center';
            messageDiv.innerHTML = `
                <div class="text-slate-500">
                    <i class="fas fa-exclamation-triangle text-2xl mb-2"></i>
                    <p class="font-medium">Datos inaccesibles</p>
                    <p class="text-sm">No se pueden obtener métricas del sistema</p>
                </div>
            `;
            parentContainer.appendChild(messageDiv);
        }
    }
}

// ============================================================================
// DEPLOYMENTS
// ============================================================================

async function loadDeployments() {
    try {
        const response = await apiCall('/api/deployments');
        
        if (response.success) {
            updateDeploymentsUI(response.deployments);
            updateDeploymentCount(response.deployments.length);
        }
    } catch (error) {
        console.error('❌ Error cargando deployments:', error);
    }
}

function updateDeploymentsUI(deployments) {
    const container = document.getElementById('deployments-list');
    const recentActivity = document.getElementById('recent-activity');
    
    if (!deployments || deployments.length === 0) {
        container.innerHTML = '<p class="text-muted">No hay deployments activos</p>';
        if (recentActivity) {
            recentActivity.innerHTML = '<p class="text-muted">No hay actividad reciente</p>';
        }
        return;
    }
    
    // Update deployments list
    container.innerHTML = deployments.map(deployment => `
        <div class="card mb-3">
            <div class="card-body">
                <div class="row align-items-center">
                    <div class="col-md-3">
                        <h6 class="mb-1">${deployment.id || 'N/A'}</h6>
                        <small class="text-muted">${deployment.type || 'general'}</small>
                    </div>
                    <div class="col-md-3">
                        <div class="progress">
                            <div class="progress-bar ${getProgressBarClass(deployment.status)}" 
                                 style="width: ${deployment.progress || 0}%">
                                ${deployment.progress || 0}%
                            </div>
                        </div>
                    </div>
                    <div class="col-md-4">
                        <small>${deployment.message || 'En proceso...'}</small>
                    </div>
                    <div class="col-md-2 text-end">
                        ${getDeploymentActions(deployment)}
                    </div>
                </div>
            </div>
        </div>
    `).join('');
    
    // Update recent activity (show last 5)
    if (recentActivity) {
        const recent = deployments.slice(0, 5);
        recentActivity.innerHTML = recent.map(deployment => `
            <div class="d-flex justify-content-between align-items-center border-bottom py-2">
                <div>
                    <strong>${deployment.id || 'N/A'}</strong>
                    <small class="text-muted ms-2">${deployment.type || 'general'}</small>
                </div>
                <div>
                    <span class="badge ${getStatusBadgeClass(deployment.status)}">${deployment.status || 'unknown'}</span>
                    <small class="text-muted ms-2">${formatTime(deployment.start_time)}</small>
                </div>
            </div>
        `).join('');
    }
}

function updateDeploymentCount(count) {
    const element = document.getElementById('deployments-count');
    if (element) {
        element.textContent = `${count} activos`;
    }
}

// New UI update functions for dashboard functionality
function updateDashboardStats(stats) {
    // Update stat cards with real data from backend
    const statCards = document.querySelectorAll('.stat-card');
    if (statCards.length >= 4) {
        // Total deployments
        const totalDeploymentsElement = statCards[0].querySelector('.text-3xl');
        if (totalDeploymentsElement) {
            totalDeploymentsElement.textContent = stats.total_deployments || 0;
        }
        
        // Successful deployments (use as successes)
        const successesElement = statCards[1].querySelector('.text-3xl');
        if (successesElement) {
            successesElement.textContent = stats.successful_deployments || 0;
        }
        
        // Failed deployments (calculate from total - successful)
        const failuresElement = statCards[2].querySelector('.text-3xl');
        if (failuresElement) {
            const failures = (stats.total_deployments || 0) - (stats.successful_deployments || 0);
            failuresElement.textContent = failures;
        }
        
        // Sitios IIS Activos: usar datos reales de IIS si están disponibles
        const iisElement = statCards[3].querySelector('.text-3xl');
        if (iisElement) {
            const sites = Array.isArray(iisSites) ? iisSites : (Array.isArray(window.iisSites) ? window.iisSites : []);
            if (sites.length > 0) {
                const running = sites.filter(s => String(s.status || '').toLowerCase() === 'running').length;
                iisElement.textContent = `${running} / ${sites.length}`;
            } else {
                // Fallback (evita mostrar 0/10 erróneo)
                iisElement.textContent = `${stats.active_deployments || 0} / ${stats.total_configs || 0}`;
            }
        }
    }
}

function updateDeploymentsHistory(deployments) {
    const tbody = document.getElementById('deploymentsHistoryTable');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (!deployments || deployments.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="px-6 py-4 text-center text-slate-500">No hay deployments disponibles</td></tr>';
        return;
    }
    
    deployments.forEach(deployment => {
        // Backend returns 'resultado' not 'status'
        const status = (deployment.resultado || deployment.status || 'info').toLowerCase();
        const statusClass = status === 'success' ?
            'bg-green-100 text-green-800' : (status === 'failed' ? 'bg-red-100 text-red-800' : 'bg-slate-100 text-slate-800');
        const statusIcon = status === 'success' ?
            '<i class="fas fa-check-circle mr-1"></i>' : (status === 'failed' ? '<i class="fas fa-exclamation-circle mr-1"></i>' : '<i class="fas fa-info-circle mr-1"></i>');

        // Prefer ISO date for robust parsing, fallback to legacy string
        const dateForDisplay = formatDateTime(deployment.fecha_iso || deployment.fecha || deployment.date);

        // Always resolve via backend by-id to avoid any filename mismatch
        const logHref = deployment.id ? `/logs/by-id/${encodeURIComponent(deployment.id)}` : '#';

        const tr = document.createElement('tr');
        tr.className = 'table-row bg-white border-b';
        tr.innerHTML = `
            <td class="px-6 py-4 font-mono text-xs text-slate-500">${deployment.id || '-'}</td>
            <td class="px-6 py-4 font-medium text-slate-900">${deployment.aplicacion || deployment.config || '-'}</td>
            <td class="px-6 py-4">${dateForDisplay}</td>
            <td class="px-6 py-4">
                <span class="px-2 py-1 text-xs font-medium rounded-full ${statusClass}">
                    ${statusIcon}${status === 'success' ? 'Éxito' : (status === 'failed' ? 'Fallo' : 'Info')}
                </span>
            </td>
            <td class="px-6 py-4">${deployment.duracion || deployment.duration || 'N/A'}</td>
            <td class="px-6 py-4 text-right">
                <div class="flex justify-end gap-3">
                    <a class="text-blue-600 hover:text-blue-800 font-medium text-sm" data-action="view-log" data-log-id="${deployment.id}" href="${logHref}" target="_blank" rel="noopener">Ver Log</a>
                    <button class="text-red-600 hover:text-red-800" onclick="deleteDeploymentLog('${deployment.id}')" title="Eliminar log">
                        <i class="fas fa-trash"></i>
                    </button>
                </div>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// Footer: "Mostrando X de Y resultados"
function updateDeploymentsHistoryFooter() {
    try {
        const info = document.getElementById('deploymentsHistoryInfo');
        if (!info) return;
        const showing = Array.isArray(deploymentsHistory) ? deploymentsHistory.length : 0;
        const total = Number.isFinite(deploymentsHistoryTotal) ? deploymentsHistoryTotal : showing;
        info.textContent = `Mostrando ${showing} de ${total} resultados`;
    } catch (e) {
        console.warn('updateDeploymentsHistoryFooter failed:', e);
    }
}

// Pagination renderer for deployments history
function renderDeploymentsPagination() {
    try {
        const pager = document.getElementById('deploymentsHistoryPagination');
        if (!pager) return;
        const total = Number(deploymentsHistoryTotal || 0);
        const pageSize = Number(deploymentsHistoryPageSize || 10);
        const pages = Number(deploymentsHistoryPages || 1);
        const current = Number(deploymentsHistoryPage || 1);
        // Hide when not needed
        if (!total || pages <= 1 || total <= pageSize) {
            pager.classList.add('hidden');
            pager.innerHTML = '';
            return;
        }
        pager.classList.remove('hidden');
        pager.innerHTML = '';
        const makeBtn = (label, page, { disabled=false, active=false }={}) => {
            const btn = document.createElement('button');
            btn.className = 'px-3 py-1 rounded-lg ' + (active ? 'bg-blue-600 text-white' : 'bg-slate-200 text-slate-600 hover:bg-slate-300');
            btn.innerHTML = label;
            btn.disabled = !!disabled;
            if (!disabled && !active) {
                btn.addEventListener('click', () => fetchDeploymentHistory({ page }));
            }
            return btn;
        };
        // Prev
        pager.appendChild(makeBtn('<i class="fas fa-chevron-left"></i>', Math.max(1, current - 1), { disabled: current <= 1 }));
        // Page window: up to 5 pages around current
        const windowSize = 5;
        let start = Math.max(1, current - 2);
        let end = Math.min(pages, start + windowSize - 1);
        if (end - start + 1 < windowSize) start = Math.max(1, end - windowSize + 1);
        for (let p = start; p <= end; p++) {
            pager.appendChild(makeBtn(String(p), p, { active: p === current }));
        }
        // Next
        pager.appendChild(makeBtn('<i class="fas fa-chevron-right"></i>', Math.min(pages, current + 1), { disabled: current >= pages }));
    } catch (e) {
        console.warn('renderDeploymentsPagination failed:', e);
    }
}

// ==========================
// Site Versioning Modal Logic
// ==========================
function openSiteVersionModal(siteName) {
    console.log('[Versioning] openSiteVersionModal for', siteName);
    if (window.__svm_opening) { console.warn('[Versioning] already opening, skipping'); return; }
    window.__svm_opening = true;
    let modal = document.getElementById('siteVersionModal');
    let inputSite = document.getElementById('svmSiteName');
    let inputCurrent = document.getElementById('svmCurrentVersion');
    let selectNew = document.getElementById('svmNewVersion');
    let noVersions = document.getElementById('svmNoVersions');
    // Auto-inject minimal modal if missing
    if (!modal || !inputSite || !inputCurrent || !selectNew) {
        console.warn('[Versioning] Modal elements missing, injecting fallback modal...');
        const wrapper = document.createElement('div');
        wrapper.innerHTML = `
            <div class="modal fixed inset-0 bg-black bg-opacity-50 z-[2147483647] hidden items-center justify-center" id="siteVersionModal" role="dialog" aria-modal="true">
                <div class="modal-content bg-white rounded-lg shadow-xl p-6 w-full max-w-lg">
                    <div class="flex justify-between items-center mb-4">
                        <h3 class="text-lg font-bold text-slate-900">Gestionar Versión de Sitio</h3>
                        <button id="closeSiteVersionModalBtn" class="text-slate-400 hover:text-slate-600"><i class="fas fa-times"></i></button>
                    </div>
                    <div class="space-y-4">
                        <div>
                            <label class="block text-sm font-medium text-slate-700 mb-2">Sitio IIS</label>
                            <input type="text" id="svmSiteName" class="w-full px-3 py-2 border border-slate-300 rounded-lg bg-slate-100" readonly>
                        </div>
                        <div>
                            <label class="block text-sm font-medium text-slate-700 mb-2">Versión Actual</label>
                            <input type="text" id="svmCurrentVersion" class="w-full px-3 py-2 border border-slate-300 rounded-lg bg-slate-100" readonly>
                        </div>
                        <div>
                            <label class="block text-sm font-medium text-slate-700 mb-2">Seleccionar Nueva Versión</label>
                            <select id="svmNewVersion" class="w-full px-3 py-2 border border-slate-300 rounded-lg"></select>
                            <p id="svmNoVersions" class="text-sm text-slate-500 mt-2 hidden">No se encontraron versiones.</p>
                        </div>
                    </div>
                    <div class="flex justify-end gap-3 mt-6">
                        <button id="svmCancelBtn" class="px-4 py-2 text-slate-600 bg-slate-200 rounded-lg hover:bg-slate-300">Cancelar</button>
                        <button id="svmApplyBtn" class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700">Aplicar Cambio</button>
                    </div>
                </div>
            </div>`;
        document.body.appendChild(wrapper.firstElementChild);
        // Re-query
        modal = document.getElementById('siteVersionModal');
        inputSite = document.getElementById('svmSiteName');
        inputCurrent = document.getElementById('svmCurrentVersion');
        selectNew = document.getElementById('svmNewVersion');
        noVersions = document.getElementById('svmNoVersions');
        // Wire buttons for injected modal
        document.addEventListener('click', (e) => {
            const closeBtn = e.target.closest('#closeSiteVersionModalBtn');
            if (closeBtn) { e.preventDefault(); closeSiteVersionModal(); }
            const cancelBtn = e.target.closest('#svmCancelBtn');
            if (cancelBtn) { e.preventDefault(); closeSiteVersionModal(); }
            const applyBtn = e.target.closest('#svmApplyBtn');
            if (applyBtn) { e.preventDefault(); applySiteVersion(); }
        }, { once: true });
        if (!modal || !inputSite || !inputCurrent || !selectNew) {
            showToast('Versiones', 'No se pudo inyectar el modal de versiones', 'error');
            return;
        }
    }

    inputSite.value = siteName;
    // Infer current version from the row if available (Tailwind badge classes)
    let currentVersion = '';
    try {
        const row = Array.from(document.querySelectorAll('#iisSitesTable tr')).find(r => r.textContent.includes(siteName));
        let badge = null;
        if (row) {
            // Try known selectors
            badge = row.querySelector('.version-badge, .badge');
            if (!badge) {
                // Fallback: find an element with both bg-blue-100 and text-blue-800
                badge = Array.from(row.querySelectorAll('*')).find(el => {
                    const cls = el.className || '';
                    return typeof cls === 'string' && cls.includes('bg-blue-100') && cls.includes('text-blue-800');
                });
            }
        }
        if (badge && badge.textContent) {
            const txt = badge.textContent.trim(); // e.g., 'v1.1'
            const m = txt.match(/v?\s*(\d+(?:\.\d+)?)/i);
            currentVersion = m ? m[1] : txt.replace(/^v/i, '').trim();
        }
    } catch (_) { /* ignore */ }
    inputCurrent.value = currentVersion ? `v${currentVersion}` : '';

    // Reset select and dedupe list
    selectNew.innerHTML = '';
    if (noVersions) noVersions.classList.add('hidden');

    // Load versions
    (async () => {
        try {
            const resp = await apiCall(`/api/iis/site/versions?name=${encodeURIComponent(siteName)}`);
            if (resp.success && Array.isArray(resp.versions)) {
                if (resp.versions.length === 0 && noVersions) {
                    // No versions at all
                    noVersions.textContent = 'Única versión disponible';
                    noVersions.classList.remove('hidden');
                }
                const seen = new Set();
                (resp.versions || []).forEach(v => {
                    if (!v || seen.has(v)) return; 
                    // Exclude current version from the selectable list
                    if (currentVersion && String(v) === String(currentVersion)) return;
                    seen.add(v);
                    const opt = document.createElement('option');
                    opt.value = v;
                    opt.textContent = `v${v}`;
                    selectNew.appendChild(opt);
                });
                const applyBtnEl = document.getElementById('svmApplyBtn');
                if (selectNew.options.length === 0) {
                    // Only current version exists; no choice to make
                    if (noVersions) {
                        noVersions.textContent = 'Única versión disponible';
                        noVersions.classList.remove('hidden');
                    }
                    const placeholder = document.createElement('option');
                    placeholder.textContent = '— Única versión —';
                    placeholder.disabled = true;
                    placeholder.selected = true;
                    selectNew.appendChild(placeholder);
                    if (applyBtnEl) {
                        applyBtnEl.setAttribute('disabled', 'disabled');
                        applyBtnEl.classList.add('opacity-50', 'cursor-not-allowed');
                    }
                } else {
                    // If after filtering no option is selected, select the last one by default
                    if (selectNew.selectedIndex === -1) {
                        selectNew.selectedIndex = selectNew.options.length - 1;
                    }
                    if (applyBtnEl) {
                        applyBtnEl.removeAttribute('disabled');
                        applyBtnEl.classList.remove('opacity-50', 'cursor-not-allowed');
                    }
                }
            } else {
                showToast('Versiones', resp.error || 'No se pudieron cargar las versiones', 'error');
            }
        } catch (e) {
            console.error('Error loading versions:', e);
            showToast('Versiones', `Error cargando versiones: ${e.message}`, 'error');
        }
    })();

    // If there are duplicate IDs, keep the last one and remove others
    try {
        const allModals = Array.from(document.querySelectorAll('#siteVersionModal'));
        if (allModals.length > 1) {
            const keep = allModals[allModals.length - 1];
            allModals.slice(0, -1).forEach(m => m.parentElement && m.parentElement.removeChild(m));
            modal = keep;
        }
        // Ensure modal is attached at end of body for top z-index stacking
        if (modal.parentElement !== document.body) {
            document.body.appendChild(modal);
        } else {
            document.body.appendChild(modal); // move to end
        }
    } catch(_) {}

    modal.classList.remove('hidden');
    modal.classList.add('flex');
    // Force visibility in case of CSS conflicts
    try {
        const s = modal.style;
        s.setProperty('display', 'flex', 'important');
        s.setProperty('position', 'fixed', 'important');
        s.setProperty('left', '0', 'important');
        s.setProperty('top', '0', 'important');
        s.setProperty('right', '0', 'important');
        s.setProperty('bottom', '0', 'important');
        s.setProperty('z-index', '2147483647', 'important');
        s.setProperty('visibility', 'visible', 'important');
        s.setProperty('opacity', '1', 'important');
        s.setProperty('pointer-events', 'auto', 'important');
        document.body.style.setProperty('overflow', 'hidden', 'important');
        // Diagnostics
        const cs = getComputedStyle(modal);
        console.log('[Versioning] modal computed style', {
            display: cs.display, visibility: cs.visibility, opacity: cs.opacity, zIndex: cs.zIndex
        });
    } catch(e) { console.warn('Modal force-show error', e); }

    // Fallback: if still not visible after a short delay, offer prompt-based version selection
    try {
        setTimeout(() => {
            const cs = getComputedStyle(modal);
            const notVisible = cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0';
            if (notVisible) {
                const opts = Array.from(selectNew ? selectNew.options : []).map(o => o.value).filter(Boolean);
                if (opts.length === 0) return;
                const chosen = window.prompt(`Seleccione versión para ${siteName} (opciones: ${opts.join(', ')})`, opts[opts.length - 1]);
                if (chosen && opts.includes(chosen)) {
                    runActionWithConfirm('/api/iis/site/version/set', { site_name: siteName, version: chosen }, (p)=>({ ...p, confirm: true }))
                        .then(resp => {
                            if (resp && resp.success) {
                                showToast('Versión', `Sitio ${siteName} cambiado a v${chosen}`, 'success');
                                setTimeout(fetchIisSites, 1200);
                                closeSiteVersionModal();
                            } else {
                                showToast('Versión', (resp && (resp.error||resp.message)) || 'No se pudo aplicar la versión', 'error');
                            }
                        })
                        .catch(err => showToast('Versión', `Error: ${err.message}`, 'error'));
                }
                window.__svm_opening = false;
            }
        }, 200);
    } catch(_) {}
}

function closeSiteVersionModal() {
    const modal = document.getElementById('siteVersionModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
    try {
        modal.style.setProperty('display', 'none', 'important');
        document.body.style.setProperty('overflow', 'auto', 'important');
    } catch(_) {}
    // Clear guard flag
    try { window.__svm_opening = false; } catch(_) {}
}

async function applySiteVersion() {
    const site = document.getElementById('svmSiteName')?.value;
    const version = document.getElementById('svmNewVersion')?.value;
    if (!site || !version) {
        showToast('Versión', 'Seleccione un sitio y una versión', 'error');
        return;
    }
    try {
        const resp = await runActionWithConfirm('/api/iis/site/version/set', { site_name: site, version }, (p)=>({ ...p, confirm: true }));
        if (resp.success) {
            showToast('Versión', `Sitio ${site} cambiado a v${version}`, 'success');
            closeSiteVersionModal();
            setTimeout(fetchIisSites, 1200);
        } else {
            showToast('Versión', resp.error || 'No se pudo aplicar la versión', 'error');
        }
    } catch (e) {
        showToast('Versión', `Error aplicando versión: ${e.message}`, 'error');
    }
}

// ==========================
// Site Configuration: Change Port
// ==========================
function openPortConfigModal(siteName) {
    // Build modal lazily if missing
    let modal = document.getElementById('sitePortModal');
    if (!modal) {
        const wrapper = document.createElement('div');
        wrapper.innerHTML = `
        <div id="sitePortModal" class="fixed inset-0 bg-black bg-opacity-40 hidden items-center justify-center z-50">
          <div class="bg-white rounded-lg shadow-xl w-full max-w-md">
            <div class="flex items-center justify-between px-6 py-4 border-b">
              <h3 class="text-lg font-semibold text-slate-900">Configurar Puerto del Sitio</h3>
              <button id="closeSitePortModalBtn" class="text-slate-500 hover:text-slate-700"><i class="fas fa-times"></i></button>
            </div>
            <div class="p-6 space-y-4">
              <div>
                <label class="block text-sm font-medium text-slate-700">Sitio IIS</label>
                <input id="spmSiteName" type="text" class="mt-1 w-full rounded-md border-slate-300 bg-slate-50" disabled>
              </div>
              <div>
                <label class="block text-sm font-medium text-slate-700">Puerto Actual (HTTP)</label>
                <input id="spmCurrentPort" type="text" class="mt-1 w-full rounded-md border-slate-200 bg-slate-50 text-slate-700" disabled>
              </div>
              <div>
                <label class="block text-sm font-medium text-slate-700">Nuevo Puerto HTTP</label>
                <input id="spmPort" type="number" min="1" max="65535" class="mt-1 w-full rounded-md border-slate-300 px-3 py-2" placeholder="8080">
                <p class="text-xs text-slate-500 mt-1">Se aplicará a todos los bindings HTTP del sitio, preservando IP y Host.</p>
                <p id="spmPortWarning" class="hidden text-xs mt-2 px-2 py-1 rounded bg-red-50 text-red-700 border border-red-200"></p>
              </div>
            </div>
            <div class="px-6 py-4 border-t flex justify-end gap-3">
              <button id="spmCancelBtn" class="px-4 py-2 rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200">Cancelar</button>
              <button id="spmApplyBtn" class="px-4 py-2 rounded-lg bg-blue-600 text-white hover:bg-blue-700">Aplicar</button>
            </div>
          </div>
        </div>`;
        document.body.appendChild(wrapper.firstElementChild);
        modal = document.getElementById('sitePortModal');
        
        // Add event listeners for the modal buttons
        const closeBtn = document.getElementById('closeSitePortModalBtn');
        const cancelBtn = document.getElementById('spmCancelBtn');
        const applyBtn = document.getElementById('spmApplyBtn');
        
        if (closeBtn) {
            closeBtn.addEventListener('click', closePortConfigModal);
        }
        if (cancelBtn) {
            cancelBtn.addEventListener('click', closePortConfigModal);
        }
        if (applyBtn) {
            applyBtn.addEventListener('click', applySitePortChange);
        }
        
        // Close modal when clicking outside
        modal.addEventListener('click', (e) => {
            if (e.target === modal) {
                closePortConfigModal();
            }
        });
    }
    document.getElementById('spmSiteName').value = siteName;
    // Populate current port using backend details for accuracy
    (async () => {
        let currentPort = null;
        try {
            const details = await apiCall(`/api/iis/site/details?name=${encodeURIComponent(siteName)}`);
            if (details && details.success) {
                const httpPorts = Array.isArray(details.httpPorts) ? details.httpPorts : [];
                if (httpPorts.length > 0) currentPort = parseInt(httpPorts[0], 10);
            }
        } catch (_) { /* ignore */ }
        if (!currentPort) {
            // fallback to local inference
            currentPort = getCurrentHttpPortForSite(siteName);
        }
        const currentEl = document.getElementById('spmCurrentPort');
        const portInput = document.getElementById('spmPort');
        if (currentEl) currentEl.value = currentPort ? String(currentPort) : '—';
        if (portInput) {
            portInput.value = '';
            portInput.placeholder = currentPort ? String(currentPort) : '8080';
        }
    })();
    // Wire realtime availability check on input
    try {
        const portInput = document.getElementById('spmPort');
        const warnEl = document.getElementById('spmPortWarning');
        if (portInput && warnEl) {
            portInput.oninput = () => {
                const v = parseInt(portInput.value || '0', 10);
                if (!Number.isInteger(v) || v < 1 || v > 65535) {
                    warnEl.textContent = 'Ingrese un puerto válido entre 1 y 65535.';
                    warnEl.classList.remove('hidden');
                    return;
                }
                const conflict = findPortConflict(v, siteName);
                if (conflict) {
                    warnEl.textContent = `El puerto ${v} ya está en uso por el sitio: ${conflict}.`;
                    warnEl.classList.remove('hidden');
                } else {
                    warnEl.textContent = '';
                    warnEl.classList.add('hidden');
                }
            };
        }
    } catch (_) {}
    modal.classList.remove('hidden');
    modal.classList.add('flex');
}

function closePortConfigModal() {
    const modal = document.getElementById('sitePortModal');
    if (!modal) return;
    modal.classList.add('hidden');
    modal.classList.remove('flex');
}

async function applySitePortChange() {
    const site = document.getElementById('spmSiteName')?.value;
    const portStr = document.getElementById('spmPort')?.value || '';
    const port = parseInt(portStr, 10);
    if (!site || !Number.isInteger(port) || port < 1 || port > 65535) {
        showToast('Configuración', 'Puerto inválido. Debe ser un número entre 1 y 65535.', 'error');
        return;
    }
    // Validate uniqueness among existing sites (client-side guard)
    const conflict = findPortConflict(port, site);
    if (conflict) {
        showToast('Configuración', `El puerto ${port} ya está en uso por el sitio "${conflict}". Seleccione otro puerto.`, 'error');
        return;
    }
    try {
        const resp = await runActionWithConfirm('/api/iis/site/port/set', { site_name: site, port }, (p)=>({ ...p, confirm: true }));
        if (resp && resp.success) {
            showToast('Configuración', `Puerto cambiado a ${port} para ${site}`, 'success');
            closePortConfigModal();
            setTimeout(fetchIisSites, 1200);
        } else {
            showToast('Configuración', (resp && (resp.error || resp.message)) || 'No se pudo cambiar el puerto', 'error');
        }
    } catch (e) {
        showToast('Configuración', `Error: ${e.message}`, 'error');
    }
}

// ==========================
// Helpers: port availability
// ==========================
function getAllUsedHttpPorts() {
    const used = new Map(); // port -> siteName
    try {
        const list = Array.isArray(iisSites) && iisSites.length ? iisSites : (Array.isArray(iisSitesAll) ? iisSitesAll : []);
        for (const s of list) {
            if (!s) continue;
            // direct port
            if (s.port) {
                const p = parseInt(s.port, 10);
                if (!isNaN(p) && p > 0 && !used.has(p)) used.set(p, s.name || '');
            }
            // bindings
            const bindings = Array.isArray(s.bindings) ? s.bindings : [];
            for (const b of bindings) {
                let p = null;
                if (typeof b === 'string') {
                    const m = b.match(/:(\d{1,5}):/);
                    if (m) p = parseInt(m[1], 10);
                } else if (b && typeof b === 'object') {
                    if (b.port) p = parseInt(b.port, 10);
                    else if (b.bindingInformation) {
                        const m = String(b.bindingInformation).match(/:(\d{1,5}):/);
                        if (m) p = parseInt(m[1], 10);
                    }
                }
                if (!isNaN(p) && p > 0 && !used.has(p)) used.set(p, s.name || '');
            }
        }
    } catch (_) {}
    return used;
}

function findPortConflict(port, currentSiteName) {
    const used = getAllUsedHttpPorts();
    const holder = used.get(port);
    if (!holder) return null;
    // If the holder is the same as current site, it's not a conflict
    if ((holder || '').toLowerCase() === String(currentSiteName || '').toLowerCase()) return null;
    return holder;
}

// Wire modal buttons (single global delegation)
document.addEventListener('click', (e) => {
    const closeBtn = e.target.closest('#closeSiteVersionModalBtn');
    if (closeBtn) { e.preventDefault(); e.stopPropagation(); closeSiteVersionModal(); }
    const cancelBtn = e.target.closest('#svmCancelBtn');
    if (cancelBtn) { e.preventDefault(); e.stopPropagation(); closeSiteVersionModal(); }
    const applyBtn = e.target.closest('#svmApplyBtn');
    if (applyBtn) { e.preventDefault(); e.stopPropagation(); applySiteVersion(); }
    // Global delegation in case versioning button is outside iisSitesTable
    const versionBtn = e.target.closest('button[data-action="versioning"][data-site]');
    if (versionBtn) { e.preventDefault(); e.stopPropagation(); openSiteVersionModal(versionBtn.dataset.site); }

    // Site configuration: change HTTP port (open modal)
    const configBtn = e.target.closest('button.action-btn');
    if (configBtn) {
        const isConfigAction = (configBtn.dataset && (configBtn.dataset.action === 'config' || configBtn.dataset.action === 'configure'));
        const site = configBtn.dataset ? configBtn.dataset.site : undefined;
        if (isConfigAction && site) {
            e.preventDefault(); e.stopPropagation();
            openPortConfigModal(site);
        }
    }
});

// Populate IIS Application Pools table
// Pagination state for IIS Pools
let iisPoolsAll = [];
let iisPoolsPage = 1;
let iisPoolsPageSize = 5;

function updateIISPools(pools) {
    const tbody = document.getElementById('iisPoolsTable');
    if (!tbody) return;
    iisPoolsAll = Array.isArray(pools) ? pools : [];
    renderIisPoolsPage();
    updateIisPoolsFooter();
    renderIisPoolsPagination();
}

function renderIisPoolsPage() {
    const tbody = document.getElementById('iisPoolsTable');
    if (!tbody) return;
    tbody.innerHTML = '';
    if (!iisPoolsAll || iisPoolsAll.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-slate-500">No se encontraron pools de aplicaciones</td></tr>';
        return;
    }
    // Clamp page if out of range
    const totalPools = iisPoolsAll.length;
    const pagesPools = Math.max(1, Math.ceil(totalPools / iisPoolsPageSize));
    if (iisPoolsPage > pagesPools) iisPoolsPage = pagesPools;
    if (iisPoolsPage < 1) iisPoolsPage = 1;
    const start = (iisPoolsPage - 1) * iisPoolsPageSize;
    const end = Math.min(start + iisPoolsPageSize, iisPoolsAll.length);
    const pageItems = iisPoolsAll.slice(start, end);
    const normalize = (s) => String(s || '').toLowerCase();
    pageItems.forEach(pool => {
        const st = normalize(pool.status);
        const statusClass = st === 'running' ? 'status-running' : st === 'stopped' ? 'status-stopped' : 'status-pending';
        const statusText = st === 'running' ? 'Activo' : st === 'stopped' ? 'Detenido' : 'En proceso';
        const sitesCount = Number(pool.sites || 0);
        const tr = document.createElement('tr');
        tr.className = 'table-row bg-white border-b';
        tr.innerHTML = `
            <td class="px-6 py-4 font-medium text-slate-900">${pool.name || 'N/A'}</td>
            <td class="px-6 py-4">
                <span class="flex items-center gap-2">
                    <span class="status-dot ${statusClass}"></span>
                    ${statusText}
                </span>
            </td>
            <td class="px-6 py-4">${pool.version || 'v4.0'}</td>
            <td class="px-6 py-4">${pool.mode || 'Integrado'}</td>
            <td class="px-6 py-4">${sitesCount}</td>`;
        tbody.appendChild(tr);
    });
}

function updateIisPoolsFooter() {
    const info = document.getElementById('iisPoolsInfo');
    if (!info) return;
    const total = iisPoolsAll.length;
    const start = total === 0 ? 0 : (iisPoolsPage - 1) * iisPoolsPageSize + 1;
    const end = Math.min(iisPoolsPage * iisPoolsPageSize, total);
    info.textContent = `Mostrando ${total === 0 ? 0 : (end - start + 1)} de ${total} resultados`;
}

function renderIisPoolsPagination() {
    const pager = document.getElementById('iisPoolsPagination');
    if (!pager) return;
    pager.innerHTML = '';
    const total = iisPoolsAll.length;
    const pageSize = iisPoolsPageSize;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    if (pages <= 1) { pager.classList.add('hidden'); return; }
    pager.classList.remove('hidden');
    const makeBtn = (label, page, opts={}) => {
        const btn = document.createElement('button');
        btn.className = `px-3 py-1 rounded ${opts.active ? 'bg-blue-600 text-white' : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50'} ${opts.disabled ? 'opacity-50 cursor-not-allowed' : ''}`;
        btn.innerHTML = label;
        if (!opts.disabled && !opts.active) {
            btn.addEventListener('click', () => { iisPoolsPage = page; renderIisPoolsPage(); updateIisPoolsFooter(); renderIisPoolsPagination(); });
        }
        return btn;
    };
    const current = iisPoolsPage;
    pager.appendChild(makeBtn('<i class="fas fa-chevron-left"></i>', Math.max(1, current - 1), { disabled: current <= 1 }));
    for (let p = 1; p <= pages; p++) pager.appendChild(makeBtn(String(p), p, { active: p === current }));
    pager.appendChild(makeBtn('<i class="fas fa-chevron-right"></i>', Math.min(pages, current + 1), { disabled: current >= pages }));
}
// Minimal resource chart + sampler helpers (safe no-ops if canvas missing)
function initResourceChart() {
    try {
        const el = document.getElementById('resourceChart');
        if (!el) return; // No chart in this template; keep silent
        const ctx = el.getContext('2d');
        if (!ctx) return;
        resourceChartInstance = new Chart(ctx, {
            type: 'line',
            data: { labels: [], datasets: [
                { label: 'CPU %', data: [], borderColor: '#2563eb', tension: 0.3 },
                { label: 'Mem %', data: [], borderColor: '#7c3aed', tension: 0.3 },
                { label: 'Disk %', data: [], borderColor: '#16a34a', tension: 0.3 },
            ]},
            options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, max: 100 } } }
        });
    } catch (_) { /* ignore */ }
}

function pushResourceSample(status) {
    try {
        const ts = new Date().toLocaleTimeString();
        // Keep last 30 points
        if (resourceHistory.labels.length > 29) {
            resourceHistory.labels.shift();
            resourceHistory.cpu.shift();
            resourceHistory.mem.shift();
            resourceHistory.disk.shift();
        }
        resourceHistory.labels.push(ts);
        resourceHistory.cpu.push(Number(status.cpu_percent || 0));
        resourceHistory.mem.push(Number(status.mem_percent || 0));
        resourceHistory.disk.push(Number(status.disk_percent || 0));

        if (resourceChartInstance) {
            resourceChartInstance.data.labels = resourceHistory.labels;
            resourceChartInstance.data.datasets[0].data = resourceHistory.cpu;
            resourceChartInstance.data.datasets[1].data = resourceHistory.mem;
            resourceChartInstance.data.datasets[2].data = resourceHistory.disk;
            resourceChartInstance.update();
        }
    } catch (_) { /* ignore */ }
}

function updateRecentActivity(activities) {
    const list = document.getElementById('recentActivityList');
    if (!list) {
        console.warn('recentActivityList element not found');
        return;
    }
    
    console.log('📊 updateRecentActivity called with:', activities);
    list.innerHTML = '';
    
    if (!activities || activities.length === 0) {
        list.innerHTML = '<li class="text-center text-slate-500 py-8">No hay actividad reciente</li>';
        return;
    }
    
    const iconMap = {
        'deployment': 'fa-code-branch',
        'system': 'fa-cog',
        'iis': 'fa-server',
        'config': 'fa-file-code'
    };
    
    const colorMap = {
        'success': 'text-green-600 bg-green-100',
        'error': 'text-red-600 bg-red-100',
        'info': 'text-blue-600 bg-blue-100',
        'warning': 'text-yellow-600 bg-yellow-100'
    };
    
    activities.forEach(activity => {
        const li = document.createElement('li');
        li.className = 'flex items-start gap-4';
        
        // Determine color based on activity type or status
        let colorClass = 'text-blue-600 bg-blue-100'; // default
        if (activity.status) {
            colorClass = colorMap[activity.status] || colorClass;
        } else if (activity.type === 'config') {
            colorClass = 'text-purple-600 bg-purple-100';
        } else if (activity.type === 'iis') {
            colorClass = 'text-green-600 bg-green-100';
        }
        
        const iconClass = iconMap[activity.type] || 'fa-info-circle';
        
        li.innerHTML = `
            <div class="${colorClass} w-10 h-10 rounded-full flex items-center justify-center mt-1">
                <i class="fas ${iconClass}"></i>
            </div>
            <div class="flex-1">
                <p class="text-sm text-slate-800">${activity.message}</p>
                <p class="text-xs text-slate-500 mt-1">${formatDateTime(activity.timestamp)}</p>
            </div>
        `;
        list.appendChild(li);
    });
}

// Pagination state for IIS Sites
let iisSitesAll = [];
let iisSitesPage = 1;
let iisSitesPageSize = 5;

function updateIISSites(sites) {
    const tbody = document.getElementById('iisSitesTable');
    if (!tbody) return;
    iisSitesAll = Array.isArray(sites) ? sites : [];
    renderIisSitesPage();
    updateIisSitesFooter();
    renderIisSitesPagination();
}

function renderIisSitesPage() {
    const tbody = document.getElementById('iisSitesTable');
    if (!tbody) return;
    tbody.innerHTML = '';
    if (!iisSitesAll || iisSitesAll.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-slate-500">No se encontraron sitios IIS</td></tr>';
        return;
    }
    // Clamp page if out of range
    const totalSites = iisSitesAll.length;
    const pagesSites = Math.max(1, Math.ceil(totalSites / iisSitesPageSize));
    if (iisSitesPage > pagesSites) iisSitesPage = pagesSites;
    if (iisSitesPage < 1) iisSitesPage = 1;
    const start = (iisSitesPage - 1) * iisSitesPageSize;
    const end = Math.min(start + iisSitesPageSize, iisSitesAll.length);
    const pageItems = iisSitesAll.slice(start, end);
    pageItems.forEach(site => {
        const statusClass = site.status === 'running' ? 'status-running' : site.status === 'stopped' ? 'status-stopped' : 'status-pending';
        const statusText = site.status === 'running' ? 'Activo' : site.status === 'stopped' ? 'Detenido' : 'Iniciando';
        const tr = document.createElement('tr');
        tr.className = 'table-row bg-white border-b';
        tr.innerHTML = `
            <td class="px-6 py-4 font-medium text-slate-900">
                <div class="flex items-center gap-2 cursor-pointer hover:text-blue-600 transition-colors" ondblclick="inspectIISSite('${site.name}')" title="Doble clic para inspeccionar el sitio">
                    <i class="fas fa-globe text-slate-400"></i>
                    ${site.name}
                </div>
            </td>
            <td class="px-6 py-4">
                <span class="flex items-center gap-2">
                    <span class="status-dot ${statusClass}"></span>
                    ${statusText}
                </span>
            </td>
            <td class="px-6 py-4">${site.appPool || 'N/A'}</td>
            <td class="px-6 py-4">
                <span class="px-2 py-1 text-xs font-medium rounded-full bg-blue-100 text-blue-800">${site.version || 'v4.0'}</span>
            </td>
            <td class="px-6 py-4 text-right">
                <div class="flex justify-end gap-2">
                    ${site.status === 'running' ? `
                        <button title="Detener" data-action="stop" data-site="${site.name}" class="action-btn text-red-600 hover:text-red-800"><i class="fas fa-stop"></i></button>
                        <button title="Reiniciar" data-action="restart" data-site="${site.name}" class="action-btn text-blue-600 hover:text-blue-800"><i class="fas fa-sync-alt"></i></button>
                    ` : `
                        <button title="Iniciar" data-action="start" data-site="${site.name}" class="action-btn text-green-600 hover:text-green-800"><i class="fas fa-play"></i></button>
                    `}
                    <button type="button" title="Gestionar Versión" data-action="versioning" data-site="${site.name}" class="action-btn text-slate-600 hover:text-slate-800"><i class="fas fa-code-branch"></i></button>
                    <button type="button" title="Configuración" data-action="config" data-site="${site.name}" class="action-btn text-slate-600 hover:text-slate-800"><i class="fas fa-cog"></i></button>
                </div>
            </td>`;
        tbody.appendChild(tr);
    });
}

function updateIisSitesFooter() {
    const info = document.getElementById('iisSitesInfo');
    if (!info) return;
    const total = iisSitesAll.length;
    const start = total === 0 ? 0 : (iisSitesPage - 1) * iisSitesPageSize + 1;
    const end = Math.min(iisSitesPage * iisSitesPageSize, total);
    info.textContent = `Mostrando ${total === 0 ? 0 : (end - start + 1)} de ${total} resultados`;
}

function renderIisSitesPagination() {
    const pager = document.getElementById('iisSitesPagination');
    if (!pager) return;
    pager.innerHTML = '';
    const total = iisSitesAll.length;
    const pageSize = iisSitesPageSize;
    const pages = Math.max(1, Math.ceil(total / pageSize));
    if (pages <= 1) { pager.classList.add('hidden'); return; }
    pager.classList.remove('hidden');
    const makeBtn = (label, page, opts={}) => {
        const btn = document.createElement('button');
        btn.className = `px-3 py-1 rounded ${opts.active ? 'bg-blue-600 text-white' : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50'} ${opts.disabled ? 'opacity-50 cursor-not-allowed' : ''}`;
        btn.innerHTML = label;
        if (!opts.disabled && !opts.active) {
            btn.addEventListener('click', () => { iisSitesPage = page; renderIisSitesPage(); updateIisSitesFooter(); renderIisSitesPagination(); });
        }
        return btn;
    };
    const current = iisSitesPage;
    pager.appendChild(makeBtn('<i class="fas fa-chevron-left"></i>', Math.max(1, current - 1), { disabled: current <= 1 }));
    for (let p = 1; p <= pages; p++) pager.appendChild(makeBtn(String(p), p, { active: p === current }));
    pager.appendChild(makeBtn('<i class="fas fa-chevron-right"></i>', Math.min(pages, current + 1), { disabled: current >= pages }));
}

// Removed deprecated updateConfigurations - now using populateConfigurations()

// Utility functions (formatDateTime moved to avoid duplication)

function getProgressBarClass(status) {
    switch (status) {
        case 'completed': return 'bg-success';
        case 'failed': return 'bg-danger';
        case 'running': return 'bg-primary';
        default: return 'bg-secondary';
    }
}

function getStatusBadgeClass(status) {
    switch (status) {
        case 'completed': return 'bg-success';
        case 'failed': return 'bg-danger';
        case 'running': return 'bg-primary';
        default: return 'bg-secondary';
    }
}

function getDeploymentActions(deployment) {
    if (deployment.status === 'running') {
        return `<button class="btn btn-sm btn-outline-danger" onclick="cancelDeployment('${deployment.id}')">
                    <i class="bi bi-stop-fill"></i> Cancelar
                </button>`;
    }
    return `<button class="btn btn-sm btn-outline-info" onclick="viewDeploymentDetails('${deployment.id}')">
                <i class="bi bi-eye"></i> Ver
            </button>`;
}

// ============================================================================
// DEPLOYMENT FORM
// ============================================================================

function showNewDeployment() {
    showSection('deployments');
    showNewDeploymentModal();
}

function showNewDeploymentModal() {
    const formCard = document.getElementById('deployment-form-card');
    if (formCard) {
        formCard.style.display = 'block';
        formCard.scrollIntoView({ behavior: 'smooth' });
    }
}

function hideDeploymentForm() {
    const formCard = document.getElementById('deployment-form-card');
    if (formCard) {
        formCard.style.display = 'none';
    }
}

function updateDeploymentForm() {
    const type = document.getElementById('deployment-type').value;
    
    // Hide all specific fields
    document.getElementById('github-fields').style.display = 'none';
    document.getElementById('remote-fields').style.display = 'none';
    document.getElementById('iis-fields').style.display = 'none';
    
    // Show relevant fields
    if (type === 'github') {
        document.getElementById('github-fields').style.display = 'block';
    } else if (type === 'remote') {
        document.getElementById('remote-fields').style.display = 'block';
    } else if (type === 'iis') {
        document.getElementById('iis-fields').style.display = 'block';
    }
}

function updateDeploymentModalFields() {
    console.log('🔄 Updating deployment modal fields...');
    
    const selectedType = document.querySelector('input[name="deploymentType"]:checked');
    if (!selectedType) {
        console.log('❌ No deployment type selected');
        return;
    }
    
    const type = selectedType.value;
    console.log('📂 Selected type:', type);
    
    const container = document.getElementById('deploymentFormFields');
    if (!container) {
        console.error('❌ deploymentFormFields container not found');
        return;
    }
    
    // Generate common fields (repository, branch, sln file)
    let commonFields = `
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
            <div>
                <label for="sourceRepo" class="block text-sm font-medium text-slate-700 mb-2">Repositorio</label>
                <input type="text" id="sourceRepo" name="repo" required
                       class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                       placeholder="https://github.com/user/repo.git">
            </div>
            <div>
                <label for="branch" class="block text-sm font-medium text-slate-700 mb-2">Rama</label>
                <input type="text" id="branch" name="branch" value="main"
                       class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500">
            </div>
        </div>
        <div class="mb-4">
            <label for="slnFile" class="block text-sm font-medium text-slate-700 mb-2">Archivo .sln (opcional)</label>
            <input type="text" id="slnFile" name="sln_file"
                   class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                   placeholder="src/MiProyecto/MiProyecto.sln">
        </div>
    `;
    
    // Generate type-specific fields
    let specificFields = '';
    
    switch (type) {
        case 'local':
            specificFields = `
                <div class="mb-4">
                    <label for="localDestPath" class="block text-sm font-medium text-slate-700 mb-2">Ruta Destino Local</label>
                    <input type="text" id="localDestPath" name="local_dest_path" required
                           class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                           placeholder="./deploy/mi_proyecto" value="./deploy/temp">
                </div>
            `;
            break;
            
        case 'remote':
            specificFields = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="remoteHost" class="block text-sm font-medium text-slate-700 mb-2">Host SSH</label>
                        <input type="text" id="remoteHost" name="remote_host" required
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="192.168.1.100">
                    </div>
                    <div>
                        <label for="remoteUser" class="block text-sm font-medium text-slate-700 mb-2">Usuario SSH</label>
                        <input type="text" id="remoteUser" name="remote_user" required
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="usuario">
                    </div>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="remotePort" class="block text-sm font-medium text-slate-700 mb-2">Puerto SSH</label>
                        <input type="number" id="remotePort" name="remote_port" value="22"
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                    <div>
                        <label for="remotePassword" class="block text-sm font-medium text-slate-700 mb-2">Contraseña SSH</label>
                        <input type="password" id="remotePassword" name="remote_password"
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="contraseña">
                    </div>
                </div>
                <div class="mb-4">
                    <label for="remoteDestPath" class="block text-sm font-medium text-slate-700 mb-2">Ruta Destino Remota</label>
                    <input type="text" id="remoteDestPath" name="remote_dest_path" required
                           class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                           placeholder="/var/www/html" value="/var/www/html">
                </div>
            `;
            break;
            
        case 'github':
            specificFields = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="destRepo" class="block text-sm font-medium text-slate-700 mb-2">Repositorio Destino</label>
                        <input type="text" id="destRepo" name="repo_dest" required
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="git@github.com:user/deploy-repo.git">
                    </div>
                    <div>
                        <label for="destBranch" class="block text-sm font-medium text-slate-700 mb-2">Rama Destino</label>
                        <input type="text" id="destBranch" name="branch_dest" value="main"
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="mb-4">
                    <label for="projectName" class="block text-sm font-medium text-slate-700 mb-2">Nombre del Proyecto</label>
                    <input type="text" id="projectName" name="project_name" required
                           class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                           placeholder="Mi-Proyecto-Deploy">
                </div>
            `;
            break;
            
        case 'iis':
            specificFields = `
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
                    <div>
                        <label for="iisSiteName" class="block text-sm font-medium text-slate-700 mb-2">Nombre del Sitio IIS</label>
                        <input type="text" id="iisSiteName" name="iis_site_name" required
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="mi-sitio-web">
                    </div>
                    <div>
                        <label for="iisPort" class="block text-sm font-medium text-slate-700 mb-2">Puerto</label>
                        <input type="number" id="iisPort" name="iis_port" value="8080"
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                    <div>
                        <label for="appPoolName" class="block text-sm font-medium text-slate-700 mb-2">Application Pool</label>
                        <input type="text" id="appPoolName" name="app_pool_name"
                               class="w-full px-3 py-2 border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="mi-app-pool">
                    </div>
                </div>
            `;
            break;
    }
    
    // Combine common and specific fields
    container.innerHTML = commonFields + specificFields;
    
    console.log('✅ Deployment modal fields updated for type:', type);
}

// Global flag to prevent multiple simultaneous deployments
let deploymentInProgress = false;

async function startDeployment(configData = null) {
    console.log('🚀 startDeployment called with configData:', configData);
    
    // Prevent multiple simultaneous deployments
    if (deploymentInProgress) {
        console.log('⚠️ Deployment already in progress, ignoring duplicate call');
        showToast('Advertencia', 'Ya hay un despliegue en progreso', 'warning');
        return;
    }
    
    deploymentInProgress = true;
    
    let formData;
    
    if (configData) {
        // Use provided configuration data (for direct execution)
        formData = {
            type: configData.destino?.tipo || configData.type,
            config_name: configData.name,
            source_repo: configData.repo,
            branch: configData.branch || 'main',
            sln_file: configData.sln_file,
            build_tool: configData.build_tool || 'dotnet',
            clean_build: configData.clean_build || false,
            timeout: configData.timeout || 300,
            exclude_patterns: configData.exclude_patterns || [],
            // Destination specific data
            destination: configData.destino || {},
            // Remote configuration for GitHub deployments
            remoto: configData.remoto || {},
            // SSH data if remote
            ssh: configData.ssh || {},
            // Enable logging by default
            enable_logging: true
        };
        console.log('📋 Form data prepared from config:', formData);
    } else {
        // Collect from form (for modal deployment)
        formData = collectDeploymentFormData();
        console.log('📋 Form data collected from form:', formData);
        
        if (!validateDeploymentForm(formData)) {
            console.error('❌ Form validation failed');
            deploymentInProgress = false;
            return;
        }
    }
    
    try {
        console.log('📤 Sending deployment request...');
        showToast('Iniciando Despliegue', 'Preparando despliegue...', 'info');
        
        const response = await apiCall('/api/deploy/start', {
            method: 'POST',
            body: JSON.stringify(formData)
        });
        
        console.log('📥 Deployment response received:', response);
        
        if (response.success) {
            console.log('✅ Deployment started successfully');
            showToast('Despliegue Iniciado', `Despliegue ${response.deployment_id} iniciado exitosamente`, 'success');
            
            // Hide modal if it was opened
            hideDeploymentModal();
            
            // Refresh deployments and dashboard
            fetchDeploymentHistory();
            fetchDashboardStats();
            
            // Show progress modal if deployment ID is provided
            if (response.deployment_id) {
                console.log('🎭 Opening progress modal for deployment:', response.deployment_id);
                showDeploymentProgress(response.deployment_id);
            } else {
                console.error('❌ No deployment_id received from server');
                console.log('📋 Full response:', response);
            }
        } else {
            console.error('❌ Deployment failed:', response.error);
            showToast('Error', response.error || 'Error iniciando despliegue', 'error');
        }
    } catch (error) {
        console.error('❌ Error starting deployment:', error);
        showToast('Error', `Error iniciando despliegue: ${error.message}`, 'error');
    } finally {
        // Reset deployment flag
        deploymentInProgress = false;
        console.log('🔓 Deployment flag reset');
    }
}

function collectDeploymentFormData() {
    console.log('📋 Collecting deployment form data from modal...');
    
    // Get deployment type from radio buttons
    const typeRadio = document.querySelector('input[name="deploymentType"]:checked');
    if (!typeRadio) {
        console.error('❌ No deployment type selected');
        return null;
    }
    
    const type = typeRadio.value;
    console.log('📂 Deployment type:', type);
    
    // Create temporary configuration object
    const tempConfig = {
        name: `temp_${type}_${Date.now()}`,
        repo: '',
        branch: 'main',
        build_tool: 'dotnet',
        clean_build: true,
        timeout: 300,
        exclude_patterns: ['*.pdb', '*.xml', '*.log'],
        destino: {
            tipo: type
        },
        enable_logging: document.getElementById('enableLogging')?.checked || true
    };
    
    // Collect type-specific data from dynamic form fields
    switch (type) {
        case 'local':
            tempConfig.repo = document.getElementById('sourceRepo')?.value || '';
            tempConfig.branch = document.getElementById('branch')?.value || 'main';
            tempConfig.sln_file = document.getElementById('slnFile')?.value || '';
            tempConfig.destino.ruta = document.getElementById('localDestPath')?.value || './deploy/temp';
            break;
            
        case 'remote':
            tempConfig.repo = document.getElementById('sourceRepo')?.value || '';
            tempConfig.branch = document.getElementById('branch')?.value || 'main';
            tempConfig.sln_file = document.getElementById('slnFile')?.value || '';
            tempConfig.remoto = {
                host: document.getElementById('remoteHost')?.value || '',
                usuario: document.getElementById('remoteUser')?.value || '',
                puerto: parseInt(document.getElementById('remotePort')?.value) || 22,
                password: document.getElementById('remotePassword')?.value || '',
                ruta_destino: document.getElementById('remoteDestPath')?.value || '/var/www/html'
            };
            tempConfig.destino.tipo = 'remoto';
            break;
            
        case 'github':
            tempConfig.repo = document.getElementById('sourceRepo')?.value || '';
            tempConfig.branch = document.getElementById('branch')?.value || 'main';
            tempConfig.sln_file = document.getElementById('slnFile')?.value || '';
            tempConfig.remoto = {
                repo_dest: document.getElementById('destRepo')?.value || '',
                branch_dest: document.getElementById('destBranch')?.value || 'main'
            };
            tempConfig.destino.project_name = document.getElementById('projectName')?.value || 'temp-project';
            tempConfig.destino.add_timestamp = true;
            break;
            
        case 'iis':
            tempConfig.repo = document.getElementById('sourceRepo')?.value || '';
            tempConfig.branch = document.getElementById('branch')?.value || 'main';
            tempConfig.sln_file = document.getElementById('slnFile')?.value || '';
            tempConfig.iis_site_name = document.getElementById('iisSiteName')?.value || 'temp-site';
            tempConfig.iis_port = parseInt(document.getElementById('iisPort')?.value) || 8080;
            tempConfig.iis_app_pool = document.getElementById('appPoolName')?.value || `${tempConfig.iis_site_name}_pool`;
            tempConfig.iis_version = '1.0';
            break;
    }
    
    console.log('📋 Temporary configuration created:', tempConfig);
    
    // Convert to deployment format expected by backend
    const deploymentData = {
        type: type,
        config_name: tempConfig.name,
        source_repo: tempConfig.repo,
        branch: tempConfig.branch,
        sln_file: tempConfig.sln_file,
        build_tool: tempConfig.build_tool,
        clean_build: tempConfig.clean_build,
        timeout: tempConfig.timeout,
        exclude_patterns: tempConfig.exclude_patterns,
        destination: tempConfig.destino,
        remoto: tempConfig.remoto || {},
        iis_site_name: tempConfig.iis_site_name,
        iis_port: tempConfig.iis_port,
        iis_app_pool: tempConfig.iis_app_pool,
        iis_version: tempConfig.iis_version,
        enable_logging: tempConfig.enable_logging,
        is_temporary: true  // Flag to indicate this is a temporary config
    };
    
    console.log('📤 Final deployment data:', deploymentData);
    return deploymentData;
}

function validateDeploymentForm(formData) {
    console.log('✅ Validating deployment form data:', formData);
    
    if (!formData) {
        showToast('Error', 'No se pudieron recolectar los datos del formulario', 'error');
        return false;
    }
    
    if (!formData.type) {
        showToast('Error', 'Debe seleccionar un tipo de despliegue', 'error');
        return false;
    }
    
    // Validate based on deployment type
    switch (formData.type) {
        case 'local':
            if (!formData.source_repo) {
                showToast('Error', 'El repositorio de origen es requerido', 'error');
                return false;
            }
            if (!formData.destination?.ruta) {
                showToast('Error', 'La ruta de destino local es requerida', 'error');
                return false;
            }
            break;
            
        case 'remote':
            if (!formData.source_repo) {
                showToast('Error', 'El repositorio de origen es requerido', 'error');
                return false;
            }
            if (!formData.remoto?.host || !formData.remoto?.usuario) {
                showToast('Error', 'Host y usuario SSH son requeridos', 'error');
                return false;
            }
            break;
            
        case 'github':
            if (!formData.source_repo) {
                showToast('Error', 'El repositorio de origen es requerido', 'error');
                return false;
            }
            if (!formData.remoto?.repo_dest) {
                showToast('Error', 'El repositorio de destino es requerido', 'error');
                return false;
            }
            break;
            
        case 'iis':
            if (!formData.source_repo) {
                showToast('Error', 'El repositorio de origen es requerido', 'error');
                return false;
            }
            if (!formData.iis_site_name) {
                showToast('Error', 'El nombre del sitio IIS es requerido', 'error');
                return false;
            }
            break;
            
        default:
            showToast('Error', 'Tipo de despliegue no válido', 'error');
            return false;
    }
    
    console.log('✅ Form validation passed');
    return true;
}

// ============================================================================
// IIS MANAGEMENT
// ============================================================================

function showIISManager() {
    showSection('iis');
}

async function loadIISSites() {
    try {
        const response = await apiCall('/api/iis/sites');
        
        if (response.success) {
            updateIISSites(response.sites);
        } else {
            updateIISSites([]);
        }
    } catch (error) {
        console.error('❌ Error cargando sitios IIS:', error);
        updateIISSites([]);
    }
}

// updateIISSitesUI function removed - using updateIISSites instead

function getIISActions(site) {
    const actions = [];
    
    if (site.status === 'Started') {
        actions.push(`<button type="button" class="px-3 py-1 text-xs font-medium text-yellow-700 bg-yellow-100 rounded-md hover:bg-yellow-200 mr-2" onclick="performIISActionConfirm('${site.name}', 'stop')">
                        <i class="fas fa-stop"></i> Stop
                      </button>`);
        actions.push(`<button type="button" class="px-3 py-1 text-xs font-medium text-blue-700 bg-blue-100 rounded-md hover:bg-blue-200" onclick="performIISActionConfirm('${site.name}', 'restart')">
                        <i class="fas fa-redo"></i> Restart
                      </button>`);
    } else {
        actions.push(`<button type="button" class="px-3 py-1 text-xs font-medium text-green-700 bg-green-100 rounded-md hover:bg-green-200" onclick="performIISActionConfirm('${site.name}', 'start')">
                        <i class="fas fa-play"></i> Start
                      </button>`);
    }
    
    return actions.join('');
}

async function performIISAction(siteName, action) {
    return await (window.performIISAction ? window.performIISAction(siteName, action) : performIISActionConfirm(siteName, action));
}

// Pool actions with same confirmation flow
async function performPoolAction(poolName, action) {
    try {
        const response = await runActionWithConfirm('/api/iis/action', { target: 'pool', pool_name: poolName, action }, (p)=>({ ...p, confirm: true }));
        if (response.success) {
            showToast('Operación Pool', `${action} ejecutado en ${poolName}`, 'success');
            setTimeout(fetchIisSites, 1200);
        } else {
            showToast('Error Pool', response.message || response.error || `Error en ${action}`, 'error');
        }
        return response;
    } catch (e) {
        console.error('❌ Error performPoolAction:', e);
        showToast('Error', `No se pudo ejecutar ${action} en ${poolName}: ${e.message}`, 'error');
        return { success: false, error: e.message };
    }
}
try { window.performPoolAction = performPoolAction; } catch(_) {}

// Event delegation for pools table buttons
document.addEventListener('click', (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    const target = btn.dataset.target;
    if (target !== 'pool') return;
    const action = btn.dataset.action;
    const pool = btn.dataset.pool;
    if (!action || !pool) return;
    e.preventDefault();
    performPoolAction(pool, action);
});

async function refreshIISSites() {
    showToast('Actualizando', 'Actualizando lista de sitios IIS...', 'info');
    await loadIISSites();
}

// ============================================================================
// CONFIGURATIONS
// ============================================================================

function showConfigurations() {
    showSection('configs');
}

async function loadConfigurations() {
    try {
        const response = await apiCall('/api/configs');
        
        if (response.success) {
            updateConfigurationsUI(response.configs);
            updateConfigCount(response.configs.length);
        }
    } catch (error) {
        console.error('❌ Error cargando configuraciones:', error);
    }
}

function updateConfigurationsUI(configs) {
    const container = document.getElementById('configs-list');
    
    if (configs.length === 0) {
        container.innerHTML = '<p class="text-muted">No hay configuraciones disponibles</p>';
        return;
    }
    
    container.innerHTML = configs.map(config => `
        <div class="card mb-3">
            <div class="card-body">
                <div class="row align-items-center">
                    <div class="col-md-3">
                        <h6 class="mb-1">${config.name}</h6>
                        <small class="text-muted">${config.filename}</small>
                    </div>
                    <div class="col-md-2">
                        <span class="badge bg-info">${config.type}</span>
                    </div>
                    <div class="col-md-4">
                        <small>${config.description || 'Sin descripción'}</small>
                    </div>
                    <div class="col-md-2">
                        <small>${formatTime(config.modified)}</small>
                    </div>
                    <div class="col-md-1 text-end">
                        <button class="btn btn-sm btn-outline-primary" onclick="loadConfiguration('${config.name}')">
                            <i class="bi bi-download"></i> Cargar
                        </button>
                    </div>
                </div>
            </div>
        </div>
    `).join('');
}

function updateConfigCount(count) {
    const element = document.getElementById('configs-count');
    if (element) {
        element.textContent = `${count} disponibles`;
    }
}

// Removed deprecated loadConfiguration - now using correct async version

function populateDeploymentForm(config) {
    // Set basic fields
    document.getElementById('deployment-type').value = config.deployment_type || 'local';
    document.getElementById('source-path').value = config.source_path || '';
    document.getElementById('destination-path').value = config.destination_path || '';
    document.getElementById('build-tool').value = config.build_config?.tool || 'auto';
    document.getElementById('build-configuration').value = config.build_config?.configuration || 'Release';
    document.getElementById('enable-logging').checked = config.enable_logging || false;
    
    // Update form to show relevant fields
    updateDeploymentForm();
    
    // Set type-specific fields
    if (config.github_config) {
        document.getElementById('github-url').value = config.github_config.url || '';
        document.getElementById('github-branch').value = config.github_config.branch || 'main';
        document.getElementById('github-token').value = config.github_config.token || '';
    }
    
    if (config.remote_config) {
        document.getElementById('ssh-host').value = config.remote_config.host || '';
        document.getElementById('ssh-user').value = config.remote_config.user || '';
        document.getElementById('ssh-port').value = config.remote_config.port || 22;
        document.getElementById('ssh-password').value = config.remote_config.password || '';
        document.getElementById('ssh-key-file').value = config.remote_config.key_file || '';
    }
    
    if (config.iis_config) {
        document.getElementById('iis-site-name').value = config.iis_config.site_name || '';
        document.getElementById('iis-port').value = config.iis_config.port || 8080;
    }
}

async function refreshConfigs() {
    showToast('Actualizando', 'Actualizando configuraciones...', 'info');
    await loadConfigurations();
}

// ============================================================================
// UTILITY FUNCTIONS
// ============================================================================

// Function removed - using the more complete version below

function showLogs() {
    showToast('Logs', 'Funcionalidad de logs en desarrollo', 'info');
}

function cancelDeployment(deploymentId) {
    if (confirm(`¿Está seguro que desea cancelar el deployment ${deploymentId}?`)) {
        // TODO: Implement cancel deployment API call
        showToast('Cancelado', `Deployment ${deploymentId} cancelado`, 'warning');
    }
}

function viewDeploymentDetails(deploymentId) {
    // TODO: Implement deployment details modal
    showToast('Detalles', `Mostrando detalles de ${deploymentId}`, 'info');
}

function formatTime(isoString) {
    try {
        const date = new Date(isoString);
        return date.toLocaleString('es-ES', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
        });
    } catch (error) {
        return 'N/A';
    }
}

// ============================================================================
// TOAST NOTIFICATIONS
// ============================================================================

function showToast(title, message, type = 'info') {
    const toastContainer = document.getElementById('toast-container');
    if (!toastContainer) return;
    
    const toastId = 'toast-' + Date.now();
    const iconClass = {
        'success': 'bi-check-circle-fill text-success',
        'error': 'bi-x-circle-fill text-danger',
        'warning': 'bi-exclamation-triangle-fill text-warning',
        'info': 'bi-info-circle-fill text-info'
    }[type] || 'bi-info-circle-fill text-info';
    
    const toastHtml = `
        <div id="${toastId}" class="toast" role="alert" aria-live="assertive" aria-atomic="true">
            <div class="toast-header">
                <i class="bi ${iconClass} me-2"></i>
                <strong class="me-auto">${title}</strong>
                <small>ahora</small>
                <button type="button" class="btn-close" data-bs-dismiss="toast"></button>
            </div>
            <div class="toast-body">
                ${message}
            </div>
        </div>
    `;
    
    toastContainer.insertAdjacentHTML('beforeend', toastHtml);
    
    const toastElement = document.getElementById(toastId);
    const toast = new bootstrap.Toast(toastElement, {
        autohide: true,
        delay: type === 'error' ? 8000 : 4000
    });
    
    toast.show();
    
    // Remove toast element after it's hidden
    toastElement.addEventListener('hidden.bs.toast', function() {
        toastElement.remove();
    });
}

// ============================================================================
// ERROR HANDLING
// ============================================================================

window.addEventListener('error', function(event) {
    console.error('❌ JavaScript Error:', event.error);
    showToast('Error', 'Se produjo un error en la aplicación', 'error');
});

window.addEventListener('unhandledrejection', function(event) {
    console.error('❌ Unhandled Promise Rejection:', event.reason);
    showToast('Error', 'Error de comunicación con el servidor', 'error');
});

// ============================================================================
// BUTTON HANDLERS AND UTILITY FUNCTIONS
// ============================================================================

// Generic confirmation modal helpers
function showConfirmModal(promptText) {
    return new Promise((resolve) => {
        let modal = document.getElementById('confirmModal');
        let txt = document.getElementById('confirmModalText');
        let btnAccept = document.getElementById('acceptConfirmBtn');
        let btnCancel = document.getElementById('cancelConfirmBtn');
        let btnClose = document.getElementById('closeConfirmModalBtn');

        // Auto-inject modal if missing in DOM
        if (!modal || !txt || !btnAccept || !btnCancel) {
            const wrapper = document.createElement('div');
            wrapper.id = 'confirmModal';
            wrapper.className = 'fixed inset-0 bg-black bg-opacity-50 z-50 hidden items-center justify-center';
            wrapper.innerHTML = `
                <div class="bg-white rounded-lg shadow-xl p-6 w-full max-w-md">
                    <div class="flex justify-between items-center mb-4">
                        <h3 class="text-lg font-bold text-slate-900">Confirmar</h3>
                        <button id="closeConfirmModalBtn" class="text-slate-400 hover:text-slate-600">
                            <i class="fas fa-times"></i>
                        </button>
                    </div>
                    <div class="space-y-4">
                        <p id="confirmModalText" class="text-slate-700 whitespace-pre-line"></p>
                    </div>
                    <div class="flex justify-end gap-3 mt-6">
                        <button id="cancelConfirmBtn" class="px-4 py-2 text-slate-600 bg-slate-200 rounded-lg hover:bg-slate-300">Cancelar</button>
                        <button id="acceptConfirmBtn" class="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700">Aceptar</button>
                    </div>
                </div>`;
            document.body.appendChild(wrapper);
            modal = wrapper;
            txt = document.getElementById('confirmModalText');
            btnAccept = document.getElementById('acceptConfirmBtn');
            btnCancel = document.getElementById('cancelConfirmBtn');
            btnClose = document.getElementById('closeConfirmModalBtn');
        }

        txt.textContent = String(promptText || '¿Confirmar?');
        modal.classList.remove('hidden');
        modal.classList.add('flex');
        // Force visibility regardless of external CSS
        modal.style.display = 'flex';
        modal.style.position = 'fixed';
        modal.style.left = 0;
        modal.style.top = 0;
        modal.style.right = 0;
        modal.style.bottom = 0;
        modal.style.zIndex = '99999';
        try { btnAccept.focus(); } catch(_) {}

        // If for some reason it's still not visible, fallback to native confirm after a short delay
        let visibilityChecked = false;
        setTimeout(() => {
            if (visibilityChecked) return;
            const isVisible = modal && getComputedStyle(modal).display !== 'none' && modal.offsetParent !== null;
            if (!isVisible) {
                visibilityChecked = true;
                const ok = window.confirm(String(promptText || '¿Confirmar?'));
                resolve(ok);
            }
        }, 300);
        const cleanup = (result) => {
            modal.classList.add('hidden');
            modal.classList.remove('flex');
            modal.style.display = 'none';
            btnAccept.removeEventListener('click', onOk);
            btnCancel.removeEventListener('click', onCancel);
            if (btnClose) btnClose.removeEventListener('click', onCancel);
            document.removeEventListener('keydown', onKey);
            resolve(result);
        };
        const onOk = () => cleanup(true);
        const onCancel = () => cleanup(false);
        const onKey = (e) => {
            if (e.key === 'Enter') { e.preventDefault(); onOk(); }
            if (e.key === 'Escape') { e.preventDefault(); onCancel(); }
        };
        btnAccept.addEventListener('click', onOk);
        btnCancel.addEventListener('click', onCancel);
        if (btnClose) btnClose.addEventListener('click', onCancel);
        document.addEventListener('keydown', onKey);
    });
}

// Generic API action with confirm support
async function runActionWithConfirm(url, initialPayload, confirmAugment = (p)=>({ ...p, confirm: true })) {
    // 1) Client-side confirm first (single request with confirm:true)
    const name = initialPayload.site_name || initialPayload.pool_name || initialPayload.name || '';
    const action = initialPayload.action || 'acción';
    const prePrompt = `¿Confirmar ${action}${name ? ` en ${name}` : ''}?`;
    // Always use styled modal; if unavailable, proceed without extra browser confirm
    let okClient = true;
    try { okClient = await showConfirmModal(prePrompt); } catch(_) { okClient = true; }
    if (!okClient) return { success: false, cancelled: true };

    const firstPayload = confirmAugment(initialPayload);
    console.log('[ConfirmFlow] single-shot payload (confirm:true)', firstPayload);
    let response = await apiCall(url, { method: 'POST', body: JSON.stringify(firstPayload) });
    console.log('[ConfirmFlow] single-shot response', response);
    if (response && response.requires_confirmation) {
        // 2) Fallback to server-prompt two-step if backend still asks
        console.log('[ConfirmFlow] backend asked confirmation despite confirm:true → fallback two-step');
        let step1 = await apiCall(url, { method: 'POST', body: JSON.stringify(initialPayload) });
        console.log('[ConfirmFlow] step1 response', step1);
        if (step1 && step1.requires_confirmation) {
            // Auto-confirm without showing another modal
            const step2Payload = confirmAugment(initialPayload);
            console.log('[ConfirmFlow] step2 payload', step2Payload);
            response = await apiCall(url, { method: 'POST', body: JSON.stringify(step2Payload) });
            console.log('[ConfirmFlow] step2 response', response);
        } else {
            response = step1;
        }
    }
    return response;
}

// IIS action without any confirmation (to eliminate duplicated prompts)
async function performIISActionConfirm(siteName, action) {
    try {
        const payload = { target: 'site', site_name: siteName, action, confirm: true };
        let response = await apiCall('/api/iis/action', { method: 'POST', body: JSON.stringify(payload) });
        if (response && response.requires_confirmation) {
            response = await apiCall('/api/iis/action', { method: 'POST', body: JSON.stringify(payload) });
        }
        if (response.success) {
            showToast('Operación IIS', `${action} ejecutado en ${siteName}`, 'success');
            setTimeout(fetchIisSites, 1200);
        } else {
            showToast('Error IIS', response.message || response.error || `Error en ${action}`, 'error');
        }
        return response;
    } catch (error) {
        console.error('❌ Error performIISActionConfirm:', error);
        showToast('Error', `No se pudo ejecutar ${action}: ${error.message}`, 'error');
        return { success: false, error: error.message };
    }
}
try { window.performIISAction = performIISActionConfirm; } catch(_) {}

// performIISAction duplicate removed - using the version at line 1579

// Configuration Management - functions moved to avoid duplication

// Removed deprecated editConfiguration - now using async version

function deleteConfiguration(configName) {
    if (confirm(`¿Está seguro que desea eliminar la configuración ${configName}?`)) {
        showToast(`Configuración ${configName} eliminada`, 'warning');
        // TODO: Implement delete configuration API call
        setTimeout(() => {
            populateConfigurations();
        }, 1000);
    }
}

// Deployment Management
function ensureSimpleLogModal() {
    let modal = document.getElementById('simpleLogModal');
    if (modal) return modal;
    modal = document.createElement('div');
    modal.id = 'simpleLogModal';
    modal.className = 'fixed inset-0 z-50 hidden items-center justify-center';
    modal.innerHTML = `
        <div class="absolute inset-0 bg-black bg-opacity-50"></div>
        <div class="relative bg-white rounded-lg shadow-xl w-[90vw] max-w-4xl h-[80vh] flex flex-col">
            <div class="flex items-center justify-between p-3 border-b">
                <h3 id="simpleLogTitle" class="text-sm font-semibold text-slate-800">Log</h3>
                <div class="flex items-center gap-2">
                    <button id="simpleLogOpenBtn" class="px-2 py-1 text-xs bg-slate-200 text-slate-700 rounded hover:bg-slate-300">Abrir en pestaña</button>
                    <button id="simpleLogCloseBtn" class="px-2 py-1 text-xs bg-slate-200 text-slate-700 rounded hover:bg-slate-300">Cerrar</button>
                </div>
            </div>
            <iframe id="simpleLogFrame" class="w-full flex-1" style="border:0"></iframe>
        </div>`;
    document.body.appendChild(modal);
    // Close handlers
    modal.addEventListener('click', (e) => {
        if (e.target === modal.firstElementChild) setSimpleLogVisible(false);
    });
    const closeBtn = modal.querySelector('#simpleLogCloseBtn');
    if (closeBtn) closeBtn.addEventListener('click', () => setSimpleLogVisible(false));
    return modal;
}

function setSimpleLogVisible(visible) {
    const modal = document.getElementById('simpleLogModal');
    if (!modal) return;
    if (visible) {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
    } else {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }
}

function viewDeploymentLog(idOrFilename) {
    try {
        if (!idOrFilename) return;
        const isFile = /\.log$/i.test(idOrFilename);
        const looksLikeId = !isFile && /^deployment_[0-9]{8}_[0-9]{6}_/.test(idOrFilename);
        let filename = null;
        let url = '';
        if (isFile) {
            filename = idOrFilename;
            url = `/logs/${encodeURIComponent(filename)}`;
        } else if (looksLikeId) {
            // Use safer backend resolver by id (no assumption about exact filename)
            filename = `${idOrFilename}.log`;
            url = `/logs/by-id/${encodeURIComponent(idOrFilename)}`;
        } else {
            // Fallback legacy behavior
            filename = `${idOrFilename}.log`;
            url = `/logs/${encodeURIComponent(filename)}`;
        }
        if (window.ProLogViewer && typeof window.ProLogViewer.open === 'function') {
            window.ProLogViewer.open(url, filename);
            return;
        }
        const modal = ensureSimpleLogModal();
        const title = modal.querySelector('#simpleLogTitle');
        const frame = modal.querySelector('#simpleLogFrame');
        const openBtn = modal.querySelector('#simpleLogOpenBtn');
        if (title) title.textContent = `Log: ${filename}`;
        if (frame) frame.src = url;
        if (openBtn) openBtn.onclick = () => window.open(url, '_blank', 'noopener');
        setSimpleLogVisible(true);
    } catch (e) {
        console.error('Error opening log:', e);
        // Fallback: open in new tab
        try {
            const isFile = /\.log$/i.test(idOrFilename);
            const looksLikeId = !isFile && /^deployment_[0-9]{8}_[0-9]{6}_/.test(idOrFilename);
            if (isFile) {
                window.open(`/logs/${encodeURIComponent(idOrFilename)}`, '_blank', 'noopener');
            } else if (looksLikeId) {
                window.open(`/logs/by-id/${encodeURIComponent(idOrFilename)}`, '_blank', 'noopener');
            } else {
                window.open(`/logs/${encodeURIComponent(idOrFilename + '.log')}`, '_blank', 'noopener');
            }
        } catch(_) {}
    }
}

// Ensure global access for inline handlers
try { window.viewDeploymentLog = viewDeploymentLog; } catch(_) {}

async function deleteDeploymentLog(deploymentId) {
    if (!deploymentId) return;
    
    const filename = `${deploymentId}.log`;
    const confirmMsg = `¿Está seguro que desea eliminar el log "${filename}"?\n\nEsta acción no se puede deshacer.`;
    
    if (!confirm(confirmMsg)) return;
    
    try {
        const response = await fetch(`/api/logs/delete/${encodeURIComponent(deploymentId)}`, {
            method: 'DELETE',
            headers: {
                'Content-Type': 'application/json'
            }
        });
        
        const data = await response.json();
        
        if (data.success) {
            showToast('Log eliminado', `El archivo ${filename} ha sido eliminado exitosamente`, 'success');
            // Refresh deployment history to update the table
            fetchDeploymentHistory();
        } else {
            showToast('Error', data.message || 'No se pudo eliminar el log', 'error');
        }
    } catch (error) {
        console.error('Error deleting log:', error);
        showToast('Error', `Error eliminando el log: ${error.message}`, 'error');
    }
}

// Deployment Modal Functions
function showDeploymentModal() {
    const modal = document.getElementById('deploymentModal');
    if (modal) {
        // Load configurations into select
        populateConfigurations().then(() => {
            const configSelect = document.getElementById('deploymentConfig');
            if (configSelect && window.allConfigurations) {
                configSelect.innerHTML = '<option value="">Seleccionar configuración existente...</option>';
                window.allConfigurations.forEach(config => {
                    const option = document.createElement('option');
                    option.value = config.name;
                    option.textContent = `${config.name} (${config.type})`;
                    option.dataset.type = config.type; // Store type for auto-selection
                    configSelect.appendChild(option);
                });
                
                // Add listener for auto-selecting deployment type
                configSelect.addEventListener('change', function() {
                    const selectedOption = this.options[this.selectedIndex];
                    if (selectedOption && selectedOption.dataset.type) {
                        const deploymentType = selectedOption.dataset.type.toLowerCase();
                        const radioButton = document.querySelector(`input[name="deploymentType"][value="${deploymentType}"]`);
                        if (radioButton) {
                            radioButton.checked = true;
                        }
                    }
                });
            }
        });
        
        modal.classList.add('show');
    }
}

function hideDeploymentModal() {
    const modal = document.getElementById('deploymentModal');
    if (modal) {
        modal.classList.remove('show');
        // Reset form
        const form = modal.querySelector('form');
        if (form) {
            form.reset();
        }
    }
}

function populateDeploymentForm(config) {
    // Set deployment type
    if (config.deployment_type) {
        const radio = document.querySelector(`input[name="deploymentType"][value="${config.deployment_type}"]`);
        if (radio) {
            radio.checked = true;
            // Trigger form field generation
            generateDeploymentFields(config.deployment_type);
        }
    }
    
    // Populate form fields
    setTimeout(() => {
        Object.keys(config).forEach(key => {
            const field = document.querySelector(`input[name="${key}"], select[name="${key}"]`);
            if (field && config[key]) {
                field.value = config[key];
            }
        });
    }, 100);
}

// Utility Functions
async function openFolder(folderType) {
    try {
        const response = await apiCall('/api/open-folder', {
            method: 'POST',
            body: JSON.stringify({ folder: folderType })
        });
        
        if (response.success) {
            showToast(response.message, 'success');
        } else {
            showToast(response.error || 'Error abriendo carpeta', 'error');
        }
    } catch (error) {
        showToast('Error abriendo carpeta', 'error');
    }
}

function refreshAllData() {
    showToast('Actualizando todos los datos...', 'info');
    fetchDashboardStats();
    fetchDeploymentHistory();
    fetchRecentActivity();
    fetchIisSites();
    // fetchConfigurations removed - now handled by showSection('configurations')
}

// Enhanced Toast Function
function showToast(message, type = 'info', duration = 4000) {
    // Remove existing toasts
    const existingToasts = document.querySelectorAll('.toast-notification');
    existingToasts.forEach(toast => toast.remove());
    
    // Create new toast
    const toast = document.createElement('div');
    toast.className = `toast-notification fixed bottom-4 right-4 z-50 px-6 py-4 rounded-lg shadow-lg text-white flex items-center gap-3 transform translate-x-full transition-transform duration-300`;
    
    // Set color based on type
    const colors = {
        'success': 'bg-green-500',
        'error': 'bg-red-500',
        'warning': 'bg-yellow-500',
        'info': 'bg-blue-500'
    };
    
    const icons = {
        'success': 'fa-check-circle',
        'error': 'fa-exclamation-circle',
        'warning': 'fa-exclamation-triangle',
        'info': 'fa-info-circle'
    };
    
    toast.classList.add(colors[type] || colors.info);
    
    toast.innerHTML = `
        <i class="fas ${icons[type] || icons.info}"></i>
        <span>${message}</span>
        <button onclick="this.parentElement.remove()" class="ml-2 text-white hover:text-gray-200">
            <i class="fas fa-times"></i>
        </button>
    `;
    
    document.body.appendChild(toast);
    
    // Show toast
    setTimeout(() => {
        toast.classList.remove('translate-x-full');
    }, 100);
    
    // Auto hide
    setTimeout(() => {
        toast.classList.add('translate-x-full');
        setTimeout(() => {
            if (toast.parentElement) {
                toast.remove();
            }
        }, 300);
    }, duration);
}

// Event Listeners Setup
function setupEventListeners() {
    // IIS Sites Table Event Delegation
    const iisSitesTable = document.getElementById('iisSitesTable');
    if (iisSitesTable) {
        iisSitesTable.addEventListener('click', async (e) => {
            const button = e.target.closest('button');
            if (!button) return;

            const action = button.dataset.action;
            const site = button.dataset.site;

            if (action === 'versioning') {
                e.preventDefault();
                e.stopPropagation();
                openSiteVersionModal(site);
                return;
            }
            if (action === 'config') {
                e.preventDefault();
                e.stopPropagation();
                openPortConfigModal(site);
                return;
            }
            if (action === 'start' || action === 'stop' || action === 'restart') {
                e.preventDefault();
                e.stopPropagation();
                await performIISActionConfirm(site, action);
                return;
            }
        });
    }

    // NOTE: Versioning buttons are handled by the single global delegation above.

    // New Deployment Button
    const newDeployBtn = document.getElementById('newDeployBtn');
    if (newDeployBtn) {
        newDeployBtn.addEventListener('click', showDeploymentModal);
    }

    // Deployment Modal Buttons
    const closeDeploymentBtn = document.getElementById('closeDeploymentModalBtn');
    if (closeDeploymentBtn) {
        closeDeploymentBtn.addEventListener('click', hideDeploymentModal);
    }

    const cancelDeploymentBtn = document.getElementById('cancelDeploymentBtn');
    if (cancelDeploymentBtn) {
        cancelDeploymentBtn.addEventListener('click', hideDeploymentModal);
    }

    const startDeploymentBtn = document.getElementById('startDeploymentBtn');
    if (startDeploymentBtn) {
        startDeploymentBtn.addEventListener('click', () => startDeployment());
    }

    // Event listeners for deployment type radio buttons
    document.querySelectorAll('input[name="deploymentType"]').forEach(radio => {
        radio.addEventListener('change', updateDeploymentModalFields);
    });

    // Close modals when clicking outside
    window.addEventListener('click', (e) => {
        const deploymentModal = document.getElementById('deploymentModal');
        if (e.target === deploymentModal) {
            hideDeploymentModal();
        }
    });
}

// Initialize everything when DOM is loaded
document.addEventListener('DOMContentLoaded', function() {
    console.log('🚀 Inicializando Python Deployer Dashboard...');
    
    // NUEVO SAVE BUTTON HANDLER - COMPLETAMENTE DESDE CERO
    document.addEventListener('click', function(e) {
        if (e.target && e.target.id === 'saveConfigBtn') {
            console.log('🆕 NEW SAVE BUTTON CLICKED!');
            e.preventDefault();
            saveConfigurationNew();
        }
    });
    
    // Setup event listeners
    setupEventListeners();
    
    // Load initial data
    refreshAllData();
    
    
    // Start auto-refresh every 30 seconds
    setInterval(() => {
        if (!document.hidden) {
            refreshAllData();
        }
    }, 30000);
    
    console.log('✅ Dashboard JavaScript cargado exitosamente');
});

// ============================================================================
// UI POPULATION FUNCTIONS
// ============================================================================

function populateRecentActivity() {
    const list = document.getElementById('recentActivityList');
    if (!list) return;
    
    list.innerHTML = '';
    
    if (!recentActivity || recentActivity.length === 0) {
        list.innerHTML = '<p class="text-slate-500">No hay actividad reciente</p>';
        return;
    }
    
    const iconMap = {
        'deployment': 'fa-code-branch',
        'system': 'fa-cog',
        'iis': 'fa-server',
        'config': 'fa-file-code'
    };
    
    const colorMap = {
        'success': 'text-green-600 bg-green-100',
        'error': 'text-red-600 bg-red-100',
        'info': 'text-blue-600 bg-blue-100',
        'warning': 'text-yellow-600 bg-yellow-100'
    };
    
    recentActivity.forEach(activity => {
        const li = document.createElement('li');
        li.className = 'flex items-start gap-4';
        
        const colorClass = colorMap[activity.status] || 'text-blue-600 bg-blue-100';
        const iconClass = iconMap[activity.type] || 'fa-info-circle';
        
        li.innerHTML = `
            <div class="${colorClass} w-10 h-10 rounded-full flex items-center justify-center mt-1">
                <i class="fas ${iconClass}"></i>
            </div>
            <div class="flex-1">
                <p class="text-sm text-slate-800">${activity.message}</p>
                <p class="text-xs text-slate-500 mt-1">${formatDateTime(activity.timestamp)}</p>
            </div>
        `;
        list.appendChild(li);
    });
}

function populateIisSites() {
    const tbody = document.getElementById('iisSitesTable');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (!iisSites || iisSites.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-slate-500">No se encontraron sitios IIS</td></tr>';
        return;
    }
    
    iisSites.forEach(site => {
        const statusClass = site.status === 'running' ? 'status-running' : 
                          site.status === 'stopped' ? 'status-stopped' : 'status-pending';
                          
        const statusText = site.status === 'running' ? 'Activo' : 
                         site.status === 'stopped' ? 'Detenido' : 'Iniciando';
        
        const tr = document.createElement('tr');
        tr.className = 'table-row bg-white border-b';
        tr.innerHTML = `
            <td class="px-6 py-4 font-medium text-slate-900">
                <div class="flex items-center gap-2 cursor-pointer hover:text-blue-600 transition-colors" 
                     ondblclick="inspectIISSite('${site.name}')" 
                     title="Doble clic para inspeccionar el sitio">
                    <i class="fas fa-globe text-slate-400"></i>
                    ${site.name}
                </div>
            </td>
            <td class="px-6 py-4">
                <span class="flex items-center gap-2">
                    <span class="status-dot ${statusClass}"></span>
                    ${statusText}
                </span>
            </td>
            <td class="px-6 py-4">${site.appPool || 'N/A'}</td>
            <td class="px-6 py-4">
                <span class="px-2 py-1 text-xs font-medium rounded-full bg-blue-100 text-blue-800">${site.version || 'v4.0'}</span>
            </td>
            <td class="px-6 py-4 text-right">
                <div class="flex justify-end gap-2">
                    ${site.status === 'running' ? `
                        <button title="Detener" data-action="stop" data-site="${site.name}" class="action-btn text-red-600 hover:text-red-800">
                            <i class="fas fa-stop"></i>
                        </button>
                        <button title="Reiniciar" data-action="restart" data-site="${site.name}" class="action-btn text-blue-600 hover:text-blue-800">
                            <i class="fas fa-sync-alt"></i>
                        </button>
                    ` : `
                        <button title="Iniciar" data-action="start" data-site="${site.name}" class="action-btn text-green-600 hover:text-green-800">
                            <i class="fas fa-play"></i>
                        </button>
                    `}
                    <button title="Gestionar Versión" data-action="versioning" data-site="${site.name}" class="action-btn text-slate-600 hover:text-slate-800">
                        <i class="fas fa-code-branch"></i>
                    </button>
                    <button type="button" title="Configuración" data-action="config" data-site="${site.name}" class="action-btn text-slate-600 hover:text-slate-800">
                        <i class="fas fa-cog"></i>
                    </button>
                </div>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

function populateDeploymentsHistory() {
    // Delegate to the unified renderer using the already-fetched array
    try {
        updateDeploymentsHistory(deploymentsHistory || []);
        updateDeploymentsHistoryFooter();
        renderDeploymentsPagination();
    } catch (e) {
        console.warn('populateDeploymentsHistory fallback failed:', e);
        const tbody = document.getElementById('deploymentsHistoryTable');
        if (tbody) tbody.innerHTML = '<tr><td colspan="6" class="px-6 py-4 text-center text-slate-500">No hay deployments disponibles</td></tr>';
    }
}

async function populateConfigurations(page = 1) {
    const tbody = document.getElementById('configurationsTable');
    
    if (!tbody) return;
    
    try {
        // Fetch real configuration data from backend
        const response = await apiCall('/api/configs');
        
        if (!response.success) {
            tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-red-500">Error cargando configuraciones: ' + (response.error || 'Unknown error') + '</td></tr>';
            return;
        }
        
        const configurations = response.configurations || [];
        const statistics = response.statistics || {};
        
        // Store globally y reset filtro
        allConfigurations = configurations;
        configurationsFiltered = null;
        configurationsPage = page;
        
        // Update statistics display
        updateConfigurationStatistics(statistics);
        
        if (configurations.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-slate-500">No hay configuraciones disponibles</td></tr>';
            configurationsTotal = 0;
            configurationsPages = 1;
            updateConfigurationsPagination();
            return;
        }
        // Store for search
        window.allConfigurations = configurations;
        // Render página actual (paginado unificado)
        renderConfigurationsCurrentPage();
        
    } catch (error) {
        console.error('❌ Error loading configurations:', error);
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-red-500">Error de conexión</td></tr>';
    }
}

function updateConfigurationStatistics(stats) {
    // Update the statistics section with real data
    const elements = {
        'total-configs': stats.total || 0,
        'active-configs': stats.active || 0,
        'inactive-configs': stats.inactive || 0,
        'local-configs': stats.local || 0,
        'remote-configs': stats.remoto || 0,
        'github-configs': stats.github || 0,
        'iis-configs': stats.iis || 0
    };
    
    Object.entries(elements).forEach(([id, value]) => {
        const element = document.getElementById(id);
        if (element) {
            element.textContent = value;
        }
    });
    
    // Update progress bar and percentage if exists
    const progressBar = document.querySelector('.config-usage-bar');
    const percentElement = document.getElementById('config-usage-percent');
    
    if (progressBar && stats.total > 0) {
        const activePercent = Math.round((stats.active / stats.total) * 100);
        progressBar.style.width = activePercent + '%';
        progressBar.setAttribute('aria-valuenow', activePercent);
        
        if (percentElement) {
            percentElement.textContent = activePercent + '%';
        }
    } else {
        // No configurations or all inactive
        if (progressBar) {
            progressBar.style.width = '0%';
            progressBar.setAttribute('aria-valuenow', 0);
        }
        if (percentElement) {
            percentElement.textContent = '0%';
        }
    }
}

function updateConfigurationsPagination() {
    const infoElement = document.getElementById('configurationsInfo');
    const paginationElement = document.getElementById('configurationsPagination');
    
    if (!infoElement || !paginationElement) return;
    
    // Basado en lista actual (filtrada o completa)
    const list = configurationsFiltered || allConfigurations;
    configurationsTotal = list.length;
    configurationsPages = Math.max(1, Math.ceil(configurationsTotal / configurationsPageSize));
    if (configurationsPage > configurationsPages) configurationsPage = configurationsPages;
    if (configurationsPage < 1) configurationsPage = 1;
    const startIndex = configurationsTotal === 0 ? 0 : (configurationsPage - 1) * configurationsPageSize + 1;
    const endIndex = Math.min(configurationsPage * configurationsPageSize, configurationsTotal);
    infoElement.textContent = `Mostrando ${startIndex} a ${endIndex} de ${configurationsTotal} configuraciones`;
    
    // Clear pagination
    paginationElement.innerHTML = '';
    
    if (configurationsPages <= 1) {
        paginationElement.classList.add('hidden');
        return;
    }
    
    paginationElement.classList.remove('hidden');
    
    // Previous button
    if (configurationsPage > 1) {
        const prevBtn = document.createElement('button');
        prevBtn.className = 'px-3 py-1 rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-50';
        prevBtn.innerHTML = '<i class="fas fa-chevron-left"></i>';
        prevBtn.onclick = () => { configurationsPage = configurationsPage - 1; renderConfigurationsCurrentPage(); };
        paginationElement.appendChild(prevBtn);
    }
    
    // Page numbers
    const maxVisiblePages = 5;
    let startPage = Math.max(1, configurationsPage - Math.floor(maxVisiblePages / 2));
    let endPage = Math.min(configurationsPages, startPage + maxVisiblePages - 1);
    
    if (endPage - startPage + 1 < maxVisiblePages) {
        startPage = Math.max(1, endPage - maxVisiblePages + 1);
    }
    
    for (let i = startPage; i <= endPage; i++) {
        const pageBtn = document.createElement('button');
        pageBtn.className = i === configurationsPage 
            ? 'px-3 py-1 rounded-lg bg-blue-600 text-white'
            : 'px-3 py-1 rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-50';
        pageBtn.textContent = i;
        pageBtn.onclick = () => { configurationsPage = i; renderConfigurationsCurrentPage(); };
        paginationElement.appendChild(pageBtn);
    }
    
    // Next button
    if (configurationsPage < configurationsPages) {
        const nextBtn = document.createElement('button');
        nextBtn.className = 'px-3 py-1 rounded-lg bg-white border border-slate-300 text-slate-700 hover:bg-slate-50';
        nextBtn.innerHTML = '<i class="fas fa-chevron-right"></i>';
        nextBtn.onclick = () => { configurationsPage = configurationsPage + 1; renderConfigurationsCurrentPage(); };
        paginationElement.appendChild(nextBtn);
    }
}

function formatDateTime(dateString) {
    try {
        console.log('DEBUG: formatDateTime input:', dateString);
        
        if (!dateString || dateString === 'N/A' || dateString === null || dateString === undefined) {
            console.log('DEBUG: formatDateTime - invalid input');
            return 'N/A';
        }
        
        // Handle both ISO strings and formatted strings
        if (dateString.includes('/')) {
            // Already formatted (DD/MM/YYYY, HH:MM)
            return dateString;
        }
        
        const date = new Date(dateString);
        if (isNaN(date.getTime())) {
            console.log('DEBUG: formatDateTime - invalid date');
            return 'N/A';
        }
        
        const formatted = date.toLocaleString('es-ES', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
        });
        
        console.log('DEBUG: formatDateTime output:', formatted);
        return formatted;
    } catch (error) {
        console.log('DEBUG: formatDateTime error:', error);
        return 'N/A';
    }
}

// Configuration management functions
async function editConfiguration(configName) {
    try {
        const response = await apiCall(`/api/config/load?name=${encodeURIComponent(configName)}`);
        
        if (response.success) {
            // Add the config name to the config data for proper loading
            const configData = { ...response.config, name: configName };
            showConfigurationModal('edit', configName, configData);
        } else {
            showToast('Error', 'No se pudo cargar la configuración: ' + response.error, 'error');
        }
    } catch (error) {
        console.error('Error loading config for edit:', error);
        showToast('Error', 'Error de conexión al cargar configuración', 'error');
    }
}

async function duplicateConfiguration(configName) {
    try {
        const newName = prompt(`Ingrese el nombre para la copia de "${configName}":`, configName + '_copy');
        
        if (!newName || newName.trim() === '') {
            return;
        }
        
        const response = await apiCall('/api/config/duplicate', {
            method: 'POST',
            body: JSON.stringify({
                source_name: configName,
                new_name: newName.trim()
            })
        });
        
        if (response.success) {
            showToast('Éxito', response.message, 'success');
            populateConfigurations(); // Refresh the list
        } else {
            showToast('Error', response.error, 'error');
        }
    } catch (error) {
        console.error('Error duplicating config:', error);
        showToast('Error', 'Error de conexión al duplicar configuración', 'error');
    }
}

async function deleteConfiguration(configName) {
    if (!confirm(`¿Está seguro de que desea eliminar la configuración "${configName}"?\n\nEsta acción no se puede deshacer.`)) {
        return;
    }
    
    try {
        const response = await apiCall(`/api/config/delete?name=${encodeURIComponent(configName)}`, {
            method: 'DELETE'
        });
        
        if (response.success) {
            showToast('Éxito', response.message, 'success');
            populateConfigurations(); // Refresh the list
        } else {
            showToast('Error', response.error, 'error');
        }
    } catch (error) {
        console.error('Error deleting config:', error);
        showToast('Error', 'Error de conexión al eliminar configuración', 'error');
    }
}

async function loadConfiguration(configName) {
    try {
        const response = await apiCall(`/api/config/load?name=${encodeURIComponent(configName)}`);
        
        if (response.success) {
            // Show deployment modal with pre-loaded configuration
            showDeploymentModal(response.config);
        } else {
            showToast('Error', 'No se pudo cargar la configuración: ' + response.error, 'error');
        }
    } catch (error) {
        console.error('Error loading config:', error);
        showToast('Error', 'Error de conexión al cargar configuración', 'error');
    }
}

// Execute configuration immediately without modal
async function executeConfiguration(configName) {
    try {
        console.log('🚀 executeConfiguration called with:', configName);
        showToast('Cargando Configuración', `Cargando configuración ${configName}...`, 'info');
        
        const response = await apiCall(`/api/config/load?name=${encodeURIComponent(configName)}`);
        console.log('📋 Config load response:', response);
        
        if (response.success) {
            console.log('✅ Configuration loaded successfully, starting deployment...');
            // Execute deployment directly with loaded configuration
            await startDeployment(response.config);
        } else {
            console.error('❌ Failed to load configuration:', response.error);
            showToast('Error', 'No se pudo cargar la configuración: ' + response.error, 'error');
        }
    } catch (error) {
        console.error('❌ Error executing config:', error);
        showToast('Error', 'Error de conexión al ejecutar configuración', 'error');
    }
}

// Show deployment progress modal
function showDeploymentProgress(deploymentId) {
    console.log('🎭 showDeploymentProgress called with:', deploymentId);
    
    // Remove existing modal if it exists
    let existingModal = document.getElementById('deploymentProgressModal');
    if (existingModal) {
        console.log('🗑️ Removing existing modal');
        existingModal.remove();
    }
    
    // Create modal overlay
    const modalOverlay = document.createElement('div');
    modalOverlay.id = 'deploymentProgressModal';
    modalOverlay.className = 'fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50';
    modalOverlay.style.display = 'flex';
    
    // Create modal content
    modalOverlay.innerHTML = `
        <div class="bg-white rounded-lg shadow-xl max-w-md w-full mx-4 max-h-[90vh] overflow-hidden">
            <!-- Modal Header -->
            <div class="flex items-center justify-between p-4 border-b border-gray-200">
                <div class="flex items-center space-x-3">
                    <div class="w-8 h-8 bg-blue-100 rounded-full flex items-center justify-center">
                        <svg class="w-4 h-4 text-blue-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"></path>
                        </svg>
                    </div>
                    <h3 class="text-lg font-semibold text-gray-900">Despliegue en Progreso</h3>
                </div>
                <button type="button" class="text-gray-400 hover:text-gray-600 transition-colors" onclick="hideDeploymentProgress()">
                    <svg class="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"></path>
                    </svg>
                </button>
            </div>
            
            <!-- Modal Body -->
            <div class="p-4 space-y-4">
                <!-- Deployment Info -->
                <div class="text-sm text-gray-600">
                    <p><strong>ID:</strong> <span id="progressDeploymentId">${deploymentId}</span></p>
                    <p><strong>Estado:</strong> <span id="progressStatus" class="font-medium text-blue-600">Iniciando despliegue...</span></p>
                </div>
                
                <!-- Progress Section -->
                <div class="space-y-2">
                    <div class="flex items-center justify-between text-sm">
                        <span class="text-gray-600">Progreso</span>
                        <span class="text-gray-900 font-medium"><span id="progressPercent">0</span>%</span>
                    </div>
                    <div class="w-full bg-gray-200 rounded-full h-2">
                        <div id="progressBar" class="bg-blue-600 h-2 rounded-full transition-all duration-500 ease-out" style="width: 0%"></div>
                    </div>
                    <p class="text-xs text-gray-500">Preparando archivos...</p>
                </div>
                
                <!-- Logs Section -->
                <div class="space-y-2">
                    <h4 class="text-sm font-medium text-gray-900">Registro de Actividad</h4>
                    <div id="progressLogs" class="bg-gray-50 border border-gray-200 rounded-lg p-3 max-h-32 overflow-y-auto text-xs font-mono text-gray-700">
                        <div class="text-green-600">Iniciando despliegue...</div>
                    </div>
                </div>
            </div>
            
            <!-- Modal Footer -->
            <div class="flex items-center justify-end space-x-3 p-4 border-t border-gray-200 bg-gray-50">
                <button type="button" class="px-4 py-2 text-sm font-medium text-gray-700 bg-white border border-gray-300 rounded-md hover:bg-gray-50 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:ring-offset-2 transition-colors" onclick="hideDeploymentProgress()">
                    Cerrar
                </button>
                <button type="button" class="px-4 py-2 text-sm font-medium text-white bg-red-600 border border-transparent rounded-md hover:bg-red-700 focus:outline-none focus:ring-2 focus:ring-red-500 focus:ring-offset-2 transition-colors" onclick="stopDeployment('${deploymentId}')">
                    <svg class="w-4 h-4 inline-block mr-1" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 10a1 1 0 011-1h4a1 1 0 011 1v4a1 1 0 01-1 1h-4a1 1 0 01-1-1v-4z"></path>
                    </svg>
                    Detener
                </button>
            </div>
        </div>
    `;
    
    // Add to DOM
    document.body.appendChild(modalOverlay);
    console.log('✅ Modal added to DOM with proper structure');
    
    // Verify elements exist
    setTimeout(() => {
        const statusSpan = document.getElementById('progressStatus');
        const progressBar = document.getElementById('progressBar');
        const progressPercent = document.getElementById('progressPercent');
        const progressLogs = document.getElementById('progressLogs');
        
        console.log('🔍 Verifying modal elements after creation:', {
            modal: !!modalOverlay,
            statusSpan: !!statusSpan,
            progressBar: !!progressBar,
            progressPercent: !!progressPercent,
            progressLogs: !!progressLogs
        });
        
        if (!statusSpan || !progressBar || !progressPercent || !progressLogs) {
            console.error('❌ Some modal elements are missing after creation!');
        } else {
            console.log('✅ All modal elements verified successfully');
        }
    }, 100);
    
    console.log('🎭 Progress modal shown for deployment:', deploymentId);
    
    // Test initial UI update after a delay to ensure DOM is ready
    setTimeout(() => {
        console.log('🧪 Testing initial UI update...');
        updateProgressUI({
            status: 'starting',
            progress: 5,
            logs: ['Iniciando despliegue...', 'Preparando archivos...']
        });
    }, 200);
    
    // Start polling for updates
    startProgressPolling(deploymentId);
}

// Hide deployment progress modal
function hideDeploymentProgress() {
    console.log('🚪 hideDeploymentProgress called');
    const progressModal = document.getElementById('deploymentProgressModal');
    if (progressModal) {
        console.log('✅ Removing progress modal');
        progressModal.remove();
        
        // Stop polling if active
        if (window.progressPollingInterval) {
            clearInterval(window.progressPollingInterval);
            window.progressPollingInterval = null;
            console.log('🛑 Progress polling stopped');
        }
    } else {
        console.log('⚠️ Progress modal not found');
    }
    
    // Stop polling
    if (window.progressPollingInterval) {
        clearInterval(window.progressPollingInterval);
        window.progressPollingInterval = null;
    }
}

// Start polling deployment progress
function startProgressPolling(deploymentId) {
    // Clear existing interval
    if (window.progressPollingInterval) {
        clearInterval(window.progressPollingInterval);
    }
    
    // Poll every 2 seconds
    window.progressPollingInterval = setInterval(async () => {
        try {
            console.log(`🔄 Polling deployment status for: ${deploymentId}`);
            const response = await apiCall(`/api/deployment/status/${deploymentId}`);
            console.log('📡 Polling response:', response);
            
            if (response.success && response.deployment) {
                console.log('✅ Updating UI with deployment data:', response.deployment);
                updateProgressUI(response.deployment);
                
                // Stop polling if deployment is finished
                if (response.deployment.status === 'completed' || response.deployment.status === 'failed') {
                    console.log(`🏁 Deployment finished with status: ${response.deployment.status}`);
                    clearInterval(window.progressPollingInterval);
                    window.progressPollingInterval = null;
                    
                    // Show final notification
                    const statusText = response.deployment.status === 'completed' ? 'completado' : 'falló';
                    showToast(
                        `Despliegue ${statusText}`, 
                        response.deployment.error || `El despliegue se ${statusText} ${response.deployment.status === 'completed' ? 'exitosamente' : 'con errores'}`,
                        response.deployment.status === 'completed' ? 'success' : 'error'
                    );
                }
            } else {
                // If deployment not found or error, stop polling
                console.warn('Deployment not found or error in response:', response);
                clearInterval(window.progressPollingInterval);
                window.progressPollingInterval = null;
            }
        } catch (error) {
            console.error('Error polling deployment status:', error);
            // Stop polling on error
            clearInterval(window.progressPollingInterval);
            window.progressPollingInterval = null;
        }
    }, 2000);
}

// Update progress UI
function updateProgressUI(deployment) {
    console.log('🎨 updateProgressUI called with:', deployment);
    
    // First check if modal exists
    const modal = document.getElementById('deploymentProgressModal');
    if (!modal) {
        console.error('❌ deploymentProgressModal not found in DOM!');
        return;
    }
    
    console.log('✅ Modal found, updating elements...');
    
    const statusSpan = document.getElementById('progressStatus');
    const progressBar = document.getElementById('progressBar');
    const progressPercent = document.getElementById('progressPercent');
    const progressLogs = document.getElementById('progressLogs');
    
    console.log('🔍 DOM elements found:', {
        modal: !!modal,
        statusSpan: !!statusSpan,
        progressBar: !!progressBar, 
        progressPercent: !!progressPercent,
        progressLogs: !!progressLogs
    });
    
    if (statusSpan) {
        // Map status to user-friendly text
        const statusText = {
            'starting': 'Iniciando despliegue...',
            'running': 'Ejecutando despliegue...',
            'completed': 'Completado ✅',
            'failed': 'Error ❌'
        }[deployment.status] || deployment.status;
        
        console.log(`📝 Updating status to: "${statusText}"`);
        statusSpan.textContent = statusText;
        
        // Update status color
        statusSpan.className = `font-medium ${
            deployment.status === 'completed' ? 'text-green-600' :
            deployment.status === 'failed' ? 'text-red-600' :
            deployment.status === 'running' ? 'text-blue-600' : 'text-blue-600'
        }`;
    } else {
        console.error('❌ progressStatus element not found!');
    }
    
    if (progressBar && progressPercent) {
        // Smooth progress calculation for better visual experience
        let progress = deployment.progress || 0;
        
        // If status is completed but progress is not 100, set to 100
        if (deployment.status === 'completed' && progress < 100) {
            progress = 100;
        }
        
        // Ensure smooth progression - don't jump too much
        const currentProgress = parseInt(progressPercent.textContent) || 0;
        if (progress > currentProgress + 20 && progress < 100) {
            progress = Math.min(currentProgress + 15, progress);
        }
        
        console.log(`📊 Updating progress to ${progress}%`);
        
        // Animate progress bar
        progressBar.style.width = `${progress}%`;
        progressPercent.textContent = progress;
        
        // Change color based on status
        const baseClasses = 'h-2 rounded-full transition-all duration-500 ease-out';
        const colorClass = deployment.status === 'completed' ? 'bg-green-600' :
                          deployment.status === 'failed' ? 'bg-red-600' : 'bg-blue-600';
        progressBar.className = `${baseClasses} ${colorClass}`;
        console.log(`🎨 Progress bar updated: ${progress}% with ${colorClass}`);
    } else {
        console.error('❌ progressBar or progressPercent elements not found!');
    }
    
    if (progressLogs) {
        let logContent = '';
        
        // Show error message if deployment failed
        if (deployment.status === 'failed' && deployment.error) {
            logContent = `<div class="text-red-600 font-medium">❌ Error: ${deployment.error}</div>`;
            console.log('📋 Showing error message:', deployment.error);
        } else if (deployment.logs && deployment.logs.length > 0) {
            logContent = deployment.logs.map((log, index) => {
                const isLatest = index === deployment.logs.length - 1;
                const textColor = isLatest ? 'text-blue-600' : 'text-gray-600';
                return `<div class="${textColor}">${log}</div>`;
            }).join('');
            console.log('📋 Showing deployment logs:', deployment.logs.length, 'entries');
        } else {
            // Show basic status message
            const logMessage = {
                'starting': 'Preparando despliegue...',
                'running': 'Ejecutando despliegue...',
                'completed': 'Despliegue completado exitosamente ✅',
                'failed': 'Despliegue falló ❌'
            }[deployment.status] || 'Procesando...';
            
            const messageColor = deployment.status === 'completed' ? 'text-green-600' :
                               deployment.status === 'failed' ? 'text-red-600' : 'text-blue-600';
            logContent = `<div class="${messageColor} font-medium">${logMessage}</div>`;
            console.log('📋 Showing status message:', logMessage);
        }
        
        progressLogs.innerHTML = logContent;
        progressLogs.scrollTop = progressLogs.scrollHeight;
    } else {
        console.error('❌ progressLogs element not found!');
    }
    
    // Auto-close modal when deployment is completed successfully
    if (deployment.status === 'completed') {
        console.log('🎉 Deployment completed! Auto-closing modal in 3 seconds...');
        
        // Show success toast notification
        showToast('Despliegue completado exitosamente', 'success');
        
        // Auto-close after 3 seconds
        setTimeout(() => {
            console.log('🚪 Auto-closing completed deployment modal');
            hideDeploymentProgress();
        }, 3000);
    }
    
    console.log('✅ updateProgressUI completed successfully');
}

// Search functionality for configurations
function searchConfigurations() {
    const searchInput = document.getElementById('configSearch');
    const tbody = document.getElementById('configurationsTable');
    
    if (!searchInput || !tbody || !window.allConfigurations) {
        return;
    }
    
    const searchTerm = searchInput.value.toLowerCase().trim();
    
    if (searchTerm === '') {
        configurationsFiltered = null;
        configurationsPage = 1;
        renderConfigurationsCurrentPage();
        return;
    }
    const filtered = window.allConfigurations.filter(config => {
        return config.name.toLowerCase().includes(searchTerm) ||
               config.type.toLowerCase().includes(searchTerm) ||
               config.repository_path.toLowerCase().includes(searchTerm);
    });
    configurationsFiltered = filtered;
    configurationsPage = 1;
    renderConfigurationsCurrentPage();
}

function populateConfigurationsFromArray(configurations) {
    const tbody = document.getElementById('configurationsTable');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (configurations.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="px-6 py-4 text-center text-slate-500">No se encontraron configuraciones</td></tr>';
        return;
    }
    
    const typeColors = {
        'IIS': 'blue',
        'LOCAL': 'slate',
        'GITHUB': 'green', 
        'REMOTO': 'purple'
    };
    
    configurations.forEach(config => {
        const color = typeColors[config.type] || 'slate';
        const tr = document.createElement('tr');
        tr.className = 'table-row bg-white border-b hover:bg-slate-50';
        tr.innerHTML = `
            <td class="px-6 py-4 font-medium text-slate-900">
                <div class="flex items-center gap-2">
                    <i class="fas fa-file-code text-${color}-600"></i>
                    ${config.name}
                </div>
            </td>
            <td class="px-6 py-4">
                <span class="px-2 py-1 text-xs font-medium rounded-full bg-${color}-100 text-${color}-800 uppercase">
                    ${config.type}
                </span>
            </td>
            <td class="px-6 py-4 font-mono text-xs truncate max-w-xs" title="${config.repository_path}">
                ${config.repository_path}
            </td>
            <td class="px-6 py-4 text-sm">${config.lastModified}</td>
            <td class="px-6 py-4 text-right">
                <div class="flex justify-end gap-2">
                    <button class="text-blue-600 hover:text-blue-800 p-1" onclick="editConfiguration('${config.name}')" title="Editar">
                        <i class="fas fa-edit"></i>
                    </button>
                    <button class="text-green-600 hover:text-green-800 p-1" onclick="duplicateConfiguration('${config.name}')" title="Duplicar">
                        <i class="fas fa-copy"></i>
                    </button>
                    <button class="text-purple-600 hover:text-purple-800 p-1" onclick="executeConfiguration('${config.name}')" title="Ejecutar">
                        <i class="fas fa-play"></i>
                    </button>
                    <button class="text-red-600 hover:text-red-800 p-1" onclick="deleteConfiguration('${config.name}')" title="Eliminar">
                        <i class="fas fa-trash"></i>
                    </button>
                </div>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

// Modal for creating/editing configurations
function showConfigurationModal(mode = 'create', configName = '', configData = {}) {
    console.log('🔧 showConfigurationModal called:', { mode, configName, configData });
    const modalId = 'configurationModal';
    let modal = document.getElementById(modalId);
    
    if (!modal) {
        console.log('🔧 Creating new modal');
        modal = createConfigurationModal();
        document.body.appendChild(modal);
    }
    
    // Set modal title and form based on mode
    const title = document.getElementById('configModalTitle');
    const form = document.getElementById('configForm');
    
    if (!form) {
        console.error('❌ configForm not found in modal!');
        return;
    }
    
    if (mode === 'create') {
        title.textContent = 'Nueva Configuración';
        form.reset();
        populateConfigForm({});
    } else if (mode === 'edit') {
        title.textContent = `Editar Configuración: ${configName}`;
        populateConfigForm(configData);
    }
    
    // Store current mode and name
    modal.dataset.mode = mode;
    modal.dataset.configName = configName;
    console.log('🔧 Modal dataset set:', { mode: modal.dataset.mode, configName: modal.dataset.configName });
    
    // Show modal
    modal.classList.remove('hidden');
    modal.classList.add('flex');
}

function createConfigurationModal() {
    const modal = document.createElement('div');
    modal.id = 'configurationModal';
    modal.className = 'fixed inset-0 z-50 hidden items-center justify-center bg-black bg-opacity-50';
    
    modal.innerHTML = `
        <div class="bg-white rounded-lg shadow-xl w-full max-w-4xl max-h-[90vh] overflow-y-auto">
            <div class="flex items-center justify-between px-6 py-4 border-b">
                <h3 id="configModalTitle" class="text-lg font-semibold text-gray-900">Nueva Configuración</h3>
                <button onclick="hideConfigurationModal()" class="text-gray-400 hover:text-gray-600">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <form id="configForm" class="p-6">
                <!-- Configuration Name -->
                <div class="mb-4">
                    <label for="configName" class="block text-sm font-medium text-gray-700 mb-2">Nombre de Configuración</label>
                    <input type="text" id="configName" name="name" required 
                           class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                           placeholder="Ej: Deploy_Produccion_1">
                </div>
                
                <!-- Deployment Type -->
                <div class="mb-4">
                    <label for="configType" class="block text-sm font-medium text-gray-700 mb-2">Tipo de Despliegue</label>
                    <select id="configType" name="type" required onchange="updateConfigFormFields()"
                            class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                        <option value="">Seleccionar tipo...</option>
                        <option value="local">Local</option>
                        <option value="remoto">Remoto (SSH)</option>
                        <option value="github">GitHub</option>
                        <option value="iis">IIS</option>
                    </select>
                </div>
                
                <!-- Dynamic Fields Container -->
                <div id="dynamicFields"></div>
                
                <!-- Common Fields -->
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="slnFile" class="block text-sm font-medium text-gray-700 mb-2">Archivo de Solución (.sln)</label>
                        <input type="text" id="slnFile" name="sln_file" 
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="src/MiProyecto/MiProyecto.sln">
                    </div>
                    <div>
                        <label for="timeout" class="block text-sm font-medium text-gray-700 mb-2">Timeout (segundos)</label>
                        <input type="number" id="timeout" name="timeout" value="300" min="60" max="3600"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="buildTool" class="block text-sm font-medium text-gray-700 mb-2">Herramienta de Build</label>
                        <select id="buildTool" name="build_tool" 
                                class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                            <option value="dotnet">dotnet CLI</option>
                            <option value="msbuild">MSBuild</option>
                            <option value="copy">Solo Copiar</option>
                        </select>
                    </div>
                    <div>
                        <label for="cleanBuild" class="flex items-center">
                            <input type="checkbox" id="cleanBuild" name="clean_build" class="mr-2">
                            <span class="text-sm font-medium text-gray-700">Build Limpio</span>
                        </label>
                    </div>
                </div>
                
                <!-- Exclude Patterns -->
                <div class="mb-6">
                    <label for="excludePatterns" class="block text-sm font-medium text-gray-700 mb-2">Patrones de Exclusión</label>
                    <textarea id="excludePatterns" name="exclude_patterns" rows="3"
                              class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                              placeholder="*.pdb, *.xml, *.log (separados por comas)">*.pdb, *.xml, *.log</textarea>
                </div>
                
                <!-- Action Buttons -->
                <div class="flex justify-end gap-3">
                    <button type="button" onclick="hideConfigurationModal()" 
                            class="px-4 py-2 text-gray-700 bg-gray-200 rounded-md hover:bg-gray-300">
                        Cancelar
                    </button>
                    <button type="button" id="saveConfigBtn"
                            class="px-4 py-2 text-white bg-blue-600 rounded-md hover:bg-blue-700">
                        Guardar Configuración
                    </button>
                </div>
            </form>
        </div>
    `;
    
    // NO EVENT HANDLERS NEEDED - HANDLED GLOBALLY
    
    return modal;
}

function updateConfigFormFields() {
    const type = document.getElementById('configType').value;
    const container = document.getElementById('dynamicFields');
    
    if (!container) return;
    
    let fieldsHTML = '';
    
    switch (type) {
        case 'local':
            fieldsHTML = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="sourceRepo" class="block text-sm font-medium text-gray-700 mb-2">Repositorio/Origen</label>
                        <input type="text" id="sourceRepo" name="repo" 
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="git@github.com:user/repo.git">
                    </div>
                    <div>
                        <label for="branch" class="block text-sm font-medium text-gray-700 mb-2">Rama</label>
                        <input type="text" id="branch" name="branch" value="main"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="mb-4">
                    <label for="localDestPath" class="block text-sm font-medium text-gray-700 mb-2">Ruta de Destino</label>
                    <input type="text" id="localDestPath" name="destino_ruta" required
                           class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                           placeholder="./deploy/mi_proyecto">
                </div>
            `;
            break;
            
        case 'remoto':
            fieldsHTML = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="sourceRepo" class="block text-sm font-medium text-gray-700 mb-2">Repositorio</label>
                        <input type="text" id="sourceRepo" name="repo" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="https://github.com/user/repo.git">
                    </div>
                    <div>
                        <label for="branch" class="block text-sm font-medium text-gray-700 mb-2">Rama</label>
                        <input type="text" id="branch" name="branch" value="main"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
                    <div>
                        <label for="sshHost" class="block text-sm font-medium text-gray-700 mb-2">Host SSH</label>
                        <input type="text" id="sshHost" name="ssh_host" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="192.168.1.100">
                    </div>
                    <div>
                        <label for="sshUser" class="block text-sm font-medium text-gray-700 mb-2">Usuario SSH</label>
                        <input type="text" id="sshUser" name="ssh_user" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="admin">
                    </div>
                    <div>
                        <label for="sshPort" class="block text-sm font-medium text-gray-700 mb-2">Puerto SSH</label>
                        <input type="number" id="sshPort" name="ssh_port" value="22"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="sshPassword" class="block text-sm font-medium text-gray-700 mb-2">Contraseña SSH</label>
                        <div class="relative">
                            <input type="password" id="sshPassword" name="ssh_password"
                                   class="w-full px-3 py-2 pr-10 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                            <button type="button" onclick="togglePasswordVisibility('sshPassword')"
                                    class="absolute inset-y-0 right-0 flex items-center px-3 text-gray-600 hover:text-gray-800">
                                <i id="sshPasswordIcon" class="fas fa-eye"></i>
                            </button>
                        </div>
                    </div>
                    <div>
                        <label for="remoteDestPath" class="block text-sm font-medium text-gray-700 mb-2">Ruta Destino Remota</label>
                        <input type="text" id="remoteDestPath" name="remote_dest_path" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="C:/Deploy/mi_proyecto">
                    </div>
                </div>
            `;
            break;
            
        case 'github':
            fieldsHTML = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="sourceRepo" class="block text-sm font-medium text-gray-700 mb-2">Repositorio Origen</label>
                        <input type="text" id="sourceRepo" name="repo" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="https://github.com/user/source-repo.git">
                    </div>
                    <div>
                        <label for="branch" class="block text-sm font-medium text-gray-700 mb-2">Rama Origen</label>
                        <input type="text" id="branch" name="branch" value="main"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="destRepo" class="block text-sm font-medium text-gray-700 mb-2">Repositorio Destino</label>
                        <input type="text" id="destRepo" name="repo_dest" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="git@github.com:user/deploy-repo.git">
                    </div>
                    <div>
                        <label for="destBranch" class="block text-sm font-medium text-gray-700 mb-2">Rama Destino</label>
                        <input type="text" id="destBranch" name="branch_dest" value="main"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="mb-4">
                    <label for="projectName" class="block text-sm font-medium text-gray-700 mb-2">Nombre del Proyecto</label>
                    <input type="text" id="projectName" name="project_name" required
                           class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                           placeholder="Mi-Proyecto-Deploy">
                </div>
            `;
            break;
            
        case 'iis':
            fieldsHTML = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    <div>
                        <label for="sourceRepo" class="block text-sm font-medium text-gray-700 mb-2">Repositorio</label>
                        <input type="text" id="sourceRepo" name="repo" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="https://github.com/user/repo.git">
                    </div>
                    <div>
                        <label for="branch" class="block text-sm font-medium text-gray-700 mb-2">Rama</label>
                        <input type="text" id="branch" name="branch" value="main"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                    </div>
                </div>
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
                    <div>
                        <label for="iisSiteName" class="block text-sm font-medium text-gray-700 mb-2">Nombre del Sitio IIS</label>
                        <input type="text" id="iisSiteName" name="iis_site_name" required
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="mi-sitio-web">
                    </div>
                    <div>
                        <label for="iisPort" class="block text-sm font-medium text-gray-700 mb-2">Puerto</label>
                        <input type="number" id="iisPort" name="iis_port" value="8080"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500">
                        <p id="iisConfigPortWarning" class="hidden text-xs mt-2 px-2 py-1 rounded bg-red-50 text-red-700 border border-red-200"></p>
                    </div>
                    <div>
                        <label for="appPoolName" class="block text-sm font-medium text-gray-700 mb-2">Application Pool</label>
                        <input type="text" id="appPoolName" name="app_pool_name"
                               class="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
                               placeholder="mi-app-pool">
                    </div>
                </div>
            `;
            break;
    }
    
    container.innerHTML = fieldsHTML;

    // After rendering IIS fields, wire realtime port usage validation
    if (type === 'iis') {
        try {
            const siteEl = document.getElementById('iisSiteName');
            const portEl = document.getElementById('iisPort');
            const warnEl = document.getElementById('iisConfigPortWarning');
            const submitBtn = document.getElementById('saveConfigBtn');

            const run = () => {
                if (!siteEl || !portEl || !warnEl) return;
                const site = String(siteEl.value || '').trim();
                const p = parseInt(portEl.value || '0', 10);
                const holder = getAllUsedHttpPorts().get(p);
                const sameSite = holder && site && holder.toLowerCase() === site.toLowerCase();
                const invalid = Number.isInteger(p) && p > 0 && holder && !sameSite;
                if (invalid) {
                    warnEl.textContent = `El puerto ${p} ya está en uso por el sitio: ${holder}. Elija otro puerto.`;
                    warnEl.classList.remove('hidden');
                } else {
                    // If it's the same sitio con mismo puerto, está OK
                    warnEl.textContent = '';
                    warnEl.classList.add('hidden');
                }
                if (submitBtn) submitBtn.disabled = !!invalid;
            };

            if (siteEl) siteEl.addEventListener('input', run);
            if (portEl) portEl.addEventListener('input', run);
            // Initial check
            run();
        } catch (_) { /* ignore */ }
    }
}

function populateConfigForm(configData) {
    console.log('🔧 populateConfigForm called with:', configData);
    
    // Populate form fields with existing configuration data
    const staticFields = {
        'name': configData.name || '',
        'type': configData.destino?.tipo || configData.type || '',
        'solution_file': configData.sln_file || configData.solution_file || '',
        'build_tool': configData.build_tool || 'dotnet CLI',
        'clean_build': configData.clean_build || false,
        'timeout': configData.timeout || 300,
        'exclude_patterns': Array.isArray(configData.exclude_patterns) ? 
            configData.exclude_patterns.join(', ') : 
            (configData.exclude_patterns || '*.pdb, *.xml, *.log')
    };
    
    console.log('🔧 Setting static fields:', staticFields);
    
    Object.entries(staticFields).forEach(([name, value]) => {
        const element = document.querySelector(`[name="${name}"]`);
        if (element) {
            if (element.type === 'checkbox') {
                element.checked = !!value;
            } else {
                element.value = value;
            }
            console.log(`🔧 Set ${name} = ${value}`);
        } else {
            console.warn(`🔧 Element not found for name: ${name}`);
        }
    });
    
    // Update dynamic fields based on type
    const tipo = configData.destino?.tipo || configData.type;
    if (tipo) {
        console.log('🔧 Updating dynamic fields for type:', tipo);
        updateConfigFormFields();
        
        // Populate type-specific fields after dynamic fields are created
        setTimeout(() => {
            // Populate common dynamic fields (repo and branch) for all types
            const commonFields = {
                'repo': configData.repo || configData.repository || '',
                'branch': configData.branch || 'main'
            };
            
            Object.entries(commonFields).forEach(([name, value]) => {
                const element = document.querySelector(`[name="${name}"]`);
                if (element && value) {
                    element.value = value;
                    console.log(`🔧 Set common field ${name} = ${value}`);
                }
            });
            
            // Populate type-specific fields
            if (tipo === 'iis') {
                const iisFields = {
                    'iis_site_name': configData.iis_site_name || configData.site_name || '',
                    'iis_port': configData.iis_port || configData.port || '8080',
                    'app_pool_name': configData.app_pool_name || configData.iis_app_pool || configData.app_pool || ''
                };
                
                console.log('🔧 Setting IIS fields:', iisFields);
                
                Object.entries(iisFields).forEach(([name, value]) => {
                    const element = document.querySelector(`[name="${name}"]`);
                    if (element && (value !== undefined && value !== null && value !== '')) {
                        element.value = value;
                        console.log(`🔧 Set IIS field ${name} = ${value}`);
                    } else if (!element) {
                        console.warn(`🔧 IIS field not found: ${name}`);
                    }
                });

                // Trigger validation after values are populated so the warning reflects the current port
                try {
                    const siteEl = document.getElementById('iisSiteName');
                    const portEl = document.getElementById('iisPort');
                    if (siteEl) siteEl.dispatchEvent(new Event('input', { bubbles: true }));
                    if (portEl) portEl.dispatchEvent(new Event('input', { bubbles: true }));
                } catch (_) { /* ignore */ }
            }
            // Add other types (local, remote, github) as needed
        }, 100);
    }
}

// FUNCIÓN COMPLETAMENTE NUEVA - DESDE CERO
async function saveConfigurationNew() {
    console.log('🆕 SAVING CONFIGURATION - COMPLETELY NEW...');
    
    // 1. Obtener modal y datos básicos
    const modal = document.getElementById('configurationModal');
    if (!modal) {
        console.error('❌ Modal not found');
        alert('Error: Modal no encontrado');
        return;
    }
    
    const mode = modal.dataset.mode || 'edit';
    const configName = modal.dataset.configName || '';
    console.log('🆕 Mode:', mode, 'Original ConfigName:', configName);
    
    // 2. Leer DIRECTAMENTE cada campo del DOM
    const getValue = (selector) => {
        const el = document.querySelector(selector);
        if (!el) {
            console.warn(`🆕 Element not found: ${selector}`);
            return '';
        }
        if (el.type === 'checkbox') {
            return el.checked;
        }
        return el.value || '';
    };
    
    // 3. Leer todos los valores DIRECTAMENTE (usando los nombres REALES del formulario)
    const name = getValue('input[name="name"]') || configName;
    const type = getValue('select[name="type"]');
    // Campos comunes
    const repository = getValue('input[name="repo"]');
    const branch = getValue('input[name="branch"]');
    const solution_file = getValue('input[name="sln_file"]');
    const timeout = getValue('input[name="timeout"]');
    const build_tool = getValue('select[name="build_tool"]');
    const clean_build = getValue('input[name="clean_build"]');
    const exclude_patterns = getValue('textarea[name="exclude_patterns"]');
    // Campos IIS (cuando corresponda)
    const site_name = getValue('input[name="iis_site_name"]');
    const port = getValue('input[name="iis_port"]');
    const app_pool_name = getValue('input[name="app_pool_name"]');
    
    // Dump quick DOM/form debug
    try {
        const form = document.getElementById('configForm');
        const allInputs = form ? Array.from(form.querySelectorAll('input, select, textarea')).map(el => ({
            name: el.name,
            id: el.id,
            type: el.type,
            value: (el.type === 'checkbox' ? el.checked : el.value)
        })) : [];
        console.log('🧩 Form inputs snapshot:', allInputs);
    } catch (e) {
        console.warn('⚠️ Could not snapshot form inputs:', e);
    }

    console.log('🆕 Direct DOM values:', {
        name, type, repository, branch, site_name, port, app_pool_name,
        solution_file, timeout, build_tool, clean_build, exclude_patterns
    });
    
    // 4. Validación
    if (!name) {
        alert('Error: Nombre es requerido');
        return;
    }
    if (!type) {
        alert('Error: Tipo es requerido');
        return;
    }
    
    // 5. Construir payload EXACTAMENTE como lo espera el backend
    const payload = {
        name: name,
        config: {
            type: type,
            repo: repository,
            branch: branch,
            sln_file: solution_file,
            build_tool: build_tool,
            clean_build: clean_build,
            timeout: parseInt(timeout) || 300,
            destino: {
                tipo: type
            },
            // Campos IIS (incluidos siempre; el backend puede ignorarlos según type)
            iis_site_name: site_name,
            iis_port: parseInt(port) || 8080,
            iis_app_pool: app_pool_name,
            app_pool_name: app_pool_name,
            exclude_patterns: (exclude_patterns || '').split(',').map(p => p.trim()).filter(p => p)
        }
    };
    
    console.log('🆕 Final payload (object):', payload);
    try { console.log('🆕 Final payload (JSON):', JSON.stringify(payload, null, 2)); } catch(_) {}
    
    // 6. Enviar con fetch directo
    try {
        const endpoint = mode === 'create' ? '/api/config/save' : '/api/config/edit';
        console.log('🆕 Sending to:', endpoint, 'Mode:', mode, 'Location:', window.location.href);
        console.log('🛰️ Request Headers:', { 'Content-Type': 'application/json' });
        
        const bodyJson = JSON.stringify(payload);
        console.log('📦 Request Body (len):', bodyJson.length);
        
        const response = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: bodyJson,
            cache: 'no-store'
        });
        
        console.log('📡 Response meta:', { ok: response.ok, status: response.status, statusText: response.statusText, url: response.url });
        const raw = await response.text();
        console.log('📝 Raw response text:', raw);
        
        let result;
        try {
            result = JSON.parse(raw);
        } catch (e) {
            console.warn('⚠️ Could not parse JSON, wrapping raw as error');
            result = { success: false, error: raw || 'Non-JSON response' };
        }
        console.log('🆕 Server response (parsed):', result);
        
        if (result.success) {
            showToast('Éxito', 'Configuración guardada correctamente', 'success');
            hideConfigurationModal();
            populateConfigurations();
        } else {
            showToast('Error', `❌ ${result.error || 'Error desconocido'}`, 'error');
        }
        
    } catch (error) {
        console.error('🆕 Fetch error:', error);
        showToast('Error de conexión', error.message, 'error');
        alert('❌ Error de conexión: ' + error.message);
    }
}

function buildConfigurationObject(formData) {
    const type = formData.get('type');
    const excludePatterns = formData.get('exclude_patterns')
        .split(',')
        .map(p => p.trim())
        .filter(p => p.length > 0);
    
    const config = {
        repo: formData.get('repo') || '',
        branch: formData.get('branch') || 'main',
        build_tool: formData.get('build_tool') || 'dotnet',
        clean_build: formData.has('clean_build'),
        timeout: parseInt(formData.get('timeout') || '300', 10),
        exclude_patterns: excludePatterns,
        destino: {
            tipo: type
        }
    };
    
    // Add type-specific configuration
    switch (type) {
        case 'local':
            config.destino.ruta = formData.get('destino_ruta');
            break;
            
        case 'remoto':
            config.remoto = {
                host: formData.get('ssh_host'),
                usuario: formData.get('ssh_user'),
                puerto: parseInt(formData.get('ssh_port')) || 22,
                password: formData.get('ssh_password'),
                ruta_destino: formData.get('remote_dest_path')
            };
            break;
            
        case 'github':
            config.destino.project_name = formData.get('project_name');
            config.destino.add_timestamp = true;
            config.remoto = {
                repo_dest: formData.get('repo_dest'),
                branch_dest: formData.get('branch_dest') || 'main'
            };
            break;
            
        case 'iis':
            config.iis_site_name = formData.get('iis_site_name');
            config.iis_port = parseInt(formData.get('iis_port')) || 8080;
            config.app_pool_name = formData.get('app_pool_name');
            break;
    }
    
    return {
        name: formData.get('name'),
        config: config
    };
}

function hideConfigurationModal() {
    const modal = document.getElementById('configurationModal');
    if (modal) {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }
}

function startAutoRefresh() {
    // Heavier data: IIS every 5s
    if (typeof refreshInterval !== 'undefined' && refreshInterval) clearInterval(refreshInterval);
    refreshInterval = setInterval(() => {
        if (document.hidden) return;
        if (currentSection === 'dashboard' || currentSection === 'iis') {
            fetchIisSites();
        }
    }, 5000);

    // Light metrics: PowerShell every 1.5s only on dashboard
    if (typeof pollInterval !== 'undefined' && pollInterval) clearInterval(pollInterval);
    pollInterval = setInterval(() => {
        if (document.hidden) return;
        if (currentSection === 'dashboard') {
            fetchSystemStatus();
        }
    }, 1500);
}

// Removed duplicate viewDeploymentLog function - using the one with ProLogViewer support

function setLogViewerVisible(visible) {
    const modal = document.getElementById('logViewerModal');
    if (!modal) return;
    if (visible) {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
    } else {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }
}

function downloadTextAsFile(text, filename) {
    try {
        const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename || 'log.txt';
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
        }, 0);
    } catch (_) { /* ignore */ }
}

// ==========================
// Pro Log Viewer (modal, search, tail, wrap, copy, download)
// ==========================
(function(){
    const state = {
        url: '',
        filename: '',
        raw: '',
        term: '',
        idx: 0,
        total: 0,
        tail: true,
        wrap: true,
        timer: null,
    };

    function esc(s){
        return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    }
    function highlight(text, term, current){
        if (!term) return {html: esc(text), total: 0};
        const escTerm = term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
        const re = new RegExp(escTerm,'gi');
        let last = 0, i = 0, html = '';
        for (const m of text.matchAll(re)){
            const start = m.index || 0; const end = start + m[0].length;
            html += esc(text.slice(last,start));
            const cls = (i===current)?'bg-yellow-300 text-slate-900':'bg-yellow-200';
            html += `<mark class="log-hit ${cls}">`+esc(text.slice(start,end))+'</mark>';
            last = end; i++;
        }
        html += esc(text.slice(last));
        return {html, total: i};
    }

    function createModal(){
        let host = document.getElementById('proLogModal');
        if (host) return host;
        host = document.createElement('div');
        host.id = 'proLogModal';
        host.className = 'fixed inset-0 z-50 hidden items-center justify-center';
        host.innerHTML = `
            <div class="absolute inset-0 bg-black bg-opacity-50" data-role="backdrop"></div>
            <div class="relative bg-white rounded-lg shadow-2xl w-[96vw] max-w-6xl h-[86vh] flex flex-col">
                <div class="flex items-center justify-between px-4 py-2 border-b bg-slate-50">
                    <div class="flex items-center gap-3">
                        <h3 id="plvTitle" class="text-sm font-semibold text-slate-800">Log</h3>
                        <span id="plvStatus" class="text-xs text-slate-500"></span>
                    </div>
                    <div class="flex items-center gap-2">
                        <div class="flex items-center gap-1 text-xs">
                            <label class="flex items-center gap-1 cursor-pointer select-none"><input id="plvTail" type="checkbox" class="accent-blue-600" checked> Tail</label>
                            <label class="flex items-center gap-1 cursor-pointer select-none"><input id="plvWrap" type="checkbox" class="accent-blue-600" checked> Wrap</label>
                        </div>
                        <button id="plvOpen" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300">Abrir pestaña</button>
                        <button id="plvCopy" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300">Copiar</button>
                        <button id="plvDownload" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300">Descargar</button>
                        <button id="plvClose" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300">Cerrar</button>
                    </div>
                </div>
                <div class="px-4 py-2 flex items-center gap-2 border-b bg-white">
                    <div class="relative flex-1">
                        <i class="fas fa-search absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"></i>
                        <input id="plvSearch" type="text" placeholder="Buscar... (Ctrl+F)" class="w-full pl-10 pr-24 py-1.5 text-sm rounded border border-slate-300 focus:outline-none focus:ring-2 focus:ring-blue-500" />
                        <span id="plvCount" class="absolute right-3 top-1/2 -translate-y-1/2 text-xs text-slate-500 select-none">0/0</span>
                    </div>
                    <button id="plvPrev" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300" title="Anterior"><i class="fas fa-chevron-up"></i></button>
                    <button id="plvNext" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300" title="Siguiente"><i class="fas fa-chevron-down"></i></button>
                    <button id="plvClear" class="px-2 py-1 text-xs bg-slate-200 rounded hover:bg-slate-300" title="Limpiar"><i class="fas fa-times"></i></button>
                </div>
                <div class="flex-1 overflow-auto bg-slate-50">
                    <pre id="plvContent" class="p-4 text-xs leading-5 whitespace-pre-wrap font-mono"></pre>
                </div>
            </div>`;
        document.body.appendChild(host);

        // Events
        const backdrop = host.querySelector('[data-role="backdrop"]');
        const close = host.querySelector('#plvClose');
        if (backdrop) backdrop.addEventListener('click', hide);
        if (close) close.addEventListener('click', hide);
        host.addEventListener('keydown', (e)=>{
            if (e.key==='Escape') { e.preventDefault(); hide(); }
            if ((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==='f') {
                e.preventDefault(); const s = host.querySelector('#plvSearch'); if (s) s.focus();
            }
            if (e.key==='Enter') {
                e.preventDefault(); next();
            }
            if (e.shiftKey && e.key==='Enter') { e.preventDefault(); prev(); }
        });

        host.querySelector('#plvPrev')?.addEventListener('click', prev);
        host.querySelector('#plvNext')?.addEventListener('click', next);
        host.querySelector('#plvClear')?.addEventListener('click', ()=>{ setTerm(''); });
        host.querySelector('#plvSearch')?.addEventListener('input', (e)=>{ setTerm(e.target.value||''); });
        host.querySelector('#plvTail')?.addEventListener('change', (e)=>{ state.tail = !!e.target.checked; });
        host.querySelector('#plvWrap')?.addEventListener('change', (e)=>{
            state.wrap = !!e.target.checked; const pre = host.querySelector('#plvContent');
            if (pre) pre.classList.toggle('whitespace-pre', !state.wrap);
            if (pre) pre.classList.toggle('whitespace-pre-wrap', state.wrap);
        });
        host.querySelector('#plvOpen')?.addEventListener('click', ()=>{ if (state.url) window.open(state.url, '_blank', 'noopener'); });
        host.querySelector('#plvCopy')?.addEventListener('click', async ()=>{ try { await navigator.clipboard.writeText(state.raw||''); showToast('Copiado', 'Contenido copiado al portapapeles', 'success'); } catch(e){ showToast('Copiar', 'No se pudo copiar', 'error'); } });
        host.querySelector('#plvDownload')?.addEventListener('click', ()=>{ const blob = new Blob([state.raw||''], {type:'text/plain;charset=utf-8'}); const u=URL.createObjectURL(blob); const a=document.createElement('a'); a.href=u; a.download=state.filename||'log.txt'; document.body.appendChild(a); a.click(); setTimeout(()=>{document.body.removeChild(a); URL.revokeObjectURL(u);},0); });

        return host;
    }

    function show(){ const m = createModal(); m.classList.remove('hidden'); m.classList.add('flex'); m.querySelector('#plvSearch')?.focus(); }
    function hide(){ const m = document.getElementById('proLogModal'); if (!m) return; m.classList.add('hidden'); m.classList.remove('flex'); stopTail(); }
    function stopTail(){ if (state.timer) { clearInterval(state.timer); state.timer=null; } }
    function startTail(){ stopTail(); if (!state.tail) return; state.timer = setInterval(fetchLog, 2000); }

    async function fetchLog(){
        if (!state.url) return;
        const status = document.getElementById('plvStatus');
        try {
            const r = await fetch(state.url, { headers: { 'Accept':'text/plain' }, cache: 'no-store' });
            if (!r.ok) throw new Error('HTTP '+r.status);
            const txt = await r.text();
            state.raw = txt || '';
            render();
            if (status) status.textContent = 'Actualizado ' + new Date().toLocaleTimeString();
        } catch (e) {
            if (status) status.textContent = 'Error: ' + e.message;
        }
    }

    function render(){
        const pre = document.getElementById('plvContent');
        const cnt = document.getElementById('plvCount');
        const {html,total} = highlight(state.raw, state.term, state.idx);
        state.total = total;
        if (pre) pre.innerHTML = html;
        if (cnt) cnt.textContent = (total? (state.idx+1):0) + '/' + total;
        if (total && pre){
            const hits = pre.querySelectorAll('mark.log-hit');
            if (hits[state.idx]) hits[state.idx].scrollIntoView({behavior:'smooth', block:'center'});
        } else if (state.tail && pre){
            pre.scrollTop = pre.scrollHeight;
        }
    }

    function setTerm(t){ state.term = String(t||'').trim(); state.idx=0; render(); }
    function next(){ if (!state.total) return; state.idx = (state.idx+1)%state.total; render(); }
    function prev(){ if (!state.total) return; state.idx = (state.idx-1+state.total)%state.total; render(); }

    async function open(url, filename){
        const m = createModal();
        state.url = url; state.filename = filename || 'log.txt';
        m.querySelector('#plvTitle').textContent = 'Log: ' + state.filename;
        m.querySelector('#plvTail').checked = state.tail = true;
        m.querySelector('#plvWrap').checked = state.wrap = true;
        setTerm('');
        show();
        await fetchLog();
        startTail();
    }

    // Expose
    try { window.ProLogViewer = { open }; } catch(_) {}
})();

// ==========================
// Log Viewer Search & Highlight
// ==========================
let __logSearchState = { term: '', index: 0, total: 0 };

function escapeHtml(s) {
    return String(s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
}

function buildHighlightHtml(text, term, currentIndex) {
    if (!term) return escapeHtml(text);
    try {
        const esc = term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
        const re = new RegExp(esc, 'gi');
        let i = 0;
        const parts = [];
        let lastIndex = 0;
        const hits = [];
        for (const m of text.matchAll(re)) {
            const start = m.index || 0;
            const end = start + (m[0] ? m[0].length : term.length);
            parts.push(escapeHtml(text.slice(lastIndex, start)));
            const cls = (i === currentIndex ? 'bg-yellow-300 text-slate-900' : 'bg-yellow-200');
            parts.push(`<mark class="log-hit ${cls}">` + escapeHtml(text.slice(start, end)) + '</mark>');
            lastIndex = end;
            hits.push([start, end]);
            i += 1;
        }
        parts.push(escapeHtml(text.slice(lastIndex)));
        return { html: parts.join(''), total: hits.length };
    } catch (e) {
        return { html: escapeHtml(text), total: 0 };
    }
}

function applyLogSearch() {
    const contentEl = document.getElementById('logViewerContent');
    const countEl = document.getElementById('logSearchCount');
    const raw = (window.__logRawText || '');
    const term = (__logSearchState.term || '').trim();
    if (!contentEl) return;
    if (!term) {
        contentEl.textContent = raw || '(log vacío)';
        __logSearchState.total = 0;
        __logSearchState.index = 0;
        if (countEl) countEl.textContent = '0/0';
        return;
    }
    const res = buildHighlightHtml(raw, term, __logSearchState.index);
    __logSearchState.total = res.total;
    if (__logSearchState.index >= res.total) __logSearchState.index = 0;
    contentEl.innerHTML = res.html;
    if (countEl) countEl.textContent = `${res.total ? (__logSearchState.index + 1) : 0}/${res.total}`;
    // Scroll to current hit
    try {
        const hits = contentEl.querySelectorAll('mark.log-hit');
        if (hits && hits.length && hits[__logSearchState.index]) {
            hits[__logSearchState.index].scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
    } catch(_) {}
}

function resetLogSearch() {
    __logSearchState = { term: '', index: 0, total: 0 };
    const input = document.getElementById('logSearchInput');
    const countEl = document.getElementById('logSearchCount');
    if (input) input.value = '';
    if (countEl) countEl.textContent = '0/0';
}

function setLogMode(mode) {
    try {
        const toolbar = document.getElementById('logSearchToolbar');
        const frameEl = document.getElementById('logViewerFrame');
        const contentEl = document.getElementById('logViewerContent');
        const url = window.__currentLogUrl || '';
        const filename = window.__currentLogFilename || 'log.txt';
        const dl = document.getElementById('logViewerDownloadBtn');
        if (mode === 'fast') {
            if (toolbar) toolbar.classList.add('hidden');
            if (contentEl) { contentEl.classList.add('hidden'); contentEl.textContent = ''; }
            if (frameEl) { frameEl.style.display = 'block'; if (url) frameEl.src = url; }
            if (dl) dl.onclick = () => { if (url) window.open(url, '_blank', 'noopener'); };
        } else if (mode === 'search') {
            if (toolbar) toolbar.classList.remove('hidden');
            if (frameEl) frameEl.style.display = 'none';
            if (contentEl) { contentEl.classList.remove('hidden'); contentEl.textContent = 'Cargando...'; }
            if (url) {
                fetch(url, { headers: { 'Accept': 'text/plain' }})
                    .then(resp => { if (!resp.ok) throw new Error(`HTTP ${resp.status}`); return resp.text(); })
                    .then(text => {
                        try { window.__logRawText = text || ''; } catch(_) {}
                        if (contentEl) contentEl.textContent = (text || '(log vacío)');
                        resetLogSearch();
                        applyLogSearch();
                    })
                    .catch(err => {
                        if (contentEl) contentEl.textContent = `Error cargando log: ${err.message}`;
                        showToast('Log', `No se pudo cargar el log: ${err.message}`, 'error');
                    });
            }
            if (dl) dl.onclick = () => {
                const text = window.__logRawText || '';
                downloadTextAsFile(text, filename);
            };
        }
    } catch (_) { /* ignore */ }
}

document.addEventListener('DOMContentLoaded', () => {
    try {
        const input = document.getElementById('logSearchInput');
        const nextBtn = document.getElementById('logNextBtn');
        const prevBtn = document.getElementById('logPrevBtn');
        const clearBtn = document.getElementById('logClearBtn');
        let t;
        if (input) {
            input.addEventListener('input', (e) => {
                clearTimeout(t);
                t = setTimeout(() => {
                    __logSearchState.term = String(e.target.value || '');
                    __logSearchState.index = 0;
                    applyLogSearch();
                }, 150);
            });
        }
        if (nextBtn) nextBtn.addEventListener('click', () => { if (__logSearchState.total) { __logSearchState.index = (__logSearchState.index + 1) % __logSearchState.total; applyLogSearch(); } });
        if (prevBtn) prevBtn.addEventListener('click', () => { if (__logSearchState.total) { __logSearchState.index = (__logSearchState.index - 1 + __logSearchState.total) % __logSearchState.total; applyLogSearch(); } });
        if (clearBtn) clearBtn.addEventListener('click', () => { resetLogSearch(); applyLogSearch(); });
    } catch (_) { /* ignore */ }
});

// Hook up search and filter for Deployment History after DOM ready
document.addEventListener('DOMContentLoaded', () => {
    try {
        const searchInput = document.getElementById('deploymentsHistorySearch');
        const filterSelect = document.getElementById('deploymentsHistoryFilter');
        if (searchInput) {
            let t; 
            searchInput.addEventListener('input', (e) => {
                clearTimeout(t);
                t = setTimeout(() => fetchDeploymentHistory({ query: e.target.value, page: 1 }), 250);
            });
        }
        if (filterSelect) {
            filterSelect.addEventListener('change', (e) => {
                const val = String(e.target.value || '').toLowerCase();
                let st = '';
                if (val.includes('éxito') || val.includes('exito') || val.includes('success')) st = 'success';
                else if (val.includes('fallo') || val.includes('failed') || val.includes('error')) st = 'failed';
                else if (val.includes('pendiente') || val.includes('info')) st = 'info';
                else st = '';
                fetchDeploymentHistory({ status: st, page: 1 });
            });
        }
    } catch (e) {
        console.warn('Search/filter wiring failed:', e);
    }
});

// Removed deprecated editConfiguration - now using async version

// Removed deprecated loadConfiguration - now using async version

async function performIisAction(siteName, action) {
    try {
        const response = await fetch('/api/iis/action', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                site_name: siteName,
                action: action
            })
        });
        
        const data = await response.json();
        
        if (data.success) {
            showToast(`${action} ejecutado exitosamente en ${siteName}`, 'success');
            // Refresh IIS sites after action
            setTimeout(() => {
                fetchIisSites();
            }, 2000);
        } else {
            showToast(data.message || `Error ejecutando ${action}`, 'error');
        }
        
        return data;
    } catch (error) {
        console.error('Error performing IIS action:', error);
        showToast('Error de conexión', 'error');
        return { success: false, error: error.message };
    }
}

// Toggle password visibility function
function togglePasswordVisibility(passwordFieldId) {
    const passwordField = document.getElementById(passwordFieldId);
    const iconElement = document.getElementById(passwordFieldId + 'Icon');
    
    if (!passwordField || !iconElement) return;
    
    if (passwordField.type === 'password') {
        passwordField.type = 'text';
        iconElement.className = 'fas fa-eye-slash';
    } else {
        passwordField.type = 'password';
        iconElement.className = 'fas fa-eye';
    }
}

// Clear recent activity function
async function clearRecentActivity() {
    if (!confirm('¿Estás seguro de que deseas limpiar toda la actividad reciente?\n\nEsta acción no se puede deshacer.')) {
        return;
    }
    
    try {
        // Call backend to clear activities.json
        const response = await apiCall('/api/recent/activity/clear', {
            method: 'POST'
        });
        
        if (response.success) {
            // Clear the activity list in the UI
            const activityList = document.getElementById('recentActivityList');
            if (activityList) {
                activityList.innerHTML = '<li class="text-center text-slate-500 py-8">No hay actividad reciente</li>';
            }
            
            // Clear the global activity array
            if (typeof recentActivity !== 'undefined') {
                recentActivity.length = 0;
            }
            
            // Refresh dashboard stats as activity affects metrics
            fetchDashboardStats();
            
            showToast('Actividad reciente limpiada correctamente', 'success');
        } else {
            showToast('Error', response.error || 'No se pudo limpiar la actividad', 'error');
        }
    } catch (error) {
        console.error('Error clearing recent activity:', error);
        showToast('Error', `Error limpiando actividad: ${error.message}`, 'error');
    }
}

// Delete deployment log function
async function deleteDeploymentLog(deploymentId) {
    if (!deploymentId) {
        showToast('Error', 'ID de despliegue no válido', 'error');
        return;
    }
    
    // Confirm deletion
    if (!confirm(`¿Estás seguro de que deseas eliminar el log del despliegue "${deploymentId}"?\n\nEsta acción no se puede deshacer.`)) {
        return;
    }
    
    try {
        const response = await apiCall(`/api/logs/delete/${deploymentId}`, {
            method: 'DELETE'
        });
        
        if (response.success) {
            showToast('Éxito', `Log del despliegue "${deploymentId}" eliminado correctamente`, 'success');
            
            // Refresh the deployments history table immediately
            await fetchDeploymentHistory();
            
            // Also refresh dashboard stats as the deployment count might change
            await fetchDashboardStats();
            
            // Refresh the chart as well
            const summaryResponse = await apiCall('/api/deployment/summary7d');
            if (summaryResponse.success) {
                window.renderDeploymentsChart(summaryResponse.summary);
            }
        } else {
            showToast('Error', response.error || 'No se pudo eliminar el log', 'error');
        }
    } catch (error) {
        console.error('Error deleting deployment log:', error);
        showToast('Error', 'Error de conexión al eliminar el log', 'error');
    }
}
