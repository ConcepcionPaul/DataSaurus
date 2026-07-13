from flask import Blueprint, request, jsonify, Response
from backend.representation.tfidf import TfidfIndex
from backend.preprocessing.tokenizer import tokenize, load_stopwords
from backend.core.spellcheck import best_correction
from backend.preprocessing.scraper import crawl
from backend.core.suggestions import suggestions_service
from backend.config import (
    ADMIN_USERNAME, ADMIN_PASSWORD, MONGO_URI, DB_NAME, DOC_COLLECTION,
    DEFAULT_SOURCES, ALLOWED_DOMAINS, SCRAPE_LOG_COLLECTION,
    HISTORY_COLLECTION, AUDIT_COLLECTION, SEARCH_QUERIES_COLLECTION,
    SUGGESTIONS_SEED_COLLECTION, DISCOVERED_LINKS_COLLECTION, SCRAPING_PROGRESS_COLLECTION,
    ALLOWED_KEYWORDS
)
from backend.core import sse
import pymongo
import os
import uuid
import datetime
import threading
import time
import json
import random
import csv
import subprocess
import sys
from pathlib import Path

# Initialize Flask blueprint
api_blueprint = Blueprint("api", __name__)

# Database connections
client = pymongo.MongoClient(MONGO_URI)
db = client[DB_NAME]
coll = db[DOC_COLLECTION]
scrape_logs = db[SCRAPE_LOG_COLLECTION]
history_coll = db[HISTORY_COLLECTION]
audit = db[AUDIT_COLLECTION]
queries_coll = db[SEARCH_QUERIES_COLLECTION]
seed_coll = db[SUGGESTIONS_SEED_COLLECTION]
discovered_links_coll = db[DISCOVERED_LINKS_COLLECTION]
scraping_progress_coll = db[SCRAPING_PROGRESS_COLLECTION]

# Token storage for authentication
_tokens = {}
# Helper to build spell-check vocabulary
def _build_spell_vocab(stopwords):
    cached_vocab = getattr(suggestions_service, 'vocabulary', set()) or set()
    allowed_vocab = set(ALLOWED_KEYWORDS or [])
    combined = cached_vocab.union(allowed_vocab)
    return {w for w in combined if w and w not in stopwords}
