"""
admin.py - Admin blueprint for keyword management

Candidate statuses:
    ignore  — not math / typo / boilerplate; excluded from everything
    math    — valid math word but too broad alone (e.g. "point", "space")
    useful  — actively tag papers and contribute to relevance score

Routes:
    /admin/              → redirect to candidates
    /admin/login         → password login
    /admin/logout        → clear session
    /admin/candidates    → browse keywords.csv and triage
    /admin/keywords      → list all useful keywords (inline-editable)
    /admin/keywords/<id>/inline  → AJAX: update phrase/url
    /admin/keywords/<id>/merge   → AJAX: merge keyword into another (becomes alias)
    /admin/keywords/<id>/score   → AJAX: update score
    /admin/keywords/<id>/aliases/add    → AJAX: add alias
    /admin/keywords/<id>/aliases/<aid>/delete → AJAX: remove alias
    /admin/keywords/<id>/delete  → delete a keyword
    /admin/retag                 → re-tag papers by date range
    /admin/paper/<arxiv_id>/refetch → AJAX: re-fetch a paper from arXiv
"""

import os
import csv
import hmac
import re
import functools
import time
from collections import defaultdict, deque
from datetime import date as date_type, datetime
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse, urljoin

from flask import (Blueprint, render_template, request, redirect,
                   url_for, session, flash, abort, jsonify, g, current_app)
import logging
import pymysql
from config import ADMIN_PASSWORD
from db import get_db_connection
from publication import (
    normalize_doi,
    parse_publication_input,
    publication_venue_label,
)
from site_stats import mark_index_cache_dirty
from title_matching import (
    author_changes, normalize_title, summarize_author_list_for_display,
    title_similarity,
)

logger = logging.getLogger(__name__)

admin = Blueprint('admin', __name__, url_prefix='/admin')
_LOGIN_WINDOW_SECONDS = 15 * 60
_LOGIN_MAX_FAILURES = 5
_login_failures = defaultdict(deque)
_login_failures_lock = Lock()

# Path to keywords.csv (one level up from src/)
CANDIDATES_CSV = os.path.join(os.path.dirname(__file__), '..', 'keywords.csv')

_SF_URL_RE = re.compile(
    r'(?:https?://)?(?:www\.)?symmetricfunctions\.com/[^#]*#(.+)', re.I)

def _normalize_kw_url(url):
    """Strip symmetricfunctions.com URLs down to just the anchor ID."""
    if not url:
        return url
    m = _SF_URL_RE.match(url.strip())
    return m.group(1) if m else url


def _mark_index_cache_dirty():
    """Schedule a debounced rebuild of cached anonymous paper-card data."""
    try:
        mark_index_cache_dirty()
    except Exception as e:
        logger.warning("Could not mark index cache dirty: %s", e)


def _merge_hexagon_keyword_links(cursor, source_id, target_id):
    """Keep Hexagon tags when their keyword is absorbed into another keyword."""
    cursor.execute("""
        INSERT IGNORE INTO hexagon_work_keywords (work_id, keyword_id)
        SELECT work_id, %s FROM hexagon_work_keywords WHERE keyword_id = %s
    """, (target_id, source_id))


def _cron_log_path():
    """Return the configured cron log path used by cron_update.sh."""
    explicit = os.environ.get('ARXIV_CRON_LOG')
    if explicit:
        return Path(explicit).expanduser()
    log_dir = os.environ.get('ARXIV_CRON_LOG_DIR')
    base = Path(log_dir).expanduser() if log_dir else Path.home() / 'logs'
    wrapper_log = base / 'arxiv-update.log'
    if wrapper_log.exists():
        return wrapper_log
    legacy_log = base / 'fetch.log'
    if legacy_log.exists():
        return legacy_log
    return wrapper_log


def _tail_text_file(path, max_lines=200, max_bytes=200_000):
    """Return the last max_lines of a text file without reading huge logs."""
    try:
        with path.open('rb') as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes), os.SEEK_SET)
            data = f.read().decode('utf-8', errors='replace')
    except FileNotFoundError:
        return ''
    lines = data.splitlines()
    return '\n'.join(lines[-max_lines:])


def _cron_log_summary(log_text):
    """Extract a compact run summary from cron_update.sh log lines."""
    lines = log_text.splitlines()
    last_start = None
    last_start_idx = None
    last_complete = None
    last_complete_idx = None
    last_failure = None
    last_failure_idx = None
    last_skip = None
    last_doi_start = None
    last_doi_start_idx = None
    last_doi_complete = None
    last_doi_complete_idx = None
    last_doi_skip = None
    last_doi_skip_idx = None
    for idx, line in enumerate(lines):
        if 'Starting scheduled arXiv update' in line:
            last_start = line
            last_start_idx = idx
        elif 'Scheduled arXiv update complete' in line:
            last_complete = line
            last_complete_idx = idx
        elif 'Scheduled arXiv update failed' in line:
            last_failure = line
            last_failure_idx = idx
        elif 'Previous update still running' in line:
            last_skip = line
        elif 'Starting DOI discovery' in line:
            last_doi_start = line
            last_doi_start_idx = idx
        elif 'DOI discovery complete' in line:
            last_doi_complete = line
            last_doi_complete_idx = idx
        elif 'DOI discovery skipped' in line:
            last_doi_skip = line
            last_doi_skip_idx = idx

    if not lines:
        status = 'No log yet'
    elif last_failure and (
        last_complete_idx is None or last_failure_idx > last_complete_idx
    ):
        status = 'Last run failed'
    elif last_complete and (
        last_start_idx is None or last_complete_idx >= last_start_idx
    ):
        status = 'Last run completed'
    elif last_start:
        status = 'Last run started; no completion line in tail'
    elif last_skip:
        status = 'Last recorded run skipped because another run was active'
    else:
        status = 'Log found'

    return {
        'status': status,
        'last_start': last_start,
        'last_complete': last_complete,
        'last_failure': last_failure,
        'last_skip': last_skip,
        'last_doi_start': last_doi_start,
        'last_doi_complete': last_doi_complete,
        'last_doi_skip': last_doi_skip,
        '_last_start_idx': last_start_idx,
        '_last_complete_idx': last_complete_idx,
        '_last_failure_idx': last_failure_idx,
        '_last_doi_start_idx': last_doi_start_idx,
        '_last_doi_complete_idx': last_doi_complete_idx,
        '_last_doi_skip_idx': last_doi_skip_idx,
    }


def _doi_attention_snapshot(cursor, min_age_days=180, recheck_days=180):
    """Return the manual-review queue and automated DOI scan backlog."""
    cursor.execute("""
        SELECT COUNT(*) AS pending
        FROM doi_candidates
        WHERE status = 'pending'
    """)
    pending_row = cursor.fetchone() or {}
    cursor.execute("""
        SELECT COUNT(*) AS eligible, MIN(p.published_date) AS oldest
        FROM papers p
        WHERE p.doi IS NULL
          AND (p.doi_status IS NULL OR p.doi_status NOT IN ('skipped'))
          AND p.published_date <= DATE_SUB(CURDATE(), INTERVAL %s DAY)
          AND (
              p.doi_checked_at IS NULL
              OR p.doi_checked_at < DATE_SUB(NOW(), INTERVAL %s DAY)
          )
          AND NOT EXISTS (
              SELECT 1 FROM doi_candidates dc
              WHERE dc.paper_id = p.id
                AND dc.status IN ('pending', 'approved')
          )
    """, (min_age_days, recheck_days))
    eligible_row = cursor.fetchone() or {}
    return {
        'pending': int(pending_row.get('pending') or 0),
        'eligible': int(eligible_row.get('eligible') or 0),
        'oldest_eligible': eligible_row.get('oldest'),
    }


