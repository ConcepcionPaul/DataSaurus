import { renderAdminPanel } from '../components/AdminPanel.js';
import api from '../core/api.js';

export function renderAdminPage(container) {
  container.innerHTML = `
    <div class="admin-page">
      <div class="admin-container" id="admin-container"></div>
    </div>
  `;

  const adminContainer = container.querySelector('#admin-container');
  renderAdminPanel(adminContainer);
}

export async function scrapeData({
  maxPages,
  maxDepth,
  concurrency,
  timeout,
  retries,
  ignoreExisting,
}) {
  const token = localStorage.getItem('dino_admin_token');
  if (!token) {
    console.error('Admin token is missing');
    return;
  }

  try {
    await api.post('/scrape', {
      max_pages: maxPages,
      max_depth: maxDepth,
      concurrency: concurrency,
      timeout: timeout,
      retries: retries,
      ignore_existing: ignoreExisting,
    });
    console.log('Scraping started successfully');
  } catch (error) {
    console.error('Scrape error:', error);
  }
}
