import { renderHeader } from './components/Header.js';
import { renderFooter } from './components/Footer.js';
import { renderSearchPage } from './pages/SearchPage.js';
import { renderAdminPage } from './pages/AdminPage.js';
import { renderAboutPage } from './pages/AboutPage.js';

// Get DOM elements
const header = document.getElementById('header');
const main = document.getElementById('main');
const footer = document.getElementById('footer');

function parseHash() {
  const h = (location.hash || '#/search');
  const frag = h.startsWith('#/') ? h.slice(2) : h.slice(1);
  const [path, query = ''] = frag.split('?');
  const params = new URLSearchParams(query);
  return { path: path || 'search', params };
}

function route() {
  const { path, params } = parseHash();
  const searchQuery = params.get('q') || '';

  // Update header with current page
  if (header) {
    renderHeader(header, path, searchQuery);
  }

  // Render main content based on route
  if (main) {
    if (path === 'search') {
      const tab = params.get('tab') || 'all';
      renderSearchPage(main, { tab, query: searchQuery });
    } else if (path === 'admin') {
      renderAdminPage(main);
    } else if (path === 'about') {
      renderAboutPage(main);
    } else {
      // Default to search page
      renderSearchPage(main, { tab: 'all', query: searchQuery });
    }
  }
  
  // Render footer
  if (footer) {
    renderFooter(footer);
  }
}

// Initialize the application
function init() {
  // Set default route if none exists
  if (!location.hash) {
    location.hash = '#/search?tab=all';
  }
  
  // Initial route
  route();
}

// Event listeners
window.addEventListener('hashchange', route);
window.addEventListener('load', init);

// Initialize immediately if DOM is already loaded
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}