def _cron_attention(log_path, log_text, now_ts=None):
    """Return admin attention items for missing, failed, or stale cron work."""
    summary = _cron_log_summary(log_text)
    href = url_for('admin.cron')
    if not log_path.exists():
        return [{
            'level': 'danger',
            'message': 'The scheduled update has no log file yet.',
            'href': href,
            'label': 'Check cron',
        }]

    now_ts = time.time() if now_ts is None else now_ts
    age_hours = max(0, now_ts - log_path.stat().st_mtime) / 3600
    complete_idx = summary['_last_complete_idx']
    failure_idx = summary['_last_failure_idx']
    start_idx = summary['_last_start_idx']
    items = []

    if failure_idx is not None and (
        complete_idx is None or failure_idx > complete_idx
    ):
        items.append({
            'level': 'danger',
            'message': 'The most recent scheduled arXiv/DOI update failed.',
            'href': href,
            'label': 'View cron log',
        })
    elif start_idx is not None and (
        complete_idx is None or start_idx > complete_idx
    ) and age_hours > 2:
        items.append({
            'level': 'danger',
            'message': 'The scheduled update started but has not completed.',
            'href': href,
            'label': 'View cron log',
        })
    elif age_hours > 80:
        items.append({
            'level': 'danger',
            'message': f'The scheduled update log is stale ({age_hours / 24:.1f} days).',
            'href': href,
            'label': 'Check cron',
        })

    doi_complete_idx = summary['_last_doi_complete_idx']
    doi_start_idx = summary['_last_doi_start_idx']
    doi_skip_idx = summary['_last_doi_skip_idx']
    if doi_skip_idx is not None and (
        doi_complete_idx is None or doi_skip_idx > doi_complete_idx
    ):
        items.append({
            'level': 'warning',
            'message': 'The latest scheduled update skipped DOI discovery.',
            'href': href,
            'label': 'Check DOI cron',
        })
    elif doi_start_idx is not None and (
        doi_complete_idx is None or doi_start_idx > doi_complete_idx
    ) and age_hours > 2:
        items.append({
            'level': 'danger',
            'message': 'The DOI scan started but has no completion record.',
            'href': href,
            'label': 'View cron log',
        })
    elif doi_complete_idx is None:
        items.append({
            'level': 'warning',
            'message': 'No successful scheduled DOI scan is recorded in the current log.',
            'href': href,
            'label': 'Check DOI cron',
        })

    return items


def _admin_attention_items():
    """Build the small action queue displayed below the admin navigation."""
    log_path = _cron_log_path()
    items = _cron_attention(log_path, _tail_text_file(log_path))

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        snapshot = _doi_attention_snapshot(cursor)
        cursor.close()
    except Exception:
        logger.exception('Could not read DOI attention state')
        items.append({
            'level': 'danger',
            'message': 'The DOI review queue could not be read.',
            'href': url_for('admin.cron'),
            'label': 'Check system status',
        })
        return items

    if snapshot['pending']:
        noun = 'match' if snapshot['pending'] == 1 else 'matches'
        verb = 'needs' if snapshot['pending'] == 1 else 'need'
        items.append({
            'level': 'warning',
            'message': (
                f"{snapshot['pending']:,} DOI {noun} {verb} manual review."
            ),
            'href': url_for('admin.dois', show='pending'),
            'label': 'Review matches',
        })

    try:
        backlog_warning = int(os.environ.get('DOI_BACKLOG_WARNING', '1000'))
    except ValueError:
        backlog_warning = 1000
    if snapshot['eligible'] >= backlog_warning:
        items.append({
            'level': 'warning',
            'message': (
                f"{snapshot['eligible']:,} papers are waiting for automated "
                'DOI checks.'
            ),
            'href': url_for('admin.cron'),
            'label': 'Review scanner health',
        })

    return items

# Simple module-level cache for the CSV
_candidates_cache = None
_candidates_mtime = None


