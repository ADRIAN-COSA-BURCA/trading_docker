# trading_modular/news_feed.py

import feedparser
import os
import time
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import hashlib
from functools import lru_cache

# RSS Feed Configuration
RSS_FEEDS = [
    ("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("Investing.com", "https://www.investing.com/rss/news_301.rss"),
    ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
    ("CNBC Market Insider", "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20409666"),
    ("Yahoo Finance Top", "https://finance.yahoo.com/rss/topstories"),
    ("The Motley Fool UK", "https://www.fool.co.uk/feed"),
    ("Proactive", "https://www.proactiveinvestors.com.au/companies/rss"),
    ("NASDAQ", "https://www.nasdaq.com/feed/rssoutbound"),
    ("Investor's Business Daily", "https://www.investors.com/rss-feeds/"),
    ("INO.com Blog", "https://www.ino.com/blog/feed"),
    ("AlphaStreet", "https://news.alphastreet.com/feed"),
    ("Moneycontrol", "https://www.moneycontrol.com/rss/latestnews.xml"),
    ("Raging Bull", "https://ragingbull.com/feed"),
    ("S&P Dow Jones Indices", "https://www.spglobal.com/spdji/en/rss/"),
]

# Cache Configuration
CACHE_DIR = 'news_cache'
MASTER_CACHE_FILE = os.path.join(CACHE_DIR, 'master_headlines.json')
INDIVIDUAL_CACHE_DIR = os.path.join(CACHE_DIR, 'feeds')
CACHE_TIMEOUT = 10 * 60  # 10 minutes for master cache
INDIVIDUAL_CACHE_TIMEOUT = 30 * 60  # 30 minutes for individual feeds
FEED_TIMEOUT = 8  # 8 seconds timeout per feed
MAX_WORKERS = 6  # Concurrent feed fetchers

# Ensure cache directories exist
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(INDIVIDUAL_CACHE_DIR, exist_ok=True)

# Thread lock for cache operations
cache_lock = threading.Lock()

# In-memory cache for ultra-fast access
_memory_cache = {}
_memory_cache_timestamp = 0
MEMORY_CACHE_TIMEOUT = 5 * 60  # 5 minutes


def get_feed_cache_path(source_name):
    """Generate cache file path for individual feed"""
    safe_name = "".join(c for c in source_name if c.isalnum() or c in (' ', '-', '_')).strip()
    safe_name = safe_name.replace(' ', '_').lower()
    return os.path.join(INDIVIDUAL_CACHE_DIR, f"{safe_name}.json")


def load_cached_feed(source_name, max_age_seconds=INDIVIDUAL_CACHE_TIMEOUT):
    """Load individual feed from cache if not expired"""
    cache_path = get_feed_cache_path(source_name)

    if not os.path.exists(cache_path):
        return None

    try:
        cache_age = time.time() - os.path.getmtime(cache_path)
        if cache_age > max_age_seconds:
            return None

        with open(cache_path, 'r', encoding='utf-8') as f:
            cached_data = json.load(f)

        return cached_data.get('headlines', [])
    except Exception as e:
        print(f"Error loading cached feed {source_name}: {e}")
        return None


def save_feed_to_cache(source_name, headlines):
    """Save individual feed to cache"""
    cache_path = get_feed_cache_path(source_name)

    try:
        cache_data = {
            'source': source_name,
            'timestamp': time.time(),
            'headlines': headlines
        }

        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(cache_data, f, ensure_ascii=False, indent=2)

    except Exception as e:
        print(f"Error caching feed {source_name}: {e}")


def fetch_single_feed(source_name, url, max_entries=8):
    """Fetch a single RSS feed with timeout and caching"""
    # First try cache
    cached_headlines = load_cached_feed(source_name)
    if cached_headlines:
        return source_name, cached_headlines, True  # True indicates from cache

    # Fetch live with timeout
    headlines = []
    try:
        # Set feedparser timeout
        feedparser.USER_AGENT = "NewsAggregator/1.0"

        # Use custom socket timeout
        import socket
        original_timeout = socket.getdefaulttimeout()
        socket.setdefaulttimeout(FEED_TIMEOUT)

        try:
            feed = feedparser.parse(url)

            if hasattr(feed, 'entries') and feed.entries:
                for entry in feed.entries[:max_entries]:
                    headline = {
                        "title": getattr(entry, 'title', 'No title'),
                        "link": getattr(entry, 'link', ''),
                        "published": getattr(entry, 'published', ''),
                        "source": source_name,
                        "summary": getattr(entry, 'summary', '')[:200] if hasattr(entry, 'summary') else ''
                    }
                    headlines.append(headline)
        finally:
            socket.setdefaulttimeout(original_timeout)

    except Exception as e:
        print(f"Error fetching {source_name} ({url}): {e}")
        # Try to load stale cache as fallback
        stale_cache = load_cached_feed(source_name, max_age_seconds=24 * 60 * 60)  # 24 hours
        if stale_cache:
            print(f"Using stale cache for {source_name}")
            return source_name, stale_cache, True

    # Cache the results if we got any
    if headlines:
        save_feed_to_cache(source_name, headlines)

    return source_name, headlines, False


def load_master_cache():
    """Load master headlines cache"""
    global _memory_cache, _memory_cache_timestamp

    # First check memory cache
    if _memory_cache and (time.time() - _memory_cache_timestamp) < MEMORY_CACHE_TIMEOUT:
        return _memory_cache.copy()

    # Then check file cache
    if os.path.exists(MASTER_CACHE_FILE):
        try:
            cache_age = time.time() - os.path.getmtime(MASTER_CACHE_FILE)
            if cache_age < CACHE_TIMEOUT:
                with open(MASTER_CACHE_FILE, 'r', encoding='utf-8') as f:
                    cached_data = json.load(f)

                # Update memory cache
                _memory_cache = cached_data.copy()
                _memory_cache_timestamp = time.time()

                return cached_data
        except Exception as e:
            print(f"Error loading master cache: {e}")

    return None


def save_master_cache(headlines):
    """Save master headlines cache"""
    global _memory_cache, _memory_cache_timestamp

    try:
        with cache_lock:
            # Save to file
            cache_data = {
                'timestamp': time.time(),
                'headlines': headlines,
                'total_feeds': len(RSS_FEEDS),
                'cache_version': '2.0'
            }

            with open(MASTER_CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)

            # Update memory cache
            _memory_cache = cache_data.copy()
            _memory_cache_timestamp = time.time()

    except Exception as e:
        print(f"Error saving master cache: {e}")


def parse_published_date(date_string):
    """Parse various date formats to timestamp for sorting"""
    if not date_string:
        return 0

    try:
        # Common RSS date formats
        formats = [
            "%a, %d %b %Y %H:%M:%S %Z",
            "%a, %d %b %Y %H:%M:%S %z",
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%d %H:%M:%S",
            "%d %b %Y %H:%M:%S"
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(date_string.strip(), fmt)
                return dt.timestamp()
            except ValueError:
                continue

        # If all parsing fails, return current time minus some random offset
        return time.time() - (hash(date_string) % 86400)

    except Exception:
        return 0


def deduplicate_headlines(headlines):
    """Advanced deduplication by title similarity and URL"""
    if not headlines:
        return []

    seen_titles = set()
    seen_urls = set()
    clean_headlines = []

    for headline in headlines:
        title = headline.get('title', '').strip().lower()
        url = headline.get('link', '').strip()

        # Skip if title or URL already seen
        if title in seen_titles or url in seen_urls:
            continue

        # Skip if title is too short or generic
        if len(title) < 10 or title in ['no title', 'untitled', '']:
            continue

        seen_titles.add(title)
        if url:
            seen_urls.add(url)

        clean_headlines.append(headline)

    return clean_headlines


def fetch_headlines(max_headlines=15, force_refresh=False):
    """
    Fetch headlines with heavy caching and concurrent fetching

    Args:
        max_headlines: Maximum number of headlines to return
        force_refresh: Force refresh even if cache is valid

    Returns:
        List of headline dictionaries
    """
    # Check cache first (unless force refresh)
    if not force_refresh:
        cached_headlines = load_master_cache()
        if cached_headlines and 'headlines' in cached_headlines:
            print("✅ Returning cached headlines")
            return cached_headlines['headlines'][:max_headlines]

    print("🔄 Fetching fresh headlines...")
    start_time = time.time()

    all_headlines = []
    cached_count = 0
    fresh_count = 0

    # Fetch feeds concurrently
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        # Submit all feed fetch tasks
        future_to_feed = {
            executor.submit(fetch_single_feed, source, url): (source, url)
            for source, url in RSS_FEEDS
        }

        # Collect results as they complete
        for future in as_completed(future_to_feed, timeout=30):  # 30 second total timeout
            try:
                source_name, headlines, from_cache = future.result(timeout=5)
                if headlines:
                    all_headlines.extend(headlines)
                    if from_cache:
                        cached_count += 1
                    else:
                        fresh_count += 1

            except Exception as e:
                source, url = future_to_feed[future]
                print(f"⚠️ Timeout/error for {source}: {e}")

    # Process and sort headlines
    if all_headlines:
        # Add sorting timestamp
        for headline in all_headlines:
            headline['sort_timestamp'] = parse_published_date(headline.get('published', ''))

        # Sort by timestamp (newest first)
        all_headlines.sort(key=lambda x: x.get('sort_timestamp', 0), reverse=True)

        # Deduplicate
        all_headlines = deduplicate_headlines(all_headlines)

        # Remove sort_timestamp (cleanup)
        for headline in all_headlines:
            headline.pop('sort_timestamp', None)

        # Cache the results
        save_master_cache(all_headlines)

        fetch_time = time.time() - start_time
        print(f"✅ Fetched {len(all_headlines)} headlines in {fetch_time:.2f}s "
              f"(cached: {cached_count}, fresh: {fresh_count})")
    else:
        print("⚠️ No headlines fetched, trying emergency cache...")
        # Emergency: try to load any existing cache regardless of age
        if os.path.exists(MASTER_CACHE_FILE):
            try:
                with open(MASTER_CACHE_FILE, 'r', encoding='utf-8') as f:
                    emergency_cache = json.load(f)
                    if 'headlines' in emergency_cache:
                        all_headlines = emergency_cache['headlines']
                        print(f"📰 Using emergency cache with {len(all_headlines)} headlines")
            except Exception as e:
                print(f"❌ Emergency cache failed: {e}")

    return all_headlines[:max_headlines]


def clear_cache():
    """Clear all caches"""
    global _memory_cache, _memory_cache_timestamp

    try:
        # Clear memory cache
        _memory_cache = {}
        _memory_cache_timestamp = 0

        # Clear master cache
        if os.path.exists(MASTER_CACHE_FILE):
            os.remove(MASTER_CACHE_FILE)

        # Clear individual feed caches
        if os.path.exists(INDIVIDUAL_CACHE_DIR):
            for file in os.listdir(INDIVIDUAL_CACHE_DIR):
                if file.endswith('.json'):
                    os.remove(os.path.join(INDIVIDUAL_CACHE_DIR, file))

        print("✅ All news caches cleared")

    except Exception as e:
        print(f"Error clearing cache: {e}")


def get_cache_stats():
    """Get cache statistics"""
    stats = {
        'master_cache_exists': os.path.exists(MASTER_CACHE_FILE),
        'master_cache_age': 0,
        'individual_caches': 0,
        'memory_cache_active': bool(_memory_cache and (time.time() - _memory_cache_timestamp) < MEMORY_CACHE_TIMEOUT)
    }

    try:
        if stats['master_cache_exists']:
            stats['master_cache_age'] = time.time() - os.path.getmtime(MASTER_CACHE_FILE)

        if os.path.exists(INDIVIDUAL_CACHE_DIR):
            stats['individual_caches'] = len([f for f in os.listdir(INDIVIDUAL_CACHE_DIR) if f.endswith('.json')])

    except Exception as e:
        print(f"Error getting cache stats: {e}")

    return stats


# Background cache warming (optional)
def warm_cache_background():
    """Warm cache in background thread"""

    def _warm():
        try:
            fetch_headlines(max_headlines=30, force_refresh=True)
        except Exception as e:
            print(f"Background cache warming failed: {e}")

    threading.Thread(target=_warm, daemon=True).start()


if __name__ == "__main__":
    # Test the news fetcher
    print("Testing news fetcher...")
    headlines = fetch_headlines(max_headlines=21)

    print(f"\nFetched {len(headlines)} headlines:")
    for i, headline in enumerate(headlines[:5], 1):
        print(f"{i}. {headline['title']} ({headline['source']})")

    print(f"\nCache stats: {get_cache_stats()}")