// About Page Renderer
export function renderAboutPage(container) {
  container.innerHTML = `
    <div class="about-page">
      <div class="about-hero">
        <div class="about-logo">
          <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/logo_aurieu.png" alt="DataSaurs Logo" class="about-logo-img" />

          <h1 class="about-title">About DataSaurs</h1>
          <p class="about-description">
            Roar into discovery with a search engine built for curious minds and ancient mysteries.
          </p>
        </div>
      </div>

      <!-- Mission Section -->
      <div class="mission-section">
        <div class="mission-card">
          <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749190/tyrannosaurus-rex_zjt9wr.png" alt="Tyrannosaurus Rex" class="mission-icon" />
          <div class="mission-content">
            <h2 class="mission-title">Mission</h2>
            <p>
              At DataSaurs, we believe that curiosity should feel like a discovery. Inspired by the thrill of unearthing ancient fossils, we've reimagined web search as a journey through time and knowledge.
            </p>
            <p>
              By blending modern search technology with the wonder of the prehistoric world, we create an experience that’s not just informative but adventurous, playful, and deeply engaging. Whether you're hunting for facts or exploring new ideas, DataSaurs makes every query feel like a step into the past with tools built for the future.
            </p>
          </div>
        </div>
      </div>

      <!-- Tech Stack Section -->
      <div class="tech-section">
        <div class="tech-card">
          <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749176/bone_bxkugs.png" alt="Bone Icon" class="tech-icon" />
          <div class="tech-content">
            <h2 class="tech-title">Tech Stack</h2>
            <div class="tech-grid">
              <div class="tech-item">
                <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749184/python_spmwbq.png" alt="Python" class="tech-logo" />
                <h3>Python</h3>
                <p>Backend Framework</p>
              </div>
              <div class="tech-item">
                <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/html_sdlp4l.png" alt="HTML" class="tech-logo" />
                <h3>Html</h3>
                <p>Frontend Framework</p>
              </div>
              <div class="tech-item">
                <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749176/css_uw8vkj.png" alt="CSS" class="tech-logo" />
                <h3>Css</h3>
                <p>Styling System</p>
              </div>
              <div class="tech-item">
                <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/js_sctujj.png" alt="JavaScript" class="tech-logo" />
                <h3>JavaScript</h3>
                <p>Frontend Framework</p>
              </div>
              <div class="tech-item">
                <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749201/flask_gr8twd.png" alt="Flask" class="tech-logo" />
                <h3>Flask</h3>
                <p>Backend Runtime</p>
              </div>
              <div class="tech-item">
                <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749202/mongodb_iwk7en.png" alt="Mongo DB Compass" class="tech-logo" />
                <h3>Mongo DB Compass</h3>
                <p>Database</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>


    <!-- Crew Section -->
    <div class="crew-section">
      <div class="crew-card">
        <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749191/workers_jz5qxg.png" alt="crew icon" class="crew-icon">
        <div class="crew-content">
          <h2 class="crew-title">The DataSaurs Crew</h2>
          <div class="crew-grid">
    <!-- Member 1 -->
    <div class="member">
      <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749183/paul_in8xdi.png" alt="Paul Concepcion">
      <h3>PAUL CONCEPCION</h3>
      <span class="role">Classifier</span>
      <p>builds and evaluates models that categorize queries or documents to improve filtering and relevance.</p>
      <!-- Social Links -->
      <div class="member-socials">
        <a href="https://github.com/ConcepcionPaul" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/github_sdvwrh.png" alt="GitHub"></a>
        <a href="https://linkedin.com/in/paul" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/linkedin_rwh7eq.png" alt="LinkedIn"></a>
        <a href="mailto:paul28concepcion@gmail.com"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749176/email_gdao3v.png" alt="Email"></a>
      </div>
    </div>

    <!-- Member 2 -->
    <div class="member">
      <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749184/serg_gpewtf.png" alt="Serg Aparri">
      <h3>SERG APARRI</h3>
      <span class="role">Frontend / API & Testing</span>
      <p>Designs and develops the search interface, creates layouts and prototypes in Figma, and conducts testing.</p>
      <div class="member-socials">
        <a href="https://github.com/sergaparri" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/github_sdvwrh.png" alt="GitHub"></a>
        <a href="https://www.linkedin.com/in/serg-michael-aparri-043a14316/" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/linkedin_rwh7eq.png" alt="LinkedIn"></a>
        <a href="mailto:sergaparri@email.com"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749176/email_gdao3v.png" alt="Email"></a>
      </div>
    </div>

    <!-- Member 3 -->
    <div class="member">
      <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/christian_ce0m09.png" alt="Christian Caingcoy">
      <h3>CHRISTIAN CAINGCOY</h3>
      <span class="role">Pre-processing Engineer</span>
      <p>Handles data scraping and prepares text by applying tokenization, 
        generating n-grams, and removing stop words to clean and structure input for analysis.</p>
      <div class="member-socials">
        <a href="https://github.com/CTCaingcoy" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/github_sdvwrh.png" alt="GitHub"></a>
        <a href="https://linkedin.com/in/christian" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/linkedin_rwh7eq.png" alt="LinkedIn"></a>
        <a href="mailto:Christian.tomaclas22@gmail.com"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749176/email_gdao3v.png" alt="Email"></a>
      </div>
    </div>

    <!-- Member 4 -->
    <div class="member">
      <img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/frederico_aa1h8m.jpg" alt="Frederico Castro">
      <h3>FREDDERICO CASTRO</h3>
      <span class="role">Representation Eng and Project leader</span>
      <p>transforms documents into weighted vectors using TF-IDF and manages the vector store for efficient retrieval.</p>
      <div class="member-socials">
        <a href="https://github.com/Fcstro" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749177/github_sdvwrh.png" alt="GitHub"></a>
        <a href="https://linkedin.com/in/frederico" target="_blank"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749178/linkedin_rwh7eq.png" alt="LinkedIn"></a>
        <a href="mailto:ycongtv@gmail.com"><img src="https://res.cloudinary.com/dy5u1ccgi/image/upload/v1759749176/email_gdao3v.png" alt="Email"></a>
      </div>
          </div>
        </div>
      </div>
    </div>



  `;
}