def load_candidates():
    """Load keywords.csv, refreshing cache if file has changed."""
    global _candidates_cache, _candidates_mtime
    try:
        mtime = os.path.getmtime(CANDIDATES_CSV)
        if _candidates_cache is None or mtime != _candidates_mtime:
            with open(CANDIDATES_CSV, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                _candidates_cache = [
                    {
                        'phrase': row['phrase'],
                        'paper_count': int(row['paper_count']),
                        'word_count': int(row['word_count']),
                    }
                    for row in reader
                ]
            _candidates_mtime = mtime
    except FileNotFoundError:
        _candidates_cache = []
    return _candidates_cache



def login_required(f):
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        if not session.get('admin_logged_in'):
            login_url = url_for('admin.login', next=request.url)
            wants_json = (
                request.headers.get('X-Requested-With') == 'XMLHttpRequest'
                or (request.accept_mimetypes.accept_json
                    and not request.accept_mimetypes.accept_html)
            )
            if wants_json:
                return jsonify({'ok': False, 'error': 'auth required', 'login_url': login_url}), 401
            return redirect(login_url)
        return f(*args, **kwargs)
    return wrapped


def _get_reviewed(cursor):
    """Return (useful_set, aliases_map, math_set, ignored_set) from DB.

    aliases_map: alias phrase -> canonical keyword phrase
    """
    cursor.execute("SELECT phrase FROM keywords")
    useful = {row['phrase'] for row in cursor.fetchall()}
    cursor.execute("""
        SELECT ka.alias, k.phrase AS canonical
        FROM keyword_aliases ka
        JOIN keywords k ON k.id = ka.keyword_id
    """)
    aliases_map = {row['alias']: row['canonical'] for row in cursor.fetchall()}
    cursor.execute("SELECT phrase FROM math_words")
    math = {row['phrase'] for row in cursor.fetchall()}
    cursor.execute("SELECT phrase FROM ignored_candidates")
    ignored = {row['phrase'] for row in cursor.fetchall()}
    return useful, aliases_map, math, ignored


def _phrase_status(phrase, useful, aliases_map, math, ignored):
    if phrase in useful:
        return 'useful'
    if phrase in aliases_map:
        return 'alias'
    if phrase in math:
        return 'math'
    if phrase in ignored:
        return 'ignore'
    return 'unreviewed'


def _candidate_review_counts(cursor):
    """Return counts for candidate review statuses shown in the admin UI."""
    cursor.execute("SELECT COUNT(*) AS n FROM keywords")
    useful_count = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM math_words")
    math_count = cursor.fetchone()['n']
    cursor.execute("SELECT COUNT(*) AS n FROM ignored_candidates")
    ignored_count = cursor.fetchone()['n']
    return {
        'useful_count': useful_count,
        'math_count': math_count,
        'ignored_count': ignored_count,
    }


# ── Auth ─────────────────────────────────────────────────────────────────────

def _is_safe_redirect(target):
    """Return True only if target resolves to the same host (prevents open redirect)."""
    ref = urlparse(request.host_url)
    test = urlparse(urljoin(request.host_url, target))
    return test.scheme in ('http', 'https') and test.netloc == ref.netloc


def _admin_login_limited(remote_addr, record_failure=False):
    """Apply a small per-process failed-login limit for the admin password."""
    now = time.monotonic()
    key = remote_addr or 'unknown'
    with _login_failures_lock:
        attempts = _login_failures[key]
        while attempts and attempts[0] <= now - _LOGIN_WINDOW_SECONDS:
            attempts.popleft()
        if record_failure:
            attempts.append(now)
        return len(attempts) >= _LOGIN_MAX_FAILURES


def _clear_admin_login_failures(remote_addr):
    with _login_failures_lock:
        _login_failures.pop(remote_addr or 'unknown', None)


@admin.route('/')
@login_required
def index():
    return redirect(url_for('admin.candidates'))


@admin.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if _admin_login_limited(request.remote_addr):
            response = render_template('admin/login.html'), 429
            logger.warning("Rate-limited admin login from %s", request.remote_addr)
            return response
        password = request.form.get('password', '')
        if ADMIN_PASSWORD and hmac.compare_digest(password, ADMIN_PASSWORD):
            _clear_admin_login_failures(request.remote_addr)
            session['admin_logged_in'] = True
            logger.info("Admin login successful from %s", request.remote_addr)
            next_url = request.args.get('next', '')
            # Only allow redirects to same-host paths (prevent open redirect)
            if next_url and _is_safe_redirect(next_url):
                return redirect(next_url)
            return redirect(url_for('admin.candidates'))
        logger.warning("Failed admin login attempt from %s", request.remote_addr)
        _admin_login_limited(request.remote_addr, record_failure=True)
        flash('Wrong password.')
    return render_template('admin/login.html')


@admin.route('/logout', methods=['POST'])
def logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin.login'))


# ── Candidates ────────────────────────────────────────────────────────────────

@admin.route('/candidates')
@login_required
def candidates():
    min_words = request.args.get('min_words',  2,  type=int)
    max_words = request.args.get('max_words',  4,  type=int)
    min_count = request.args.get('min_count',  10, type=int)
    search    = request.args.get('search', '').strip().lower()
    show      = request.args.get('show', 'unreviewed')  # unreviewed|useful|math|ignore|all
    page      = request.args.get('page', 1, type=int)
    per_page  = 50

    all_candidates = load_candidates()

    conn = get_db_connection()
    cursor = conn.cursor()
    useful, aliases_map, math, ignored = _get_reviewed(cursor)
    cursor.close()

    filtered = []
    for c in all_candidates:
        if not (min_words <= c['word_count'] <= max_words):
            continue
        if c['paper_count'] < min_count:
            continue
        if search and search not in c['phrase']:
            continue
        status = _phrase_status(c['phrase'], useful, aliases_map, math, ignored)
        if show != 'all' and status != show:
            continue
        extra = {'alias_of': aliases_map.get(c['phrase'])} if status == 'alias' else {}
        filtered.append({**c, 'status': status, **extra})

    total = len(filtered)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = min(page, total_pages)
    page_candidates = filtered[(page - 1) * per_page: page * per_page]

    return render_template(
        'admin/candidates.html',
        candidates=page_candidates,
        keyword_phrases=sorted(useful),
        page=page,
        total_pages=total_pages,
        total=total,
        min_words=min_words,
        max_words=max_words,
        min_count=min_count,
        search=search,
        show=show,
        useful_count=len(useful),
        math_count=len(math),
        ignored_count=len(ignored),
    )


@admin.route('/candidates/mark', methods=['POST'])
@login_required
def mark_candidate():
    """Mark a candidate as useful / alias / math / ignore, or unmark it."""
    wants_json = _wants_json_response()
    phrase = request.form.get('phrase', '').strip()
    status = request.form.get('status', '')   # useful | alias | math | ignore | unreviewed
    # keyword_phrase: corrected phrase (for useful) or the alias text (for alias)
    keyword_phrase = request.form.get('keyword_phrase', '').strip() or phrase
    # alias_of: canonical keyword phrase this candidate is an alias of
    alias_of = request.form.get('alias_of', '').strip()

    if not phrase:
        if wants_json:
            return jsonify({'ok': False, 'error': 'empty phrase'}), 400
        return redirect(request.referrer or url_for('admin.candidates'))

    conn = get_db_connection()
    cursor = conn.cursor()

    # If phrase is currently a keyword, save its id so we can reassign paper_keywords
    # before deleting (avoids cascade-deleting paper associations).
    cursor.execute("SELECT id FROM keywords WHERE phrase = %s", (phrase,))
    existing_kw = cursor.fetchone()
    existing_kw_id = existing_kw['id'] if existing_kw else None

    # Remove from all three tables and any existing alias entry (clean slate)
    cursor.execute("DELETE FROM math_words         WHERE phrase = %s", (phrase,))
    cursor.execute("DELETE FROM ignored_candidates WHERE phrase = %s", (phrase,))
    cursor.execute("DELETE FROM keyword_aliases    WHERE alias  = %s", (phrase,))

    response_status = status
    response_phrase = phrase
    response_alias_of = None

    if status == 'useful':
        try:
            if existing_kw_id:
                cursor.execute("UPDATE keywords SET phrase = %s WHERE id = %s",
                               (keyword_phrase, existing_kw_id))
            else:
                cursor.execute(
                    "INSERT IGNORE INTO keywords (phrase, score) VALUES (%s, 5)",
                    (keyword_phrase,)
                )
            response_phrase = keyword_phrase
        except pymysql.IntegrityError:
            conn.rollback()
            cursor.close()
            msg = f'Could not save "{keyword_phrase}": a keyword with that phrase already exists.'
            if wants_json:
                return jsonify({'ok': False, 'error': msg}), 409
            flash(msg)
            return redirect(request.referrer or url_for('admin.candidates'))
    elif status == 'alias' and alias_of:
        # Look up the canonical keyword
        cursor.execute("SELECT id FROM keywords WHERE phrase = %s", (alias_of,))
        row = cursor.fetchone()
        if row:
            canonical_id = row['id']
            if existing_kw_id:
                # Move paper_keywords and sub-aliases to canonical; avoid duplicate key errors
                cursor.execute("""
                    INSERT IGNORE INTO paper_keywords (paper_id, keyword_id)
                    SELECT paper_id, %s FROM paper_keywords WHERE keyword_id = %s
                """, (canonical_id, existing_kw_id))
                cursor.execute("DELETE FROM paper_keywords WHERE keyword_id = %s", (existing_kw_id,))
                _merge_hexagon_keyword_links(cursor, existing_kw_id, canonical_id)
                cursor.execute("""
                    INSERT IGNORE INTO keyword_aliases (keyword_id, alias)
                    SELECT %s, alias FROM keyword_aliases WHERE keyword_id = %s
                """, (canonical_id, existing_kw_id))
                cursor.execute("DELETE FROM keyword_aliases WHERE keyword_id = %s", (existing_kw_id,))
                cursor.execute("DELETE FROM keywords WHERE id = %s", (existing_kw_id,))
            cursor.execute(
                "INSERT IGNORE INTO keyword_aliases (keyword_id, alias) VALUES (%s, %s)",
                (canonical_id, keyword_phrase)
            )
            response_phrase = keyword_phrase
            response_alias_of = alias_of
        else:
            # Canonical not found — fall back to creating a new keyword
            if existing_kw_id:
                cursor.execute("UPDATE keywords SET phrase = %s WHERE id = %s",
                               (keyword_phrase, existing_kw_id))
            else:
                cursor.execute(
                    "INSERT IGNORE INTO keywords (phrase, score) VALUES (%s, 5)",
                    (keyword_phrase,)
                )
            response_status = 'useful'
            response_phrase = keyword_phrase
    else:
        # math / ignore / unreviewed — delete the keyword if it existed
        if existing_kw_id:
            cursor.execute("DELETE FROM keywords WHERE id = %s", (existing_kw_id,))
        if status == 'math':
            cursor.execute("INSERT INTO math_words (phrase) VALUES (%s)", (phrase,))
        elif status == 'ignore':
            cursor.execute("INSERT INTO ignored_candidates (phrase) VALUES (%s)", (phrase,))
    # 'unreviewed' → already removed from all tables above

    conn.commit()
    _mark_index_cache_dirty()
    counts = _candidate_review_counts(cursor)
    cursor.close()
    if wants_json:
        return jsonify({
            'ok': True,
            'status': response_status,
            'phrase': phrase,
            'keyword_phrase': response_phrase,
            'alias_of': response_alias_of,
            **counts,
        })
    return redirect(request.referrer or url_for('admin.candidates'))


# ── Keywords (useful) ─────────────────────────────────────────────────────────

@admin.route('/keywords')
@login_required
def keywords():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT k.*, COUNT(pk.paper_id) AS paper_count
        FROM keywords k
        LEFT JOIN paper_keywords pk ON k.id = pk.keyword_id
        GROUP BY k.id
        ORDER BY k.phrase ASC
    """)
    kws = cursor.fetchall()
    cursor.execute("SELECT * FROM keyword_aliases ORDER BY alias")
    aliases_by_kw = {}
    for a in cursor.fetchall():
        aliases_by_kw.setdefault(a['keyword_id'], []).append(a)
    all_phrases = sorted(row['phrase'] for row in kws)
    cursor.close()
    return render_template('admin/keywords.html', keywords=kws,
                           aliases_by_kw=aliases_by_kw,
                           keyword_phrases=all_phrases)


@admin.route('/keywords/add', methods=['POST'])
@login_required
def add_keyword():
    phrase = request.form.get('phrase', '').strip().lower()
    if not phrase:
        return jsonify({'ok': False, 'error': 'empty'}), 400
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT IGNORE INTO keywords (phrase, score) VALUES (%s, 5)",
        (phrase,)
    )
    conn.commit()
    kid = cursor.lastrowid
    cursor.close()
    if not kid:
        return jsonify({'ok': False, 'error': 'duplicate'}), 409
    return jsonify({'ok': True, 'id': kid, 'phrase': phrase})


@admin.route('/keywords/<int:kid>/inline', methods=['POST'])
@login_required
def inline_edit(kid):
    field = request.form.get('field')
    _COL_SQL = {
        'phrase': 'UPDATE keywords SET phrase=%s WHERE id=%s',
        'url':    'UPDATE keywords SET url=%s    WHERE id=%s',
    }
    sql = _COL_SQL.get(field)
    if not sql:
        abort(400)
    value = request.form.get('value', '').strip() or None
    if field == 'phrase' and not value:
        return jsonify({'ok': False, 'error': 'phrase cannot be empty'}), 400
    if field == 'url' and value:
        value = _normalize_kw_url(value)
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(sql, (value, kid))
        conn.commit()
        _mark_index_cache_dirty()
    except pymysql.IntegrityError:
        cursor.close()
        return jsonify({'ok': False, 'error': 'duplicate'}), 409
    cursor.close()
    return jsonify({'ok': True, 'value': value})


@admin.route('/keywords/<int:kid>/aliases/add', methods=['POST'])
@login_required
def add_alias(kid):
    alias = request.form.get('alias', '').strip().lower()
    if not alias:
        return jsonify({'ok': False, 'error': 'empty'}), 400
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT phrase FROM keywords WHERE id = %s", (kid,))
    kw = cursor.fetchone()
    if kw and kw['phrase'] == alias:
        cursor.close()
        return jsonify({'ok': False, 'error': 'self'}), 400
    try:
        # If the alias phrase already exists as a standalone keyword, absorb it:
        # reassign its paper_keywords and aliases to kid, then delete it.
        cursor.execute("SELECT id FROM keywords WHERE phrase = %s AND id != %s", (alias, kid))
        dup = cursor.fetchone()
        if dup:
            dup_id = dup['id']
            cursor.execute("""
                INSERT IGNORE INTO paper_keywords (paper_id, keyword_id)
                SELECT paper_id, %s FROM paper_keywords WHERE keyword_id = %s
            """, (kid, dup_id))
            cursor.execute("DELETE FROM paper_keywords WHERE keyword_id = %s", (dup_id,))
            _merge_hexagon_keyword_links(cursor, dup_id, kid)
            cursor.execute("""
                INSERT IGNORE INTO keyword_aliases (keyword_id, alias)
                SELECT %s, alias FROM keyword_aliases WHERE keyword_id = %s
            """, (kid, dup_id))
            cursor.execute("DELETE FROM keyword_aliases WHERE keyword_id = %s", (dup_id,))
            cursor.execute("DELETE FROM keywords WHERE id = %s", (dup_id,))

        cursor.execute(
            "INSERT INTO keyword_aliases (keyword_id, alias) VALUES (%s, %s)",
            (kid, alias)
        )
        conn.commit()
        _mark_index_cache_dirty()
        aid = cursor.lastrowid
        cursor.close()
        return jsonify({'ok': True, 'id': aid, 'alias': alias, 'absorbed': bool(dup)})
    except pymysql.IntegrityError:
        cursor.close()
        return jsonify({'ok': False, 'error': 'duplicate'}), 409


@admin.route('/keywords/<int:kid>/aliases/<int:aid>/delete', methods=['POST'])
@login_required
def delete_alias(kid, aid):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM keyword_aliases WHERE id=%s AND keyword_id=%s", (aid, kid))
    conn.commit()
    cursor.close()
    return jsonify({'ok': True})


@admin.route('/keywords/<int:kid>/merge', methods=['POST'])
@login_required
def merge_keyword(kid):
    """Merge keyword kid into another keyword (by phrase). kid becomes an alias."""
    into_phrase = request.form.get('into_phrase', '').strip().lower()
    if not into_phrase:
        return jsonify({'ok': False, 'error': 'empty'}), 400
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, phrase FROM keywords WHERE id = %s", (kid,))
    src = cursor.fetchone()
    if not src:
        cursor.close(); return jsonify({'ok': False, 'error': 'not found'}), 404
    if into_phrase == src['phrase']:
        cursor.close(); return jsonify({'ok': False, 'error': 'cannot merge into itself'}), 400
    cursor.execute("SELECT id FROM keywords WHERE phrase = %s AND id != %s", (into_phrase, kid))
    dst = cursor.fetchone()
    if not dst:
        cursor.close();        return jsonify({'ok': False, 'error': 'target not found'}), 404
    dst_id = dst['id']
    # Merge paper_keywords: copy papers src has that dst doesn't, then drop src's rows
    cursor.execute("""
        INSERT IGNORE INTO paper_keywords (paper_id, keyword_id)
        SELECT paper_id, %s FROM paper_keywords WHERE keyword_id = %s
    """, (dst_id, kid))
    cursor.execute("DELETE FROM paper_keywords WHERE keyword_id = %s", (kid,))
    _merge_hexagon_keyword_links(cursor, kid, dst_id)
    # Merge sub-aliases similarly
    cursor.execute("""
        INSERT IGNORE INTO keyword_aliases (keyword_id, alias)
        SELECT %s, alias FROM keyword_aliases WHERE keyword_id = %s
    """, (dst_id, kid))
    cursor.execute("DELETE FROM keyword_aliases WHERE keyword_id = %s", (kid,))
    cursor.execute("DELETE FROM keywords WHERE id = %s", (kid,))
    # Add src phrase as alias of dst (ignore if already exists)
    cursor.execute("INSERT IGNORE INTO keyword_aliases (keyword_id, alias) VALUES (%s, %s)",
                   (dst_id, src['phrase']))
    conn.commit()
    _mark_index_cache_dirty()
    cursor.close();    return jsonify({'ok': True})


@admin.route('/keywords/<int:kid>/score', methods=['POST'])
@login_required
def set_score(kid):
    score = max(1, min(10, request.form.get('score', 5, type=int)))
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE keywords SET score=%s WHERE id=%s", (score, kid))
    conn.commit()
    _mark_index_cache_dirty()
    cursor.close()
    return jsonify({'ok': True, 'score': score})



@admin.route('/keywords/<int:kid>/delete', methods=['POST'])
@login_required
def delete_keyword(kid):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM keywords WHERE id = %s", (kid,))
    conn.commit()
    _mark_index_cache_dirty()
    cursor.close()
    return jsonify({'ok': True})


@admin.route('/keywords/bulk_delete', methods=['POST'])
@login_required
def bulk_delete():
    ids = request.form.getlist('ids', type=int)
    if ids:
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholders = ','.join(['%s'] * len(ids))
        cursor.execute(f"DELETE FROM keywords WHERE id IN ({placeholders})", ids)
        conn.commit()
        _mark_index_cache_dirty()
        cursor.close()
    return jsonify({'ok': True, 'deleted': ids})


@admin.route('/keywords/<int:kid>/retag', methods=['POST'])
@login_required
def retag_keyword(kid):
    """Re-tag all papers for a single keyword (phrase + all its aliases)."""
    from auto_tag import tokenize, extract_matching_keyword_ids
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT phrase FROM keywords WHERE id=%s AND active=1", (kid,))
    kw = cursor.fetchone()
    if not kw:
        cursor.close()
        return jsonify({'ok': False, 'error': 'not found'}), 404

    phrase_to_id = {kw['phrase']: kid}
    cursor.execute("SELECT alias FROM keyword_aliases WHERE keyword_id=%s", (kid,))
    for row in cursor.fetchall():
        phrase_to_id[row['alias']] = kid

    max_ngram = max(len(p.split()) for p in phrase_to_id)

    cursor.execute("SELECT id, title, abstract FROM papers")
    papers = cursor.fetchall()

    cursor.execute("DELETE FROM paper_keywords WHERE keyword_id=%s", (kid,))

    rows = []
    for paper in papers:
        text = (paper['title'] or '') + ' ' + (paper['abstract'] or '')
        if extract_matching_keyword_ids(text, phrase_to_id, max_ngram):
            rows.append((paper['id'], kid))

    if rows:
        cursor.executemany(
            "INSERT IGNORE INTO paper_keywords (paper_id, keyword_id) VALUES (%s, %s)", rows
        )
    cursor.execute('SELECT id, title, abstract FROM hexagon_works ORDER BY id FOR UPDATE')
    hexagon_works = cursor.fetchall()
    cursor.execute('DELETE FROM hexagon_work_keywords WHERE keyword_id = %s', (kid,))
    hexagon_rows = []
    for work in hexagon_works:
        text = (work['title'] or '') + ' ' + (work['abstract'] or '')
        if extract_matching_keyword_ids(text, phrase_to_id, max_ngram):
            hexagon_rows.append((work['id'], kid))
    if hexagon_rows:
        cursor.executemany(
            'INSERT IGNORE INTO hexagon_work_keywords (work_id, keyword_id) VALUES (%s, %s)',
            hexagon_rows,
        )
    conn.commit()
    _mark_index_cache_dirty()
    cursor.close()
    return jsonify({'ok': True, 'count': len(rows), 'hexagon_count': len(hexagon_rows)})


# ── Retag ─────────────────────────────────────────────────────────────────────

def _refetch_arxiv_paper(arxiv_id):
    """Re-fetch a single paper from arXiv and return the fetch log."""
    from fetch_arxiv import fetch_by_arxiv_id, fetch_lock
    import io, contextlib
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        with fetch_lock():
            fetch_by_arxiv_id(arxiv_id)
    return output.getvalue()


def _wants_json_response():
    """Return True when the request is an AJAX/json admin action."""
    best = request.accept_mimetypes.best
    return (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or request.is_json
        or best == 'application/json'
    )


def _mark_other_doi_candidates_rejected(cursor, paper_id, keep_doi=None):
    """Reject other pending DOI candidates for the same paper."""
    if keep_doi:
        cursor.execute("""
            UPDATE doi_candidates
            SET status = 'rejected', reviewed_at = NOW()
            WHERE paper_id = %s AND status = 'pending' AND doi <> %s
        """, (paper_id, keep_doi))
    else:
        cursor.execute("""
            UPDATE doi_candidates
            SET status = 'rejected', reviewed_at = NOW()
            WHERE paper_id = %s AND status = 'pending'
        """, (paper_id,))


@admin.route('/paper/<path:arxiv_id>/refetch', methods=['POST'])
@login_required
def refetch_paper(arxiv_id):
    """Re-fetch a single paper from arXiv and update the DB."""
    try:
        return jsonify({'ok': True, 'log': _refetch_arxiv_paper(arxiv_id)})
    except Exception as e:
        logger.exception("refetch_paper failed for %s", arxiv_id)
        return jsonify({'ok': False, 'error': str(e)}), 500


@admin.route('/users')
@login_required
def users():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT u.id, u.provider, u.provider_id, u.display_name, u.created_at,
               COUNT(DISTINCT wk.keyword_id) AS watched_keywords,
               COUNT(DISTINCT wa.author_id)  AS watched_authors,
               COUNT(DISTINCT ul.id)         AS list_papers
        FROM users u
        LEFT JOIN user_watched_keywords wk ON wk.user_id = u.id
        LEFT JOIN user_watched_authors  wa ON wa.user_id = u.id
        LEFT JOIN user_categories       uc ON uc.user_id = u.id
        LEFT JOIN user_lists            ul ON ul.category_id = uc.id
        GROUP BY u.id, u.provider, u.provider_id, u.display_name, u.created_at
        ORDER BY u.created_at DESC
    """)
    all_users = cursor.fetchall()
    cursor.close()
    return render_template('admin/users.html', users=all_users)


