export function renderSearchBar(container, onSearch, onTabChange, currentTab = 'all', initialQuery = '') {
  container.innerHTML = `
    <div class="search-section">
      <div class="search-container">
        <div class="search-input-group">
          <input 
            type="text" 
            id="search-input" 
            class="search-input" 
            placeholder="Search for dinosaurs, fossils, paleontology..."
            autocomplete="off"
          >
          <button id="search-btn" class="search-btn">
            <span class="search-icon">🔍</span>
            Search
          </button>
        </div>
        <div class="search-suggestions" id="search-suggestions"></div>
      </div>
      
      <div class="search-tabs">
        <button class="search-tab ${currentTab === 'all' ? 'active' : ''}" data-tab="all">
          🌐 All Results
        </button>
        <button class="search-tab ${currentTab === 'news' ? 'active' : ''}" data-tab="news">
          📰 News
        </button>
        <button class="search-tab ${currentTab === 'articles' ? 'active' : ''}" data-tab="articles">
          📄 Articles
        </button>
        <button class="search-tab ${currentTab === 'images' ? 'active' : ''}" data-tab="images">
          🖼️ Images
        </button>
      </div>
    </div>
  `;

  const searchInput = container.querySelector('#search-input');
  const searchBtn = container.querySelector('#search-btn');
  const searchTabs = container.querySelectorAll('.search-tab');
  const suggestions = container.querySelector('#search-suggestions');

  // Pre-fill with initial query if provided
  if (searchInput && typeof initialQuery === 'string') {
    searchInput.value = initialQuery;
  }

  // Search functionality
  const performSearch = () => {
    const query = searchInput.value.trim();
    if (query && onSearch) {
      onSearch(query);
    }
  };

  searchBtn.addEventListener('click', performSearch);
  searchInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
      performSearch();
    }
  });

  // Tab switching
  searchTabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const tabName = tab.dataset.tab;
      
      // Update active tab
      searchTabs.forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      
      if (onTabChange) {
        onTabChange(tabName);
      }
    });
  });

  // Search suggestions with debouncing
  let suggestionTimeout;
  searchInput.addEventListener('input', (e) => {
    const query = e.target.value.trim();
    
    // Clear previous timeout
    if (suggestionTimeout) {
      clearTimeout(suggestionTimeout);
    }
    
    if (query.length >= 2) {
      // Debounce the API call
      suggestionTimeout = setTimeout(() => {
        fetchSuggestions(query);
      }, 300);
    } else {
      suggestions.innerHTML = '';
    }
  });

  // Hide suggestions when clicking outside
  document.addEventListener('click', (e) => {
    if (!container.contains(e.target)) {
      suggestions.innerHTML = '';
    }
  });

  async function fetchSuggestions(query) {
    try {
      const response = await fetch(`/api/suggestions?q=${encodeURIComponent(query)}&limit=5`);
      const data = await response.json();
      
      if (data.suggestions && data.suggestions.length > 0) {
        displaySuggestions(data.suggestions, query);
      } else {
        suggestions.innerHTML = '';
      }
    } catch (error) {
      console.error('Error fetching suggestions:', error);
      suggestions.innerHTML = '';
    }
  }

  // Helpers for safe rendering
  function escapeHtml(str) {
    return (str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function escapeAttr(str) {
    return escapeHtml(str);
  }

  function escapeRegex(str) {
    return (str || '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  function highlight(text, query) {
    if (!query) return escapeHtml(text || '');
    const pattern = new RegExp(escapeRegex(query), 'gi');
    let lastIndex = 0;
    let result = '';
    let m;
    const src = String(text || '');
    while ((m = pattern.exec(src)) !== null) {
      result += escapeHtml(src.slice(lastIndex, m.index));
      result += '<strong>' + escapeHtml(m[0]) + '</strong>';
      lastIndex = m.index + m[0].length;
    }
    result += escapeHtml(src.slice(lastIndex));
    return result;
  }

  function displaySuggestions(suggestionsList, query) {
    const suggestionsHtml = suggestionsList.map(suggestion => {
      // Check if this is a "Did you mean" suggestion
      const isSpellCorrection = suggestion.startsWith('Did you mean:');
      
      if (isSpellCorrection) {
        // Extract the corrected query from "Did you mean: corrected_query"
        const correctedQuery = suggestion.replace('Did you mean: ', '');
        const correctedAttr = escapeAttr(correctedQuery);
        const suggestionText = escapeHtml(suggestion);
        return `
          <div class="suggestion-item spell-correction" data-suggestion="${correctedAttr}">
            <span class="suggestion-icon">✏️</span>
            <span class="suggestion-text">${suggestionText}</span>
          </div>
        `;
      } else {
        // Regular suggestion
        const highlightedSuggestion = highlight(suggestion, query);
        
        return `
          <div class="suggestion-item" data-suggestion="${escapeAttr(suggestion)}">
            <span class="suggestion-icon">🔍</span>
            <span class="suggestion-text">${highlightedSuggestion}</span>
          </div>
        `;
      }
    }).join('');

    suggestions.innerHTML = `
      <div class="suggestions-dropdown">
        ${suggestionsHtml}
      </div>
    `;

    // Add click handlers for suggestions
    const suggestionItems = suggestions.querySelectorAll('.suggestion-item');
    suggestionItems.forEach(item => {
      item.addEventListener('click', () => {
        const suggestion = item.dataset.suggestion;
        searchInput.value = suggestion;
        suggestions.innerHTML = '';
        performSearch();
      });
      
      // Add hover effects
      item.addEventListener('mouseenter', () => {
        item.classList.add('hovered');
      });
      
      item.addEventListener('mouseleave', () => {
        item.classList.remove('hovered');
      });
    });
  }

  // Focus search input on page load
  searchInput.focus();
}