# Background builder for suggestions index
def _start_suggestions_build_background():
    try:
        builder_script = os.path.join(os.path.dirname(__file__), '..', 'sugg_builder.py')
        env = dict(os.environ)
        env['DS_SKIP_GLOBAL_SUGGESTIONS'] = '1'
        subprocess.Popen([
            sys.executable, builder_script
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    except Exception as e:
        print(f"Failed to start background suggestions builder: {e}")


# Global process management for scraping
SCRAPE_PROCESS = {"process": None, "running": False}


# Shared query preprocessor for consistent behavior across endpoints
def _preprocess_query(q: str) -> str:
    ql = (q or '').strip().lower()
    # remove leading question words/phrases
    question_prefixes = [
        'what is', 'what are', 'how to', 'how do i', 'where is', 'where are',
        'when did', 'who is', 'who are', 'why is', 'why are'
    ]
    for p in question_prefixes:
        if ql.startswith(p + ' '):
            ql = ql[len(p):].strip()
            break
    # normalize known synonyms
    synonyms = {
        't rex': 'tyrannosaurus rex',
        't-rex': 'tyrannosaurus rex',
        'trex': 'tyrannosaurus rex',
        'dino ': 'dinosaur ',
        ' dinos ': ' dinosaurs ',
        'raptor ': ' velociraptor ',
        'giga ': ' giganotosaurus ',
        'trike ': ' triceratops ',
        't rex ': ' tyrannosaurus rex ',
    }
    for k, v in synonyms.items():
        ql = ql.replace(k, v)
    return ql


@api_blueprint.route('/login', methods=['POST'])
def login():
    """Handle admin login and return authentication token"""
    body = request.get_json() or {}
    user = body.get('username', '')
    pw = body.get('password', '')
    
    if user == ADMIN_USERNAME and pw == ADMIN_PASSWORD:
        token = str(uuid.uuid4())
        _tokens[token] = True
        return jsonify({'token': token})
    
    return jsonify({'error': 'invalid'}), 401


def require_token(req):
    """Check if request has valid admin token"""
    token = req.headers.get('X-Admin-Token') or (
        req.headers.get('Authorization') or ''
    ).replace('Bearer ', '')
    return _tokens.get(token)
@api_blueprint.route('/stream')
def stream():
    """Server-sent events endpoint for real-time updates"""
    def generate_events(queue):
        try:
            while True:
                data = queue.get()
                yield f"data: {data}\n\n"
        except GeneratorExit:
            pass
    
    queue = sse.subscribe()
    resp = Response(generate_events(queue), mimetype='text/event-stream')
    # Help browsers/servers avoid buffering SSE
    resp.headers['Cache-Control'] = 'no-cache'
    resp.headers['Connection'] = 'keep-alive'
    # For proxies like nginx to disable buffering if present
    resp.headers['X-Accel-Buffering'] = 'no'
    return resp
 
# Ensure suggestions index exists; start background build if missing (after helper exists)
try:
    from backend.core.suggestions import suggestions_service
    try:
        if getattr(suggestions_service, 'needs_build', False):
            _start_suggestions_build_background()
    except Exception:
        pass
except Exception:
    pass
@api_blueprint.route('/scrape', methods=['POST'])
def scrape():
    """Start web scraping process with configurable parameters"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401

    # Check if scraping is already running
    if SCRAPE_PROCESS.get('running') and SCRAPE_PROCESS.get('process'):
        # Check if process is still alive
        try:
            if SCRAPE_PROCESS['process'].poll() is None:
                return jsonify({'error': 'scrape_in_progress'}), 409
            else:
                # Process finished, clean up
                SCRAPE_PROCESS['process'] = None
                SCRAPE_PROCESS['running'] = False
        except Exception:
            # Process is dead, clean up
            SCRAPE_PROCESS['process'] = None
            SCRAPE_PROCESS['running'] = False
    
    body = request.get_json() or {}
    sources = body.get('sources') or DEFAULT_SOURCES
    allowed = body.get('allowed_domains') or ALLOWED_DOMAINS
    max_pages = int(body.get('max_pages', 50))
    max_depth = int(body.get('max_depth', 2))
    concurrency = int(body.get('concurrency', 5))
    timeout = int(body.get('timeout', 12))
    retries = int(body.get('retries', 2))
    ignore_existing = bool(body.get('ignore_existing', False))
    resume = bool(body.get('resume', False))
    phase2_only = bool(body.get('phase2_only', False))
    
    # Prepare configuration for the scraping process
    config = {
        'sources': sources,
        'allowed_domains': allowed,
        'max_pages': max_pages,
        'max_depth': max_depth,
        'concurrency': concurrency,
        'timeout': timeout,
        'retries': retries,
        'ignore_existing': ignore_existing,
        'resume': resume,
        'phase2_only': phase2_only
    }
    
    try:
        # Start the scraping process
        scraper_script = os.path.join(os.path.dirname(__file__), '..', 'scraper_process.py')
        # Capture stdout so we can relay SSE events emitted by the subprocess
        process = subprocess.Popen([
            sys.executable, scraper_script, json.dumps(config)
        ], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, bufsize=1, text=True)
        
        # Store process reference
        SCRAPE_PROCESS['process'] = process
        SCRAPE_PROCESS['running'] = True
        
        # Start a thread to relay SSE events from the subprocess stdout
        def relay_stdout():
            try:
                assert process.stdout is not None
                for line in process.stdout:
                    try:
                        line = (line or '').strip()
                        if not line:
                            continue
                        # Expect lines prefixed with "SSE " followed by JSON
                        if line.startswith('SSE '):
                            payload_str = line[4:].strip()
                            try:
                                payload = json.loads(payload_str)
                            except Exception:
                                continue
                            event_type = payload.get('type') or 'scrape'
                            data = {k: v for k, v in payload.items() if k != 'type'}
                            sse.publish(event_type, data)
                    except Exception:
                        # Ignore malformed lines
                        pass
            except Exception:
                pass

        relay_thread = threading.Thread(target=relay_stdout, daemon=True)
        relay_thread.start()

        # Start a thread to monitor the process
        def monitor_process():
            """Monitor the scraping process and clean up when done"""
            try:
                process.wait()  # Wait for process to complete
                SCRAPE_PROCESS['process'] = None
                SCRAPE_PROCESS['running'] = False
                print(f"Scraping process completed with return code: {process.returncode}")
                # Emit a final status based on return code if no explicit SSE completion was received
                try:
                    if process.returncode == 0:
                        sse.publish("scrape_complete", {"progress": 100})
                    else:
                        sse.publish("scrape_error", {"message": "Scraper exited with error", "return_code": process.returncode})
                except Exception:
                    pass
            except Exception as e:
                print(f"Error monitoring scraping process: {e}")
                SCRAPE_PROCESS['process'] = None
                SCRAPE_PROCESS['running'] = False
        
        monitor_thread = threading.Thread(target=monitor_process, daemon=True)
        monitor_thread.start()
        
        return jsonify({'status': 'started', 'pid': process.pid})
        
    except Exception as e:
        print(f"Error starting scraping process: {e}")
        return jsonify({'error': 'failed_to_start_scraping'}), 500

@api_blueprint.route('/scrape/cancel', methods=['POST'])
def scrape_cancel():
    """Cancel ongoing scraping process"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    if not SCRAPE_PROCESS.get('running') or not SCRAPE_PROCESS.get('process'):
        return jsonify({'error': 'no_scrape_running'}), 400
    
    try:
        process = SCRAPE_PROCESS['process']
        if process.poll() is None:  # Process is still running
            # Send SIGTERM for graceful shutdown
            process.terminate()
            
            # Wait a bit for graceful shutdown
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                # Force kill if it doesn't stop gracefully
                process.kill()
                process.wait()
            
            SCRAPE_PROCESS['process'] = None
            SCRAPE_PROCESS['running'] = False
            sse.publish("scrape", {"message": "cancel_requested"})
            return jsonify({"status": "cancel_requested"})
        else:
            # Process already finished
            SCRAPE_PROCESS['process'] = None
            SCRAPE_PROCESS['running'] = False
            return jsonify({"status": "already_finished"})
            
    except Exception as e:
        print(f"Error canceling scraping process: {e}")
        return jsonify({'error': 'failed_to_cancel'}), 500


@api_blueprint.route('/scrape/status', methods=['GET'])
def get_scrape_status():
    """Get current scraping process status"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    if not SCRAPE_PROCESS.get('running') or not SCRAPE_PROCESS.get('process'):
        return jsonify({
            'running': False,
            'pid': None,
            'status': 'not_running'
        })
    
    try:
        process = SCRAPE_PROCESS['process']
        if process.poll() is None:
            # Process is still running
            return jsonify({
                'running': True,
                'pid': process.pid,
                'status': 'running'
            })
        else:
            # Process finished
            SCRAPE_PROCESS['process'] = None
            SCRAPE_PROCESS['running'] = False
            return jsonify({
                'running': False,
                'pid': None,
                'status': 'finished',
                'return_code': process.returncode
            })
    except Exception as e:
        print(f"Error checking scrape status: {e}")
        return jsonify({
            'running': False,
            'pid': None,
            'status': 'error',
            'error': str(e)
        })

@api_blueprint.route('/scrape-history', methods=['GET'])
def get_history():
    """Get scraping history"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    docs = list(
        history_coll.find({}, {'_id': 0})
        .sort('timestamp', -1)
        .limit(50)
    )
    return jsonify({'history': docs})


@api_blueprint.route('/documents', methods=['GET'])
def documents():
    """Get recent documents (admin only)"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    docs = list(
        coll.find({}, {'_id': 0, 'title': 1, 'url': 1, 'date_added': 1})
        .sort('date_added', -1)
        .limit(50)
    )
    return jsonify({'documents': docs})

@api_blueprint.route('/scraping/progress', methods=['GET'])
def get_scraping_progress():
    """Get current scraping progress and discovered links (admin only)"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    # Return live stats from Mongo
    try:
        try:
            doc_count = coll.count_documents({})
        except Exception:
            doc_count = 0

        try:
            total_discovered = discovered_links_coll.count_documents({})
            unvisited_links = discovered_links_coll.count_documents({'visited': False})
            visited_links = discovered_links_coll.count_documents({'visited': True})
            recent = list(
                discovered_links_coll.find({}, {'_id': 0, 'url': 1, 'visited': 1, 'discovered_at': 1})
                .sort('discovered_at', -1)
                .limit(10)
            )
        except Exception:
            total_discovered = 0
            unvisited_links = 0
            visited_links = 0
            recent = []

        return jsonify({
            'progress': None,
            'total_discovered': total_discovered,
            'unvisited_links': unvisited_links,
            'visited_links': visited_links,
            'recent_links': recent,
            'total_documents': doc_count,
            'successful_scrapes': doc_count,  # Documents = successful scrapes
            'failed_scrapes': max(0, visited_links - doc_count)  # Visited but no content = failed (clamped)
        })
    except Exception as e:
        print(f"DEBUG: Error in get_scraping_progress: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to get scraping progress: {str(e)}'}), 500

@api_blueprint.route('/scraping/resume', methods=['POST'])
def resume_scraping():
    """Resume scraping from discovered but unvisited links (admin only)"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    # Get unvisited links
    unvisited_links = list(
        discovered_links_coll.find({'visited': False}, {'url': 1, '_id': 0})
        .limit(100)  # Limit to prevent overwhelming
    )
    
    if not unvisited_links:
        return jsonify({'message': 'No unvisited links found', 'links': []})
    
    urls = [link['url'] for link in unvisited_links]
    
    return jsonify({
        'message': f'Found {len(urls)} unvisited links to resume from',
        'links': urls[:10],  # Show first 10 for preview
        'total': len(urls)
    })
@api_blueprint.route('/search', methods=['POST'])
def search():
    """Main search endpoint with spell correction and pagination"""
    import time
    start_time = time.time()
    
    body = request.get_json() or {}
    query = body.get('query', '')
    page = int(body.get('page', 1))
    limit = int(body.get('limit', 10))
    limit = max(1, limit)
    
    # Preprocess: remove question words and map common phrases
    processed_query = _preprocess_query(query)
    
    # Tokenize query
    tokens = tokenize(processed_query, stopwords=load_stopwords())
    
    sw = load_stopwords()
    vocab = _build_spell_vocab(sw)
    
    # Check for spelling errors and suggest corrections
    suggestion = None
    for token in tokens:
        if token not in vocab:
            # Use adaptive distance in best_correction for better results on longer words
            correction = best_correction(token, vocab, max_distance=None)
            if correction and correction != token:
                suggestion = ' '.join([
                    correction if x == token else x for x in tokens
                ])
                break
    
    # Perform search with TF-IDF vector scoring across the corpus
    candidate_ids = []
    MAX_DOCS = 200
    try:
        cursor = coll.find(
            {'$text': {'$search': processed_query}},
            {'_id': 1, 'score': {'$meta': 'textScore'}}
        ).sort([('score', {'$meta': 'textScore'})]).limit(MAX_DOCS)
        candidate_ids = [doc['_id'] for doc in cursor]
    except Exception:
        candidate_ids = []

    index = TfidfIndex(doc_ids=candidate_ids if candidate_ids else None)
    corpus_size = getattr(index, 'N', None) or len(getattr(index, 'docs', [])) or 0
    raw_results = index.rank(tokens, topk=corpus_size if corpus_size else 10)
    search_results = [result for result in raw_results if result.get('score', 0) > 0]
    
    # Calculate pagination
    total_results = len(search_results)
    # Gate 'Did you mean' suggestion: only keep if it improves results
    if suggestion:
        try:
            suggestion_tokens = tokenize(suggestion, stopwords=load_stopwords())
            suggestion_candidate_ids = candidate_ids
            if candidate_ids:
                try:
                    suggestion_cursor = coll.find(
                        {'$text': {'$search': suggestion}},
                        {'_id': 1, 'score': {'$meta': 'textScore'}}
                    ).sort([('score', {'$meta': 'textScore'})]).limit(MAX_DOCS)
                    suggestion_candidate_ids = [doc['_id'] for doc in suggestion_cursor]
                except Exception:
                    suggestion_candidate_ids = candidate_ids
            suggestion_index = TfidfIndex(doc_ids=suggestion_candidate_ids if suggestion_candidate_ids else None)
            suggestion_raw = suggestion_index.rank(suggestion_tokens, topk=len(suggestion_candidate_ids) if suggestion_candidate_ids else (corpus_size if corpus_size else 10))
            suggestion_results = [res for res in suggestion_raw if res.get('score', 0) > 0]
            # Only show suggestion if it provides strictly more results than the original
            if total_results > 0 and len(suggestion_results) <= total_results:
                suggestion = None
        except Exception:
            # If gating fails, hide suggestion to avoid false positives
            suggestion = None
    total_pages = (total_results + limit - 1) // limit
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    paginated_results = search_results[start_idx:end_idx]
    
    # Format results
    formatted_results = []
    for result in paginated_results:
        doc = result['doc']
        formatted_results.append({
            'title': doc.get('title'),
            'url': doc.get('url'),
            'score': result['score'],
            'snippet': doc.get('content', '')[:300]
        })
    
    # Calculate search time
    search_time = time.time() - start_time

    return jsonify({
        'query': query,
        'processed_query': processed_query,
        'suggestion': suggestion,
        'results': formatted_results,
        'pagination': {
            'page': page,
            'limit': limit,
            'total_results': total_results,
            'total_pages': total_pages,
            'has_next': page < total_pages,
            'has_prev': page > 1
        },
        'search_time': round(search_time, 3)
    })

def _rank_results(processed_query, query_terms, topk=40, max_candidates=800, filter_query=None):
    """Helper function to rank search results"""
    candidate_ids = None
    query_filter = filter_query.copy() if filter_query else None
    if max_candidates != 0:
        try:
            mongo_query = {'$text': {'$search': processed_query}}
            if query_filter:
                mongo_query.update(query_filter)
            cursor = coll.find(
                mongo_query,
                {'_id': 1, 'score': {'$meta': 'textScore'}}
            ).sort([('score', {'$meta': 'textScore'})])
            if max_candidates is not None:
                cursor = cursor.limit(max_candidates)
            candidate_ids = [doc['_id'] for doc in cursor]
            if candidate_ids is not None and len(candidate_ids) == 0:
                candidate_ids = None
        except Exception:
            candidate_ids = None
    elif query_filter:
        try:
            cursor = coll.find(query_filter, {'_id': 1})
            candidate_ids = [doc['_id'] for doc in cursor]
            if candidate_ids is not None and len(candidate_ids) == 0:
                candidate_ids = None
        except Exception:
            candidate_ids = None

    index = TfidfIndex(doc_ids=candidate_ids if candidate_ids else None)
    corpus_size = getattr(index, 'N', None) or len(getattr(index, 'docs', [])) or 0
    effective_topk = min(topk, corpus_size) if corpus_size else topk
    results = index.rank(query_terms, topk=effective_topk or topk)
    
    formatted_results = []
    for result in results:
        doc = result['doc']
        formatted_results.append({
            'title': doc.get('title'),
            'url': doc.get('url'),
            'score': result['score'],
            'snippet': doc.get('content', '')[:300],
            'image': doc.get('image', '')
        })
    
    return formatted_results


def _is_news_url(url: str) -> bool:
    """Check if URL is from a news source"""
    try:
        from urllib.parse import urlparse
        host = urlparse(url).hostname or ''
        host = host.lower()
        
        news_hints = [
            'news', 'nytimes', 'bbc', 'cnn', 'guardian', 'reuters',
            'apnews', 'bloomberg', 'forbes', 'npr', 'aljazeera',
            'washingtonpost', 'wsj', 'ft.com', 'theatlantic', 'vox', 'axios'
        ]
        
        for hint in news_hints:
            if hint in host:
                return True
    except:
        pass
    
    return False


def _is_image_url(url: str) -> bool:
    """Check if URL points to an image"""
    url_lower = (url or '').lower()
    
    # Check file extensions
    image_extensions = ['.jpg', '.jpeg', '.png', '.gif', '.webp']
    for ext in image_extensions:
        if url_lower.endswith(ext):
            return True
    
    # Check URL patterns
    image_patterns = ['/image/', '/images/', '/img/']
    for pattern in image_patterns:
        if pattern in url_lower:
            return True
    
    # Check common image hosting patterns
    hosting_patterns = ['media', 'wp-content/uploads']
    for pattern in hosting_patterns:
        if pattern in url_lower:
            return True
    
    return False

@api_blueprint.route('/search/news', methods=['POST'])
def search_news():
    """Search for news articles only with pagination"""
    import time
    start_time = time.time()
    
    body = request.get_json() or {}
    query = body.get('query', '')
    page = int(body.get('page', 1))
    limit = int(body.get('limit', 10))
    
    processed_query = _preprocess_query(query)
    
    tokens = tokenize(processed_query, stopwords=load_stopwords())
    sw = load_stopwords()
    vocab = _build_spell_vocab(sw)
    # Suggestion detection (news)
    suggestion = None
    for token in tokens:
        if token not in vocab:
            correction = best_correction(token, vocab, max_distance=None)
            if correction and correction != token:
                suggestion = ' '.join([
                    correction if x == token else x for x in tokens
                ])
                break
    # Rank and filter news
    results = _rank_results(processed_query, tokens, topk=1000)  # Get more results for pagination
    
    # Filter for news URLs only
    news_results = [
        result for result in results
        if _is_news_url(result.get('url', ''))
    ]
    
    # Calculate pagination
    total_results = len(news_results)
    # Gate suggestion by improvement
    if suggestion:
        try:
            suggestion_tokens = tokenize(suggestion, stopwords=load_stopwords())
            sug_results = _rank_results(suggestion, suggestion_tokens, topk=1000)
            sug_news_results = [r for r in sug_results if _is_news_url(r.get('url', ''))]
            if total_results > 0 and len(sug_news_results) <= total_results:
                suggestion = None
        except Exception:
            suggestion = None
    total_pages = (total_results + limit - 1) // limit
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    paginated_results = news_results[start_idx:end_idx]
    
    search_time = time.time() - start_time
    
    return jsonify({
        'query': query, 
        'processed_query': processed_query, 
        'suggestion': suggestion,
        'results': paginated_results,
        'pagination': {
            'page': page,
            'limit': limit,
            'total_results': total_results,
            'total_pages': total_pages,
            'has_next': page < total_pages,
            'has_prev': page > 1
        },
        'search_time': round(search_time, 3)
    })


@api_blueprint.route('/search/articles', methods=['POST'])
def search_articles():
    """Search for article-style results (exclude news and purely image URLs)"""
    import time
    start_time = time.time()

    body = request.get_json() or {}
    query = body.get('query', '')
    page = int(body.get('page', 1))
    limit = int(body.get('limit', 10))

    processed_query = _preprocess_query(query)

    tokens = tokenize(processed_query, stopwords=load_stopwords())
    sw = load_stopwords()
    vocab = _build_spell_vocab(sw)

    suggestion = None
    for token in tokens:
        if token not in vocab:
            correction = best_correction(token, vocab, max_distance=None)
            if correction and correction != token:
                suggestion = ' '.join([
                    correction if x == token else x for x in tokens
                ])
                break

    results = _rank_results(processed_query, tokens, topk=1000)

    article_results = [
        result for result in results
        if not _is_news_url(result.get('url', ''))
        and not _is_image_url(result.get('url', ''))
    ]

    total_results = len(article_results)
    if suggestion:
        try:
            suggestion_tokens = tokenize(suggestion, stopwords=load_stopwords())
            sug_results = _rank_results(suggestion, suggestion_tokens, topk=1000)
            sug_article_results = [
                r for r in sug_results
                if not _is_news_url(r.get('url', ''))
                and not _is_image_url(r.get('url', ''))
            ]
            if total_results > 0 and len(sug_article_results) <= total_results:
                suggestion = None
        except Exception:
            suggestion = None

    total_pages = (total_results + limit - 1) // limit
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    paginated_results = article_results[start_idx:end_idx]

    search_time = time.time() - start_time

    return jsonify({
        'query': query,
        'processed_query': processed_query,
        'suggestion': suggestion,
        'results': paginated_results,
        'pagination': {
            'page': page,
            'limit': limit,
            'total_results': total_results,
            'total_pages': total_pages,
            'has_next': page < total_pages,
            'has_prev': page > 1
        },
        'search_time': round(search_time, 3)
    })


@api_blueprint.route('/search/images', methods=['POST'])
def search_images():
    """Search for images only with pagination"""
    import time
    start_time = time.time()
    
    body = request.get_json() or {}
    query = body.get('query', '')
    page = int(body.get('page', 1))
    limit = int(body.get('limit', 10))
    
    processed_query = _preprocess_query(query)
    
    tokens = tokenize(processed_query, stopwords=load_stopwords())
    sw = load_stopwords()
    vocab = _build_spell_vocab(sw)
    # Suggestion detection (images)
    suggestion = None
    for token in tokens:
        if token not in vocab:
            correction = best_correction(token, vocab, max_distance=None)
            if correction and correction != token:
                suggestion = ' '.join([
                    correction if x == token else x for x in tokens
                ])
                break
    image_filter = {'image': {'$ne': ''}}
    # Rank and filter images (first try via indexed candidate set with thumbnail constraint)
    results = _rank_results(
        processed_query,
        tokens,
        topk=300,
        max_candidates=300,
        filter_query=image_filter
    )
    image_results = [
        result for result in results
        if result.get('image')
    ]
    if not image_results:
        results = _rank_results(
            processed_query,
            tokens,
            topk=300,
            max_candidates=0,
            filter_query=image_filter
        )
        image_results = [
            result for result in results
            if result.get('image')
        ]

    # Calculate pagination
    total_results = len(image_results)
    # Gate suggestion by improvement
    if suggestion:
        try:
            suggestion_tokens = tokenize(suggestion, stopwords=load_stopwords())
            sug_results = _rank_results(
                suggestion,
                suggestion_tokens,
                topk=300,
                max_candidates=300,
                filter_query=image_filter
            )
            sug_image_results = [r for r in sug_results if r.get('image')]
            if not sug_image_results:
                sug_results = _rank_results(
                    suggestion,
                    suggestion_tokens,
                    topk=300,
                    max_candidates=0,
                    filter_query=image_filter
                )
                sug_image_results = [r for r in sug_results if r.get('image')]
            if total_results > 0 and len(sug_image_results) <= total_results:
                suggestion = None
        except Exception:
            suggestion = None
    total_pages = (total_results + limit - 1) // limit
    start_idx = (page - 1) * limit
    end_idx = start_idx + limit
    paginated_results = image_results[start_idx:end_idx]
    
    search_time = time.time() - start_time
    
    return jsonify({
        'query': query, 
        'processed_query': processed_query, 
        'suggestion': suggestion,
        'results': paginated_results,
        'pagination': {
            'page': page,
            'limit': limit,
            'total_results': total_results,
            'total_pages': total_pages,
            'has_next': page < total_pages,
            'has_prev': page > 1
        },
        'search_time': round(search_time, 3)
    })

@api_blueprint.route('/suggestions', methods=['GET'])
def get_suggestions():
    """Get search suggestions based on query"""
    query = request.args.get('q', '').strip()
    limit = int(request.args.get('limit', 5))
    
    if not query or len(query) < 2:
        return jsonify({'suggestions': []})
    
    try:
        suggestions = suggestions_service.get_suggestions(query, limit)
        return jsonify({'suggestions': suggestions})
    except Exception as e:
        print(f"Error getting suggestions: {e}")
        return jsonify({'suggestions': []})


@api_blueprint.route('/suggestions/rebuild', methods=['POST'])
def rebuild_suggestions():
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    try:
        # Kick off background builder so API stays responsive
        _start_suggestions_build_background()
        sse.publish("suggestions", {"message": "rebuild_started"})
        return jsonify({'status': 'started'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_blueprint.route('/suggestions/seed', methods=['POST'])
def seed_suggestions():
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    # Accept CSV upload or JSON list
    file = request.files.get('file')
    phrases = []
    try:
        if file:
            # CSV with column 'phrase'
            content = file.stream.read().decode('utf-8', errors='ignore')
            reader = csv.DictReader(content.splitlines())
            for row in reader:
                p = (row.get('phrase') or '').strip()
                if p:
                    phrases.append(p)
        else:
            data = request.get_json(silent=True) or {}
            phrases = [p.strip() for p in data.get('phrases', []) if p and p.strip()]

        if not phrases:
            return jsonify({'error': 'no_phrases'}), 400

        # Upsert into seed collection
        inserted = 0
        for p in phrases:
            res = seed_coll.update_one({'phrase': p}, {'$set': {'phrase': p}}, upsert=True)
            if res.upserted_id:
                inserted += 1

        suggestions_service.rebuild_index()
        sse.publish("suggestions", {"message": "seed_loaded", "inserted": inserted})
        return jsonify({'inserted': inserted, 'total': seed_coll.count_documents({})})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api_blueprint.route('/report/accuracy', methods=['GET'])
def report_accuracy():
    """Generate accuracy report for search system"""
    # Get sample documents for testing
    docs = list(
        coll.find({}, {'_id': 1, 'title': 1, 'url': 1, 'tokens': 1})
        .limit(2000)
    )
    
    if not docs:
        return jsonify({
            'samples': 0,
            'recall_at_5': 0.0,
            'message': 'no documents'
        })
    
    # Shuffle for random sampling
    random.shuffle(docs)
    
    samples = 0
    hits = 0
    index = TfidfIndex()
    
    # Test on up to 50 documents
    for doc in docs[:min(50, len(docs))]:
        title = doc.get('title') or ''
        tokens = tokenize(title, stopwords=load_stopwords()) or doc.get('tokens', [])
        
        if not tokens:
            continue
        
        # Use first 3 tokens as query
        query_terms = tokens[:3]
        ranked_results = index.rank(query_terms, topk=5)
        
        samples += 1
        
        # Check if original document is in top 5 results
        if any(
            result['doc'].get('url') == doc.get('url')
            for result in ranked_results
        ):
            hits += 1
    
    recall_at_5 = (hits / samples) if samples else 0.0
    
    # Log accuracy report
    history_coll.insert_one({
        "type": "accuracy_report",
        "samples": samples,
        "hits": hits,
        "recall_at_5": recall_at_5,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
    })
    
    return jsonify({
        'samples': samples,
        'hits': hits,
        'recall_at_5': recall_at_5
    })
@api_blueprint.route('/export', methods=['GET'])
def export_all():
    """Export all documents"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    docs = list(coll.find({}, {'_id': 0}))
    return jsonify({
        'docs': docs,
        'exported_at': datetime.datetime.utcnow().isoformat() + "Z"
    })


@api_blueprint.route('/history/export', methods=['GET'])
def export_history():
    """Export scraping history"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    docs = list(
        history_coll.find({}, {'_id': 0})
        .sort('timestamp', -1)
    )
    return jsonify({
        'history': docs,
        'exported_at': datetime.datetime.utcnow().isoformat() + "Z"
    })


@api_blueprint.route('/import', methods=['POST'])
def import_data():
    """Import documents from JSON file"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    mode = request.args.get('mode', 'merge')
    confirm = request.args.get('confirm', '')
    file = request.files.get('file')
    
    if not file:
        return jsonify({'error': 'no_file'}), 400
    
    # Parse JSON data
    data = json.load(file)
    docs = data.get('docs', [])
    
    inserted = 0
    skipped = 0
    
    # Handle replace mode
    if mode == 'replace':
        if confirm != 'OVERWRITE':
            return jsonify({'error': 'confirm_required'}), 400
        coll.delete_many({})
    
    # Process documents
    for doc in docs:
        url = doc.get('url')
        if not url:
            skipped += 1
            continue
        
        if coll.find_one({'url': url}):
            skipped += 1
        else:
            coll.insert_one(doc)
            inserted += 1
    
    # Rebuild indexes
    TfidfIndex().rebuild_and_store()
    
    # Publish import completion
    sse.publish("import", {
        "progress": 100,
        "imported": inserted,
        "skipped": skipped
    })
    
    # Log import
    history_coll.insert_one({
        "type": "import",
        "source": "file_upload",
        "inserted": inserted,
        "skipped": skipped,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
    })
    
    return jsonify({
        "mode": mode,
        "inserted": inserted,
        "skipped": skipped,
        "total_after_import": coll.count_documents({}),
        "index_rebuilt": True
    })


@api_blueprint.route('/history/clear', methods=['DELETE'])
def clear_history():
    """Clear scraping history (admin only)"""
    if not require_token(request):
        return jsonify({'error': 'unauthorized'}), 401
    
    # Clear history
    result = history_coll.delete_many({})
    
    # Optionally clear scrape logs
    try:
        cleared_logs = scrape_logs.delete_many({}).deleted_count
    except Exception:
        cleared_logs = 0
    
    return jsonify({
        'cleared': result.deleted_count,
        'scrape_logs_cleared': cleared_logs
    })