@admin.route('/users/<int:uid>/delete', methods=['POST'])
@login_required
def delete_user(uid):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE id = %s", (uid,))
    conn.commit()
    cursor.close()
    return jsonify({'ok': True})


@admin.route('/retag', methods=['GET', 'POST'])
@login_required
def retag():
    from auto_tag import load_keywords, tag_papers, tag_hexagon_works

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT MIN(published_date) as earliest FROM papers")
    row = cursor.fetchone()
    earliest = str(row['earliest']) if row and row['earliest'] else '2000-01-01'
    today = str(date_type.today())

    result = None

    if request.method == 'POST':
        from_date = request.form.get('from_date', earliest)
        to_date   = request.form.get('to_date',   today)

        phrase_to_id = load_keywords(cursor)
        if not phrase_to_id:
            if _wants_json_response():
                cursor.close()
                return jsonify({'ok': False, 'error': 'No active keywords found.'}), 400
            flash('No active keywords found.')
        else:
            max_ngram = max(len(p.split()) for p in phrase_to_id)
            cursor.execute(
                "SELECT id, title, abstract FROM papers"
                " WHERE published_date BETWEEN %s AND %s ORDER BY published_date",
                (from_date, to_date)
            )
            papers = [(r['id'], r['title'], r['abstract']) for r in cursor.fetchall()]
            n_tags = tag_papers(cursor, papers, phrase_to_id, max_ngram)
            cursor.execute("""
                SELECT id FROM hexagon_works WHERE version_published_at >= %s
                    AND version_published_at < DATE_ADD(%s, INTERVAL 1 DAY)
                ORDER BY id
            """, (from_date, to_date))
            work_ids = [r['id'] for r in cursor.fetchall()]
            hexagon_tags = tag_hexagon_works(cursor, work_ids, phrase_to_id, max_ngram)
            conn.commit()
            _mark_index_cache_dirty()
            result = {'papers': len(papers), 'tags': n_tags,
                      'hexagon_works': len(work_ids), 'hexagon_tags': hexagon_tags,
                      'from': from_date, 'to': to_date}
            if _wants_json_response():
                cursor.close()
                return jsonify({'ok': True, **result})

    cursor.close()
    return render_template('admin/retag.html',
                           earliest=earliest, today=today, result=result)


