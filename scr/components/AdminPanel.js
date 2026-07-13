import api from '../core/api.js';
import { connect } from '../core/sse.js';

export function renderAdminPanel(container) {
  const isAuthed = !!localStorage.getItem('dino_admin_token');

  container.innerHTML = `
    <div class="admin-panel">
      ${!isAuthed ? `
        <div class="admin-hero">
          <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/logo_aurieu.png" alt="DataSaurs Logo" class="hero-logo">
        </div>
      ` : ''}
      
      <div class="admin-header">
        <h2>🔧 Admin Panel</h2>
        ${isAuthed ? `<div class="auth-status authenticated">✅ Authenticated</div>` : ''}
      </div>

      ${!isAuthed ? renderLoginForm() : ''}

      <div class="admin-sections" style="${isAuthed ? '' : 'display: none;'}">
        ${renderScrapingSection()}
        ${renderHistorySection()}
        ${renderImportExportSection()}
        ${renderAnalyticsSection()}
        ${renderSuggestionsSection()}
      </div>
    </div>
  `;

  if (isAuthed) {
    initializeAdminFunctionality(container);
  } else {
    initializeLoginFunctionality(container);
  }

  // If token becomes invalid mid-session, prompt login again
  const onUnauthorized = () => {
    try {
      const msg = container.querySelector('#login-message');
      if (msg) {
        msg.textContent = '❌ Session expired. Please log in again.';
        msg.className = 'login-message error';
      }
    } catch (_) {}
    renderAdminPanel(container);
  };
  window.addEventListener('dino:unauthorized', onUnauthorized, { once: true });


}

function renderLoginForm() {
  return `
    <div class="login-section">
      <form id="admin-login-form" class="login-form" autocomplete="on">
        <div class="form-group">
          <label for="admin-username">Username:</label>
          <input type="text" id="admin-username" name="username" autocomplete="username" value="" placeholder="Enter username">
        </div>
        <div class="form-group">
          <label for="admin-password">Password:</label>
          <input type="password" id="admin-password" name="password" autocomplete="current-password" value="" placeholder="Enter password">
        </div>
        <div class="form-actions">
          <button id="login-btn" type="submit" class="btn btn-primary">Login</button>
          <button id="logout-btn" class="btn btn-secondary" style="display: none;">Logout</button>
        </div>
        <div id="login-message" class="login-message"></div>
      </form>
    </div>
  `;
}

function renderScrapingSection() {
  return `
    <div class="admin-section">
      <h3>🕷️ Web Scraping</h3>
      <div class="scraping-controls">
        <div class="form-row">
          <div class="form-group">
            <label for="scrape-max-pages">Max Pages:</label>
            <input type="number" id="scrape-max-pages" value="50" min="1" max="1000">
          </div>
          <div class="form-group">
            <label for="scrape-max-depth">Max Depth:</label>
            <input type="number" id="scrape-max-depth" value="2" min="1" max="5">
          </div>
          <div class="form-group">
            <label for="scrape-concurrency">Concurrency:</label>
            <input type="number" id="scrape-concurrency" value="5" min="1" max="20">
          </div>
        </div>
        <div class="form-row">
          <div class="form-group">
            <label for="scrape-timeout">Timeout (s):</label>
            <input type="number" id="scrape-timeout" value="12" min="5" max="60">
          </div>
          <div class="form-group">
            <label for="scrape-retries">Retries:</label>
            <input type="number" id="scrape-retries" value="2" min="0" max="5">
          </div>
          <div class="form-group">
            <label class="checkbox-label">
              <input type="checkbox" id="scrape-ignore-existing">
              Ignore existing URLs
            </label>
          </div>
          <div class="form-group">
            <label class="checkbox-label">
              <input type="checkbox" id="scrape-resume" checked>
              Resume from discovered links
            </label>
          </div>
        </div>
        <div class="form-actions">
          <button id="start-scrape-btn" class="btn btn-primary">Start Scraping</button>
          <button id="cancel-scrape-btn" class="btn btn-danger">Cancel</button>
        </div>
      </div>
      
      <div class="scraping-status">
        <div class="status-info">
          <span id="scrape-status">Status: Ready</span>
          <span id="scrape-progress-text"></span>
        </div>
        <div class="progress-bar">
          <div id="scrape-progress" class="progress"></div>
        </div>
        <div class="scraping-log" id="scraping-log"></div>
      </div>
      
      <div class="scraping-progress-info">
        <h4>📊 Scraping Progress</h4>
        <div class="progress-stats">
          <div class="stat-item">
            <span class="stat-label">Successful Scrapes:</span>
            <span id="successful-scrapes">-</span>
          </div>
          <div class="stat-item">
            <span class="stat-label">Failed Scrapes:</span>
            <span id="failed-scrapes">-</span>
          </div>
          <div class="stat-item">
            <span class="stat-label">Total Discovered:</span>
            <span id="total-discovered">-</span>
          </div>
          <div class="stat-item">
            <span class="stat-label">Unvisited:</span>
            <span id="unvisited-links">-</span>
          </div>
        </div>
        <div class="form-actions">
          <button id="refresh-progress-btn" class="btn btn-secondary">Refresh Progress</button>
          <button id="resume-scraping-btn" class="btn btn-success">Resume Scraping</button>
          <button id="phase2-only-btn" class="btn btn-primary">Run Phase 2 Only</button>
        </div>
        <div class="progress-note">
          <small>Note: Progress data requires admin authentication</small>
        </div>
      </div>
    </div>
  `;
}

