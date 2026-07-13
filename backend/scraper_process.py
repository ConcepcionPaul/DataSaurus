#!/usr/bin/env python3
"""
Standalone scraping process that runs independently from the main Flask application.
This allows scraping to run without blocking the search functionality.
"""

import sys
import os
import json
import time
import datetime
import signal
import pymongo
"""Ensure project root is on sys.path so 'backend' package imports work when
running this file as a standalone subprocess.
"""
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from backend.preprocessing.scraper import crawl
from backend.preprocessing.tokenizer import tokenize
from backend.representation.tfidf import TfidfIndex
from backend.core.sse import publish
from backend.config import (
    MONGO_URI, DB_NAME, DOC_COLLECTION, SCRAPE_LOG_COLLECTION,
    HISTORY_COLLECTION, DEFAULT_SOURCES, ALLOWED_DOMAINS,
    DISCOVERED_LINKS_COLLECTION
)

# Global flag for graceful shutdown
shutdown_requested = False
discovered_links_coll = None  # set in main()

def emit(event_type: str, data: dict):
    """Emit an event to stdout for the parent process to relay via SSE, and
    also try local in-process publish (harmless when running standalone).
    """
    try:
        payload = {"type": event_type, **(data or {})}
        # Line-prefixed marker so parent can detect and parse
        print("SSE " + json.dumps(payload), flush=True)
    except Exception:
        # Fallback: at least log something
        try:
            print(f"SSE {{'type': '{event_type}'}}", flush=True)
        except Exception:
            pass
    # Best-effort local publish (won't reach web clients across processes)
    try:
        publish(event_type, data or {})
    except Exception:
        pass

def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    global shutdown_requested
    shutdown_requested = True
    print("Shutdown signal received, stopping gracefully...")

def progress_callback(visited, attempts, depth, url, event, max_pages):
    """Progress callback for scraping updates"""
    # Normalize phase 1 progress to 0-40%
    progress_percent = int(min(visited, max_pages) * 40 / max(1, max_pages))
    
    # Handle different event types
    message = event
    if event == "skipped_existing":
        message = "skipped (already scraped)"
    
    # Gather live discovered-link counters if available
    totals = {}
    try:
        if discovered_links_coll is not None:
            totals = {
                "total_discovered": discovered_links_coll.count_documents({}),
                "unvisited": discovered_links_coll.count_documents({"visited": False}),
                "visited_links": discovered_links_coll.count_documents({"visited": True}),
            }
    except Exception:
        totals = {}

    # Emit progress for parent process to relay
    emit("scrape", {
        "progress": progress_percent,
        "visited": visited,
        "depth": depth,
        "url": url,
        "message": message,
        "phase": "collecting_links",
        **totals
    })