@admin.route('/retag/fetch-keywords', methods=['POST'])
@login_required
def fetch_symcat_keywords():
    """Explicitly import the latest published SymCat definition terms."""
    from symcat_keywords import fetch_keywords, import_keywords
    import requests
    try:
        keywords = fetch_keywords()
    except (ValueError, requests.RequestException) as exc:
        logger.warning('SymCat keyword fetch failed: %s', exc)
        return jsonify({'ok': False, 'error': 'Could not fetch the keyword list. '
                        'Check that SymCat has published site-keywords.json, then retry.'}), 502
    try:
        counts = import_keywords(get_db_connection(), keywords)
    except pymysql.Error:
        logger.exception('SymCat keyword import failed')
        return jsonify({'ok': False, 'error': 'Keyword import failed; no changes were saved.'}), 500
    if counts['added']:
        _mark_index_cache_dirty()
    return jsonify({'ok': True, **counts})


@admin.route('/fetch', methods=['GET', 'POST'])
@login_required
def fetch():
    today = str(date_type.today())
    result = None

    if request.method == 'POST':
        import io, contextlib
        mode      = request.form.get('mode', 'recent')
        from_date = request.form.get('from_date', '')
        to_date   = request.form.get('to_date',   today)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                from fetch_arxiv import (
                    fetch_date_range,
                    fetch_lock,
                    fetch_recent_papers,
                )
                with fetch_lock():
                    if mode == 'range' and from_date:
                        fetch_date_range(from_date, to_date)
                    else:
                        raw_days = request.form.get('days', '').strip()
                        days = int(raw_days) if raw_days else None
                        fetch_recent_papers(days, retry_delays=())
            rebuild_index_cache = current_app.extensions.get('rebuild_index_cache')
            if rebuild_index_cache:
                rebuild_index_cache()
            result = {'log': buf.getvalue(), 'ok': True}
            if _wants_json_response():
                return jsonify(result)
        except Exception as e:
            result = {'log': buf.getvalue() + f'\nERROR: {e}', 'ok': False}
            if _wants_json_response():
                return jsonify(result), 500

    return render_template('admin/fetch.html', today=today, result=result)


