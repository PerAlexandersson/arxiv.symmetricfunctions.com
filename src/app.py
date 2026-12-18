#!/usr/bin/env python3
"""
app.py - Flask web application for arXiv combinatorics frontend

Main web interface for browsing arXiv papers.
"""

from flask import Flask, render_template, request, jsonify, abort, redirect, url_for, session
from markupsafe import Markup, escape
from urllib.parse import unquote, urlencode
import io
import contextlib
import calendar
import html
import hmac
import json
import logging
import random
import re
import tempfile
from pathlib import Path
from threading import Lock
import pymysql
import requests
from config import (
    DB_CONFIG,
    FETCH_SECRET,
    FLASK_CONFIG,
    SF_LABEL_CACHE_PATH,
    validate_config,
)
from db import get_db_connection, close_db_connection, get_paper_authors, attach_authors, attach_keywords
from datetime import datetime, date, timedelta
from publication import publication_venue_label
from site_stats import (
    get_site_stats,
    index_cache_rebuild_due,
    refresh_site_stats,
)
from utils import (
    strip_accents,
    slugify,
    protect_capitals_for_bibtex,
    generate_bibtex_key,
    arxiv2bib,
    bibtex_keys_for_authors_year,
    extract_arxiv_id,
    parse_bibtex_search_key,
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s',
)
logger = logging.getLogger(__name__)
SITE_URL = 'https://arxiv.symmetricfunctions.com'
OEIS_SEARCH_URL = 'https://oeis.org/search'

# Validate configuration on startup
validate_config(require_web_security=True)

app = Flask(__name__)
app.config.update(FLASK_CONFIG)
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)

# Trust reverse-proxy headers so url_for(_external=True) generates https:// URLs
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

from flask_wtf.csrf import CSRFError, CSRFProtect, generate_csrf
csrf = CSRFProtect(app)


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    if request.headers.get('X-Requested-With') != 'XMLHttpRequest':
        return error.get_response()
    # CSRFProtect rejected this request before the route could perform a write.
    # Same-origin JavaScript can safely refresh the token and retry once.
    response = jsonify(
        error='The page security token is no longer valid. Please reload and try again.',
        code='csrf_failed',
        csrf_token=generate_csrf(),
    )
    response.status_code = 400
    response.headers['Cache-Control'] = 'no-store'
    return response

from admin import admin as admin_blueprint
app.register_blueprint(admin_blueprint)

from auth import auth as auth_blueprint, init_oauth
app.register_blueprint(auth_blueprint)
init_oauth(app)

from lists import lists_bp
app.register_blueprint(lists_bp)

from watch import watch_bp
app.register_blueprint(watch_bp)

from hexagon_views import hexagon_bp
app.register_blueprint(hexagon_bp)

from api_v1 import configure_api
app.register_blueprint(configure_api(lambda: sf_labels))

# Dedicated bearer-only API; browser sessions never authorize these writes.
from doi_review_api import review_api
csrf.exempt(review_api)
app.register_blueprint(review_api)


@app.after_request
def add_security_headers(response):
    """Apply browser security headers that are safe for every response."""
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault(
        'Content-Security-Policy',
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
    )
    response.headers.setdefault(
        'Permissions-Policy',
        'camera=(), geolocation=(), microphone=()',
    )
    if not app.debug:
        response.headers.setdefault(
            'Strict-Transport-Security',
            'max-age=31536000; includeSubDomains',
        )
    return response