function renderHistorySection() {
  return `
    <div class="admin-section">
      <h3 style="display:flex;justify-content:space-between;align-items:center;">
        <span>📊 History & Analytics</span>
        <button id="toggle-history-btn" class="btn btn-secondary">Show</button>
      </h3>
      <div class="history-controls" style="display: none;">
        <div class="form-row">
          <div class="form-group">
            <input type="text" id="history-search" placeholder="Search history...">
          </div>
          <div class="form-group">
            <select id="history-type-filter">
              <option value="">All Types</option>
              <option value="scrape">Scraping</option>
              <option value="import">Import</option>
              <option value="accuracy_report">Accuracy Reports</option>
            </select>
          </div>
          <div class="form-group">
            <select id="history-time-filter">
              <option value="">All Time</option>
              <option value="1d">Last 24 hours</option>
              <option value="7d">Last 7 days</option>
              <option value="30d">Last 30 days</option>
            </select>
          </div>
        </div>
        <div class="form-actions">
          <button id="refresh-history-btn" class="btn btn-secondary">Refresh</button>
          <button id="export-history-btn" class="btn btn-success">Export History</button>
          <button id="clear-history-btn" class="btn btn-danger">Clear History</button>
        </div>
      </div>
      <div class="history-list" id="history-list" style="display: none;"></div>
    </div>
  `;
}

function renderImportExportSection() {
  return `
    <div class="admin-section">
      <h3>📁 Import / Export</h3>
      <div class="import-export-controls">
        <div class="form-row">
          <div class="form-group">
            <input type="file" id="import-file" accept=".json">
            <label for="import-file" class="file-label">Choose JSON file</label>
          </div>
          <div class="form-group">
            <select id="import-mode">
              <option value="merge">Merge with existing</option>
              <option value="replace">Replace all data</option>
            </select>
          </div>
        </div>
        <div class="form-actions">
          <button id="import-btn" class="btn btn-primary">Import Data</button>
          <button id="export-btn" class="btn btn-success">Export All Data</button>
        </div>
      </div>
      <div class="import-status">
        <div id="import-status-text">Ready to import/export</div>
        <div class="progress-bar">
          <div id="import-progress" class="progress"></div>
        </div>
        <div class="import-log" id="import-log"></div>
      </div>
    </div>
  `;
}

function renderAnalyticsSection() {
  return `
    <div class="admin-section">
      <h3>📈 System Analytics</h3>
      <div class="analytics-controls">
        <button id="run-accuracy-btn" class="btn btn-primary">Run Accuracy Report</button>
        <button id="system-stats-btn" class="btn btn-secondary">System Statistics</button>
      </div>
      <div class="analytics-results" id="analytics-results"></div>
    </div>
  `;
}

function renderSuggestionsSection() {
  return `
    <div class="admin-section">
      <h3>💡 Suggestions</h3>
      <div class="form-row">
        <div class="form-group">
          <input type="file" id="seed-file" accept=".csv">
          <label for="seed-file" class="file-label">Upload seed CSV (column: "query")</label>
        </div>
      </div>
      <div class="form-actions">
        <button id="upload-seed-btn" class="btn btn-primary">Upload Seed</button>
        <button id="rebuild-suggestions-btn" class="btn btn-secondary">Rebuild Suggestions</button>
      </div>
      <div id="suggestions-status" class="small"></div>
    </div>
  `;
}