@admin.route('/cron')
@login_required
def cron():
    """Read-only status view for the scheduled fetch/DOI cron wrapper."""
    max_lines = request.args.get('lines', 200, type=int)
    max_lines = min(max(max_lines or 200, 20), 1000)
    log_path = _cron_log_path()
    log_text = _tail_text_file(log_path, max_lines=max_lines)
    exists = log_path.exists()
    stat = log_path.stat() if exists else None
    summary = _cron_log_summary(log_text)
    cron = {
        'path': str(log_path),
        'exists': exists,
        'size': stat.st_size if stat else None,
        'mtime': (
            datetime.fromtimestamp(stat.st_mtime).isoformat(sep=' ', timespec='seconds')
            if stat else None
        ),
        **summary,
    }
    return render_template(
        'admin/cron.html',
        cron=cron,
        log_text=log_text,
        max_lines=max_lines,
    )


@admin.route('/attention')
@login_required
def attention():
    """Return actionable admin-only cron and DOI queue notifications."""
    return jsonify({'ok': True, 'items': _admin_attention_items()})


@admin.route('/symcat')
@login_required
def symcat():
    """Show SymCat (symmetricfunctions.com) label mappings for keywords."""
    from app import sf_labels, SF_BASE
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, phrase, url FROM keywords WHERE active = 1 ORDER BY phrase"
    )
    keywords = cursor.fetchall()
    cursor.close()
    # Annotate each keyword with resolved info + suggestions
    for kw in keywords:
        anchor = kw['url']
        kw['suggestions'] = []
        if anchor and not anchor.startswith(('http://', 'https://')):
            label = sf_labels.get(anchor)
            kw['sf_label'] = label
            kw['sf_resolved'] = SF_BASE + label['href'] if label else None
        else:
            kw['sf_label'] = None
            kw['sf_resolved'] = anchor  # full external URL or None
            # Suggest labels for keywords without a symcat anchor
            if not anchor and sf_labels:
                from utils import suggest_sf_labels
                kw['suggestions'] = suggest_sf_labels(kw['phrase'], sf_labels)

    # Collect keywords whose anchor no longer exists in the labels JSON
    stale_anchors = [kw for kw in keywords
                     if kw['url'] and not kw['url'].startswith(('http://', 'https://'))
                     and not kw.get('sf_label')]

    return render_template('admin/symcat.html',
                           keywords=keywords,
                           label_count=len(sf_labels),
                           stale_anchors=stale_anchors)


@admin.route('/symcat/refresh', methods=['POST'])
@login_required
def symcat_refresh():
    from app import refresh_sf_labels
    count, error = refresh_sf_labels()
    return jsonify({'ok': error is None, 'count': count, 'error': error})


# ── DOI Discovery ─────────────────────────────────────────────────────────────

def _doi_counts(cursor):
    """Return dict of status -> count for doi_candidates."""
    cursor.execute("""
        SELECT status, COUNT(*) AS cnt
        FROM doi_candidates GROUP BY status
    """)
    return {row['status']: row['cnt'] for row in cursor.fetchall()}


def _attach_doi_display_fields(candidates):
    """Prepare consistently formatted title/author/year display fields."""
    for candidate in candidates:
        candidate['paper_title_display'] = normalize_title(
            candidate.get('paper_title') or '')
        candidate['crossref_title_display'] = normalize_title(
            candidate.get('crossref_title') or '')
        paper_summary, paper_full = summarize_author_list_for_display(
            candidate.get('paper_authors') or []
        )
        crossref_summary, crossref_full = summarize_author_list_for_display(
            candidate.get('crossref_authors') or ''
        )
        candidate['paper_authors_display'] = paper_summary
        candidate['paper_authors_full'] = paper_full
        candidate['crossref_authors_display'] = crossref_summary
        candidate['crossref_authors_full'] = crossref_full
        title_score = title_similarity(candidate.get('paper_title') or '',
                                       candidate.get('crossref_title') or '')
        changes = author_changes(
            candidate.get('paper_authors') or [],
            [name.strip() for name in (candidate.get('crossref_authors') or '').split(';')
             if name.strip()],
        )
        candidate['confidence_tooltip'] = (
            f'Current title agreement: {title_score:.0%}; authors: '
            f"{changes['matched']} matched, {changes['missing']} missing, {changes['added']} added "
            f"(-{changes['penalty'] * 100:g} points, including "
            f"{changes['contradiction_penalty'] * 100:g} for identity contradictions). "
            'Stored match score may also include dates, journal metadata and competing DOIs. '
            'Older scores are not automatically recalculated.'
        )
        published = candidate.get('published_date')
        candidate['paper_year'] = published.year if hasattr(published, 'year') else None
        conflicts = candidate.get('doi_conflicts') or []
        labels = []
        details = []
        for conflict in conflicts:
            conflict['title_display'] = normalize_title(conflict.get('title') or '')
            label = f"arXiv: {conflict['arxiv_id']}"
            if conflict.get('doi_status'):
                label += f" ({conflict['doi_status']})"
            labels.append(label)
            detail = label
            if conflict.get('title'):
                detail += f": {conflict['title']}"
            details.append(detail)
        candidate['doi_conflict_summary'] = ', '.join(labels[:2])
        if len(labels) > 2:
            candidate['doi_conflict_summary'] += f" +{len(labels) - 2} more"
        candidate['doi_conflict_tooltip'] = ' | '.join(details)


