import time, urllib.parse, concurrent.futures, logging, asyncio
import requests
import pymongo
import datetime
from backend.config import (
    ALLOWED_KEYWORDS, FOLLOW_KEYWORD_CONNECTED, SCRAPER_TIMEOUT_SECS, SCRAPER_RETRIES,
    PLAYWRIGHT_HEADLESS, PLAYWRIGHT_BROWSER, PLAYWRIGHT_VIEWPORT, 
    PLAYWRIGHT_USER_AGENT, PLAYWRIGHT_WAIT_FOR_LOAD, PLAYWRIGHT_SCREENSHOT, PLAYWRIGHT_USE_CHROME,
    MONGO_URI, DB_NAME, DISCOVERED_LINKS_COLLECTION, SCRAPING_PROGRESS_COLLECTION
)
from bs4 import BeautifulSoup

"""Logging is configured before optional imports so we can log import errors properly."""
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Try to import Playwright, fallback to requests if not available
try:
    from playwright.async_api import async_playwright, Browser, Page
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    # Logger is available now; emit a warning without breaking import
    logger.warning("Playwright not available, falling back to requests")

# Database connection for saving links
client = pymongo.MongoClient(MONGO_URI)
db = client[DB_NAME]
discovered_links_coll = db[DISCOVERED_LINKS_COLLECTION]
scraping_progress_coll = db[SCRAPING_PROGRESS_COLLECTION]

def save_discovered_links(links, source_url=None):
    """Save discovered links to database"""
    if not links:
        return
    
    timestamp = datetime.datetime.utcnow().isoformat() + "Z"
    link_docs = []
    
    for link in links:
        link_docs.append({
            'url': link,
            'source_url': source_url,
            'visited': False,
            'discovered_at': timestamp,
            'priority': 1  # Default priority
        })
    
    try:
        # Use upsert to avoid duplicates
        for doc in link_docs:
            discovered_links_coll.update_one(
                {'url': doc['url']}, 
                {'$setOnInsert': doc}, 
                upsert=True
            )
        logger.info(f"Saved {len(link_docs)} discovered links to database")
    except Exception as e:
        logger.error(f"Error saving discovered links: {e}")

def mark_link_visited(url, success=True):
    """Mark a link as visited in the database"""
    try:
        discovered_links_coll.update_one(
            {'url': url},
            {
                '$set': {
                    'visited': True,
                    'visited_at': datetime.datetime.utcnow().isoformat() + "Z",
                    'success': success
                }
            }
        )
    except Exception as e:
        logger.error(f"Error marking link as visited: {e}")

def get_unvisited_links(limit=100):
    """Get unvisited links from database"""
    try:
        links = list(
            discovered_links_coll.find(
                {'visited': False}, 
                {'url': 1, '_id': 0}
            ).limit(limit)
        )
        return [link['url'] for link in links]
    except Exception as e:
        logger.error(f"Error getting unvisited links: {e}")
        return []

def save_scraping_progress(progress_data):
    """Save current scraping progress"""
    try:
        progress_data['timestamp'] = datetime.datetime.utcnow().isoformat() + "Z"
        scraping_progress_coll.insert_one(progress_data)
    except Exception as e:
        logger.error(f"Error saving scraping progress: {e}")

async def fetch_with_playwright(page: Page, url: str, retries=SCRAPER_RETRIES, timeout=SCRAPER_TIMEOUT_SECS):
    """Fetch URL using Playwright with better error handling and JavaScript rendering"""
    for attempt in range(max(1, retries+1)):
        try:
            # Set timeout for the page
            page.set_default_timeout(timeout * 1000)
            
            # Navigate to the URL
            response = await page.goto(url, wait_until=PLAYWRIGHT_WAIT_FOR_LOAD)
            
            if response and response.status == 200:
                # Wait for content to load
                await page.wait_for_load_state(PLAYWRIGHT_WAIT_FOR_LOAD)
                
                # Take screenshot if enabled (for debugging)
                if PLAYWRIGHT_SCREENSHOT:
                    try:
                        await page.screenshot(path=f"debug_{int(time.time())}.png")
                    except Exception:
                        pass
                
                # Get the page content
                content = await page.content()
                return content
            elif response and response.status == 404:
                logger.warning(f"404 Not Found: {url}")
                return None
            elif response and response.status in [403, 429]:
                logger.warning(f"Access denied/rate limited ({response.status}): {url}")
                time.sleep(2)  # Wait before retry for rate limiting
            else:
                logger.warning(f"HTTP {response.status if response else 'unknown'}: {url}")
                
        except Exception as e:
            logger.warning(f"Error on attempt {attempt+1} for {url}: {e}")
            if attempt < retries:
                time.sleep(1 * (attempt + 1))  # Exponential backoff
    
    return None