@app.context_processor
def inject_current_user():
    user_id = session.get('user_id')
    ctx = {'is_admin': bool(session.get('admin_logged_in'))}
    if user_id:
        ctx['current_user'] = {
            'id':       user_id,
            'name':     session.get('user_name', ''),
            'orcid_id': session.get('orcid_id', ''),
        }
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT 'keyword' AS kind, k.phrase AS value, 0 AS is_starred
                FROM user_watched_keywords uwk
                JOIN keywords k ON k.id = uwk.keyword_id
                WHERE uwk.user_id = %s
                UNION ALL
                SELECT 'author' AS kind, a.name AS value, 0 AS is_starred
                FROM user_watched_authors uwa
                JOIN authors a ON a.id = uwa.author_id
                WHERE uwa.user_id = %s
                UNION ALL
                SELECT 'paper' AS kind, p.arxiv_id AS value,
                       MAX(uc.is_starred) AS is_starred
                FROM user_lists ul
                JOIN user_categories uc ON uc.id = ul.category_id
                JOIN papers p ON p.id = ul.paper_id
                WHERE uc.user_id = %s
                GROUP BY p.arxiv_id
            """, (user_id, user_id, user_id))
            personalized_rows = cursor.fetchall()
            ctx['watched_kw_phrases'] = frozenset(
                row['value'] for row in personalized_rows
                if row['kind'] == 'keyword'
            )
            ctx['watched_author_names'] = frozenset(
                row['value'] for row in personalized_rows
                if row['kind'] == 'author'
            )
            list_rows = [row for row in personalized_rows if row['kind'] == 'paper']
            ctx['saved_arxiv_ids'] = frozenset(row['value'] for row in list_rows)
            ctx['starred_arxiv_ids'] = frozenset(
                row['value'] for row in list_rows if row['is_starred']
            )
        except Exception:
            logger.exception('Could not load personalized template state')
            ctx['watched_kw_phrases']   = frozenset()
            ctx['watched_author_names'] = frozenset()
            ctx['saved_arxiv_ids']      = frozenset()
            ctx['starred_arxiv_ids']    = frozenset()
        finally:
            if cursor is not None:
                cursor.close()
    else:
        ctx['current_user']          = None
        ctx['watched_kw_phrases']    = frozenset()
        ctx['watched_author_names']  = frozenset()
        ctx['saved_arxiv_ids']       = frozenset()
        ctx['starred_arxiv_ids']     = frozenset()
    return ctx


@app.template_filter('publication_venue_label')
def publication_venue_label_filter(venue_key):
    return publication_venue_label(venue_key)


def _canonical_query_items():
    """Return normalized query params for public page canonicals."""
    if not request.args:
        return []

    endpoint = request.endpoint or ''
    current_year = str(datetime.now().year)
    items = []
    order = {'q': 0, 'sort': 1, 'year': 2, 'page': 99}

    for key in sorted(request.args.keys(), key=lambda k: (order.get(k, 50), k)):
        value = request.args.get(key)
        if value is None or value == '':
            continue
        if key.startswith('utm_') or key in {'fbclid', 'gclid', 'mc_cid', 'mc_eid'}:
            continue
        if key == 'page':
            try:
                page_num = int(value)
            except (TypeError, ValueError):
                continue
            if page_num <= 1:
                continue
            value = str(page_num)
        if endpoint == 'search' and key == 'sort':
            if value not in {'relevance', 'date'}:
                continue
            if value == 'relevance':
                continue
        if endpoint == 'prolific_authors' and key == 'sort':
            if value not in {'count', 'name'}:
                continue
            if value == 'count':
                continue
        if endpoint == 'browse_by_date' and key == 'year':
            try:
                year_num = int(value)
            except (TypeError, ValueError):
                continue
            if str(year_num) == current_year:
                continue
            value = str(year_num)
        items.append((key, value))

    return items


def _canonical_relative_url():
    """Return the normalized relative URL for the current page."""
    if not request.endpoint:
        return request.path

    rel = url_for(request.endpoint, **(request.view_args or {}))
    query_items = _canonical_query_items()
    if query_items:
        rel = f"{rel}?{urlencode(query_items)}"
    return rel


@app.context_processor
def inject_seo_metadata():
    return {
        'canonical_url': f"{SITE_URL}{_canonical_relative_url()}",
        'robots_meta': 'noindex,follow' if request.endpoint == 'search' else None,
    }


@app.before_request
def redirect_public_query_duplicates():
    """Redirect obvious duplicate public URLs to a single normalized form."""
    if request.method not in ('GET', 'HEAD'):
        return None

    if request.endpoint not in {
        'index',
        'search',
        'prolific_authors',
        'browse_by_date',
        'keyword_papers',
        'category_papers',
        'author_papers',
    }:
        return None

    current_items = [
        (key, value)
        for key, value in request.args.items()
        if value is not None and value != ''
    ]
    canonical_items = _canonical_query_items()
    if current_items != canonical_items:
        return redirect(_canonical_relative_url(), code=301)

    return None


# Register slugify as a Jinja filter
app.jinja_env.filters['slugify'] = lambda name: slugify(name) if name else ''

# Keyword URL filter: bare anchor → full symmetricfunctions.com URL
# Fetch site-labels.json to resolve anchors to direct page URLs
SF_BASE = 'https://www.symmetricfunctions.com/'
sf_labels = {}


def load_sf_labels_cache():
    """Load the last successful SymCat label snapshot without network I/O."""
    global sf_labels
    try:
        data = json.loads(Path(SF_LABEL_CACHE_PATH).read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('label cache must contain a JSON object')
        sf_labels = data
        logger.info("Loaded %d cached site-labels", len(sf_labels))
    except FileNotFoundError:
        logger.info("No cached site-labels snapshot is available")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Could not load cached site-labels: %s", exc)

def refresh_sf_labels():
    """Fetch and persist site-labels.json. Return ``(count, error)``."""
    global sf_labels
    try:
        resp = requests.get(SF_BASE + 'site-labels.json', timeout=5)
        if resp.ok:
            data = resp.json()
            if not isinstance(data, dict):
                raise ValueError('site-labels response must be a JSON object')
            cache_path = Path(SF_LABEL_CACHE_PATH)
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                    mode='w', encoding='utf-8', dir=cache_path.parent,
                    prefix='.site-labels-', delete=False) as temporary:
                json.dump(data, temporary, ensure_ascii=False, sort_keys=True)
                temporary_path = Path(temporary.name)
            temporary_path.replace(cache_path)
            sf_labels = data
            logger.info("Loaded %d site-labels from symmetricfunctions.com", len(sf_labels))
            return len(sf_labels), None
        return 0, f'HTTP {resp.status_code}'
    except Exception as e:
        logger.warning("Could not fetch site-labels.json: %s", e)
        return 0, str(e)

load_sf_labels_cache()

def _sf_url(value):
    if not value:
        return ''
    if value.startswith(('http://', 'https://')):
        return value
    label = sf_labels.get(value)
    if label:
        return SF_BASE + label['href']
    return f'{SF_BASE}#{value}'

app.jinja_env.filters['sf_url'] = _sf_url


def _sf_label(value):
    if not value or value.startswith(('http://', 'https://')):
        return None
    return sf_labels.get(value)


app.jinja_env.filters['sf_label'] = _sf_label


def _search_highlight_terms(query):
    """Return short, safe-ish text terms to highlight in search results."""
    terms = []
    for raw in re.findall(r'[A-Za-z0-9][A-Za-z0-9_.-]*', query or ''):
        term = raw.strip('._-').lower()
        if len(term) < 2 or term in terms:
            continue
        terms.append(term)
        if len(terms) >= 8:
            break
    return terms


def _normalized_search_text(value):
    return strip_accents(str(value or '')).casefold()


def _contains_search_term(value, terms):
    haystack = _normalized_search_text(value)
    return any(_normalized_search_text(term) in haystack for term in terms)


def _annotate_search_matches(papers, query, forced_label=None):
    """Attach compact search reason labels to paper dicts."""
    terms = _search_highlight_terms(query)
    for paper in papers:
        labels = []
        if forced_label:
            labels.append(forced_label)
        if terms and _contains_search_term(paper.get('title'), terms):
            labels.append('title')
        authors = paper.get('authors') or []
        if paper.get('author_match') or any(_contains_search_term(author, terms) for author in authors):
            labels.append('author')
        keywords = paper.get('keywords') or []
        if any(_contains_search_term(kw.get('phrase'), terms) for kw in keywords):
            labels.append('keyword')
        if terms and _contains_search_term(paper.get('abstract'), terms):
            labels.append('abstract')
        if not labels and paper.get('text_score'):
            labels.append('text')
        paper['search_match_labels'] = list(dict.fromkeys(labels))
    return terms


@app.template_filter('highlight_terms')
def highlight_terms_filter(value, terms):
    """Escape value, then wrap matched terms in a search highlight mark."""
    text = str(value or '')
    clean_terms = [str(term) for term in (terms or []) if term]
    if not text or not clean_terms:
        return escape(text)
    pattern = re.compile(
        '|'.join(re.escape(term) for term in sorted(clean_terms, key=len, reverse=True)),
        re.IGNORECASE,
    )
    parts = []
    last = 0
    for match in pattern.finditer(text):
        if match.start() > last:
            parts.append(str(escape(text[last:match.start()])))
        parts.append('<mark class="search-hit">')
        parts.append(str(escape(match.group(0))))
        parts.append('</mark>')
        last = match.end()
    if last < len(text):
        parts.append(str(escape(text[last:])))
    return Markup(''.join(parts))


def _extract_arxiv_id(value):
    """Compatibility wrapper for older app-local call sites."""
    return extract_arxiv_id(value)


def _resolve_paper_arxiv_id(cursor, value):
    """Resolve raw arXiv input to the canonical stored paper ID, if present."""
    arxiv_id = _extract_arxiv_id(value)
    if not arxiv_id:
        return None

    cursor.execute("""
        SELECT arxiv_id
        FROM papers
        WHERE arxiv_id = %s
        ORDER BY id DESC
        LIMIT 1
    """, (arxiv_id,))
    paper = cursor.fetchone()
    if paper:
        return paper['arxiv_id']

    base_id = re.sub(r'v\d+$', '', arxiv_id, flags=re.IGNORECASE)
    cursor.execute("""
        SELECT arxiv_id
        FROM papers
        WHERE arxiv_base_id = %s
        ORDER BY arxiv_version DESC, id DESC
        LIMIT 1
    """, (base_id,))
    paper = cursor.fetchone()
    return paper['arxiv_id'] if paper else None


# ── Index page data cache ─────────────────────────────────────────────────────
# Pre-computed after each /fetch run; avoids DB queries for anonymous visitors.
_index_cache = {}   # {page_num: {papers, page, total_pages, total, total_authors, latest_date}}
_index_cache_version = None
_index_cache_last_checked = None
_index_cache_rebuild_after = None
_INDEX_CACHE_CHECK_INTERVAL = timedelta(seconds=60)
_index_cache_lock = Lock()

def _build_index_page(cursor, page, per_page, stats):
    """Query one page of papers and attach authors + keywords."""
    offset = (page - 1) * per_page
    cursor.execute("""
        SELECT id, arxiv_id, title, abstract, published_date, updated_date,
               journal_ref, doi, comment, primary_category,
               publication_url, publication_venue_key, publication_status
        FROM papers
        ORDER BY published_date DESC, id DESC
        LIMIT %s OFFSET %s
    """, (per_page, offset))
    papers = cursor.fetchall()
    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)
    total_pages = max(1, (stats['total'] + per_page - 1) // per_page)
    return {
        'papers': papers,
        'page': page,
        'total_pages': total_pages,
        'total': stats['total'],
        'total_authors': stats['total_authors'],
        'latest_date': stats['latest_date'],
    }

def rebuild_index_cache(refresh_stats=True):
    """Pre-warm the index cache for pages 1-2. Call after data changes."""
    global _index_cache, _index_cache_version
    global _index_cache_last_checked, _index_cache_rebuild_after
    with _index_cache_lock:
        row = refresh_site_stats() if refresh_stats else get_site_stats()
        conn = pymysql.connect(**DB_CONFIG, cursorclass=pymysql.cursors.DictCursor)
        cursor = conn.cursor()
        try:
            stats = {'total': row['paper_count'], 'total_authors': row['author_count'],
                     'latest_date': row['latest_date']}
            new_cache = {}
            for pg in (1, 2):
                new_cache[pg] = _build_index_page(cursor, pg, 20, stats)
        finally:
            cursor.close()
            conn.close()
        _index_cache = new_cache
        _index_cache_version = row['updated_at']
        _index_cache_last_checked = datetime.now()
        _index_cache_rebuild_after = None
        logger.info("Index cache rebuilt (pages 1-2, %d papers)", stats['total'])


def _index_cache_is_fresh():
    """Return whether the in-process cache matches the persisted stats row."""
    global _index_cache_last_checked, _index_cache_rebuild_after
    if not _index_cache or _index_cache_version is None:
        return False

    now = datetime.now()
    if _index_cache_rebuild_after and now >= _index_cache_rebuild_after:
        return False

    if (_index_cache_last_checked and
            now - _index_cache_last_checked < _INDEX_CACHE_CHECK_INTERVAL):
        return True

    try:
        stats = get_site_stats()
    except Exception as e:
        logger.warning("Could not check index cache freshness: %s", e)
        _index_cache_last_checked = now
        return True

    _index_cache_last_checked = now
    if not stats:
        return False
    _index_cache_rebuild_after = (
        stats.get('cache_rebuild_after') if stats.get('cache_dirty_at') else None
    )
    if index_cache_rebuild_due(stats, now=now):
        return False
    return stats and stats.get('updated_at') == _index_cache_version


app.extensions['rebuild_index_cache'] = rebuild_index_cache


def _clean_doi_title(title):
    """Strip publisher markup from DOI titles while preserving text content."""
    clean_title = re.sub(r'\{([^{}]*)\}', r'\1', title)
    clean_title = html.unescape(clean_title)
    if re.search(r'</?[A-Za-z][^>]*>', clean_title):
        clean_title = re.sub(r'<[^>]+>', '', clean_title)
    clean_title = ' '.join(clean_title.split())
    clean_title = re.sub(r'([(\[{])\s+', r'\1', clean_title)
    clean_title = re.sub(r'\s+([)\]}])', r'\1', clean_title)
    clean_title = re.sub(r'\s+([,;:.!?])', r'\1', clean_title)
    clean_title = re.sub(r'([)\]}])\s+-\s*', r'\1-', clean_title)
    return clean_title


def _reformat_doi_bibtex(raw_bib, doi):
    """Reformat a raw BibTeX string from doi.org to match our house style.

    - Key: ConcatenatedLastNames + Year (no 'x' suffix)
    - Lowercase field names, 2-space indent
    - Capital letters protected with {..}
    """
    # Parse entry type
    m = re.match(r'@(\w+)\s*\{', raw_bib)
    entry_type = m.group(1).lower() if m else 'article'

    # Extract fields from raw bibtex
    fields = {}
    # Match field = {value} or field = value patterns
    for fm in re.finditer(r'(\w+)\s*=\s*\{((?:[^{}]|\{[^{}]*\})*)\}', raw_bib):
        fields[fm.group(1).lower()] = fm.group(2).strip()

    # Extract authors and year for key generation
    author_str = fields.get('author', '')
    year = fields.get('year', '')

    # Parse author names for key: handle "Last, First and Last, First" format
    authors = []
    if author_str:
        for part in re.split(r'\s+and\s+', author_str):
            part = part.strip()
            if ',' in part:
                last = part.split(',')[0].strip()
            else:
                words = part.split()
                last = words[-1] if words else part
            authors.append(last)

    key = generate_bibtex_key(authors, year, published=True) if authors and year else None
    if not key:
        # Fallback: use first author underscore year from raw
        key = re.search(r'\{([^,]+)', raw_bib)
        key = key.group(1) if key else f"doi{year}"

    # Protect capitals in title
    title = fields.get('title', '')
    if title:
        fields['title'] = protect_capitals_for_bibtex(_clean_doi_title(title))

    # Build formatted output
    # Field order preference
    order = ['author', 'title', 'year', 'journal', 'volume', 'number',
             'pages', 'publisher', 'doi', 'url', 'issn', 'isbn', 'month']
    lines = [f"@{entry_type}{{{key},"]
    seen = set()
    for fname in order:
        if fname in fields:
            lines.append(f"  {fname} = {{{fields[fname]}}},")
            seen.add(fname)
    # Remaining fields not in preferred order
    for fname, val in fields.items():
        if fname not in seen:
            lines.append(f"  {fname} = {{{val}}},")
    # Remove trailing comma from last field
    if lines[-1].endswith(','):
        lines[-1] = lines[-1][:-1]
    lines.append("}")
    return '\n'.join(lines)


def _fetch_doi_bibtex(doi):
    """Fetch DOI BibTeX from doi.org and reformat it to match our style."""
    try:
        doi_url = f"https://doi.org/{doi}"
        headers = {'Accept': 'application/x-bibtex'}
        response = requests.get(doi_url, headers=headers, timeout=10)
        response.raise_for_status()
        raw = response.text.strip()
        if not raw or '@' not in raw[:50]:
            return None
        return _reformat_doi_bibtex(raw, doi)
    except requests.RequestException:
        return None


def _custom_doi_bibtex(doi, paper_data):
    """Generate a DOI BibTeX entry from local paper metadata."""
    year = (paper_data['published_date'].year
            if hasattr(paper_data['published_date'], 'year')
            else paper_data['published_date'])
    bibtex_key = generate_bibtex_key(paper_data.get('authors', []), year, published=True)
    author_str = ' and '.join(paper_data.get('authors', [])) if paper_data.get('authors') else 'Unknown'
    protected_title = protect_capitals_for_bibtex(paper_data['title'])

    fields = [
        ('author', author_str),
        ('title', protected_title),
        ('year', year),
        ('journal', paper_data.get('journal_ref')),
        ('doi', doi),
        ('url', f"https://doi.org/{doi}"),
    ]
    lines = [f"@article{{{bibtex_key},"]
    field_lines = [f"  {name} = {{{value}}}" for name, value in fields if value]
    lines.extend(f"{line}," for line in field_lines[:-1])
    if field_lines:
        lines.append(field_lines[-1])
    lines.append("}")
    return '\n'.join(lines)


def _custom_publication_bibtex(paper_data):
    """Generate a published BibTeX entry for a DOI-less publication URL."""
    year = (paper_data['published_date'].year
            if hasattr(paper_data['published_date'], 'year')
            else paper_data['published_date'])
    bibtex_key = generate_bibtex_key(paper_data.get('authors', []), year, published=True)
    author_str = ' and '.join(paper_data.get('authors', [])) if paper_data.get('authors') else 'Unknown'
    protected_title = protect_capitals_for_bibtex(paper_data['title'])

    fields = [
        ('author', author_str),
        ('title', protected_title),
        ('year', year),
        ('journal', paper_data.get('journal_ref')),
        ('url', paper_data.get('publication_url')),
    ]
    lines = [f"@article{{{bibtex_key},"]
    field_lines = [f"  {name} = {{{value}}}" for name, value in fields if value]
    lines.extend(f"{line}," for line in field_lines[:-1])
    if field_lines:
        lines.append(field_lines[-1])
    lines.append("}")
    return '\n'.join(lines)


def published_doi_bibtex(doi, paper_data=None):
    """Generate published BibTeX from DOI metadata, with local metadata fallback."""
    bibtex = _fetch_doi_bibtex(doi)
    if bibtex:
        return bibtex
    if paper_data:
        return _custom_doi_bibtex(doi, paper_data)
    return None


def doi2bib(doi, paper_data=None):
    """
    Generate BibTeX entry from DOI using content negotiation,
    or create a custom entry if paper_data is provided.

    Args:
        doi: DOI string
        paper_data: Optional dict with paper metadata for custom formatting

    Returns:
        BibTeX string or None on error
    """
    if paper_data:
        return _custom_doi_bibtex(doi, paper_data)
    return _fetch_doi_bibtex(doi)


app.teardown_appcontext(close_db_connection)


@app.route('/')
def index():
    """Homepage - list recent papers."""
    page = max(1, request.args.get('page', 1, type=int))
    per_page = 20

    # Serve from cache for anonymous visitors on pages 1-2
    if not session.get('user_id') and page in (1, 2):
        if page not in _index_cache or not _index_cache_is_fresh():
            try:
                rebuild_index_cache(refresh_stats=False)
            except Exception as e:
                logger.warning("Could not refresh index cache: %s", e)
        if page in _index_cache:
            cached = _index_cache[page]
            return render_template('index.html', **cached)

    offset = (page - 1) * per_page

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT paper_count, author_count, latest_date FROM site_stats WHERE id = 1")
    stats = cursor.fetchone()
    if stats:
        total        = stats['paper_count']
        total_authors = stats['author_count']
        latest_date  = stats['latest_date']
    else:
        cursor.execute("SELECT COUNT(*) as count FROM papers")
        total = cursor.fetchone()['count']
        cursor.execute("SELECT COUNT(*) as count FROM authors")
        total_authors = cursor.fetchone()['count']
        cursor.execute("SELECT MAX(published_date) as latest FROM papers")
        latest_date = cursor.fetchone()['latest']

    # Get papers for current page
    cursor.execute("""
        SELECT id, arxiv_id, title, abstract, published_date, updated_date,
               journal_ref, doi, comment, primary_category,
               publication_url, publication_venue_key, publication_status
        FROM papers
        ORDER BY published_date DESC, id DESC
        LIMIT %s OFFSET %s
    """, (per_page, offset))

    papers = cursor.fetchall()

    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)

    cursor.close()

    total_pages = (total + per_page - 1) // per_page

    return render_template('index.html',
                         papers=papers,
                         page=page,
                         total_pages=total_pages,
                         total=total,
                         total_authors=total_authors,
                         latest_date=latest_date)


@app.route('/paper/<path:arxiv_id>')
def paper_detail(arxiv_id):
    """Paper detail page."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, arxiv_id, title, abstract, published_date, updated_date,
               comment, journal_ref, doi, doi_status, primary_category,
               publication_url, publication_venue_key, publication_status,
               editor_note
        FROM papers
        WHERE arxiv_id = %s
    """, (arxiv_id,))

    paper = cursor.fetchone()

    if not paper:
        canonical_id = _resolve_paper_arxiv_id(cursor, arxiv_id)
        cursor.close()
        if canonical_id and canonical_id != arxiv_id:
            return redirect(url_for('paper_detail', arxiv_id=canonical_id))
        abort(404)

    paper['authors'] = get_paper_authors(cursor, paper['id'])

    cursor.execute("""
        SELECT k.phrase, k.score, k.url
        FROM paper_keywords pk
        JOIN keywords k ON pk.keyword_id = k.id
        WHERE pk.paper_id = %s
          AND k.active = 1
        ORDER BY k.score DESC, k.phrase ASC
    """, (paper['id'],))
    paper['keywords'] = cursor.fetchall()

    cursor.execute(
        "SELECT category FROM paper_categories WHERE paper_id = %s ORDER BY category",
        (paper['id'],)
    )
    paper['categories'] = [row['category'] for row in cursor.fetchall()]

    cursor.close()

    return render_template('paper.html', paper=paper)


@app.route('/api/bibtex/<path:arxiv_id>')
def bibtex(arxiv_id):
    """Generate arXiv BibTeX entry for a paper."""
    conn = get_db_connection()
    cursor = conn.cursor()

    canonical_id = _resolve_paper_arxiv_id(cursor, arxiv_id)
    if not canonical_id:
        cursor.close()
        abort(404)

    cursor.execute("""
        SELECT id, arxiv_id, title, published_date, journal_ref, doi
        FROM papers
        WHERE arxiv_id = %s
    """, (canonical_id,))

    paper = cursor.fetchone()

    if not paper:
        abort(404)

    paper['authors'] = get_paper_authors(cursor, paper['id'])
    cursor.close()

    bibtex = arxiv2bib(paper)
    return bibtex, 200, {'Content-Type': 'text/plain; charset=utf-8'}


@app.route('/api/doi-bibtex/<path:arxiv_id>')
def doi_bibtex(arxiv_id):
    """Generate published BibTeX entry for a paper with DOI."""
    conn = get_db_connection()
    cursor = conn.cursor()

    canonical_id = _resolve_paper_arxiv_id(cursor, arxiv_id)
    if not canonical_id:
        cursor.close()
        abort(404)

    cursor.execute("""
        SELECT id, arxiv_id, title, published_date, journal_ref, doi
        FROM papers
        WHERE arxiv_id = %s
    """, (canonical_id,))

    paper = cursor.fetchone()

    if not paper or not paper['doi']:
        abort(404)

    paper['authors'] = get_paper_authors(cursor, paper['id'])
    cursor.close()

    bibtex = published_doi_bibtex(paper['doi'], paper)
    if bibtex:
        return bibtex, 200, {'Content-Type': 'text/plain; charset=utf-8'}
    else:
        return "Error generating DOI BibTeX", 500, {'Content-Type': 'text/plain; charset=utf-8'}


@app.route('/api/publication-bibtex/<path:arxiv_id>')
def publication_bibtex(arxiv_id):
    """Generate published BibTeX for DOI or DOI-less publication metadata."""
    conn = get_db_connection()
    cursor = conn.cursor()

    canonical_id = _resolve_paper_arxiv_id(cursor, arxiv_id)
    if not canonical_id:
        cursor.close()
        abort(404)

    cursor.execute("""
        SELECT id, arxiv_id, title, published_date, journal_ref, doi,
               publication_url, publication_venue_key, publication_status
        FROM papers
        WHERE arxiv_id = %s
    """, (canonical_id,))

    paper = cursor.fetchone()

    if not paper or (not paper['doi'] and not paper['publication_url']):
        abort(404)

    paper['authors'] = get_paper_authors(cursor, paper['id'])
    cursor.close()

    if paper['doi']:
        bibtex = published_doi_bibtex(paper['doi'], paper)
    else:
        bibtex = _custom_publication_bibtex(paper)
    if bibtex:
        return bibtex, 200, {'Content-Type': 'text/plain; charset=utf-8'}
    return "Error generating publication BibTeX", 500, {'Content-Type': 'text/plain; charset=utf-8'}


@app.route('/tools')
def tools():
    """Tools page for BibTeX generation."""
    return render_template('tools.html')


@app.route('/authors')
def prolific_authors():
    """List authors with 50 or more papers."""
    sort = request.args.get('sort', 'count')
    if sort not in ('count', 'name'):
        sort = 'count'
    conn = get_db_connection()
    cursor = conn.cursor()
    if sort == 'name':
        order = "SUBSTRING_INDEX(a.name, ' ', -1) ASC, a.name ASC"
    else:
        order = "paper_count DESC, a.name ASC"
    cursor.execute(f"""
        SELECT a.name, a.slug, COUNT(*) AS paper_count
        FROM paper_authors pa
        JOIN authors a ON pa.author_id = a.id
        GROUP BY a.id, a.name, a.slug
        HAVING paper_count >= 50
        ORDER BY {order}
    """)
    authors = cursor.fetchall()
    cursor.close()
    # Split into 3 roughly equal columns
    n = len(authors)
    col_size = (n + 2) // 3
    columns = [authors[i:i + col_size] for i in range(0, n, col_size)]
    return render_template('authors.html', columns=columns, total=n, sort=sort)


@app.route('/keywords')
def keyword_cloud():
    """Keyword cloud — all active keywords sized by paper count."""
    import math
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT k.id, k.phrase, k.url, COUNT(pk.paper_id) AS paper_count
        FROM keywords k
        LEFT JOIN paper_keywords pk ON pk.keyword_id = k.id
        WHERE k.active = 1
        GROUP BY k.id, k.phrase, k.url
        HAVING paper_count > 0
        ORDER BY k.phrase
    """)
    keywords = cursor.fetchall()
    cursor.close()
    if keywords:
        hi = max(k['paper_count'] for k in keywords)
        lo = min(k['paper_count'] for k in keywords)
        lo_log = math.log(lo + 1)
        span = math.log(hi + 1) - lo_log or 1
        for k in keywords:
            k['weight'] = (math.log(k['paper_count'] + 1) - lo_log) / span

    # For admins: compute symcat suggestions for keywords without URLs
    suggestions = []
    if session.get('admin_logged_in') and sf_labels:
        from utils import suggest_sf_labels
        for kw in keywords:
            if kw['url']:
                continue
            kw_sugs = suggest_sf_labels(kw['phrase'], sf_labels)
            if kw_sugs:
                suggestions.append({'id': kw['id'], 'phrase': kw['phrase'],
                                    'suggestions': kw_sugs})

    return render_template('keywords.html', keywords=keywords,
                           symcat_suggestions=suggestions)