def _attach_doi_conflicts(cursor, candidates):
    """Annotate candidates whose DOI is already assigned to another paper."""
    dois = sorted({c.get('doi') for c in candidates if c.get('doi')})
    if not dois:
        return

    placeholders = ','.join(['%s'] * len(dois))
    cursor.execute(f"""
        SELECT id AS paper_id, arxiv_id, title, doi, doi_status
        FROM papers
        WHERE doi IN ({placeholders})
    """, dois)
    assignments_by_doi = {}
    for row in cursor.fetchall():
        assignments_by_doi.setdefault(row['doi'], []).append({
            'paper_id': row['paper_id'],
            'arxiv_id': row['arxiv_id'],
            'title': row['title'],
            'doi_status': row['doi_status'],
        })

    for candidate in candidates:
        candidate['doi_conflicts'] = [
            row for row in assignments_by_doi.get(candidate.get('doi'), [])
            if row['paper_id'] != candidate['paper_id']
        ]


def _doi_candidates_page(cursor, show, page, per_page=50):
    """Fetch one page of DOI candidates with paper info + authors.

    Returns (candidates_list, total_count, total_pages).
    """
    where = "WHERE dc.status = %s" if show != 'all' else ""
    params = [show] if show != 'all' else []

    # Total count for pagination
    cursor.execute(f"""
        SELECT COUNT(*) AS cnt FROM doi_candidates dc
        JOIN papers p ON p.id = dc.paper_id {where}
    """, params)
    total = cursor.fetchone()['cnt']
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))

    # Fetch page
    offset = (page - 1) * per_page
    cursor.execute(f"""
        SELECT dc.*, p.arxiv_id, p.title AS paper_title,
               p.published_date, p.doi AS current_doi, p.doi_status
        FROM doi_candidates dc
        JOIN papers p ON p.id = dc.paper_id
        {where}
        ORDER BY dc.confidence DESC, dc.created_at DESC
        LIMIT %s OFFSET %s
    """, params + [per_page, offset])
    candidates = cursor.fetchall()

    # Get authors for each paper
    paper_ids = [c['paper_id'] for c in candidates]
    authors_map = {}
    if paper_ids:
        placeholders = ','.join(['%s'] * len(paper_ids))
        cursor.execute(f"""
            SELECT pa.paper_id, a.name
            FROM paper_authors pa
            JOIN authors a ON a.id = pa.author_id
            WHERE pa.paper_id IN ({placeholders})
            ORDER BY pa.author_order
        """, paper_ids)
        for row in cursor.fetchall():
            authors_map.setdefault(row['paper_id'], []).append(row['name'])

    for c in candidates:
        c['paper_authors'] = authors_map.get(c['paper_id'], [])
    _attach_doi_conflicts(cursor, candidates)
    _attach_doi_display_fields(candidates)

    return candidates, total, total_pages, page


@admin.route('/dois')
@login_required
def dois():
    show = request.args.get('show', 'pending')
    page = request.args.get('page', 1, type=int)
    conn = get_db_connection()
    cursor = conn.cursor()
    counts = _doi_counts(cursor)
    candidates, total, total_pages, page = _doi_candidates_page(cursor, show, page)
    cursor.close()
    today = str(date_type.today())
    one_year_ago = str(date_type.today().replace(year=date_type.today().year - 1))
    return render_template('admin/dois.html',
                           candidates=candidates, counts=counts, show=show,
                           page=page, total_pages=total_pages, total=total,
                           default_from=one_year_ago, default_to=today)


@admin.route('/dois/tab')
@login_required
def dois_tab():
    """AJAX endpoint: return paginated DOI candidates as JSON."""
    show = request.args.get('show', 'pending')
    page = request.args.get('page', 1, type=int)
    conn = get_db_connection()
    cursor = conn.cursor()
    counts = _doi_counts(cursor)
    candidates, total, total_pages, page = _doi_candidates_page(cursor, show, page)
    cursor.close()
    return jsonify({
        'ok': True,
        'candidates': [
            {
                'id': c['id'],
                'arxiv_id': c['arxiv_id'],
                'paper_title': c['paper_title'],
                'paper_title_display': c['paper_title_display'],
                'paper_authors_display': c['paper_authors_display'],
                'paper_authors_full': c['paper_authors_full'],
                'paper_year': c['paper_year'],
                'crossref_title': c['crossref_title'],
                'crossref_title_display': c['crossref_title_display'],
                'crossref_authors_display': c['crossref_authors_display'],
                'crossref_authors_full': c['crossref_authors_full'],
                'crossref_year': c['crossref_year'],
                'doi': c['doi'],
                'doi_conflicts': c['doi_conflicts'],
                'doi_conflict_summary': c['doi_conflict_summary'],
                'doi_conflict_tooltip': c['doi_conflict_tooltip'],
                'confidence': float(c['confidence']),
                'confidence_tooltip': c['confidence_tooltip'],
                'status': c['status'],
            }
            for c in candidates
        ],
        'counts': counts,
        'page': page,
        'total_pages': total_pages,
        'total': total,
        'show': show,
    })


@admin.route('/dois/<int:cid>/approve', methods=['POST'])
@login_required
def approve_doi(cid):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT dc.paper_id, dc.doi, dc.confidence
        FROM doi_candidates dc WHERE dc.id = %s
    """, (cid,))
    cand = cursor.fetchone()
    if not cand:
        cursor.close()
        return jsonify({'ok': False, 'error': 'not found'}), 404
    cursor.execute("""
        UPDATE papers SET doi = %s, doi_status = 'verified',
               doi_confidence = %s WHERE id = %s
    """, (cand['doi'], cand['confidence'], cand['paper_id']))
    cursor.execute("""
        UPDATE doi_candidates SET status = 'approved', reviewed_at = NOW()
        WHERE id = %s
    """, (cid,))
    _mark_other_doi_candidates_rejected(cursor, cand['paper_id'], keep_doi=cand['doi'])
    conn.commit()
    _mark_index_cache_dirty()
    counts = _doi_counts(cursor)
    cursor.close()
    return jsonify({'ok': True, 'doi': cand['doi'], 'counts': counts})


@admin.route('/dois/<int:cid>/reassign', methods=['POST'])
@login_required
def reassign_doi(cid):
    """Move an already-assigned DOI to this candidate's paper."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT dc.paper_id, dc.doi, dc.confidence
        FROM doi_candidates dc WHERE dc.id = %s
    """, (cid,))
    cand = cursor.fetchone()
    if not cand:
        cursor.close()
        return jsonify({'ok': False, 'error': 'not found'}), 404

    cursor.execute("""
        SELECT id AS paper_id, arxiv_id, title, doi_status
        FROM papers
        WHERE doi = %s AND id != %s
    """, (cand['doi'], cand['paper_id']))
    conflicts = cursor.fetchall()
    conflict_ids = [row['paper_id'] for row in conflicts]

    if conflict_ids:
        placeholders = ','.join(['%s'] * len(conflict_ids))
        cursor.execute(f"""
            UPDATE papers
            SET doi = NULL,
                doi_status = NULL,
                doi_confidence = NULL,
                publication_status = CASE
                    WHEN publication_url IS NULL AND publication_venue_key IS NULL THEN NULL
                    ELSE publication_status
                END
            WHERE id IN ({placeholders})
        """, conflict_ids)
        cursor.execute(f"""
            UPDATE doi_candidates
            SET status = 'rejected', reviewed_at = NOW()
            WHERE doi = %s AND paper_id IN ({placeholders})
        """, [cand['doi']] + conflict_ids)

    cursor.execute("""
        UPDATE papers SET doi = %s, doi_status = 'verified',
               doi_confidence = %s WHERE id = %s
    """, (cand['doi'], cand['confidence'], cand['paper_id']))
    cursor.execute("""
        UPDATE doi_candidates SET status = 'approved', reviewed_at = NOW()
        WHERE id = %s
    """, (cid,))
    _mark_other_doi_candidates_rejected(cursor, cand['paper_id'], keep_doi=cand['doi'])
    conn.commit()
    _mark_index_cache_dirty()
    counts = _doi_counts(cursor)
    cursor.close()
    return jsonify({
        'ok': True,
        'doi': cand['doi'],
        'counts': counts,
        'reassigned_from': [
            {
                'paper_id': row['paper_id'],
                'arxiv_id': row['arxiv_id'],
                'title': row['title'],
                'doi_status': row['doi_status'],
            }
            for row in conflicts
        ],
    })


@admin.route('/dois/<int:cid>/reject', methods=['POST'])
@login_required
def reject_doi(cid):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE doi_candidates SET status = 'rejected', reviewed_at = NOW()
        WHERE id = %s
    """, (cid,))
    conn.commit()
    counts = _doi_counts(cursor)
    cursor.close()
    return jsonify({'ok': True, 'counts': counts})