def fetch_with_requests(url, retries=SCRAPER_RETRIES, timeout=SCRAPER_TIMEOUT_SECS):
    """Fallback fetch using requests"""
    headers = {
        "User-Agent": PLAYWRIGHT_USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1"
    }
    
    for attempt in range(max(1, retries+1)):
        try:
            r = requests.get(url, timeout=timeout, headers=headers, allow_redirects=True)
            if r.status_code == 200:
                return r.text
            elif r.status_code == 404:
                logger.warning(f"404 Not Found: {url}")
                return None
            elif r.status_code in [403, 429]:
                logger.warning(f"Access denied/rate limited ({r.status_code}): {url}")
                time.sleep(2)
            else:
                logger.warning(f"HTTP {r.status_code}: {url}")
        except requests.exceptions.Timeout:
            logger.warning(f"Timeout on attempt {attempt+1} for {url}")
        except requests.exceptions.ConnectionError:
            logger.warning(f"Connection error on attempt {attempt+1} for {url}")
        except requests.exceptions.RequestException as e:
            logger.warning(f"Request error on attempt {attempt+1} for {url}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error fetching {url}: {e}")
        
        if attempt < retries:
            time.sleep(1 * (attempt + 1))
    
    return None

def fetch(url, retries=SCRAPER_RETRIES, timeout=SCRAPER_TIMEOUT_SECS):
    """Fetch URL with Playwright or fallback to requests"""
    if not PLAYWRIGHT_AVAILABLE:
        logger.info("Using requests fallback for fetching")
        return fetch_with_requests(url, retries, timeout)
    
    try:
        async def _fetch():
            async with async_playwright() as p:
                # Launch browser with different options based on configuration
                browser_args = ['--no-sandbox', '--disable-dev-shm-usage']
                if PLAYWRIGHT_USE_CHROME:
                    # Use regular Chrome instead of headless shell
                    browser_args.extend(['--disable-gpu', '--disable-web-security'])
                
                browser = await getattr(p, PLAYWRIGHT_BROWSER).launch(
                    headless=PLAYWRIGHT_HEADLESS,
                    args=browser_args
                )
                
                try:
                    # Create context and page
                    context = await browser.new_context(
                        viewport=PLAYWRIGHT_VIEWPORT,
                        user_agent=PLAYWRIGHT_USER_AGENT
                    )
                    page = await context.new_page()
                    
                    # Fetch the URL
                    return await fetch_with_playwright(page, url, retries, timeout)
                finally:
                    await browser.close()
        
        # Run the async function
        return asyncio.run(_fetch())
    except Exception as e:
        logger.warning(f"Playwright failed, falling back to requests: {e}")
        return fetch_with_requests(url, retries, timeout)
def is_valid_url(url):
    """Check if URL is valid and should be crawled"""
    try:
        parsed = urllib.parse.urlparse(url)
        if not parsed.scheme or not parsed.netloc:
            return False
        
        # Skip non-HTTP(S) protocols
        if parsed.scheme not in ['http', 'https']:
            return False
            
        # Skip common file extensions that aren't web pages
        skip_extensions = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', 
                          '.zip', '.rar', '.tar', '.gz', '.mp3', '.mp4', '.avi', 
                          '.mov', '.wmv', '.flv', '.jpg', '.jpeg', '.png', '.gif', 
                          '.bmp', '.svg', '.ico', '.css', '.js', '.xml', '.json'}
        
        path_lower = parsed.path.lower()
        if any(path_lower.endswith(ext) for ext in skip_extensions):
            return False
            
        return True
    except:
        return False

def extract_links(html, base):
    """Extract and validate links from HTML"""
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        
        # Skip anchors, mailto, tel, etc.
        if (href.startswith("#") or 
            href.lower().startswith(("mailto:", "tel:", "javascript:", "data:"))):
            continue
            
        try:
            full_url = urllib.parse.urljoin(base, href)
            if is_valid_url(full_url):
                links.add(full_url)
        except:
            continue
            
    return links