def _crossref_lookup_doi(title, authors, year):
    """Try to find a DOI via Crossref for a paper without one.

    Returns (doi, confidence) or (None, 0).
    """
    try:
        from doi_lookup import query_crossref, rank_crossref_matches, _last_name
        first_last = _last_name(authors[0]) if authors else ''
        items = query_crossref(title, first_last)
        ranked = rank_crossref_matches(title, authors, year, items)
        if ranked and ranked[0]['score'] >= 0.75 and ranked[0]['auto_eligible']:
            return ranked[0]['doi'], ranked[0]['score']
    except Exception:
        logger.debug("Crossref lookup failed for %s", title[:60], exc_info=True)
    return None, 0


def _generate_bibtex(input_text, lookup_doi=False):
    """Core BibTeX generation logic. Returns (result_dict, status_code).

    If lookup_doi is True and the paper has no DOI, attempt a Crossref lookup.
    """
    import xml.etree.ElementTree as ET

    if not input_text:
        return {'error': 'Please provide an arXiv ID or DOI'}, 400

    arxiv_id = _extract_arxiv_id(input_text)
    doi = None

    if not arxiv_id:
        if 'doi.org/' in input_text.lower():
            doi = input_text.split('doi.org/')[-1]
        elif re.match(r'^10\.\d+/', input_text):
            doi = input_text

    if arxiv_id:
        # Try local database first
        conn = get_db_connection()
        cursor = conn.cursor()
        paper = None
        canonical_id = _resolve_paper_arxiv_id(cursor, arxiv_id)
        if canonical_id:
            cursor.execute("""
                SELECT id, arxiv_id, title, published_date, journal_ref, doi
                FROM papers
                WHERE arxiv_id = %s
            """, (canonical_id,))
            paper = cursor.fetchone()

        if paper:
            paper['authors'] = get_paper_authors(cursor, paper['id'])
            cursor.close()
            result = {'arxiv': arxiv2bib(paper)}
            paper_doi = paper['doi']
            # Optionally look up DOI via Crossref
            if not paper_doi and lookup_doi:
                year = (paper['published_date'].year
                        if hasattr(paper['published_date'], 'year')
                        else int(str(paper['published_date'])[:4]))
                found_doi, conf = _crossref_lookup_doi(
                    paper['title'], paper['authors'], year)
                if found_doi:
                    paper_doi = found_doi
                    result['doi_lookup'] = {
                        'doi': found_doi, 'confidence': conf, 'source': 'crossref'}
            if paper_doi:
                published_bib = published_doi_bibtex(paper_doi, paper)
                if published_bib:
                    result['published'] = published_bib
            return result, 200

        cursor.close()
        # Fallback: fetch directly from arXiv API
        try:
            api_url = f"https://export.arxiv.org/api/query?id_list={arxiv_id}"
            resp = requests.get(api_url, timeout=10)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            ns = {'atom': 'http://www.w3.org/2005/Atom',
                  'arxiv': 'http://arxiv.org/schemas/atom'}
            entry = root.find('atom:entry', ns)
            if entry is None or entry.find('atom:title', ns) is None:
                return {'error': 'Paper not found on arXiv'}, 404
            entry_id_el = entry.find('atom:id', ns)
            entry_arxiv_id = (
                extract_arxiv_id(entry_id_el.text)
                if entry_id_el is not None and entry_id_el.text
                else arxiv_id
            )
            title = ' '.join(entry.find('atom:title', ns).text.split())
            authors = [a.find('atom:name', ns).text
                       for a in entry.findall('atom:author', ns)]
            published = entry.find('atom:published', ns).text[:4]
            doi_el = entry.find('arxiv:doi', ns)
            doi_val = doi_el.text.strip() if doi_el is not None else None
            journal_el = entry.find('arxiv:journal_ref', ns)
            journal_val = journal_el.text.strip() if journal_el is not None else None
            paper_data = {
                'arxiv_id': entry_arxiv_id, 'title': title, 'authors': authors,
                'published_date': published, 'journal_ref': journal_val, 'doi': doi_val,
            }
            result = {'arxiv': arxiv2bib(paper_data)}
            # Optionally look up DOI via Crossref
            if not doi_val and lookup_doi:
                found_doi, conf = _crossref_lookup_doi(title, authors, int(published))
                if found_doi:
                    doi_val = found_doi
                    result['doi_lookup'] = {
                        'doi': found_doi, 'confidence': conf, 'source': 'crossref'}
            if doi_val:
                published_bib = published_doi_bibtex(doi_val, paper_data)
                if published_bib:
                    result['published'] = published_bib
            return result, 200
        except Exception:
            logger.exception("arXiv API fallback failed for %s", arxiv_id)
            return {'error': 'Paper not found in database and arXiv lookup failed'}, 404

    elif doi:
        bibtex = published_doi_bibtex(doi)
        if bibtex:
            return {'published': bibtex}, 200
        return {'error': f'Could not resolve DOI: {doi}'}, 404

    return {'error': 'Could not parse input as arXiv ID or DOI'}, 400