def main():
    """Main scraping process function"""
    global shutdown_requested
    
    # Set up signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    # Parse command line arguments
    if len(sys.argv) < 2:
        print("Error: No configuration provided")
        sys.exit(1)
    
    try:
        config = json.loads(sys.argv[1])
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON configuration: {e}")
        sys.exit(1)
    
    # Extract configuration
    sources = config.get('sources', DEFAULT_SOURCES)
    allowed_domains = config.get('allowed_domains', ALLOWED_DOMAINS)
    max_pages = int(config.get('max_pages', 50))
    max_depth = int(config.get('max_depth', 2))
    concurrency = int(config.get('concurrency', 5))
    timeout = int(config.get('timeout', 12))
    retries = int(config.get('retries', 2))
    ignore_existing = bool(config.get('ignore_existing', False))
    resume = bool(config.get('resume', False))
    phase2_only = bool(config.get('phase2_only', False))
    
    print(f"Starting scraping process with config: {config}")
    
    # Database connections
    client = pymongo.MongoClient(MONGO_URI)
    db = client[DB_NAME]
    coll = db[DOC_COLLECTION]
    scrape_logs = db[SCRAPE_LOG_COLLECTION]
    history_coll = db[HISTORY_COLLECTION]
    global discovered_links_coll
    discovered_links_coll = db[DISCOVERED_LINKS_COLLECTION]
    
    start_time = time.time()
    inserted = 0
    
    try:
        # Emit start event
        emit("scrape", {"progress": 0, "message": "starting", "phase": "starting"})
        
        # Preload existing URLs to skip
        if ignore_existing:
            existing_urls = set()
        else:
            existing_urls = set(
                doc.get('url') for doc in coll.find({}, {'url': 1})
            )
        
        # Create cancel flag for this process
        cancel_flag = {"cancel": False}
        
        # Start crawling with progress callback
        crawl_result = crawl(
            sources, allowed_domains,
            max_pages=max_pages,
            max_depth=max_depth,
            delay=0.5,
            progress_callback=lambda visited, attempts, depth, url, event: 
                progress_callback(visited, attempts, depth, url, event, max_pages),
            cancel_flag=cancel_flag,
            skip_urls=existing_urls,
            concurrency=concurrency,
            resume=resume,
            phase2_only=phase2_only
        )
        
        # Process scraped pages (Phase 2: insertion ~60%)
        pages_to_insert = list(crawl_result.get('pages', []))
        total_pages_to_insert = len(pages_to_insert)
        
        for i, page in enumerate(pages_to_insert):
            # Check for shutdown signal
            if shutdown_requested:
                print("Shutdown requested, stopping gracefully...")
                break
                
            tokens = tokenize(page.get('content', ''))
            document = {
                "title": page.get('url'),
                "url": page.get('url'),
                "content": page.get('content'),
                "tokens": tokens,
                "date_added": datetime.datetime.utcnow().isoformat() + "Z",
                "image": page.get('image', '')
            }
            
            # Check if document already exists
            existing = coll.find_one({"url": document["url"]})
            if existing:
                scrape_logs.insert_one({
                    "url": document["url"],
                    "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
                    "status": "duplicate"
                })
            else:
                coll.insert_one(document)
                inserted += 1
                scrape_logs.insert_one({
                    "url": document["url"],
                    "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
                    "status": "success"
                })
            
            # Publish normalized overall progress: 40% + insertion share (60%)
            progress_percent = 40 + int(inserted * 60 / max(1, total_pages_to_insert))
            # Live counters from discovered_links collection
            totals = {}
            try:
                if discovered_links_coll is not None:
                    totals = {
                        "total_discovered": discovered_links_coll.count_documents({}),
                        "unvisited": discovered_links_coll.count_documents({"visited": False}),
                        "visited_links": discovered_links_coll.count_documents({"visited": True}),
                    }
            except Exception:
                totals = {}

            emit("scrape", {
                "progress": progress_percent,
                "inserted": inserted,
                "total": total_pages_to_insert,
                "visited": i + 1,
                "url": document["url"],
                "phase": "inserting_documents",
                "message": "inserted",
                **totals
            })
        
        # Log additional scraper statistics
        total_links = crawl_result.get('total_links_collected', 0)
        failed_urls = crawl_result.get('failed_urls', [])
        emit("scrape", {
            "message": f"Collected {total_links} links, {len(failed_urls)} failed"
        })
        
        # Rebuild TF-IDF index
        print("Rebuilding TF-IDF index...")
        TfidfIndex().rebuild_and_store()
        
        # Log completion
        duration = time.time() - start_time
        history_coll.insert_one({
            "type": "scrape",
            "source": ",".join(sources),
            "inserted": inserted,
            "skipped": crawl_result.get('skipped_existing', 0),
            "duration": duration,
            "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
        })
        
        emit("scrape_complete", {
            "progress": 100,
            "inserted": inserted,
            "pages": len(crawl_result.get('pages', [])),
            "skipped": crawl_result.get('skipped_existing', 0),
            "duration": duration,
            "index_rebuilt": True
        })
        
        print(f"Scraping completed successfully. Inserted: {inserted}, Duration: {duration:.2f}s")
        
    except Exception as e:
        print(f"Error during scraping: {e}")
        emit("scrape_error", {
            "error": str(e),
            "message": "Scraping failed"
        })
        sys.exit(1)
    
    finally:
        # Clean up database connection
        client.close()

if __name__ == "__main__":
    main()