def extract_first_image(html, base):
    try:
        soup=BeautifulSoup(html,"html.parser")
        # Prefer <meta property="og:image">
        m=soup.find('meta', attrs={'property':'og:image'}) or soup.find('meta', attrs={'name':'og:image'})
        if m and m.get('content'): return urllib.parse.urljoin(base, m.get('content'))
        # Fallback to first <img>
        img = soup.find('img', src=True)
        if img:
            return urllib.parse.urljoin(base, img.get('src'))
    except:
        pass
    return ""
def extract_text(html):
    soup=BeautifulSoup(html,"html.parser"); parts=[]
    for tag in soup.find_all(["h1","h2","h3","p"]):
        t=tag.get_text(separator=" ", strip=True)
        if t: parts.append(t)
    return " ".join(parts)[:16000]
def is_url_allowed(url, allowed_domains):
    """Check if URL is allowed based on domain and keyword rules"""
    try:
        parsed = urllib.parse.urlparse(url)
        url_lc = url.lower()
        
        # Check domain allowlist
        domain_allowed = any(domain in parsed.netloc for domain in allowed_domains)
        
        # Check keyword allowlist
        keyword_allowed = any(k in url_lc for k in ALLOWED_KEYWORDS)
        
        return domain_allowed or keyword_allowed
    except:
        return False