@app.route('/api/generate-bibtex', methods=['POST'])
def generate_bibtex_api():
    """POST endpoint for the tools page (requires CSRF)."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Request body must be a JSON object'}), 400
    lookup = data.get('lookup_doi', False)
    result, status = _generate_bibtex(data.get('input', '').strip(),
                                      lookup_doi=bool(lookup))
    return jsonify(result), status


@app.route('/api/bibtex.json')
@csrf.exempt
def bibtex_json():
    """GET JSON API: /api/bibtex.json?id=2001.00092&lookup_doi=1"""
    input_text = request.args.get('id') or request.args.get('doi', '')
    lookup = request.args.get('lookup_doi', '')
    result, status = _generate_bibtex(input_text.strip(),
                                      lookup_doi=lookup in ('1', 'true', 'yes'))
    return jsonify(result), status


SEARCH_AUTHOR_STOPWORDS = {
    'a', 'an', 'and', 'by', 'for', 'from', 'in', 'of', 'on', 'or', 'the',
    'to', 'with',
}


def _search_author_terms(query):
    """Return significant tokens for matching a query against paper authors."""
    terms = []
    seen = set()
    for term in re.findall(r"[\w'-]+", query.lower()):
        term = term.strip("'-")
        if len(term) < 2 or term in SEARCH_AUTHOR_STOPWORDS or term in seen:
            continue
        seen.add(term)
        terms.append(term)
    return terms


def _author_search_condition(author_terms):
    """Build SQL requiring every term to appear among a paper's authors."""
    if not author_terms:
        return "0 = 1", []

    having = []
    params = []
    for term in author_terms:
        having.append("SUM(CASE WHEN LOWER(a.name) LIKE %s THEN 1 ELSE 0 END) > 0")
        params.append(f"%{term}%")

    return f"""
        EXISTS (
            SELECT 1
            FROM paper_authors pa
            JOIN authors a ON pa.author_id = a.id
            WHERE pa.paper_id = p.id
            GROUP BY pa.paper_id
            HAVING {' AND '.join(having)}
        )
    """, params


