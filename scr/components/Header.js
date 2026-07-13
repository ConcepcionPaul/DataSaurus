export function renderHeader(container, currentPage, searchQuery = '') {
  container.innerHTML = `
    <header class="header">
      <div class="header-content">
        <!-- Logo -->
        <div class="logo">
          <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/logo_aurieu.png" alt="DataSaurs Logo" class="logo-img" />
        </div>

        <!-- Search -->
        <div class="header-search">
          <div class="search-input-group">
            <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749184/search-icon_l8mvyz.png" alt="Search" class="search-icon" />
            <input 
              type="text" 
              id="header-search-input" 
              class="search-input" 
              placeholder="search..."
              autocomplete="off"
            >
          </div>
        </div>

        <!-- Navigation -->
        <nav class="main-nav">
          <a href="#/search" class="nav-link ${currentPage === 'search' ? 'active' : ''}">
            Search
          </a>

          <!-- Settings Dropdown -->
          <div class="nav-dropdown">
            <button class="nav-link dropdown-toggle">⚙ Settings</button>
            <div class="dropdown-menu">
              <a href="#/admin" class="dropdown-item ${currentPage === 'admin' ? 'active' : ''}">
                Admin
              </a>
              <a href="#/about" class="dropdown-item ${currentPage === 'about' ? 'active' : ''}">
                About
              </a>
            </div>
          </div>
        </nav>

        <!-- Theme Chooser -->
        <div class="theme-selector">
          <button class="theme-btn" data-theme="jungle" title="Jurassic Jungle">🌴</button>
          <button class="theme-btn" data-theme="desert" title="Fossil Desert">🏜️</button>
          <button class="theme-btn" data-theme="volcano" title="Volcanic Wasteland">🌋</button>
        </div>
      </div>
    </header>
  `;

  // Navigation click handlers
  const navLinks = container.querySelectorAll('.nav-link');
  navLinks.forEach(link => {
    if (link.classList.contains('dropdown-toggle')) {
      return;
    }
    link.addEventListener('click', (e) => {
      e.preventDefault();
      const href = link.getAttribute('href');
      if (href) {
        window.location.hash = href;
      }
    });
  });

  // Search functionality
  const headerSearchInput = container.querySelector('#header-search-input');
  const headerSearchBtn = container.querySelector('#header-search-btn');

  const performHeaderSearch = () => {
    const query = headerSearchInput.value.trim();
    if (query) {
      window.location.hash = `#/search?q=${encodeURIComponent(query)}`;
    }
  };

  if (headerSearchBtn) {
    headerSearchBtn.addEventListener('click', performHeaderSearch);
  }

  if (headerSearchInput) {
    if (typeof searchQuery === 'string') {
      headerSearchInput.value = searchQuery;
    }
    headerSearchInput.addEventListener('input', () => {
      const updateEvent = new CustomEvent('headerSearchUpdate', {
        detail: { value: headerSearchInput.value }
      });
      window.dispatchEvent(updateEvent);
    });
    headerSearchInput.addEventListener('keypress', (e) => {
      if (e.key === 'Enter') {
        performHeaderSearch();
      }
    });
  }

  // Theme chooser functionality
  const themeButtons = container.querySelectorAll('.theme-btn');

  const applyTheme = (theme) => {
    document.body.setAttribute("data-theme", theme);
    localStorage.setItem("dino_theme", theme);

    // Highlight active
    themeButtons.forEach(btn => {
      btn.classList.toggle("active", btn.dataset.theme === theme);
    });
  };

  // Restore saved theme
  const savedTheme = localStorage.getItem("dino_theme");
  if (savedTheme) {
    applyTheme(savedTheme);
  } else {
    applyTheme("jungle"); // default
  }

  // Handle theme button clicks
  themeButtons.forEach(btn => {
    btn.addEventListener("click", () => {
      applyTheme(btn.dataset.theme);
    });
  });

  // Settings dropdown toggle behaviour
  const dropdown = container.querySelector('.nav-dropdown');
  const dropdownToggle = container.querySelector('.dropdown-toggle');
  const dropdownMenu = container.querySelector('.dropdown-menu');

  if (window.__headerDropdownOutsideHandler) {
    document.removeEventListener('click', window.__headerDropdownOutsideHandler);
  }
  if (window.__headerDropdownEscapeHandler) {
    document.removeEventListener('keydown', window.__headerDropdownEscapeHandler);
  }

  if (dropdown && dropdownToggle && dropdownMenu) {
    const closeDropdown = () => {
      dropdown.classList.remove('open');
      dropdownToggle.setAttribute('aria-expanded', 'false');
    };

    dropdownToggle.setAttribute('aria-haspopup', 'true');
    dropdownToggle.setAttribute('aria-expanded', 'false');

    dropdownToggle.addEventListener('click', (event) => {
      event.preventDefault();
      event.stopPropagation();
      const isOpen = dropdown.classList.toggle('open');
      dropdownToggle.setAttribute('aria-expanded', String(isOpen));
      if (isOpen) {
        const firstInteractive = dropdownMenu.querySelector('a, button');
        if (firstInteractive && typeof firstInteractive.focus === 'function') {
          firstInteractive.focus();
        }
      }
    });

    dropdownToggle.addEventListener('keydown', (event) => {
      if (event.key === ' ' || event.key === 'Enter') {
        event.preventDefault();
        dropdownToggle.click();
      }
      if (event.key === 'Escape') {
        closeDropdown();
      }
    });

    window.__headerDropdownOutsideHandler = (event) => {
      if (!dropdown.contains(event.target)) {
        closeDropdown();
      }
    };
    document.addEventListener('click', window.__headerDropdownOutsideHandler);

    window.__headerDropdownEscapeHandler = (event) => {
      if (event.key === 'Escape') {
        closeDropdown();
      }
    };
    document.addEventListener('keydown', window.__headerDropdownEscapeHandler);

    dropdownMenu.addEventListener('click', (event) => {
      event.stopPropagation();
      closeDropdown();
    });
  }
}