@admin.route('/dois/run', methods=['POST'])
@login_required
def run_doi_lookup():
    """Trigger a small DOI lookup batch from the admin UI."""
    import io, contextlib
    try:
        from doi_lookup import main as doi_main
        buf = io.StringIO()
        argv = ['--batch', '20', '--auto-approve', '0.93']
        from_date = request.form.get('from_date', '').strip()
        to_date = request.form.get('to_date', '').strip()
        if from_date:
            argv += ['--from-date', from_date]
        # Default: only papers up to end of 2023 (older papers more likely to have DOIs)
        argv += ['--to-date', to_date or '2023-12-31']
        with contextlib.redirect_stdout(buf):
            exit_code = doi_main(argv)
        if exit_code:
            return jsonify({
                'ok': False,
                'error': 'One or more Crossref requests failed; affected papers remain eligible.',
                'log': buf.getvalue(),
            }), 502
        _mark_index_cache_dirty()
        return jsonify({'ok': True, 'log': buf.getvalue()})
    except Exception as e:
        logger.exception("DOI lookup failed")
        return jsonify({'ok': False, 'error': str(e)}), 500


@admin.route('/dois/<int:paper_id>/manual', methods=['POST'])
@login_required
def manual_doi(paper_id):
    """Manually assign a DOI to a paper.

    Keep this request fast and reliable: the paper page already exposes a
    separate "Re-fetch" action for refreshing arXiv metadata.
    """
    doi = normalize_doi(request.form.get('doi', '').strip())
    if not doi:
        return jsonify({'ok': False, 'error': 'empty'}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT arxiv_id FROM papers WHERE id = %s", (paper_id,))
    paper = cursor.fetchone()
    if not paper:
        cursor.close()
        return jsonify({'ok': False, 'error': 'paper not found'}), 404

    cursor.execute("""
        UPDATE papers SET doi = %s, doi_status = 'verified',
               doi_confidence = 1.000, doi_checked_at = NOW(),
               publication_url = NULL, publication_venue_key = NULL,
               publication_status = 'published'
        WHERE id = %s
    """, (doi, paper_id))
    cursor.execute("""
        INSERT INTO doi_candidates
            (paper_id, doi, confidence, status, reviewed_at)
        VALUES (%s, %s, 1.000, 'approved', NOW())
        ON DUPLICATE KEY UPDATE
            confidence = VALUES(confidence),
            status = 'approved',
            reviewed_at = NOW()
    """, (paper_id, doi))
    _mark_other_doi_candidates_rejected(cursor, paper_id, keep_doi=doi)
    conn.commit()
    _mark_index_cache_dirty()
    cursor.close()
    return jsonify({
        'ok': True,
        'doi': doi,
        'publication_status': 'published',
        'saved': True,
        'message': 'DOI saved',
        'arxiv_id': paper['arxiv_id'],
    })


@admin.route('/papers/<int:paper_id>/publication', methods=['POST'])
@login_required
def set_publication(paper_id):
    """Set publication metadata from DOI, DOI-less URL, or arXiv-only status."""
    mode = request.form.get('publication_mode', 'auto')
    value = request.form.get('publication_value', '')
    try:
        parsed = parse_publication_input(mode, value)
    except ValueError as exc:
        return jsonify({'ok': False, 'error': str(exc)}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT arxiv_id FROM papers WHERE id = %s", (paper_id,))
    paper = cursor.fetchone()
    if not paper:
        cursor.close()
        return jsonify({'ok': False, 'error': 'paper not found'}), 404

    if parsed['kind'] == 'doi':
        doi = parsed['doi']
        cursor.execute("""
            UPDATE papers
            SET doi = %s,
                doi_status = 'verified',
                doi_confidence = 1.000,
                doi_checked_at = NOW(),
                publication_url = NULL,
                publication_venue_key = NULL,
                publication_status = 'published'
            WHERE id = %s
        """, (doi, paper_id))
        cursor.execute("""
            INSERT INTO doi_candidates
                (paper_id, doi, confidence, status, reviewed_at)
            VALUES (%s, %s, 1.000, 'approved', NOW())
            ON DUPLICATE KEY UPDATE
                confidence = VALUES(confidence),
                status = 'approved',
                reviewed_at = NOW()
        """, (paper_id, doi))
        _mark_other_doi_candidates_rejected(cursor, paper_id, keep_doi=doi)
    else:
        cursor.execute("""
            UPDATE papers
            SET doi = NULL,
                doi_status = %s,
                doi_confidence = NULL,
                doi_checked_at = CASE WHEN %s = 'skipped' THEN NOW() ELSE doi_checked_at END,
                publication_url = %s,
                publication_venue_key = %s,
                publication_status = %s
            WHERE id = %s
        """, (
            parsed['doi_status'],
            parsed['doi_status'],
            parsed['publication_url'],
            parsed['publication_venue_key'],
            parsed['publication_status'],
            paper_id,
        ))
        if parsed['doi_status'] == 'skipped':
            _mark_other_doi_candidates_rejected(cursor, paper_id)

    conn.commit()
    _mark_index_cache_dirty()
    cursor.close()
    return jsonify({
        'ok': True,
        'saved': True,
        'arxiv_id': paper['arxiv_id'],
        'kind': parsed['kind'],
        'doi': parsed['doi'],
        'publication_url': parsed['publication_url'],
        'publication_status': parsed['publication_status'],
        'publication_venue_key': parsed['publication_venue_key'],
        'publication_venue_label': publication_venue_label(parsed['publication_venue_key']),
    })


@admin.route('/papers/<int:paper_id>/editor-note', methods=['POST'])
@login_required
def set_editor_note(paper_id):
    """Set a public editor note for a paper."""
    note = request.form.get('editor_note', '').strip() or None
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT arxiv_id FROM papers WHERE id = %s", (paper_id,))
    paper = cursor.fetchone()
    if not paper:
        cursor.close()
        return jsonify({'ok': False, 'error': 'paper not found'}), 404
    cursor.execute(
        "UPDATE papers SET editor_note = %s WHERE id = %s",
        (note, paper_id),
    )
    conn.commit()
    cursor.close()
    return jsonify({'ok': True, 'saved': True, 'editor_note': note})


@admin.route('/dois/<int:paper_id>/skip', methods=['POST'])
@login_required
def skip_doi(paper_id):
    """Mark a paper as unlikely to ever receive a DOI."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE papers SET doi_status = 'skipped' WHERE id = %s AND doi IS NULL",
        (paper_id,)
    )
    conn.commit()
    cursor.close()
    return jsonify({'ok': True})


@admin.route('/dois/<int:paper_id>/unskip', methods=['POST'])
@login_required
def unskip_doi(paper_id):
    """Remove the 'skipped' flag so the paper is eligible for DOI lookup again."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE papers SET doi_status = NULL WHERE id = %s AND doi_status = 'skipped'",
        (paper_id,)
    )
    conn.commit()
    cursor.close()
    return jsonify({'ok': True})