def _keyword_search_condition(keyword_terms):
    """Build SQL requiring every term to appear among active keywords/aliases."""
    if not keyword_terms:
        return "0 = 1", []

    having = []
    params = []
    for term in keyword_terms:
        having.append("""
            SUM(
                CASE
                    WHEN LOWER(k.phrase) LIKE %s OR LOWER(ka.alias) LIKE %s
                    THEN 1 ELSE 0
                END
            ) > 0
        """)
        like_term = f"%{term}%"
        params.extend([like_term, like_term])

    return f"""
        EXISTS (
            SELECT 1
            FROM paper_keywords pk_match
            JOIN keywords k ON k.id = pk_match.keyword_id
            LEFT JOIN keyword_aliases ka ON ka.keyword_id = k.id
            WHERE pk_match.paper_id = p.id
              AND k.active = 1
            GROUP BY pk_match.paper_id
            HAVING {' AND '.join(having)}
        )
    """, params


def _latest_search_date(cursor):
    cursor.execute("SELECT latest_date FROM site_stats WHERE id = 1")
    row = cursor.fetchone()
    return row['latest_date'] if row else None


def _papers_matching_bibtex_key(cursor, query):
    """Return papers whose generated arXiv or publication BibTeX key matches."""
    parsed_key = parse_bibtex_search_key(query)
    if not parsed_key:
        return None

    year = parsed_key['year']
    cursor.execute("""
        SELECT p.id, p.arxiv_id, p.title, p.abstract,
               p.published_date, p.updated_date, p.journal_ref, p.doi,
               p.publication_url, p.publication_venue_key, p.publication_status,
               p.comment, p.primary_category,
               auth.authors_str
        FROM papers p
        LEFT JOIN (
            SELECT pa.paper_id,
                   GROUP_CONCAT(a.name ORDER BY pa.author_order SEPARATOR '\t') AS authors_str
            FROM paper_authors pa
            JOIN authors a ON pa.author_id = a.id
            GROUP BY pa.paper_id
        ) auth ON p.id = auth.paper_id
        WHERE p.published_date >= %s
          AND p.published_date < %s
        ORDER BY p.published_date DESC, p.id DESC
    """, (date(year, 1, 1), date(year + 1, 1, 1)))

    matches = []
    for paper in cursor.fetchall():
        authors = [a for a in (paper.pop('authors_str') or '').split('\t') if a]
        keys = bibtex_keys_for_authors_year(authors, year)
        if parsed_key['key_lower'] in keys:
            paper['authors'] = authors
            matches.append(paper)
    return matches