async def crawl_with_playwright(start_urls, allowed_domains, max_pages=50, max_depth=2, delay=0.5, progress_callback=None, cancel_flag=None, skip_urls=None, concurrency=5, resume=False, phase2_only=False):
    """
    Playwright-based crawler with browser reuse for better performance
    """
    visited = set()
    all_links = set()
    pages = []
    skip_urls = set(skip_urls or [])
    attempts = 0
    skipped_existing = 0
    failed_urls = set()
    
    # Log how many URLs we're skipping
    if skip_urls:
        logger.info(f"Skipping {len(skip_urls)} already scraped URLs")
    
    concurrency = max(1, min(concurrency, 5))  # Lower concurrency for Playwright
    
    logger.info(f"Starting Playwright crawl with {len(start_urls)} starting URLs, max_pages={max_pages}, concurrency={concurrency}")
    
    async with async_playwright() as p:
        # Launch browser once and reuse
        browser_args = ['--no-sandbox', '--disable-dev-shm-usage', '--disable-gpu']
        if PLAYWRIGHT_USE_CHROME:
            browser_args.extend(['--disable-web-security'])
        
        browser = await getattr(p, PLAYWRIGHT_BROWSER).launch(
            headless=PLAYWRIGHT_HEADLESS,
            args=browser_args
        )
        
        try:
            # Create browser context
            context = await browser.new_context(
                viewport=PLAYWRIGHT_VIEWPORT,
                user_agent=PLAYWRIGHT_USER_AGENT
            )
            
            if not phase2_only:
                # Phase 1: Collect all links from starting URLs
                if progress_callback:
                    progress_callback(0, 0, 0, "", "phase1_collecting_links")
                
                # When resuming, we want to discover links from unvisited URLs
                # When not resuming, we start with the provided start_urls
                if resume:
                    logger.info("Resume mode: Phase 1 will discover links from unvisited URLs")
                    link_collection_queue = [(url, 0) for url in start_urls]
                else:
                    link_collection_queue = [(url, 0) for url in start_urls]
                
                link_collection_visited = set()
                
                while link_collection_queue and len(link_collection_visited) < max_pages:
                    if cancel_flag and cancel_flag.get("cancel"):
                        break
                        
                    # Process batch for link collection
                    batch = []
                    while link_collection_queue and len(batch) < concurrency and len(link_collection_visited) + len(batch) < max_pages:
                        url, depth = link_collection_queue.pop(0)
                        if url in link_collection_visited or url in skip_urls:
                            continue
                        batch.append((url, depth))
                    
                    if not batch:
                        break
                        
                    # Filter allowed URLs and check for existing URLs
                    filtered_batch = []
                    for url, depth in batch:
                        if url in skip_urls:
                            # Skip already scraped URLs
                            skipped_existing += 1
                            link_collection_visited.add(url)
                            if progress_callback:
                                progress_callback(len(link_collection_visited), attempts, depth, url, "skipped_existing")
                        elif is_url_allowed(url, allowed_domains):
                            filtered_batch.append((url, depth))
                        else:
                            link_collection_visited.add(url)
                    
                    if not filtered_batch:
                        continue
                    
                    # Process batch with Playwright
                    tasks = []
                    for url, depth in filtered_batch:
                        task = process_url_for_links(context, url, depth, progress_callback, cancel_flag)
                        tasks.append(task)
                    
                    if tasks:
                        results = await asyncio.gather(*tasks, return_exceptions=True)
                        
                        for i, result in enumerate(results):
                            if isinstance(result, Exception):
                                logger.error(f"Error processing {filtered_batch[i][0]}: {result}")
                                failed_urls.add(filtered_batch[i][0])
                                link_collection_visited.add(filtered_batch[i][0])
                                continue
                                
                            url, depth, html, page_links = result
                            link_collection_visited.add(url)
                            attempts += 1
                            
                            if html is None:
                                failed_urls.add(url)
                                if progress_callback:
                                    progress_callback(len(link_collection_visited), attempts, depth, url, "failed")
                                continue
                            
                            all_links.update(page_links)
                            # Persist discovered links for progress stats
                            try:
                                save_discovered_links(page_links, source_url=url)
                            except Exception as _e:
                                logger.debug(f"save_discovered_links failed: {_e}")
                            
                            if progress_callback:
                                progress_callback(len(link_collection_visited), attempts, depth, url, f"collected_{len(page_links)}_links")
                            
                            # Add new links to queue if within depth limit
                            if depth < max_depth:
                                for link in page_links:
                                    if (link not in link_collection_visited and 
                                        link not in skip_urls and 
                                        len(link_collection_visited) + len(link_collection_queue) < max_pages):
                                        
                                        # Check if link should be followed
                                        should_follow = False
                                        if FOLLOW_KEYWORD_CONNECTED:
                                            link_lc = link.lower()
                                            if any(k in link_lc for k in ALLOWED_KEYWORDS):
                                                should_follow = True
                                        
                                        if not should_follow:
                                            try:
                                                link_parsed = urllib.parse.urlparse(link)
                                                if any(domain in link_parsed.netloc for domain in allowed_domains):
                                                    should_follow = True
                                            except:
                                                pass
                                        
                                        if should_follow:
                                            link_collection_queue.append((link, depth + 1))
                                    elif link in skip_urls:
                                        # Track skipped existing URLs
                                        skipped_existing += 1
                    
                    await asyncio.sleep(delay)
                
                logger.info(f"Phase 1 complete. Collected {len(all_links)} unique links from {len(link_collection_visited)} pages")
            
            # Phase 2: Visit collected links to extract content
            if progress_callback:
                progress_callback(0, attempts, 0, "", "phase2_extracting_content")
            
            # Filter links to visit based on allow rules
            links_to_visit = []
            
            if phase2_only:
                # Directly visit unvisited links from DB (bypass phase 1)
                seed_links = get_unvisited_links(max_pages)
                for link in seed_links:
                    if (link not in visited and 
                        link not in failed_urls and
                        (link not in skip_urls) and
                        is_url_allowed(link, allowed_domains) and
                        len(links_to_visit) < max_pages):
                        links_to_visit.append(link)
            elif resume:
                # In resume mode, prioritize newly discovered links for content extraction
                # but also include some of the original unvisited links that weren't processed in Phase 1
                logger.info("Resume mode: Phase 2 will extract content from newly discovered links")
                
                # First, add newly discovered links
                for link in all_links:
                    if (link not in visited and 
                        link not in failed_urls and
                        link not in skip_urls and
                        is_url_allowed(link, allowed_domains) and
                        len(links_to_visit) < max_pages):
                        links_to_visit.append(link)
                
                # Then, add some of the original unvisited links that weren't processed in Phase 1
                remaining_slots = max_pages - len(links_to_visit)
                if remaining_slots > 0:
                    for link in start_urls:
                        if (link not in visited and 
                            link not in failed_urls and
                            link not in skip_urls and
                            link not in links_to_visit and
                            is_url_allowed(link, allowed_domains) and
                            len(links_to_visit) < max_pages):
                            links_to_visit.append(link)
            else:
                # Normal mode: visit discovered links
                for link in all_links:
                    if link in skip_urls:
                        # Skip already scraped URLs
                        skipped_existing += 1
                        if progress_callback:
                            progress_callback(len(visited), attempts, 0, link, "skipped_existing")
                    elif (link not in visited and 
                        link not in failed_urls and
                        is_url_allowed(link, allowed_domains) and
                        len(links_to_visit) < max_pages):
                        links_to_visit.append(link)
            
            logger.info(f"Phase 2: Visiting {len(links_to_visit)} filtered links")
            
            # Visit links in batches
            for i in range(0, len(links_to_visit), concurrency):
                if cancel_flag and cancel_flag.get("cancel"):
                    break
                    
                batch = links_to_visit[i:i + concurrency]
                
                tasks = []
                for url in batch:
                    task = process_url_for_content(context, url, progress_callback, cancel_flag)
                    tasks.append(task)
                
                if tasks:
                    results = await asyncio.gather(*tasks, return_exceptions=True)
                    
                    for i, result in enumerate(results):
                        if isinstance(result, Exception):
                            logger.error(f"Error processing {batch[i]}: {result}")
                            visited.add(batch[i])
                            continue
                            
                        url, html = result
                        visited.add(url)
                        attempts += 1
                        
                        if html is None:
                            if progress_callback:
                                progress_callback(len(visited), attempts, 0, url, "failed")
                            continue
                        
                        # Extract content
                        text = extract_text(html)
                        img = extract_first_image(html, url)
                        
                        if text.strip():  # Only save pages with content
                            pages.append({
                                "url": url,
                                "content": text,
                                "links": [],
                                "depth": 0,
                                "image": img
                            })
                            # Mark link as successfully visited
                            mark_link_visited(url, success=True)
                        else:
                            # Mark link as visited but unsuccessful
                            mark_link_visited(url, success=False)
                        
                        if progress_callback:
                            progress_callback(len(visited), attempts, 0, url, "extracted_content")
                
                await asyncio.sleep(delay)
            
            logger.info(f"Playwright crawl complete. Visited {len(visited)} URLs, extracted {len(pages)} pages with content")
            
        finally:
            await browser.close()
    
    return {
        "visited": list(visited),
        "pages": pages,
        "attempts": attempts,
        "skipped_existing": skipped_existing,
        "failed_urls": list(failed_urls),
        "total_links_collected": len(all_links)
    }