function initializeLoginFunctionality(container) {
  const loginForm = container.querySelector('#admin-login-form');
  const logoutBtn = container.querySelector('#logout-btn');
  const usernameInput = container.querySelector('#admin-username');
  const passwordInput = container.querySelector('#admin-password');
  const messageDiv = container.querySelector('#login-message');

  loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const username = usernameInput.value;
    const password = passwordInput.value;
    
    try {
      const response = await api.post('/login', { username, password });
      localStorage.setItem('dino_admin_token', response.data.token);
      messageDiv.textContent = '✅ Login successful!';
      messageDiv.className = 'login-message success';
      
      // Refresh the admin panel
      setTimeout(() => {
        renderAdminPanel(container);
        // Load progress data after successful login
        const progressContainer = container.querySelector('#admin-container');
        if (progressContainer) {
          const successfulScrapes = progressContainer.querySelector('#successful-scrapes');
          const failedScrapes = progressContainer.querySelector('#failed-scrapes');
          const totalDiscovered = progressContainer.querySelector('#total-discovered');
          const unvisitedLinks = progressContainer.querySelector('#unvisited-links');
          
          if (successfulScrapes && failedScrapes && totalDiscovered && unvisitedLinks) {
            // Load progress data
            (async () => {
              try {
                const resp = await api.get('/scraping/progress');
                const data = resp.data;
                
                successfulScrapes.textContent = data.successful_scrapes || 0;
                failedScrapes.textContent = data.failed_scrapes || 0;
                totalDiscovered.textContent = data.total_discovered || 0;
                unvisitedLinks.textContent = data.unvisited_links || 0;
              } catch (e) {
                console.log('Could not load progress data:', e);
              }
            })();
          }
        }
      }, 1000);
    } catch (error) {
      messageDiv.textContent = '❌ Login failed. Check credentials.';
      messageDiv.className = 'login-message error';
    }
  });
}

function initializeAdminFunctionality(container) {
  // Initialize component functionality first so update handlers are available
  initializeScraping(container);
  initializeProgress(container);
  initializeHistory(container);
  initializeImportExport(container);
  initializeAnalytics(container);
  initializeSuggestions(container);

  // Initialize SSE connection for real-time updates AFTER handlers are ready
  // Persist EventSource on window to prevent garbage collection closing the stream
  function handleSSEMessage(data) {
    try {
      if (data && (data.type === 'scrape' || data.type === 'scrape_complete' || data.type === 'scrape_error')) {
        if (window.__dino_updateScrapingStatus) window.__dino_updateScrapingStatus(data);
      } else if (data && data.type === 'import') {
        if (window.__dino_updateImportStatus) window.__dino_updateImportStatus(data);
      }
    } catch (e) {
      console.error('SSE handler error:', e);
    }
  }
  try { window.__dino_es && window.__dino_es.close(); } catch (_) {}
  window.__dino_es = connect(handleSSEMessage);
}