def _cors_json(payload, status=200, max_age=3600):
    resp = jsonify(payload)
    resp.status_code = status
    resp.headers['Access-Control-Allow-Origin'] = '*'
    resp.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
    resp.headers['Access-Control-Max-Age'] = '86400'
    resp.headers['Cache-Control'] = f'public, max-age={max_age}'
    return resp


@app.route('/api/oeis-search', methods=['GET', 'OPTIONS'])
@csrf.exempt
def oeis_search_proxy():
    """Proxy OEIS JSON search for static symmetricfunctions.com tools."""
    if request.method == 'OPTIONS':
        return _cors_json({'ok': True}, 200)

    query = (request.args.get('q') or '').strip()
    limit = request.args.get('limit', default=3, type=int) or 3
    limit = max(1, min(limit, 10))

    if not query:
        return _cors_json({'ok': False, 'error': 'missing q parameter'}, 400, max_age=300)
    if len(query) > 5000:
        return _cors_json({'ok': False, 'error': 'query too long'}, 400, max_age=300)
    if not re.fullmatch(r'[-\d,\s]+', query):
        return _cors_json({'ok': False, 'error': 'query must be a comma-separated integer sequence'}, 400, max_age=300)

    try:
        upstream = requests.get(
            OEIS_SEARCH_URL,
            params={'q': query, 'fmt': 'json'},
            headers={'User-Agent': 'arxiv.symmetricfunctions.com OEIS proxy'},
            timeout=12,
        )
        upstream.raise_for_status()
        payload = upstream.json()
    except Exception as exc:
        logger.warning("OEIS proxy lookup failed for %r: %s", query[:120], exc)
        return _cors_json({'ok': False, 'error': 'OEIS lookup failed'}, 502, max_age=300)

    if isinstance(payload, list):
        raw_results = payload
    elif isinstance(payload, dict):
        raw_results = payload.get('results') or []
    else:
        raw_results = []

    if isinstance(raw_results, dict):
        raw_results = [raw_results]
    elif not isinstance(raw_results, list):
        raw_results = []
    results = []
    for item in raw_results[:limit]:
        number = item.get('number')
        try:
            anum = f"A{int(number):06d}"
        except (TypeError, ValueError):
            anum = None
        results.append({
            'number': number,
            'id': anum,
            'name': item.get('name', ''),
            'data': item.get('data', ''),
        })

    return _cors_json({
        'ok': True,
        'query': query,
        'count': len(raw_results),
        'results': results,
    }, 200, max_age=21600)


@app.route('/search')
def search():
    """Search papers by title, abstract, author, BibTeX key, or arXiv ID."""
    query = request.args.get('q', '').strip()[:500]  # cap at 500 chars
    sort  = request.args.get('sort', 'relevance')  # 'relevance' or 'date'
    if sort not in ('relevance', 'date'):
        sort = 'relevance'
    page  = max(1, request.args.get('page', 1, type=int))
    per_page = 20
    offset = (page - 1) * per_page

    if not query:
        return render_template('search.html', papers=[], query='', total=0, sort=sort)

    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Direct arXiv ID / URL → redirect to the paper page
    canonical_id = _resolve_paper_arxiv_id(cursor, query)
    if canonical_id:
        cursor.close()
        return redirect(url_for('paper_detail', arxiv_id=canonical_id))

    # 2. Exact author name match → redirect to their page
    cursor.execute(
        "SELECT slug FROM authors WHERE LOWER(name) = LOWER(%s) LIMIT 1",
        (query,)
    )
    author = cursor.fetchone()
    if author:
        cursor.close()
        return redirect(url_for('author_papers', author_slug=author['slug']))

    # 3. Exact keyword phrase match → redirect to keyword page
    cursor.execute(
        "SELECT phrase FROM keywords WHERE phrase = %s AND active = 1",
        (query.lower(),)
    )
    keyword = cursor.fetchone()
    if keyword:
        cursor.close()
        return redirect(url_for('keyword_papers', phrase=keyword['phrase']))

    # 4. Exact generated BibTeX key match
    bibtex_matches = _papers_matching_bibtex_key(cursor, query)
    if bibtex_matches:
        total = len(bibtex_matches)
        papers = bibtex_matches[offset:offset + per_page]
        attach_keywords(cursor, papers)
        search_terms = _annotate_search_matches(papers, query, forced_label='BibTeX key')
        latest_date = _latest_search_date(cursor)
        cursor.close()
        return render_template('search.html',
                               papers=papers,
                               query=query,
                               sort=sort,
                               search_terms=search_terms,
                               page=page,
                               total_pages=(total + per_page - 1) // per_page,
                               total=total,
                               latest_date=latest_date)

    # 5. Full-text / LIKE search on titles and abstracts
    latest_date = _latest_search_date(cursor)

    kw_subquery = """
        (SELECT pk.paper_id, COALESCE(SUM(k.score), 0) AS kw_score
         FROM paper_keywords pk
         JOIN keywords k ON pk.keyword_id = k.id
        GROUP BY pk.paper_id) kw
    """
    order_clause = ("author_match DESC, keyword_match DESC, text_score DESC, "
                    "kw_score DESC, p.published_date DESC, p.id DESC"
                    if sort == 'relevance'
                    else "p.published_date DESC, p.id DESC")

    words = query.split()
    use_fulltext = all(len(w) >= 3 for w in words) and len(words) > 0
    author_condition, author_params = _author_search_condition(
        _search_author_terms(query))
    keyword_condition, keyword_params = _keyword_search_condition(
        _search_highlight_terms(query))

    if use_fulltext:
        ft_query = '+' + ' +'.join(words)  # boolean mode: require all words

        cursor.execute(f"""
            SELECT COUNT(DISTINCT p.id) as count
            FROM papers p
            WHERE MATCH(p.title, p.abstract) AGAINST(%s IN BOOLEAN MODE)
               OR {author_condition}
               OR {keyword_condition}
        """, [ft_query] + author_params + keyword_params)
        total = cursor.fetchone()['count']

        cursor.execute(f"""
            SELECT p.id, p.arxiv_id, p.title, p.abstract,
                   p.published_date, p.updated_date, p.journal_ref, p.doi,
                   p.publication_url, p.publication_venue_key, p.publication_status,
                   p.comment, p.primary_category,
                   ({author_condition}) AS author_match,
                   ({keyword_condition}) AS keyword_match,
                   MATCH(p.title, p.abstract) AGAINST(%s IN BOOLEAN MODE) AS text_score,
                   COALESCE(kw.kw_score, 0) AS kw_score
            FROM papers p
            LEFT JOIN {kw_subquery} ON p.id = kw.paper_id
            WHERE MATCH(p.title, p.abstract) AGAINST(%s IN BOOLEAN MODE)
               OR {author_condition}
               OR {keyword_condition}
            ORDER BY {order_clause}
            LIMIT %s OFFSET %s
        """, (
            author_params + keyword_params + [ft_query, ft_query] +
            author_params + keyword_params + [per_page, offset]
        ))
    else:
        like_term = f"%{query}%"

        cursor.execute(f"""
            SELECT COUNT(DISTINCT p.id) as count FROM papers p
            WHERE p.title LIKE %s OR p.abstract LIKE %s
               OR {author_condition}
               OR {keyword_condition}
        """, [like_term, like_term] + author_params + keyword_params)
        total = cursor.fetchone()['count']

        cursor.execute(f"""
            SELECT p.id, p.arxiv_id, p.title, p.abstract,
                   p.published_date, p.updated_date, p.journal_ref, p.doi,
                   p.publication_url, p.publication_venue_key, p.publication_status,
                   p.comment, p.primary_category,
                   ({author_condition}) AS author_match,
                   ({keyword_condition}) AS keyword_match,
                   CASE
                       WHEN p.title LIKE %s THEN 2
                       WHEN p.abstract LIKE %s THEN 1
                       ELSE 0
                   END AS text_score,
                   COALESCE(kw.kw_score, 0) AS kw_score
            FROM papers p
            LEFT JOIN {kw_subquery} ON p.id = kw.paper_id
            WHERE p.title LIKE %s OR p.abstract LIKE %s
               OR {author_condition}
               OR {keyword_condition}
            ORDER BY {order_clause}
            LIMIT %s OFFSET %s
        """, (
            author_params + keyword_params + [like_term, like_term, like_term, like_term] +
            author_params + keyword_params + [per_page, offset]
        ))

    papers = cursor.fetchall()
    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)
    search_terms = _annotate_search_matches(papers, query)

    cursor.close()

    total_pages = (total + per_page - 1) // per_page

    return render_template('search.html',
                           papers=papers,
                           query=query,
                           sort=sort,
                           search_terms=search_terms,
                           page=page,
                           total_pages=total_pages,
                           total=total,
                           latest_date=latest_date)