async def process_url_for_links(context, url, depth, progress_callback, cancel_flag):
    """Process a URL to extract links"""
    page = await context.new_page()
    try:
        html = await fetch_with_playwright(page, url, SCRAPER_RETRIES, SCRAPER_TIMEOUT_SECS)
        if html:
            page_links = extract_links(html, url)
        else:
            page_links = []
        return (url, depth, html, page_links)
    finally:
        await page.close()

async def process_url_for_content(context, url, progress_callback, cancel_flag):
    """Process a URL to extract content"""
    page = await context.new_page()
    try:
        html = await fetch_with_playwright(page, url, SCRAPER_RETRIES, SCRAPER_TIMEOUT_SECS)
        return (url, html)
    finally:
        await page.close()

def crawl_with_requests(start_urls, allowed_domains, max_pages=50, max_depth=2, delay=0.5, progress_callback=None, cancel_flag=None, skip_urls=None, concurrency=5, resume=False, phase2_only=False):
    """Fallback crawl using requests (original implementation)"""
    visited = set()
    all_links = set()
    pages = []
    skip_urls = set(skip_urls or [])
    attempts = 0
    skipped_existing = 0
    failed_urls = set()
    
    # Log how many URLs we're skipping
    if skip_urls:
        logger.info(f"Skipping {len(skip_urls)} already scraped URLs")
    
    concurrency = max(1, min(concurrency, 10))
    
    logger.info(f"Starting requests-based crawl with {len(start_urls)} starting URLs, max_pages={max_pages}, concurrency={concurrency}")
    
    if not phase2_only:
        # Phase 1: Collect all links from starting URLs
        if progress_callback:
            progress_callback(0, 0, 0, "", "phase1_collecting_links")
        
        # When resuming, we want to discover links from unvisited URLs
        # When not resuming, we start with the provided start_urls
        if resume:
            logger.info("Resume mode: Phase 1 will discover links from unvisited URLs")
            link_collection_queue = [(url, 0) for url in start_urls]
        else:
            link_collection_queue = [(url, 0) for url in start_urls]
        
        link_collection_visited = set()
        
        while link_collection_queue and len(link_collection_visited) < max_pages:
            if cancel_flag and cancel_flag.get("cancel"):
                break
                
            # Process batch for link collection
            batch = []
            while link_collection_queue and len(batch) < concurrency and len(link_collection_visited) + len(batch) < max_pages:
                url, depth = link_collection_queue.pop(0)
                if url in link_collection_visited or url in skip_urls:
                    continue
                batch.append((url, depth))
            
            if not batch:
                break
                
            # Filter allowed URLs and check for existing URLs
            filtered_batch = []
            for url, depth in batch:
                if url in skip_urls:
                    # Skip already scraped URLs
                    skipped_existing += 1
                    link_collection_visited.add(url)
                    if progress_callback:
                        progress_callback(len(link_collection_visited), attempts, depth, url, "skipped_existing")
                elif is_url_allowed(url, allowed_domains):
                    filtered_batch.append((url, depth))
                else:
                    link_collection_visited.add(url)
            
            if not filtered_batch:
                continue
                
            # Fetch pages to collect links
            with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
                future_to_url = {executor.submit(fetch_with_requests, url): (url, depth) for url, depth in filtered_batch}
                
                for future in concurrent.futures.as_completed(future_to_url):
                    if cancel_flag and cancel_flag.get("cancel"):
                        break
                        
                    url, depth = future_to_url[future]
                    attempts += 1
                    
                    try:
                        html = future.result()
                        link_collection_visited.add(url)
                        
                        if html is None:
                            failed_urls.add(url)
                            if progress_callback:
                                progress_callback(len(link_collection_visited), attempts, depth, url, "failed")
                            continue
                        
                        # Extract links from this page
                        page_links = extract_links(html, url)
                        all_links.update(page_links)
                        
                        # Save discovered links to database
                        save_discovered_links(page_links, source_url=url)
                        
                        if progress_callback:
                            progress_callback(len(link_collection_visited), attempts, depth, url, f"collected_{len(page_links)}_links")
                        
                        # Add new links to queue if within depth limit
                        if depth < max_depth:
                            for link in page_links:
                                if (link not in link_collection_visited and 
                                    link not in skip_urls and 
                                    len(link_collection_visited) + len(link_collection_queue) < max_pages):
                                    
                                    # Check if link should be followed
                                    should_follow = False
                                    if FOLLOW_KEYWORD_CONNECTED:
                                        link_lc = link.lower()
                                        if any(k in link_lc for k in ALLOWED_KEYWORDS):
                                            should_follow = True
                                    
                                    if not should_follow:
                                        try:
                                            link_parsed = urllib.parse.urlparse(link)
                                            if any(domain in link_parsed.netloc for domain in allowed_domains):
                                                should_follow = True
                                        except:
                                            pass
                                    
                                    if should_follow:
                                        link_collection_queue.append((link, depth + 1))
                                elif link in skip_urls:
                                    # Track skipped existing URLs
                                    skipped_existing += 1
                    
                    except Exception as e:
                        logger.error(f"Error processing {url}: {e}")
                        failed_urls.add(url)
                        link_collection_visited.add(url)
            
            time.sleep(delay)
        
        logger.info(f"Phase 1 complete. Collected {len(all_links)} unique links from {len(link_collection_visited)} pages")
    
    # Phase 2: Visit collected links to extract content
    if progress_callback:
        progress_callback(0, attempts, 0, "", "phase2_extracting_content")
    
    # Filter links to visit based on allow rules
    links_to_visit = []
    
    if phase2_only:
        seed_links = get_unvisited_links(max_pages)
        for link in seed_links:
            if link in skip_urls:
                skipped_existing += 1
                if progress_callback:
                    progress_callback(len(visited), attempts, 0, link, "skipped_existing")
            elif (link not in visited and 
                link not in failed_urls and
                is_url_allowed(link, allowed_domains) and
                len(links_to_visit) < max_pages):
                links_to_visit.append(link)
    elif resume:
        # In resume mode, prioritize newly discovered links for content extraction
        # but also include some of the original unvisited links that weren't processed in Phase 1
        logger.info("Resume mode: Phase 2 will extract content from newly discovered links")
        
        # First, add newly discovered links
        for link in all_links:
            if (link not in visited and 
                link not in failed_urls and
                link not in skip_urls and
                is_url_allowed(link, allowed_domains) and
                len(links_to_visit) < max_pages):
                links_to_visit.append(link)
        
        # Then, add some of the original unvisited links that weren't processed in Phase 1
        remaining_slots = max_pages - len(links_to_visit)
        if remaining_slots > 0:
            for link in start_urls:
                if (link not in visited and 
                    link not in failed_urls and
                    link not in skip_urls and
                    link not in links_to_visit and
                    is_url_allowed(link, allowed_domains) and
                    len(links_to_visit) < max_pages):
                    links_to_visit.append(link)
    else:
        # Normal mode: visit discovered links
        for link in all_links:
            if link in skip_urls:
                # Skip already scraped URLs
                skipped_existing += 1
                if progress_callback:
                    progress_callback(len(visited), attempts, 0, link, "skipped_existing")
            elif (link not in visited and 
                link not in failed_urls and
                is_url_allowed(link, allowed_domains) and
                len(links_to_visit) < max_pages):
                links_to_visit.append(link)
    
    logger.info(f"Phase 2: Visiting {len(links_to_visit)} filtered links")
    
    # Visit links in batches
    for i in range(0, len(links_to_visit), concurrency):
        if cancel_flag and cancel_flag.get("cancel"):
            break
            
        batch = links_to_visit[i:i + concurrency]
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            future_to_url = {executor.submit(fetch_with_requests, url): url for url in batch}
            
            for future in concurrent.futures.as_completed(future_to_url):
                if cancel_flag and cancel_flag.get("cancel"):
                    break
                    
                url = future_to_url[future]
                attempts += 1
                
                try:
                    html = future.result()
                    visited.add(url)
                    
                    if html is None:
                        if progress_callback:
                            progress_callback(len(visited), attempts, 0, url, "failed")
                        continue
                    
                    # Extract content
                    text = extract_text(html)
                    img = extract_first_image(html, url)
                    
                    if text.strip():
                        pages.append({
                            "url": url,
                            "content": text,
                            "links": [],
                            "depth": 0,
                            "image": img
                        })
                    
                    if progress_callback:
                        progress_callback(len(visited), attempts, 0, url, "extracted_content")
                
                except Exception as e:
                    logger.error(f"Error extracting content from {url}: {e}")
                    visited.add(url)
        
        time.sleep(delay)
    
    logger.info(f"Requests crawl complete. Visited {len(visited)} URLs, extracted {len(pages)} pages with content")
    
    return {
        "visited": list(visited),
        "pages": pages,
        "attempts": attempts,
        "skipped_existing": skipped_existing,
        "failed_urls": list(failed_urls),
        "total_links_collected": len(all_links)
    }

