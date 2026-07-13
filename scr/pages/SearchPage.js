import { renderSearchBar } from '../components/SearchBar.js';
import { renderSearchResults } from '../components/SearchResults.js';
import api from '../core/api.js';

export function renderSearchPage(container, options = {}) {
  let currentTab = options.tab || 'all';
  const initialQuery = options.query || '';
  let currentQuery = initialQuery;
  const PAGE_SIZE = 10;
  let allResults = [];
  let currentPage = 1;
  let lastSuggestion = null;
  let lastSearchTime = null;

  container.innerHTML = `
    <div class="search-page">
      <div class="search-container" id="search-container"></div>
      <div class="results-container" id="results-container"></div>
    </div>
  `;

  const searchContainer = container.querySelector('#search-container');
  const resultsContainer = container.querySelector('#results-container');

  // Initialize search bar
  renderSearchBar(searchContainer, performSearch, handleTabChange, currentTab, initialQuery);

  // Keep main search bar in sync with header input
  if (window.__headerSearchSyncHandler) {
    window.removeEventListener('headerSearchUpdate', window.__headerSearchSyncHandler);
  }

  window.__headerSearchSyncHandler = (event) => {
    const searchInput = searchContainer.querySelector('#search-input');
    if (searchInput && event.detail && typeof event.detail.value === 'string') {
      const newValue = event.detail.value;
      const currentValue = searchInput.value;
      if (currentValue !== newValue) {
        searchInput.value = newValue;
        const inputEvent = new Event('input', { bubbles: true });
        searchInput.dispatchEvent(inputEvent);
      }
    }
  };

  window.addEventListener('headerSearchUpdate', window.__headerSearchSyncHandler);

  if (initialQuery) {
    performSearch(initialQuery, 1);
  }

  async function performSearch(query, page = 1) {
    if (!query.trim()) return;
    
    currentQuery = query;
    currentPage = 1; // reset to first page on new search
    resultsContainer.innerHTML = '<div class="loading">🔍 Searching...</div>';
    
    try {
      let response;
      // Fetch all results in one go (server ranks up to 1000); we'll paginate locally
      const searchParams = { query, page: 1, limit: 1000 };
      
      if (currentTab === 'news') {
        response = await api.post('/search/news', searchParams);
      } else if (currentTab === 'articles') {
        response = await api.post('/search/articles', searchParams);
      } else if (currentTab === 'images') {
        response = await api.post('/search/images', searchParams);
      } else {
        response = await api.post('/search', searchParams);
      }
      
      const data = response.data;
      allResults = Array.isArray(data.results) ? data.results : [];
      lastSuggestion = data.suggestion || null;
      lastSearchTime = data.search_time || null;
      
      renderCurrentPage();
    } catch (error) {
      console.error('Search error:', error);
      resultsContainer.innerHTML = `
        <div class="error">
          <h3>Search Error</h3>
          <p>There was an error performing your search. Please try again.</p>
        </div>
      `;
    }
  }

  function renderCurrentPage() {
    const totalResults = allResults.length;
    const totalPages = Math.max(1, Math.ceil(totalResults / PAGE_SIZE));
    if (currentPage > totalPages) currentPage = totalPages;
    const start = (currentPage - 1) * PAGE_SIZE;
    const pageResults = allResults.slice(start, start + PAGE_SIZE);
    const pagination = {
      page: currentPage,
      limit: PAGE_SIZE,
      total_results: totalResults,
      total_pages: totalPages,
      has_next: currentPage < totalPages,
      has_prev: currentPage > 1
    };
    renderSearchResults(
      resultsContainer,
      pageResults,
      currentQuery,
      lastSuggestion,
      pagination,
      lastSearchTime,
      { mode: currentTab }
    );
  }

  function handleTabChange(tabName) {
    currentTab = tabName;
    let url = new URL(window.location); // Change 'const' to 'let'
    url.hash = `#/search?tab=${tabName}`;
    history.replaceState(null, '', url);
    
    // Re-run search with current query if we have one
    if (currentQuery) {
      performSearch(currentQuery, 1); // Reset to page 1 when changing tabs
    } else {
      // Show appropriate empty state
      resultsContainer.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">
  <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759753381/animal-footprint_wthtft.png" 
       alt="Dinosaur Footprint" 
       class="footprint-gif">
</div>

          <h3>Search ${getTabDisplayName(tabName)}</h3>
          <p>Enter a search term to find ${getTabDisplayName(tabName).toLowerCase()}.</p>
        </div>
      `;
    }
  }

  function getTabDisplayName(tab) {
    switch (tab) {
      case 'news': return 'News';
      case 'articles': return 'Articles';
      case 'images': return 'Images';
      default: return 'All Results';
    }
  }

  // Show initial empty state
  resultsContainer.innerHTML = `
    <div class="empty-state">
      <div class="empty-icon">
  <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759753381/animal-footprint_wthtft.png" 
       alt="Dinosaur Footprint" 
       class="footprint-gif">
</div>
      <h3>Welcome to DataSaurus</h3>
      <p>Search for dinosaurs, fossils, paleontology, and more!</p>
      <div class="search-suggestions">
        <h4>Try searching for:</h4>
        <div class="suggestion-tags">
          <span class="suggestion-tag" data-query="tyrannosaurus rex">Tyrannosaurus Rex</span>
          <span class="suggestion-tag" data-query="fossils">Fossils</span>
          <span class="suggestion-tag" data-query="paleontology">Paleontology</span>
          <span class="suggestion-tag" data-query="cretaceous period">Cretaceous Period</span>
          <span class="suggestion-tag" data-query="dinosaur extinction">Dinosaur Extinction</span>
        </div>
      </div>
    </div>
  `;

  // Add click handlers for suggestion tags
  const suggestionTags = resultsContainer.querySelectorAll('.suggestion-tag');
  suggestionTags.forEach(tag => {
    tag.addEventListener('click', () => {
      const query = tag.dataset.query;
      const searchInput = document.querySelector('#search-input');
      if (searchInput) {
        searchInput.value = query;
        performSearch(query, 1); // Reset to page 1 for new searches
      }
    });
  });

  // Listen for pagination events
  window.addEventListener('searchPage', (event) => {
    const { page, query } = event.detail;
    if (page) {
      // If query changed externally, run a new search; otherwise, paginate locally
      if (query && query !== currentQuery) {
        performSearch(query, 1);
      } else {
        currentPage = page;
        renderCurrentPage();
      }
    }
  });
}