@app.route('/keyword/<path:phrase>')
def keyword_papers(phrase):
    """List papers tagged with a specific keyword, ordered by date."""
    phrase = unquote(phrase).replace('+', ' ')  # handle both %20 and + encodings
    page = max(1, request.args.get('page', 1, type=int))
    per_page = 20
    offset = (page - 1) * per_page

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, phrase, score, url FROM keywords WHERE phrase = %s AND active = 1", (phrase,))
    keyword = cursor.fetchone()
    if not keyword:
        abort(404)

    cursor.execute("""
        SELECT COUNT(*) as count FROM paper_keywords WHERE keyword_id = %s
    """, (keyword['id'],))
    total = cursor.fetchone()['count']

    cursor.execute("""
        SELECT p.id, p.arxiv_id, p.title, p.abstract,
               p.published_date, p.updated_date, p.journal_ref, p.doi,
               p.publication_url, p.publication_venue_key, p.publication_status,
               p.comment, p.primary_category
        FROM paper_keywords pk
        JOIN papers p ON pk.paper_id = p.id
        WHERE pk.keyword_id = %s
        ORDER BY p.published_date DESC, p.id DESC
        LIMIT %s OFFSET %s
    """, (keyword['id'], per_page, offset))
    papers = cursor.fetchall()

    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)

    # Watch state
    watching = False
    user_id = session.get('user_id')
    if user_id:
        cursor.execute(
            "SELECT 1 FROM user_watched_keywords WHERE user_id=%s AND keyword_id=%s",
            (user_id, keyword['id'])
        )
        watching = cursor.fetchone() is not None

    # Admin: fetch aliases and all keyword phrases for autocomplete
    cursor.execute(
        "SELECT id, alias FROM keyword_aliases WHERE keyword_id=%s ORDER BY alias",
        (keyword['id'],)
    )
    aliases = cursor.fetchall()

    all_kw_phrases = []
    url_suggestions = []
    if session.get('admin_logged_in'):
        cursor.execute(
            "SELECT phrase FROM keywords WHERE active = 1 ORDER BY phrase"
        )
        all_kw_phrases = [row['phrase'] for row in cursor.fetchall()]

        # Suggest symcat anchors if keyword has no URL
        if not keyword['url'] and sf_labels:
            phrase_lower = keyword['phrase'].lower()
            words = phrase_lower.split()
            phrase_norm = phrase_lower.replace(' ', '').replace('-', '').replace('_', '')
            for key, label in sf_labels.items():
                title_lower = label['title'].lower()
                key_lower = key.lower()
                key_norm = key_lower.replace('-', '').replace('_', '')
                if phrase_lower == title_lower:
                    url_suggestions.insert(0, (key, label, 'exact title'))
                elif key_norm == phrase_norm:
                    url_suggestions.insert(0, (key, label, 'key match'))
                elif (len(phrase_norm) >= 4 and
                      (key_norm.startswith(phrase_norm) or phrase_norm.startswith(key_norm))):
                    url_suggestions.insert(0, (key, label, 'key prefix'))
                elif phrase_lower in title_lower:
                    url_suggestions.append((key, label, 'in title'))
                elif title_lower in phrase_lower:
                    url_suggestions.append((key, label, 'title in phrase'))
                elif (len(phrase_norm) >= 4 and
                      (phrase_norm in key_norm or key_norm in phrase_norm)):
                    url_suggestions.append((key, label, 'key substr'))
                elif len(words) > 1 and all(w in key_norm for w in words):
                    url_suggestions.append((key, label, 'words in key'))
                elif len(words) > 1 and all(w in title_lower for w in words):
                    url_suggestions.append((key, label, 'words in title'))
            url_suggestions = url_suggestions[:8]

    cursor.close()

    total_pages = (total + per_page - 1) // per_page
    return render_template('keyword.html',
                           keyword=keyword,
                           papers=papers,
                           page=page,
                           total_pages=total_pages,
                           total=total,
                           watching=watching,
                           aliases=aliases,
                           all_kw_phrases=all_kw_phrases,
                           url_suggestions=url_suggestions)


@app.route('/category/<path:cat>')
def category_papers(cat):
    """List papers with a given arXiv subject category."""
    page = max(1, request.args.get('page', 1, type=int))
    per_page = 20
    offset = (page - 1) * per_page

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT COUNT(*) as count FROM paper_categories WHERE category = %s", (cat,)
    )
    total = cursor.fetchone()['count']
    if not total:
        abort(404)

    cursor.execute("""
        SELECT p.id, p.arxiv_id, p.title, p.abstract,
               p.published_date, p.updated_date, p.journal_ref, p.doi,
               p.publication_url, p.publication_venue_key, p.publication_status,
               p.comment, p.primary_category
        FROM paper_categories pc
        JOIN papers p ON pc.paper_id = p.id
        WHERE pc.category = %s
        ORDER BY p.published_date DESC, p.id DESC
        LIMIT %s OFFSET %s
    """, (cat, per_page, offset))
    papers = cursor.fetchall()

    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)

    cursor.close()

    total_pages = (total + per_page - 1) // per_page
    return render_template('category.html',
                           cat=cat,
                           papers=papers,
                           page=page,
                           total_pages=total_pages,
                           total=total)


