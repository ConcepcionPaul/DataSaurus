import os
from typing import Optional
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # backend/
ROOT_DIR = os.path.dirname(BASE_DIR)  # project root
DOTENV_PATH = os.path.join(ROOT_DIR, ".env")
loaded = load_dotenv(DOTENV_PATH)  # force load from root

def _get_env(name: str, default: Optional[str] = None, required: bool = False) -> str:
    value = os.getenv(name, default if default is not None else None)
    if required and (value is None or str(value).strip() == ""):
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value  # type: ignore[return-value]

# Required secrets / connection settings must be supplied via .env or environment
MONGO_URI = _get_env("MONGO_URI", required=True)
DB_NAME = _get_env("DB_NAME", required=True)
ADMIN_USERNAME = _get_env("ADMIN_USERNAME", required=True)
ADMIN_PASSWORD = _get_env("ADMIN_PASSWORD", required=True)

# Optional collections with sensible defaults (can be overridden in .env)
DOC_COLLECTION = _get_env("DOC_COLLECTION", "documents")
SCRAPE_LOG_COLLECTION = _get_env("SCRAPE_LOG_COLLECTION", "scrape_logs")
HISTORY_COLLECTION = _get_env("HISTORY_COLLECTION", "history")
AUDIT_COLLECTION = _get_env("AUDIT_COLLECTION", "audit_log")
SEARCH_QUERIES_COLLECTION = _get_env("SEARCH_QUERIES_COLLECTION", "search_queries")
SUGGESTIONS_SEED_COLLECTION = _get_env("SUGGESTIONS_SEED_COLLECTION", "suggestions_seed")
DISCOVERED_LINKS_COLLECTION = _get_env("DISCOVERED_LINKS_COLLECTION", "discovered_links")
SCRAPING_PROGRESS_COLLECTION = _get_env("SCRAPING_PROGRESS_COLLECTION", "scraping_progress")

DEFAULT_SOURCES = [
    "https://www.livescience.com/topic/dinosaurs",
    "https://naturalhistory.si.edu/research/paleobiology/fossil-records",
    "https://www.britannica.com/science/dinosaur",
    "https://dinopedia.fandom.com/wiki/Main_Page",
    "https://www.nhm.ac.uk/discover/dinosaurs.html",
    "https://www.pbs.org/wgbh/nova/dinosaurs/",
    "https://www.sciencedaily.com/news/fossils_ruins/dinosaurs/",
    "https://en.wikipedia.org/wiki/Portal:Dinosaurs",
    "https://press.uchicago.edu/ucp/books/book/chicago/T/bo54144300.html"
]

ALLOWED_DOMAINS = [
    "wikipedia.org", "livescience.com", "si.edu", "britannica.com",
    "fandom.com", "nhm.ac.uk", "pbs.org", "sciencedaily.com",
    "uchicago.edu", "nature.com", "sciencedirect.com", "springer.com"
]

# URLs containing any of these keywords are considered dinosaur-related and allowed
def load_allowed_keywords():
    path = os.path.join(os.path.dirname(__file__), 'data', 'allowed_keywords.csv')
    out = []
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                w = line.strip().lower()
                if w and not w.startswith('#'):
                    out.append(w)
    return out

ALLOWED_KEYWORDS = load_allowed_keywords()

FOLLOW_KEYWORD_CONNECTED = True
SCRAPER_CONCURRENCY = 5
SCRAPER_TIMEOUT_SECS = 12
SCRAPER_RETRIES = 2

# Playwright configuration
PLAYWRIGHT_HEADLESS = True
PLAYWRIGHT_BROWSER = "chromium"  # chromium, firefox, webkit
PLAYWRIGHT_VIEWPORT = {"width": 1920, "height": 1080}
PLAYWRIGHT_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
PLAYWRIGHT_WAIT_FOR_LOAD = "networkidle"  # load, domcontentloaded, networkidle
PLAYWRIGHT_SCREENSHOT = False  # Enable to take screenshots for debugging
PLAYWRIGHT_USE_CHROME = True  # Use regular Chrome instead of headless shell
