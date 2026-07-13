export function renderFooter(container) {
  container.innerHTML = `
    <footer class="footer">
      <div class="footer-content">
        <div class="footer-section">
          <h4>About DataSaurs</h4>
          <p>A specialized search engine for dinosaur and paleontology information, built with modern web technologies.</p>
        </div>
        <div class="footer-section">
          <h4>Features</h4>
          <ul>
            <li>Advanced TF-IDF search</li>
            <li>Spell correction</li>
            <li>News & Image filtering</li>
            <li>Real-time scraping</li>
          </ul>
        </div>
        <div class="footer-section">
          <h4>Technology</h4>
          <ul>
            <li>Flask Backend</li>
            <li>MongoDB Database</li>
            <li>BeautifulSoup Scraping</li>
            <li>Vanilla JavaScript</li>
          </ul>
        </div>
      </div>
      <div class="footer-bottom">
        <p>&copy; 2025 DataSaurs. Built for educational purposes.</p>
      </div>
    </footer>
  `;
}