@app.route('/author/<author_slug>')
def author_papers(author_slug):
    """List all papers by a specific author (looked up by slug)."""
    page = max(1, request.args.get('page', 1, type=int))
    per_page = 20
    offset = (page - 1) * per_page

    conn = get_db_connection()
    cursor = conn.cursor()

    # Look up by slug first, fall back to name (for old-format URLs)
    cursor.execute("SELECT id, name, slug FROM authors WHERE slug = %s", (author_slug,))
    author = cursor.fetchone()
    if not author:
        # Fall back: try matching by exact name (old URLs with spaces)
        cursor.execute("SELECT id, name, slug FROM authors WHERE name = %s", (author_slug,))
        author = cursor.fetchone()
    if not author:
        abort(404)

    # Redirect old-format URLs to the slug URL
    if author.get('slug') and author_slug != author['slug']:
        return redirect(url_for('author_papers', author_slug=author['slug'], page=page), code=301)

    # Get latest published date
    cursor.execute("SELECT MAX(published_date) as latest FROM papers")
    latest_date = cursor.fetchone()['latest']

    # Get total count
    cursor.execute("""
        SELECT COUNT(*) as count
        FROM papers p
        JOIN paper_authors pa ON p.id = pa.paper_id
        WHERE pa.author_id = %s
    """, (author['id'],))
    total = cursor.fetchone()['count']

    # Get papers
    cursor.execute("""
        SELECT p.id, p.arxiv_id, p.title, p.abstract,
               p.published_date, p.updated_date, p.journal_ref, p.doi,
               p.publication_url, p.publication_venue_key, p.publication_status,
               p.comment, p.primary_category
        FROM papers p
        JOIN paper_authors pa ON p.id = pa.paper_id
        WHERE pa.author_id = %s
        ORDER BY p.published_date DESC, p.id DESC
        LIMIT %s OFFSET %s
    """, (author['id'], per_page, offset))

    papers = cursor.fetchall()

    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)

    # Watch state
    watching = False
    user_id = session.get('user_id')
    if user_id:
        cursor.execute(
            "SELECT 1 FROM user_watched_authors WHERE user_id=%s AND author_id=%s",
            (user_id, author['id'])
        )
        watching = cursor.fetchone() is not None

    cursor.close()

    total_pages = (total + per_page - 1) // per_page

    return render_template('author.html',
                         author=author,
                         papers=papers,
                         page=page,
                         total_pages=total_pages,
                         total=total,
                         latest_date=latest_date,
                         watching=watching)


@app.route('/browse')
def browse_by_date():
    """Browse papers by calendar date."""
    year = request.args.get('year', datetime.now().year, type=int)

    conn = get_db_connection()
    cursor = conn.cursor()

    # Get paper counts by date for the year
    cursor.execute("""
        SELECT DATE(published_date) as date, COUNT(*) as count
        FROM papers
        WHERE YEAR(published_date) = %s
        GROUP BY DATE(published_date)
    """, (year,))

    date_counts = {row['date']: row['count'] for row in cursor.fetchall()}

    # Get available years with paper counts
    cursor.execute("""
        SELECT YEAR(published_date) as year, COUNT(*) as count
        FROM papers
        GROUP BY YEAR(published_date)
        ORDER BY year DESC
    """)
    available_years = [(row['year'], row['count']) for row in cursor.fetchall()]

    cursor.close()

    # Build calendar data for each month
    month_data = []
    month_names = ['', 'January', 'February', 'March', 'April', 'May', 'June',
                   'July', 'August', 'September', 'October', 'November', 'December']

    for month in range(1, 13):
        cal = calendar.monthcalendar(year, month)
        days = []
        for week in cal:
            for day in week:
                if day == 0:
                    days.append({'day': 0, 'count': 0})
                else:
                    date_obj = date(year, month, day)
                    count = date_counts.get(date_obj, 0)
                    days.append({
                        'day': day,
                        'count': count,
                        'date_str': f"{year:04d}-{month:02d}-{day:02d}"
                    })

        month_data.append({
            'name': month_names[month],
            'days': days
        })

    return render_template('browse.html',
                         year=year,
                         month_data=month_data,
                         available_years=available_years)


@app.route('/date/<date_str>')
def papers_by_date(date_str):
    """Show papers from a specific date."""
    try:
        date = datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        abort(404)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, arxiv_id, title, abstract, published_date, updated_date,
               journal_ref, doi, comment, primary_category,
               publication_url, publication_venue_key, publication_status
        FROM papers
        WHERE DATE(published_date) = %s
        ORDER BY id DESC
    """, (date,))

    papers = cursor.fetchall()

    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)

    cursor.close()

    return render_template('date.html',
                         date=date,
                         papers=papers)


@app.route('/random')
def random_paper():
    """Redirect to a random paper."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT MIN(id) as lo, MAX(id) as hi FROM papers")
    bounds = cursor.fetchone()
    if not bounds or not bounds['lo']:
        abort(404)
    rand_id = random.randint(bounds['lo'], bounds['hi'])
    cursor.execute("SELECT arxiv_id FROM papers WHERE id >= %s LIMIT 1", (rand_id,))
    paper = cursor.fetchone()
    cursor.close()
    if not paper:
        abort(404)
    return redirect(url_for('paper_detail', arxiv_id=paper['arxiv_id']))


@app.route('/api/author-bibtex/<author_slug>')
def author_bibtex(author_slug):
    """Generate BibTeX for all papers by an author."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, name FROM authors WHERE slug = %s", (author_slug,))
    author = cursor.fetchone()
    if not author:
        cursor.execute("SELECT id, name FROM authors WHERE name = %s", (author_slug,))
        author = cursor.fetchone()
    if not author:
        abort(404)

    cursor.execute("""
        SELECT p.id, p.arxiv_id, p.title, p.published_date, p.journal_ref, p.doi
        FROM papers p
        JOIN paper_authors pa ON p.id = pa.paper_id
        WHERE pa.author_id = %s
        ORDER BY p.published_date DESC
    """, (author['id'],))

    papers = cursor.fetchall()
    attach_authors(cursor, papers)
    attach_keywords(cursor, papers)
    entries = []
    for paper in papers:
        # Always include arXiv entry
        entries.append(arxiv2bib(paper))
        # If published, also include the published entry
        if paper.get('doi'):
            pub_bib = published_doi_bibtex(paper['doi'], paper)
            if pub_bib:
                entries.append(pub_bib)

    cursor.close()

    bibtex_all = '\n\n'.join(entries)
    return bibtex_all, 200, {'Content-Type': 'text/plain; charset=utf-8'}


@app.route('/fetch', methods=['POST'])
@csrf.exempt
def fetch_papers():
    """Fetch recent papers from arXiv using a header-carried secret."""
    authorization = request.headers.get('Authorization', '')
    bearer = authorization[7:].strip() if authorization.startswith('Bearer ') else ''
    key = request.headers.get('X-Fetch-Secret', '') or bearer

    if not FETCH_SECRET or not hmac.compare_digest(key, FETCH_SECRET):
        logger.warning("Unauthorized /fetch attempt from %s", request.remote_addr)
        abort(403)

    payload = request.get_json(silent=True) or {}
    raw_days = request.form.get('days', payload.get('days'))
    try:
        days = int(raw_days) if raw_days not in (None, '') else None
    except (TypeError, ValueError):
        return jsonify({'error': 'days must be an integer'}), 400
    if days is not None:
        days = max(1, min(days, 30))
    logger.info(
        "/fetch triggered: %s from %s",
        f'days={days}' if days is not None else 'database checkpoint',
        request.remote_addr,
    )

    from fetch_arxiv import fetch_lock, fetch_recent_papers
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        with fetch_lock():
            fetch_recent_papers(days=days, retry_delays=())

    # Rebuild the index page cache with fresh data
    rebuild_index_cache()

    return output.getvalue(), 200, {'Content-Type': 'text/plain; charset=utf-8'}


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=app.config.get('DEBUG', False))