function initializeScraping(container) {
  const startBtn = container.querySelector('#start-scrape-btn');
  const cancelBtn = container.querySelector('#cancel-scrape-btn');
  const phase2Btn = container.querySelector('#phase2-only-btn');
  const resumeBtn = container.querySelector('#resume-scraping-btn');
  const statusDiv = container.querySelector('#scrape-status');
  const progressBar = container.querySelector('#scrape-progress');
  const progressText = container.querySelector('#scrape-progress-text');
  const logDiv = container.querySelector('#scraping-log');
  let scrapingActive = false;
  let processMonitorInterval = null;
  let progressAutoRefreshInterval = null;
  let __monitorInFlight = false;
  let __progressRefreshInFlight = false;
  let lastLogSignature = null;

  function setSimplifiedStatus(kind) {
    const map = { ready: 'Ready', on_progress: 'On Progress', done: 'Done', error: 'Error' };
    statusDiv.textContent = 'Status: ' + (map[kind] || 'Ready');
  }

  function appendScrapeLog(data = {}) {
    if (!logDiv) return;
    const segments = [];
    if (data.phase) segments.push(`[${data.phase}]`);
    if (typeof data.progress === 'number') segments.push(`${data.progress}%`);
    if (data.url) segments.push(data.url);
    if (data.message) segments.push(String(data.message).replace(/_/g, ' '));
    if (!segments.length) return;

    const signature = segments.join('|');
    if (signature === lastLogSignature) return;
    lastLogSignature = signature;

    const entry = document.createElement('div');
    entry.textContent = `[${new Date().toLocaleTimeString()}] ${segments.join(' - ')}`;
    logDiv.appendChild(entry);
    while (logDiv.children.length > 100) {
      logDiv.removeChild(logDiv.firstChild);
    }
    logDiv.scrollTop = logDiv.scrollHeight;
  }

  function lockScrapeControls() {
    startBtn.disabled = true;
    if (resumeBtn) resumeBtn.disabled = true;
    if (phase2Btn) phase2Btn.disabled = true;
    cancelBtn.disabled = false;
  }

  function unlockScrapeControls() {
    startBtn.disabled = false;
    if (resumeBtn) resumeBtn.disabled = false;
    if (phase2Btn) phase2Btn.disabled = false;
    cancelBtn.disabled = true;
  }

  startBtn.addEventListener('click', async () => {
    // Require login before starting scrape
    if (!localStorage.getItem('dino_admin_token')) {
      setSimplifiedStatus('error');
      return;
    }
    if (scrapingActive) {
      setSimplifiedStatus('on_progress');
      return;
    }
    const maxPages = parseInt(container.querySelector('#scrape-max-pages').value);
    const maxDepth = parseInt(container.querySelector('#scrape-max-depth').value);
    const concurrency = parseInt(container.querySelector('#scrape-concurrency').value);
    const timeout = parseInt(container.querySelector('#scrape-timeout').value);
    const retries = parseInt(container.querySelector('#scrape-retries').value);
    const ignoreExisting = container.querySelector('#scrape-ignore-existing').checked;
    const resume = container.querySelector('#scrape-resume').checked;

    try {
      scrapingActive = true;
      lockScrapeControls();
      progressBar.style.width = '0%';
      progressText.textContent = '';
      lastLogSignature = null;
      if (logDiv) logDiv.innerHTML = '';
      appendScrapeLog({ message: 'Scrape started' });
      
      const response = await api.post('/scrape', {
        max_pages: maxPages,
        max_depth: maxDepth,
        concurrency: concurrency,
        timeout: timeout,
        retries: retries,
        ignore_existing: ignoreExisting,
        resume: resume
      });
      
      setSimplifiedStatus('on_progress');
      progressBar.style.background = '#2196F3';
      
      // Start monitoring the process status
      startProcessMonitoring();
      // Begin auto-refreshing progress and trigger an immediate refresh
      startProgressAutoRefresh();
      try { window.__dino_load_progress && window.__dino_load_progress(); } catch (_) {}
      
    } catch (error) {
      if (error && error.response && error.response.status === 409) {
        setSimplifiedStatus('on_progress');
        scrapingActive = true;
        lockScrapeControls();
        appendScrapeLog({ message: 'Scrape already running' });
        startProcessMonitoring();
      } else {
        setSimplifiedStatus('error');
        scrapingActive = false;
        unlockScrapeControls();
      }
      console.error('Scrape error:', error);
    }
  });

  cancelBtn.addEventListener('click', async () => {
    try {
      await api.post('/scrape/cancel');
      setSimplifiedStatus('ready');
      progressBar.style.background = '#e53935';
      scrapingActive = false;
      unlockScrapeControls();
      appendScrapeLog({ message: 'Cancel requested' });
      stopProcessMonitoring();
      stopProgressAutoRefresh();
    } catch (error) {
      console.error('Cancel error:', error);
    }
  });

  if (phase2Btn) {
    phase2Btn.addEventListener('click', async () => {
      // Require login
      if (!localStorage.getItem('dino_admin_token')) {
        setSimplifiedStatus('error');
        return;
      }
      if (scrapingActive) {
        setSimplifiedStatus('on_progress');
        return;
      }
      try {
        scrapingActive = true;
        lockScrapeControls();
        progressBar.style.width = '0%';
        progressText.textContent = '';
        lastLogSignature = null;
        if (logDiv) logDiv.innerHTML = '';
        appendScrapeLog({ message: 'Phase 2 scrape started', phase: 'inserting_documents' });
        // Trigger scrape with phase2_only
        await api.post('/scrape', {
          max_pages: parseInt(container.querySelector('#scrape-max-pages').value),
          max_depth: parseInt(container.querySelector('#scrape-max-depth').value),
          concurrency: parseInt(container.querySelector('#scrape-concurrency').value),
          timeout: parseInt(container.querySelector('#scrape-timeout').value),
          retries: parseInt(container.querySelector('#scrape-retries').value),
          ignore_existing: true,
          resume: true,
          phase2_only: true
        });
        setSimplifiedStatus('on_progress');
        progressBar.style.background = '#2196F3';
        startProcessMonitoring();
        startProgressAutoRefresh();
        try { window.__dino_load_progress && window.__dino_load_progress(); } catch (_) {}
      } catch (error) {
        setSimplifiedStatus('error');
        scrapingActive = false;
        unlockScrapeControls();
        console.error('Phase 2 only error:', error);
      }
    });
  }

  function startProcessMonitoring() {
    // Clear any existing monitoring
    stopProcessMonitoring();
    
    // Check process status every 5 seconds
    processMonitorInterval = setInterval(async () => {
      if (__monitorInFlight || document.hidden) return;
      __monitorInFlight = true;
      try {
        const response = await api.get('/scrape/status');
        const status = response.data;
        
        if (!status.running) {
          // Process finished or not running
          scrapingActive = false;
          unlockScrapeControls();
          stopProcessMonitoring();
          stopProgressAutoRefresh();
          
          if (status.status === 'finished') {
            setSimplifiedStatus(status.return_code === 0 ? 'done' : 'error');
            progressBar.style.background = status.return_code === 0 ? '#4caf50' : '#e53935';
          } else if (status.status === 'not_running') {
            setSimplifiedStatus('ready');
            progressBar.style.background = '#f5f5f5';
          }
        }
      } catch (error) {
        console.error('Error monitoring process:', error);
        // If we can't check status, assume it's still running
      } finally {
        __monitorInFlight = false;
      }
    }, 5000);
  }

  function stopProcessMonitoring() {
    if (processMonitorInterval) {
      clearInterval(processMonitorInterval);
      processMonitorInterval = null;
    }
  }

  function startProgressAutoRefresh() {
    stopProgressAutoRefresh();
    progressAutoRefreshInterval = setInterval(async () => {
      if (__progressRefreshInFlight || document.hidden) return;
      __progressRefreshInFlight = true;
      try {
        if (window.__dino_load_progress) {
          await window.__dino_load_progress();
        }
      } catch (_) {}
      finally {
        __progressRefreshInFlight = false;
      }
    }, 5000);
  }

  function stopProgressAutoRefresh() {
    if (progressAutoRefreshInterval) {
      clearInterval(progressAutoRefreshInterval);
      progressAutoRefreshInterval = null;
    }
  }

  function updateScrapingStatus(data) {
    // Lock UI while any scrape events are coming in
    if (data.type === 'scrape') {
      scrapingActive = true;
      lockScrapeControls();
      // Kick off periodic progress refresh while scraping
      startProgressAutoRefresh();
      try { window.__dino_load_progress && window.__dino_load_progress(); } catch (_) {}
      // Ensure progress bar is visible/active color while running
      progressBar.style.background = '#2196F3';
      appendScrapeLog(data);
    }
    if (data.progress !== undefined) {
      progressBar.style.width = data.progress + '%';
      const pct = ` (${data.progress}%)`;
      const counts = (data.inserted !== undefined && data.total !== undefined)
        ? ` - ${data.inserted}/${data.total}`
        : '';
      progressText.textContent = pct + counts;
    }
    // Live update of stats from SSE if present
    try {
      const successfulScrapes = container.querySelector('#successful-scrapes');
      const failedScrapes = container.querySelector('#failed-scrapes');
      const totalDiscovered = container.querySelector('#total-discovered');
      const unvisitedLinks = container.querySelector('#unvisited-links');
      if (successfulScrapes && data.inserted !== undefined) {
        // If server polling will update too, but show immediate inserted increment
        const current = parseInt(successfulScrapes.textContent || '0', 10) || 0;
        if (data.phase === 'inserting_documents') successfulScrapes.textContent = Math.max(current, data.inserted);
      }
      if (totalDiscovered && data.total_discovered !== undefined) totalDiscovered.textContent = data.total_discovered;
      if (unvisitedLinks && data.unvisited !== undefined) unvisitedLinks.textContent = data.unvisited;
      if (failedScrapes && data.failed !== undefined) failedScrapes.textContent = data.failed;
    } catch (_) {}
    
    if (data.message || data.phase) {
      const phaseMap = {
        starting: 'Starting',
        collecting_links: 'Collecting links',
        inserting_documents: 'Inserting documents',
      };
      const phaseText = data.phase && phaseMap[data.phase] ? phaseMap[data.phase] : '';
      const messageText = data.message ? data.message.replace(/_/g, ' ') : '';
      const combined = [phaseText, messageText].filter(Boolean).join(' - ');
      if (combined) statusDiv.textContent = 'Status: ' + combined;
      if (data.message === 'cancel_requested') {
        scrapingActive = false;
        unlockScrapeControls();
        setSimplifiedStatus('ready');
        appendScrapeLog({ message: 'Cancel acknowledged', phase: data.phase });
      }
    }
    
    if (data.type === 'scrape_complete') {
      const skipped = data.skipped || 0;
      setSimplifiedStatus('done');
      progressBar.style.background = '#4caf50';
      // Ensure the progress bar shows completion
      progressBar.style.width = '100%';
      progressText.textContent = ' (100%)';
      scrapingActive = false;
      unlockScrapeControls();
      stopProcessMonitoring();
      stopProgressAutoRefresh();
      try { window.__dino_load_progress && window.__dino_load_progress(); } catch (_) {}
      appendScrapeLog({ message: `Scrape completed - skipped ${skipped}`, ...data, phase: 'complete' });
    }

    if (data.type === 'scrape_error') {
      setSimplifiedStatus('error');
      progressBar.style.background = '#e53935';
      scrapingActive = false;
      unlockScrapeControls();
      stopProcessMonitoring();
      stopProgressAutoRefresh();
      try { window.__dino_load_progress && window.__dino_load_progress(); } catch (_) {}
      appendScrapeLog({ message: data.message || 'Scrape error', ...data, phase: 'error' });
    }
  }
  // Expose handler globally so SSE callback can invoke it (avoids scope issues)
  try { window.__dino_updateScrapingStatus = updateScrapingStatus; } catch (_) {}
}