def crawl(start_urls, allowed_domains, max_pages=50, max_depth=2, delay=0.5, progress_callback=None, cancel_flag=None, skip_urls=None, concurrency=5, resume=False, phase2_only=False):
    """Crawl with Playwright or fallback to requests, with resume functionality"""
    
    # Check if we should resume from unvisited links
    if resume:
        unvisited_links = get_unvisited_links(max_pages)
        if unvisited_links:
            logger.info(f"Resuming from {len(unvisited_links)} unvisited links")
            start_urls = unvisited_links
        else:
            logger.info("No unvisited links found, starting fresh")
    
    # Save initial progress
    save_scraping_progress({
        'status': 'starting',
        'start_urls': start_urls,
        'max_pages': max_pages,
        'resume_mode': resume
    })
    
    if not PLAYWRIGHT_AVAILABLE:
        logger.info("Using requests fallback for crawling")
        return crawl_with_requests(start_urls, allowed_domains, max_pages, max_depth, delay, progress_callback, cancel_flag, skip_urls, concurrency, resume, phase2_only)
    
    try:
        return asyncio.run(crawl_with_playwright(
            start_urls, allowed_domains, max_pages, max_depth, delay, 
            progress_callback, cancel_flag, skip_urls, concurrency, resume, phase2_only
        ))
    except Exception as e:
        logger.warning(f"Playwright crawl failed, falling back to requests: {e}")
        return crawl_with_requests(start_urls, allowed_domains, max_pages, max_depth, delay, progress_callback, cancel_flag, skip_urls, concurrency, resume, phase2_only)
