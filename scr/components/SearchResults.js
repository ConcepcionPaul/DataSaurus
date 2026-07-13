export function renderSearchResults(container, results, query, suggestion = null, pagination = null, searchTime = null, options = {}) {
  const mode = options.mode || 'all';
  const isImageMode = mode === 'images';

  if (!results || results.length === 0) {
    container.innerHTML = `
      <div class="no-results">
        <div class="no-results-icon">🔍</div>
        <h3>No results found</h3>
        <p>Try different keywords or check your spelling.</p>
        ${suggestion ? `<p>Did you mean: <a href="#" class="suggestion-link">${suggestion}</a></p>` : ''}
      </div>
    `;
    
    // Handle suggestion click
    const suggestionLink = container.querySelector('.suggestion-link');
    if (suggestionLink) {
      suggestionLink.addEventListener('click', (e) => {
        e.preventDefault();
        // Trigger search with suggestion
        const searchInput = document.querySelector('#search-input');
        if (searchInput) {
          searchInput.value = suggestion;
          // Clear dropdowns if any
          const suggBox = document.querySelector('#search-suggestions');
          if (suggBox) suggBox.innerHTML = '';
          // Click the search button to perform search
          const searchBtn = document.querySelector('#search-btn');
          if (searchBtn) {
            searchBtn.click();
          } else {
            // Fallback: simulate Enter key
            searchInput.dispatchEvent(new KeyboardEvent('keypress', { key: 'Enter' }));
          }
        }
      });
    }
    return;
  }

  const buildHostname = (link) => {
    if (!link) return '';
    try {
      return new URL(link).hostname.replace(/^www\./, '');
    } catch (_) {
      return '';
    }
  };

  const regularResults = () => results.map(result => {
    const url = result.url || '';
    const hostname = buildHostname(url);
    const favicon = hostname ?
      `https://www.google.com/s2/favicons?domain=${hostname}&sz=32` : '';

    const score = result.score ? `Score: ${result.score.toFixed(3)}` : '';
    const image = result.image ? `<img src="${result.image}" alt="Preview" class="result-image">` : '';

    return `
      <div class="search-result">
        <div class="result-header">
          <div class="result-meta">
            ${favicon ? `<img class="favicon" src="${favicon}" alt="${hostname}">` : ''}
            <span class="domain">${hostname}</span>
            ${score ? `<span class="score">${score}</span>` : ''}
          </div>
        </div>
        <a class="result-title" href="${url}" target="_blank" rel="noopener noreferrer">
          ${result.title || url}
        </a>
        <div class="result-snippet">
          ${result.snippet || ''}
        </div>
        ${image}
      </div>
    `;
  }).join('');

  const imageResults = () => {
    return results.map(result => {
      const linkHref = result.url || result.image || '';
      const imgSrc = result.image || result.url || '';
      if (!imgSrc) return '';
      const hostname = buildHostname(result.url || imgSrc);
      const title = result.title || hostname || linkHref;

      return `
        <a class="image-card" href="${linkHref}" target="_blank" rel="noopener noreferrer">
          <div class="image-thumb">
            <img src="${imgSrc}" alt="${title}">
          </div>
          <div class="image-meta">
            <span class="image-title">${title}</span>
            ${hostname ? `<span class="image-domain">${hostname}</span>` : ''}
          </div>
        </a>
      `;
    }).join('');
  };

  const resultsMarkup = isImageMode
    ? `<div class="image-results">${imageResults()}</div>`
    : `<div class="results-list">${regularResults()}</div>`;

  // Build pagination controls
  let paginationHtml = '';
  if (pagination && pagination.total_pages > 1) {
    const { page, total_pages, has_prev, has_next } = pagination;
    
    paginationHtml = `
      <div class="pagination">
        <div class="pagination-info">
          Page ${page} of ${total_pages} (${pagination.total_results} total results)
          ${searchTime ? ` • Found in ${searchTime}s` : ''}
        </div>
        <div class="pagination-controls">
          <button class="pagination-btn ${!has_prev ? 'disabled' : ''}" 
                  ${!has_prev ? 'disabled' : ''} 
                  data-page="${page - 1}">
            ← Previous
          </button>
          <span class="pagination-pages">
            ${Array.from({length: Math.min(5, total_pages)}, (_, i) => {
              const pageNum = Math.max(1, Math.min(total_pages - 4, page - 2)) + i;
              if (pageNum > total_pages) return '';
              return `
                <button class="pagination-btn ${pageNum === page ? 'active' : ''}" 
                        data-page="${pageNum}">
                  ${pageNum}
                </button>
              `;
            }).join('')}
          </span>
          <button class="pagination-btn ${!has_next ? 'disabled' : ''}" 
                  ${!has_next ? 'disabled' : ''} 
                  data-page="${page + 1}">
            Next →
          </button>
        </div>
      </div>
    `;
  }

  container.innerHTML = `
    <div class="search-results">
      <div class="results-header">
        <h3>Search Results for "${query}"</h3>
        <p class="results-count">
          ${pagination ? `${pagination.total_results} result${pagination.total_results !== 1 ? 's' : ''} found` : `${results.length} result${results.length !== 1 ? 's' : ''} found`}
          ${searchTime ? ` • Found in ${searchTime}s` : ''}
        </p>
        ${suggestion ? `<p class="did-you-mean">Did you mean: <a href="#" class="suggestion-link">${suggestion}</a></p>` : ''}
      </div>
      ${resultsMarkup}
      ${paginationHtml}
    </div>
  `;

  // Handle suggestion click when results exist
  const suggestionLink = container.querySelector('.suggestion-link');
  if (suggestionLink) {
    suggestionLink.addEventListener('click', (e) => {
      e.preventDefault();
      const searchInput = document.querySelector('#search-input');
      if (searchInput) {
        searchInput.value = suggestion;
        const suggBox = document.querySelector('#search-suggestions');
        if (suggBox) suggBox.innerHTML = '';
        const searchBtn = document.querySelector('#search-btn');
        if (searchBtn) {
          searchBtn.click();
        } else {
          searchInput.dispatchEvent(new KeyboardEvent('keypress', { key: 'Enter' }));
        }
      }
    });
  }

  // Add pagination event listeners
  if (pagination && pagination.total_pages > 1) {
    const paginationBtns = container.querySelectorAll('.pagination-btn:not(.disabled)');
    paginationBtns.forEach(btn => {
      btn.addEventListener('click', () => {
        const page = parseInt(btn.dataset.page);
        if (page && page !== pagination.page) {
          // Trigger search with new page
          const searchEvent = new CustomEvent('searchPage', { 
            detail: { page, query } 
          });
          window.dispatchEvent(searchEvent);
        }
      });
    });
  }

  // Add click tracking for analytics (optional)
  const resultLinks = container.querySelectorAll('.result-title');
  resultLinks.forEach(link => {
    link.addEventListener('click', () => {
      // TODO: Track click analytics
      console.log('Result clicked:', link.href);
    });
  });
}
