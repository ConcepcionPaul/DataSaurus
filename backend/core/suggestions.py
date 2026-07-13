import re
import math
import os
import pickle
import csv
from collections import Counter, defaultdict
from backend.config import MONGO_URI, DB_NAME, DOC_COLLECTION, SUGGESTIONS_SEED_COLLECTION
from backend.representation.tfidf import TfidfIndex
from backend.core.spellcheck import levenshtein, best_correction
import pymongo
from backend.preprocessing.tokenizer import load_stopwords
import os as _os_env

class SearchSuggestions:
    def __init__(self):
        self.client = pymongo.MongoClient(MONGO_URI)
        self.db = self.client[DB_NAME]
        self.coll = self.db[DOC_COLLECTION]
        self.seed_coll = self.db[SUGGESTIONS_SEED_COLLECTION]
        self.ngram_index = defaultdict(list)
        self.trigram_index = defaultdict(list)
        self.popular_queries = Counter()
        self.tfidf_index = None
        self.suggestion_seeds = []
        self.trigram_model = defaultdict(Counter)  # For trigram word prediction (content words)
        self.next_word_model = defaultdict(Counter)  # For next-word prediction given a single content word
        # N-gram counts for interpolated LM
        self.unigram_counts = Counter()
        self.bigram_counts = defaultdict(Counter)
        self.trigram_counts = defaultdict(Counter)
        self.vocabulary = set()
        self.stopwords = load_stopwords()
        self.needs_build = False
        # Path to pickle file (inside backend/data)
        self.index_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'suggestions_index.pkl')
        self.index_path = os.path.abspath(self.index_path)
        # Load suggestion seeds
        self._load_suggestion_seeds()
        # Try to load from pickle; mark for build if missing
        if not self._try_load_index():
            print("Suggestions index missing; background build required")
            self.needs_build = True
    
    def _load_suggestion_seeds(self):
        """Load suggestion seeds from CSV file"""
        data_dir = os.path.join(os.path.dirname(__file__), '..', 'data')
        # Prefer singular filename (updated dataset), keep plural for backward compatibility
        candidates = [
            os.path.join(data_dir, 'suggestion_seed.csv'),
            os.path.join(data_dir, 'suggestions_seed.csv'),
        ]
        existing = [p for p in candidates if os.path.exists(p)]
        if len(existing) > 1:
            try:
                print("Warning: Both suggestion_seed.csv and suggestions_seed.csv exist; preferring suggestion_seed.csv")
            except Exception:
                pass
        seed_file = next((p for p in candidates if os.path.exists(p)), None)
        try:
            if seed_file and os.path.exists(seed_file):
                phrases = []
                # Try headered CSV with DictReader first
                try:
                    with open(seed_file, 'r', encoding='utf-8') as f:
                        reader = csv.DictReader(f)
                        phrases = [
                            (row.get('phrase') or '').strip()
                            for row in reader
                            if (row.get('phrase') or '').strip()
                        ]
                except Exception:
                    phrases = []

                # Fallback: headerless, one phrase per line
                if not phrases:
                    with open(seed_file, 'r', encoding='utf-8') as f:
                        phrases = [line.strip() for line in f if line.strip()]

                self.suggestion_seeds = phrases
                print(f"Loaded {len(self.suggestion_seeds)} suggestion seeds from {os.path.basename(seed_file)}")
            else:
                print("No suggestions_seed.csv found, using default seeds")
                self.suggestion_seeds = [
                    "what is", "what are", "who is", "who are", "how to", "how do",
                    "where is", "where are", "when did", "when was", "why is", "why are"
                ]
        except Exception as e:
            print(f"Error loading suggestion seeds: {e}")
            self.suggestion_seeds = ["what is", "what are", "who is", "who are"]
    
    def build_ngram_index(self):
        """Build n-gram index using suggestion seeds only."""
        print("Building n-gram index for search suggestions (seed data only)...")

        # Reset language model statistics before rebuilding
        self.trigram_model.clear()
        self.next_word_model.clear()
        self.unigram_counts.clear()
        self.bigram_counts.clear()
        self.trigram_counts.clear()

        # Extract searchable terms strictly from CSV seeds
        searchable_terms = set()
        seed_phrases = [p for p in (self.suggestion_seeds or []) if p]

        for phrase in seed_phrases:
            searchable_terms.update(self._extract_words(phrase))

        base_vocabulary = set(searchable_terms)
        try:
            # Build a tiny pseudo-document list from seeds for trigram learning
            docs = [{
                'title': '',
                'content': phrase,
                'tokens': list(self._extract_words(phrase))
            } for phrase in seed_phrases]
            self._build_trigram_model(docs, [])
        except Exception as e:
            print(f"Warning: Could not build trigram model from seeds: {e}")

        # Combine content vocabulary with observed unigrams (keeps question words like 'how')
        if self.unigram_counts:
            base_vocabulary.update(self.unigram_counts.keys())
        self.vocabulary = base_vocabulary

        # Build n-gram index
        for term in searchable_terms:
            if len(term) >= 3:  # Only index terms with 3+ characters
                # Generate n-grams (2-grams and 3-grams)
                for n in [2, 3]:
                    ngrams = self._generate_ngrams(term.lower(), n)
                    for ngram in ngrams:
                        if n == 2:
                            self.ngram_index[ngram].append(term)
                        else:  # n == 3
                            self.trigram_index[ngram].append(term)
        self.popular_queries.clear()
        for phrase in seed_phrases:
            for term in self._extract_words(phrase):
                self.popular_queries[term] += 1

        try:
            print(
                f"Built n-gram index with {len(self.ngram_index)} 2-grams, "
                f"{len(self.trigram_index)} 3-grams and {len(self.popular_queries)} terms"
            )
        except Exception:
            pass
        # Disable TF-IDF over documents since we're seed-only now
        self.tfidf_index = None

        # Persist to pickle file
        self._save_index()
    
    def _extract_words(self, text):
        """Extract meaningful words from text"""
        if not text:
            return set()
        # Clean and split text
        text = re.sub(r'[^\w\s]', ' ', text.lower())
        words = text.split()
        
        # Filter out common words and short terms using CSV-based stopwords
        sw = self.stopwords or set(load_stopwords())
        self.stopwords = sw
        
        return {word for word in words if len(word) >= 3 and word not in sw}
    
    def _generate_ngrams(self, text, n):
        """Generate n-grams from text"""
        if len(text) < n:
            return [text]

        ngrams = []
        for i in range(len(text) - n + 1):
            ngrams.append(text[i:i+n])
        
        return ngrams
    
    def _build_trigram_model(self, docs, recent_queries):
        """Build trigram model for word sequence prediction and n-gram counts"""
        print("Building trigram model for word sequence prediction...")
        
        # Process documents (preserve order, remove stopwords)
        for doc in docs:
            text = (doc.get('title', '') + ' ' + (doc.get('content', '') or '')).lower()
            words = self._tokenize_for_trigram(text)
            self._add_to_trigram_model(words)
        
        # Process recent queries
        for q in recent_queries:
            qtext = (q.get('query') or '').strip().lower()
            words = self._tokenize_for_trigram(qtext)
            self._add_to_trigram_model(words)
        
        print(f"Built trigram model with {len(self.trigram_model)} bigrams and {len(self.next_word_model)} next-word entries")
    
    def _add_to_trigram_model(self, words):
        """Add word sequence to trigram model"""
        if not words or len(words) < 2:
            return
        
        # Unigram counts
        for w in words:
            self.unigram_counts[w] += 1

        # Build next-word counts and initialize trigram bigram keys
        for i in range(len(words) - 1):
            w = words[i]
            nxt = words[i + 1]
            self.next_word_model[w][nxt] += 1
            self.bigram_counts[w][nxt] += 1
            bigram = (w, nxt)
            self.trigram_model[bigram]  # Initialize if not exists
        
        # Build trigram model: bigram -> next word counts
        for i in range(len(words) - 2):
            bigram = (words[i], words[i + 1])
            next_word = words[i + 2]
            self.trigram_model[bigram][next_word] += 1
            self.trigram_counts[bigram][next_word] += 1
    
    def get_suggestions(self, query, limit=5):
        """Get search suggestions using seed + TF-IDF + trigram approach"""
        if not query or len(query) < 2:
            return []
        
        query = query.lower().strip()
        
        # Check for spell correction first
        spell_correction = self._check_spelling(query)
        
        # Generate suggestions using seed + TF-IDF + trigram approach
        suggestions = self._generate_seed_based_suggestions(query, limit)
        
        # If we have spell correction, add it to suggestions
        if spell_correction and spell_correction != query:
            suggestions.insert(0, f"Did you mean: {spell_correction}")
        
        return suggestions[:limit]
    
    def _check_spelling(self, query):
        """Check for spelling errors and return correction"""
        words = query.split()
        corrected_words = []
        
        for word in words:
            if word in self.vocabulary:
                corrected_words.append(word)
            else:
                # Try to find correction
                correction = best_correction(word, self.vocabulary, max_distance=None)
                if correction:
                    corrected_words.append(correction)
                else:
                    corrected_words.append(word)
        
        corrected_query = ' '.join(corrected_words)
        return corrected_query if corrected_query != query else None
    
    def _generate_seed_based_suggestions(self, query, limit):
        """Generate suggestions using seed + TF-IDF + trigram approach"""
        suggestions = []

        q = (query or '').strip().lower()
        if not q:
            return []

        # 1) Use n-gram language model to predict next tokens based on query context
        context_tokens = self._tokenize_for_trigram(q)
        if context_tokens:
            context_phrase = ' '.join(context_tokens)
            next_words = self._predict_next_words(context_phrase, topk=limit)
            for w in next_words:
                suggestions.append(f"{q} {w}".strip())

        # 2) Blend in seed-based completions that prefix-match the query
        matching_seeds = [s for s in (self.suggestion_seeds or []) if s.startswith(q) or q.startswith(s)]
        for s in matching_seeds[:5]:
            suggestions.append(s)

        # 3) Fallbacks if underfilled
        if len(suggestions) < limit:
            suggestions.extend(self._generate_partial_suggestions(q, limit))

        # Deduplicate while preserving order
        seen = set()
        out = []
        for s in suggestions:
            if s and s not in seen:
                seen.add(s)
                out.append(s)

        return out[:limit]
    
    def _find_matching_seeds(self, query):
        """Find suggestion seeds that match the query"""
        matching_seeds = []
        
        for seed in self.suggestion_seeds:
            if seed.startswith(query) or query.startswith(seed):
                matching_seeds.append(seed)
        
        # If no exact matches, find partial matches
        if not matching_seeds:
            for seed in self.suggestion_seeds:
                if any(word in seed for word in query.split()):
                    matching_seeds.append(seed)
        
        return matching_seeds[:3]  # Limit to 3 seeds
    
    def _get_tfidf_words_for_seed(self, seed):
        """Get top TF-IDF words that would work well with this seed"""
        if not self.tfidf_index:
            # Fallback to popular terms if TF-IDF is unavailable
            return [t for t, _ in self.popular_queries.most_common(10) if len(t) >= 3]
        
        try:
            # Try to compute a vector for the seed. If it collapses to stopwords, we will fallback.
            seed_tokens = list(self._extract_words(seed))
            if seed_tokens:
                seed_vector = self.tfidf_index.tfidf_vec(seed_tokens)
                # Find words with high TF-IDF scores relative to the seed
                tfidf_words = []
                for term, count in self.popular_queries.most_common(200):  # broader pool
                    if len(term) < 3:
                        continue
                    term_tokens = list(self._extract_words(term))
                    if not term_tokens:
                        continue
                    term_vector = self.tfidf_index.tfidf_vec(term_tokens)
                    similarity = self._cosine_similarity(seed_vector, term_vector)
                    if similarity > 0.05:  # slightly lower threshold
                        score = similarity * math.log(count + 1)
                        tfidf_words.append((term, score))
                tfidf_words.sort(key=lambda x: x[1], reverse=True)
                if tfidf_words:
                    return [word for word, _ in tfidf_words[:10]]
            
            # Fallback: when seed is composed of stopwords only, attach top corpus terms
            # Prefer popular query terms; otherwise fall back to DF from TF-IDF index
            if self.popular_queries:
                return [t for t, _ in self.popular_queries.most_common(10) if len(t) >= 3]
            # DF-based selection
            df_items = sorted(self.tfidf_index.df.items(), key=lambda x: x[1], reverse=True)
            return [t for t, _ in df_items[:10] if len(t) >= 3]
        except Exception as e:
            print(f"Error getting TF-IDF words for seed: {e}")
            # Graceful fallback
            if self.popular_queries:
                return [t for t, _ in self.popular_queries.most_common(10) if len(t) >= 3]
            return []
    
    def _predict_next_words(self, phrase, topk=5):
        """Predict next words using an interpolated n-gram model built from seeds."""
        tokens = re.findall(r'\w+', (phrase or '').lower())
        if not tokens:
            return []

        # Use last up to two words as context (retain question words like 'how')
        w2 = tokens[-1]
        w1 = tokens[-2] if len(tokens) >= 2 else None

        # Only continue if the model has seen this context word
        if self.unigram_counts.get(w2, 0) == 0:
            return []

        lambda3 = 0.6
        lambda2 = 0.3
        lambda1 = 0.1

        vocab = self.vocabulary or set(self.unigram_counts.keys())
        if not vocab:
            return []

        candidates = set()
        if w1 is not None:
            bigram = (w1, w2)
            trigram_options = self.trigram_counts.get(bigram, {})
            if trigram_options:
                candidates.update(trigram_options.keys())

        bigram_options = self.bigram_counts.get(w2, {})
        if bigram_options:
            candidates.update(bigram_options.keys())

        if not candidates:
            return []

        total_unigrams = sum(self.unigram_counts.values()) or 1

        def prob_unigram(w: str) -> float:
            return self.unigram_counts.get(w, 0) / total_unigrams

        def prob_bigram(prev: str, w: str) -> float:
            prev_total = sum(self.bigram_counts.get(prev, {}).values()) or 1
            return self.bigram_counts.get(prev, {}).get(w, 0) / prev_total

        def prob_trigram(p1: str, p2: str, w: str) -> float:
            tri_total = sum(self.trigram_counts.get((p1, p2), {}).values()) or 1
            return self.trigram_counts.get((p1, p2), {}).get(w, 0) / tri_total

        scored = []
        for cand in candidates:
            if self.unigram_counts.get(cand, 0) == 0:
                continue
            p3 = prob_trigram(w1, w2, cand) if w1 is not None else 0.0
            p2 = prob_bigram(w2, cand)
            p1 = prob_unigram(cand)
            score = lambda3 * p3 + lambda2 * p2 + lambda1 * p1
            if score > 0:
                scored.append((cand, score))

        scored.sort(key=lambda x: x[1], reverse=True)
        return [w for w, _ in scored[:topk]]
    
    def _generate_partial_suggestions(self, query, limit):
        """Generate suggestions when no seed matches"""
        suggestions = []
        
        # Try to find words that start with the query
        for term, count in self.popular_queries.most_common(50):
            if term.startswith(query):
                suggestions.append(term)
        
        # Try trigram-based suggestions
        if len(query) >= 3:
            query_trigrams = set(self._generate_ngrams(query, 3))
            for trigram in query_trigrams:
                if trigram in self.trigram_index:
                    for term in self.trigram_index[trigram][:5]:
                        if term not in suggestions:
                            suggestions.append(term)
        
        return suggestions[:limit]
    
    def _get_tfidf_suggestions(self, query, limit):
        """Get suggestions based on TF-IDF vector similarity"""
        if not self.tfidf_index:
            return []
        
        try:
            # Tokenize query
            query_tokens = self._extract_words(query)
            if not query_tokens:
                return []
            
            # Get TF-IDF vector for query
            query_vector = self.tfidf_index.tfidf_vec(list(query_tokens))
            
            # Find similar terms by comparing with document vectors
            suggestions = []
            for term, count in self.popular_queries.most_common(200):  # Limit for performance
                if len(term) < 3:
                    continue
                
                # Create term vector
                term_tokens = self._extract_words(term)
                if not term_tokens:
                    continue
                
                term_vector = self.tfidf_index.tfidf_vec(list(term_tokens))
                
                # Calculate cosine similarity
                similarity = self._cosine_similarity(query_vector, term_vector)
                if similarity > 0.1:  # Threshold for relevance
                    score = similarity * math.log(count + 1)
                    suggestions.append((term, score, 'tfidf'))
            
            return sorted(suggestions, key=lambda x: x[1], reverse=True)[:limit]
        except Exception as e:
            print(f"Error in TF-IDF suggestions: {e}")
            return []
    
    def _get_trigram_suggestions(self, query, limit):
        """Get suggestions based on trigram similarity with interpolation"""
        if len(query) < 3:
            return []
        
        query_trigrams = set(self._generate_ngrams(query, 3))
        suggestions = []
        
        # Find terms with overlapping trigrams
        for trigram in query_trigrams:
            if trigram in self.trigram_index:
                for term in self.trigram_index[trigram]:
                    if len(term) < 3:
                        continue
                    
                    term_trigrams = set(self._generate_ngrams(term, 3))
                    
                    # Calculate trigram similarity with interpolation
                    intersection = len(query_trigrams & term_trigrams)
                    union = len(query_trigrams | term_trigrams)
                    jaccard_similarity = intersection / union if union > 0 else 0
                    
                    # Interpolation: weight by trigram overlap ratio
                    trigram_ratio = intersection / len(query_trigrams) if len(query_trigrams) > 0 else 0
                    interpolated_score = (jaccard_similarity * 0.7) + (trigram_ratio * 0.3)
                    
                    if interpolated_score > 0.2:  # Threshold for relevance
                        count = self.popular_queries.get(term, 1)
                        score = interpolated_score * math.log(count + 1)
                        suggestions.append((term, score, 'trigram'))
        
        return sorted(suggestions, key=lambda x: x[1], reverse=True)[:limit]
    
    def _get_edit_distance_suggestions(self, query, limit):
        """Get suggestions based on edit distance for spell correction"""
        suggestions = []
        
        for term, count in self.popular_queries.most_common(100):  # Limit for performance
            if len(term) < 3:
                continue
            
            # Calculate edit distance
            distance = levenshtein(query, term)
            max_distance = min(3, len(query) // 2)  # Adaptive threshold
            
            if distance <= max_distance:
                # Score based on edit distance and popularity
                edit_score = 1.0 / (distance + 1)
                popularity_score = math.log(count + 1)
                combined_score = edit_score * popularity_score
                
                suggestions.append((term, combined_score, 'edit_distance'))
        
        return sorted(suggestions, key=lambda x: x[1], reverse=True)[:limit]
    
    def _get_prefix_suggestions(self, query, limit):
        """Get suggestions based on exact prefix matching"""
        suggestions = []
        
        for term, count in self.popular_queries.most_common():
            if term.startswith(query):
                score = math.log(count + 1) * 2.0  # Higher weight for exact prefix
                suggestions.append((term, score, 'prefix'))
        
        return suggestions[:limit]
    
    def _combine_suggestions(self, tfidf_suggestions, trigram_suggestions, edit_distance_suggestions, prefix_suggestions):
        """Combine all suggestion methods with weighted scoring"""
        combined = {}
        
        # Weight different methods
        weights = {
            'tfidf': 0.4,        # Highest weight for semantic similarity
            'trigram': 0.3,      # Good for partial matches
            'edit_distance': 0.2, # Good for spell correction
            'prefix': 0.1        # Fallback for exact matches
        }
        
        # Combine suggestions from all methods
        all_suggestions = [
            (tfidf_suggestions, 'tfidf'),
            (trigram_suggestions, 'trigram'),
            (edit_distance_suggestions, 'edit_distance'),
            (prefix_suggestions, 'prefix')
        ]
        
        for suggestions, method in all_suggestions:
            for term, score, _ in suggestions:
                if term not in combined:
                    combined[term] = {'score': 0, 'methods': []}
                
                weighted_score = score * weights[method]
                combined[term]['score'] += weighted_score
                combined[term]['methods'].append(method)
        
        # Sort by combined score
        sorted_suggestions = sorted(
            [(term, data['score'], data['methods']) for term, data in combined.items()],
            key=lambda x: x[1], reverse=True
        )
        
        return sorted_suggestions
    
    def _expand_to_sentences(self, suggestions, query, limit):
        """Expand terms into sentence-like question prompts"""
        base_terms = [term for term, _, _ in suggestions]
        sentences = []
        
        def _question_phrases(term: str) -> list[str]:
            term_clean = term.strip()
            if not term_clean:
                return []
            
            # Choose verb based on plural heuristic
            is_plural = term_clean.endswith('s') and not term_clean.endswith('ss')
            what_verb = 'are' if is_plural else 'is'
            
            # Avoid duplicating if query already starts with a question phrase
            qlc = query.lower().strip()
            starts_with_q = qlc.startswith(('what ', 'how ', 'where ', 'when ', 'why ', 'who '))
            phrases = []
            
            if not starts_with_q:
                phrases.extend([
                    f"what {what_verb} {term_clean}",
                    f"how to {term_clean}",
                    f"where is {term_clean}" if not is_plural else f"where are {term_clean}",
                    f"when did {term_clean}"
                ])
            else:
                # If user already typed a question word, prefer completing the object
                phrases.append(f"{qlc} {term_clean}")
            
            return [p.strip() for p in phrases if p.strip()]
        
        # Build sentence suggestions while respecting the limit
        seen_sentences = set()
        for term in base_terms:
            for sent in _question_phrases(term):
                if sent not in seen_sentences:
                    seen_sentences.add(sent)
                    sentences.append(sent)
                    if len(sentences) >= limit:
                        break
            if len(sentences) >= limit:
                break
        
        # Fallback to raw terms if we didn't reach the limit
        if len(sentences) < limit:
            for term in base_terms:
                if term not in seen_sentences:
                    sentences.append(term)
                    if len(sentences) >= limit:
                        break
        
        return sentences
    
    def _cosine_similarity(self, vec1, vec2):
        """Calculate cosine similarity between two vectors"""
        if not vec1 or not vec2:
            return 0.0
        
        # Get common keys
        common_keys = set(vec1.keys()) & set(vec2.keys())
        if not common_keys:
            return 0.0
        
        # Calculate dot product
        dot_product = sum(vec1[key] * vec2[key] for key in common_keys)
        
        # Calculate magnitudes
        magnitude1 = math.sqrt(sum(v * v for v in vec1.values()))
        magnitude2 = math.sqrt(sum(v * v for v in vec2.values()))
        
        if magnitude1 == 0 or magnitude2 == 0:
            return 0.0
        
        return dot_product / (magnitude1 * magnitude2)
    
    def _levenshtein_distance(self, s1, s2):
        """Calculate Levenshtein distance between two strings"""
        if len(s1) < len(s2):
            return self._levenshtein_distance(s2, s1)
        
        if len(s2) == 0:
            return len(s1)
        
        previous_row = list(range(len(s2) + 1))
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]
    
    def rebuild_index(self):
        """Rebuild the n-gram index (call when documents are updated)"""
        self.ngram_index.clear()
        self.trigram_index.clear()
        self.popular_queries.clear()
        self.trigram_model.clear()
        self.next_word_model.clear()
        self.vocabulary.clear()
        self.tfidf_index = None
        # Refresh stopwords from CSV to ensure latest list is used
        try:
            self.stopwords = load_stopwords()
        except Exception:
            # Keep existing stopwords if reload fails
            pass
        # Reload seeds from CSV to pick up updates
        try:
            self._load_suggestion_seeds()
        except Exception as e:
            print(f"Warning: Could not reload suggestion seeds: {e}")
        self.build_ngram_index()
    
    def _save_index(self):
        """Save n-gram index and popularity to pickle"""
        try:
            os.makedirs(os.path.dirname(self.index_path), exist_ok=True)
            payload = {
                'ngram_index': dict(self.ngram_index),
                'trigram_index': dict(self.trigram_index),
                'popular_queries': dict(self.popular_queries),
                'trigram_model': {k: dict(v) for k, v in self.trigram_model.items()},
                'next_word_model': {k: dict(v) for k, v in self.next_word_model.items()},
                'vocabulary': list(self.vocabulary),
                'unigram_counts': dict(self.unigram_counts),
                'bigram_counts': {k: dict(v) for k, v in self.bigram_counts.items()},
                'trigram_counts': {k: dict(v) for k, v in self.trigram_counts.items()},
            }
            with open(self.index_path, 'wb') as f:
                pickle.dump(payload, f)
            print(f"Saved suggestions index to {self.index_path}")
        except Exception as e:
            print(f"Error saving suggestions index: {e}")

    def _try_load_index(self) -> bool:
        """Attempt to load index from pickle. Returns True if successful."""
        try:
            if os.path.exists(self.index_path):
                with open(self.index_path, 'rb') as f:
                    payload = pickle.load(f)
                ngram = payload.get('ngram_index') or {}
                trigram = payload.get('trigram_index') or {}
                popular = payload.get('popular_queries') or {}
                trigram_model = payload.get('trigram_model') or {}
                next_word_model = payload.get('next_word_model') or {}
                vocabulary = payload.get('vocabulary') or []
                unigram_counts = payload.get('unigram_counts') or {}
                bigram_counts = payload.get('bigram_counts') or {}
                trigram_counts = payload.get('trigram_counts') or {}
                
                self.ngram_index = defaultdict(list, {k: list(v) for k, v in ngram.items()})
                self.trigram_index = defaultdict(list, {k: list(v) for k, v in trigram.items()})
                self.popular_queries = Counter(popular)
                self.trigram_model = defaultdict(Counter, {k: Counter(v) for k, v in trigram_model.items()})
                self.next_word_model = defaultdict(Counter, {k: Counter(v) for k, v in next_word_model.items()})
                self.vocabulary = set(vocabulary)
                self.unigram_counts = Counter(unigram_counts)
                self.bigram_counts = defaultdict(Counter, {k: Counter(v) for k, v in bigram_counts.items()})
                self.trigram_counts = defaultdict(Counter, {k: Counter(v) for k, v in trigram_counts.items()})
                
                print(f"Loaded suggestions index from {self.index_path}")
                return True
        except Exception as e:
            print(f"Error loading suggestions index: {e}")
        return False

    def _tokenize_for_trigram(self, text: str):
        """Tokenize text into an ordered list preserving question words and context."""
        if not text:
            return []
        tokens = re.findall(r'\w+', text.lower())
        return [w for w in tokens if w]

# Global instance (allow opt-out for builder subprocess)
if not _os_env.environ.get('DS_SKIP_GLOBAL_SUGGESTIONS'):
    suggestions_service = SearchSuggestions()