function initializeHistory(container) {
  const refreshBtn = container.querySelector('#refresh-history-btn');
  const exportBtn = container.querySelector('#export-history-btn');
  const clearBtn = container.querySelector('#clear-history-btn');
  const historyList = container.querySelector('#history-list');
  const toggleBtn = container.querySelector('#toggle-history-btn');
  const section = historyList.closest('.admin-section');

  refreshBtn.addEventListener('click', loadHistory);
  exportBtn.addEventListener('click', exportHistory);
  clearBtn.addEventListener('click', clearHistory);
  toggleBtn.addEventListener('click', () => {
    const controls = section.querySelector('.history-controls');
    const list = section.querySelector('.history-list');
    const hidden = controls.style.display === 'none';
    controls.style.display = hidden ? '' : 'none';
    list.style.display = hidden ? '' : 'none';
    toggleBtn.textContent = hidden ? 'Hide' : 'Show';
    if (hidden && !historyList.innerHTML.trim()) {
      loadHistory();
    }
  });

  function loadHistory() {
    historyList.innerHTML = '<div>Loading history...</div>';
    (async () => {
      try {
        const resp = await api.get('/scrape-history');
        const items = (resp.data && resp.data.history) || [];
        if (!items.length) {
          historyList.innerHTML = '<div class="small">No history yet.</div>';
          return;
        }
        const html = items.map(it => {
          const t = it.timestamp || '';
          const ts = t ? new Date(t).toLocaleString() : '';
          const type = it.type || 'unknown';
          const meta = [];
          if (type === 'scrape') {
            if (it.inserted !== undefined) meta.push(`inserted: ${it.inserted}`);
            if (it.skipped !== undefined) meta.push(`skipped: ${it.skipped}`);
            if (it.duration !== undefined) meta.push(`duration: ${it.duration.toFixed ? it.duration.toFixed(1) : it.duration}s`);
          } else if (type === 'import') {
            if (it.inserted !== undefined) meta.push(`inserted: ${it.inserted}`);
            if (it.skipped !== undefined) meta.push(`skipped: ${it.skipped}`);
          } else if (type === 'accuracy_report') {
            if (it.samples !== undefined) meta.push(`samples: ${it.samples}`);
            if (it.hits !== undefined) meta.push(`hits: ${it.hits}`);
            if (it.recall_at_5 !== undefined) meta.push(`R@5: ${(it.recall_at_5 * 100).toFixed ? (it.recall_at_5 * 100).toFixed(1) : it.recall_at_5}%`);
          }
          const metaStr = meta.join(' · ');
          return `
            <div class="history-item">
              <div class="history-item-header">
                <span class="history-type">${type}</span>
                <span class="history-time">${ts}</span>
              </div>
              <div class="history-item-body">${metaStr}</div>
            </div>
          `;
        }).join('');
        historyList.innerHTML = `<div class="history-items">${html}</div>`;
      } catch (e) {
        historyList.innerHTML = '<div class="error">Failed to load history</div>';
        console.error(e);
      }
    })();
  }

  function exportHistory() {
    (async () => {
      try {
        const resp = await api.get('/history/export');
        const blob = new Blob([JSON.stringify(resp.data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `dinosaurus_history_${new Date().toISOString().split('T')[0]}.json`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      } catch (e) {
        console.error('Export history error:', e);
        alert('Failed to export history');
      }
    })();
  }

  function clearHistory() {
    if (confirm('Are you sure you want to clear all history? This cannot be undone.')) {
      (async () => {
        try {
          await api.post('/history/clear', undefined, { method: 'DELETE' });
          loadHistory();
        } catch (e) {
          console.error('Clear history error:', e);
          alert('Failed to clear history');
        }
      })();
    }
  }

}

function initializeImportExport(container) {
  const importBtn = container.querySelector('#import-btn');
  const exportBtn = container.querySelector('#export-btn');
  const fileInput = container.querySelector('#import-file');
  const modeSelect = container.querySelector('#import-mode');
  const statusDiv = container.querySelector('#import-status-text');
  const progressBar = container.querySelector('#import-progress');
  const logDiv = container.querySelector('#import-log');
  let importInProgress = false;

  function setImportState(state, detail = '') {
    const stateText = {
      idle: 'Status: Ready to import/export',
      processing: 'Status: Processing...',
      success: 'Status: Done',
      failed: 'Status: Failed'
    };
    const base = stateText[state] || stateText.idle;
    statusDiv.textContent = detail ? `${base} ${detail}` : base;
    statusDiv.dataset.state = state;
  }

  setImportState('idle');

  importBtn.addEventListener('click', async () => {
    if (importInProgress) {
      return;
    }
    const file = fileInput.files[0];
    if (!file) {
      alert('Please select a JSON file to import');
      return;
    }

    const mode = modeSelect.value;
    let confirmText = '';
    
    if (mode === 'replace') {
      confirmText = prompt('Type "OVERWRITE" to confirm replacing all data:');
      if (confirmText !== 'OVERWRITE') {
        alert('Import cancelled');
        return;
      }
    }

    const formData = new FormData();
    formData.append('file', file);

    importInProgress = true;
    importBtn.disabled = true;
    importBtn.classList.add('loading');
    fileInput.disabled = true;
    modeSelect.disabled = true;
    setImportState('processing');
    progressBar.style.width = '0%';

    try {
      const response = await api.post(`/import?mode=${mode}${confirmText ? '&confirm=' + confirmText : ''}`, formData);
      setImportState('success', `Inserted: ${response.data.inserted}, Skipped: ${response.data.skipped}`);
      progressBar.style.width = '100%';
      fileInput.value = '';
    } catch (error) {
      const serverMessage = error?.response?.data?.error || error?.response?.data?.detail || '';
      setImportState('failed', serverMessage ? `(${serverMessage})` : '');
      console.error('Import error:', error);
    } finally {
      importInProgress = false;
      importBtn.disabled = false;
      importBtn.classList.remove('loading');
      fileInput.disabled = false;
      modeSelect.disabled = false;
    }
  });

  exportBtn.addEventListener('click', async () => {
    try {
      const response = await api.get('/export');
      const blob = new Blob([JSON.stringify(response.data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `dinosaurus_export_${new Date().toISOString().split('T')[0]}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      console.error('Export error:', error);
    }
  });

  function updateImportStatus(data) {
    if (data.progress !== undefined) {
      progressBar.style.width = data.progress + '%';
    }
    
    if (data.status) {
      if (data.status === 'processing') {
        setImportState('processing', data.message || '');
        importInProgress = true;
        importBtn.disabled = true;
        importBtn.classList.add('loading');
        fileInput.disabled = true;
        modeSelect.disabled = true;
      } else if (data.status === 'failed') {
        setImportState('failed', data.message || '');
        importInProgress = false;
        importBtn.disabled = false;
        importBtn.classList.remove('loading');
        fileInput.disabled = false;
        modeSelect.disabled = false;
      } else if (data.status === 'done' || data.status === 'completed') {
        setImportState('success', data.message || '');
        importInProgress = false;
        importBtn.disabled = false;
        importBtn.classList.remove('loading');
        fileInput.disabled = false;
        modeSelect.disabled = false;
        progressBar.style.width = '100%';
        fileInput.value = '';
      }
    } else if (data.message) {
      setImportState('processing', data.message);
    }
    
    if (data.inserted !== undefined || data.skipped !== undefined) {
      const logEntry = document.createElement('div');
      logEntry.textContent = `[${new Date().toLocaleTimeString()}] Imported: ${data.inserted || 0}, Skipped: ${data.skipped || 0}`;
      logDiv.appendChild(logEntry);
    }
  }
  // Expose handler globally so SSE callback can invoke it (avoids scope issues)
  try { window.__dino_updateImportStatus = updateImportStatus; } catch (_) {}
}

function initializeAnalytics(container) {
  const accuracyBtn = container.querySelector('#run-accuracy-btn');
  const statsBtn = container.querySelector('#system-stats-btn');
  const resultsDiv = container.querySelector('#analytics-results');

  accuracyBtn.addEventListener('click', async () => {
    try {
      const response = await api.get('/report/accuracy');
      const data = response.data;
      resultsDiv.innerHTML = `
        <div class="analytics-result">
          <h4>Accuracy Report</h4>
          <p>Samples: ${data.samples}</p>
          <p>Hits: ${data.hits}</p>
          <p>Recall@5: ${(data.recall_at_5 * 100).toFixed(1)}%</p>
        </div>
      `;
    } catch (error) {
      resultsDiv.innerHTML = '<div class="error">Error running accuracy report</div>';
      console.error('Accuracy report error:', error);
    }
  });

  statsBtn.addEventListener('click', async () => {
    try {
      const response = await api.get('/documents');
      const docCount = response.data.documents.length;
      resultsDiv.innerHTML = `
        <div class="analytics-result">
          <h4>System Statistics</h4>
          <p>Total Documents: ${docCount}</p>
          <p>Last Updated: ${new Date().toLocaleString()}</p>
        </div>
      `;
    } catch (error) {
      resultsDiv.innerHTML = '<div class="error">Error loading system statistics</div>';
      console.error('Stats error:', error);
    }
  });
}

function initializeProgress(container) {
  const refreshBtn = container.querySelector('#refresh-progress-btn');
  const resumeBtn = container.querySelector('#resume-scraping-btn');
  const successfulScrapes = container.querySelector('#successful-scrapes');
  const failedScrapes = container.querySelector('#failed-scrapes');
  const totalDiscovered = container.querySelector('#total-discovered');
  const unvisitedLinks = container.querySelector('#unvisited-links');

  if (!refreshBtn || !resumeBtn) return;

  refreshBtn.addEventListener('click', () => {
    loadProgress().catch(error => {
      if (error.response && error.response.status === 401) {
        console.log('Please log in to refresh progress');
      }
    });
  });
  resumeBtn.addEventListener('click', resumeScraping);

  function loadProgress() {
    return (async () => {
      try {
        const resp = await api.get('/scraping/progress');
        const data = resp.data;
        
        successfulScrapes.textContent = data.successful_scrapes || 0;
        failedScrapes.textContent = data.failed_scrapes || 0;
        totalDiscovered.textContent = data.total_discovered || 0;
        unvisitedLinks.textContent = data.unvisited_links || 0;
      } catch (e) {
        console.error('Error loading progress:', e);
        // Don't show error if it's just an authentication issue
        if (e.response && e.response.status === 401) {
          console.log('Progress loading skipped - not authenticated');
          // Set placeholder values when not authenticated
          successfulScrapes.textContent = '-';
          failedScrapes.textContent = '-';
          totalDiscovered.textContent = '-';
          unvisitedLinks.textContent = '-';
        } else {
          // Set default values on other errors
          successfulScrapes.textContent = 0;
          failedScrapes.textContent = 0;
          totalDiscovered.textContent = 0;
          unvisitedLinks.textContent = 0;
        }
        throw e; // Re-throw to allow caller to handle
      }
    })();
  }
  // Expose loader globally so scraping module can trigger refreshes
  try { window.__dino_load_progress = () => { loadProgress().catch(() => {}); }; } catch (_) {}

  function resumeScraping() {
    (async () => {
      try {
        const resp = await api.post('/scraping/resume');
        const data = resp.data;
        
        if (data.total > 0) {
          // Start scraping with resume mode
          const startBtn = container.querySelector('#start-scrape-btn');
          const resumeCheckbox = container.querySelector('#scrape-resume');
          
          resumeCheckbox.checked = true;
          startBtn.click();
          // Ensure an immediate progress refresh
          try { window.__dino_load_progress && window.__dino_load_progress(); } catch (_) {}
        } else {
          alert('No unvisited links found to resume from');
        }
      } catch (e) {
        console.error('Error resuming scraping:', e);
        alert('Error resuming scraping');
      }
    })();
  }

  // Load initial progress only if authenticated
  const token = localStorage.getItem('dino_admin_token');
  if (token) {
    // Verify token is still valid before loading progress
    loadProgress().catch(error => {
      if (error.response && error.response.status === 401) {
        // Token is invalid, remove it and don't show error
        localStorage.removeItem('dino_admin_token');
        console.log('Admin token expired, please log in again');
      }
    });
  }
}

function initializeSuggestions(container) {
  const uploadBtn = container.querySelector('#upload-seed-btn');
  const rebuildBtn = container.querySelector('#rebuild-suggestions-btn');
  const seedInput = container.querySelector('#seed-file');
  const statusDiv = container.querySelector('#suggestions-status');

  if (!uploadBtn || !rebuildBtn) return;

  uploadBtn.addEventListener('click', async () => {
    const file = seedInput.files[0];
    if (!file) {
      alert('Select a CSV file with a column named "phrase"');
      return;
    }
    const formData = new FormData();
    formData.append('file', file);
    try {
      const resp = await api.post('/suggestions/seed', formData);
      statusDiv.textContent = `Seed uploaded. Inserted: ${resp.data.inserted}, Total: ${resp.data.total}`;
    } catch (e) {
      statusDiv.textContent = 'Error uploading seed';
      console.error(e);
    }
  });

  rebuildBtn.addEventListener('click', async () => {
    try {
      await api.post('/suggestions/rebuild');
      statusDiv.textContent = 'Suggestions rebuilt successfully';
    } catch (e) {
      statusDiv.textContent = 'Error rebuilding suggestions';
      console.error(e);
    }
  });
}
