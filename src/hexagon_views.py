"""Public listing of Hexagon (hexagonmath.org) math.CO works at /hexagon.

Hexagon works live in ``hexagon_works`` and are rendered separately from
arXiv papers. Their identifiers have the ``hexagon:`` prefix and source links
point to hexagonmath.org. Declared arXiv twins link to arxiv.org. Keyword tags
filter the Hexagon listing using the shared curated keyword catalogue.
"""

import json

from flask import Blueprint, abort, render_template, request
import pymysql

from db import get_db_connection
from hexagon_feed import HEXAGON_BASE_URL, HexagonRecordError, hexagon_urls
from utils import split_arxiv_id_version


hexagon_bp = Blueprint('hexagon', __name__)
PER_PAGE = 20

AUTHORSHIP_LABELS = {
    'human': 'Human-written text',
    'mixed': 'A mix of human-written and AI-generated text',
    'no-human-author-claimed': 'No human author claimed',
}
# Short, always-visible marker for works that do not claim fully human text.
DECLARATION_MARKERS = {
    'mixed': 'human + AI text',
    'no-human-author-claimed': 'no human author claimed',
}
UNDERSTANDING_LABELS = {
    'all': 'all parts',
    'some': 'some parts',
    'none': 'no parts',
}


def _decorate(row):
    """Turn a DB row into template data, or None if the identifier is bad."""
    try:
        urls = hexagon_urls(row['hexagon_id'], row['version'])
    except (HexagonRecordError, TypeError, ValueError):
        return None
    try:
        authors = json.loads(row.get('authors_json') or '[]')
    except ValueError:
        authors = []
    authors = [a for a in authors if isinstance(a, dict) and a.get('name')]
    arxiv_base, _ = split_arxiv_id_version(row.get('arxiv_id') or '')
    mode = row.get('authorship_mode')
    understanding = row.get('human_understanding')
    return dict(
        row,
        source_id=f"hexagon:{row['hexagon_id']}v{row['version']}",
        urls=urls,
        authors=authors,
        subjects=(row.get('subjects') or '').split(),
        arxiv_twin=arxiv_base,
        authorship_label=AUTHORSHIP_LABELS.get(mode, mode) if mode else None,
        declaration_marker=DECLARATION_MARKERS.get(mode),
        understanding_label=(
            UNDERSTANDING_LABELS.get(understanding, understanding) if understanding else None
        ),
    )


@hexagon_bp.route('/hexagon')
def hexagon_list():
    page = max(1, request.args.get('page', 1, type=int))
    offset = (page - 1) * PER_PAGE
    phrase = request.args.get('keyword', '').strip()
    keyword = None
    cursor = get_db_connection().cursor()
    try:
        where = "WHERE status = 'published'"
        params = ()
        if phrase:
            cursor.execute(
                'SELECT id, phrase FROM keywords WHERE phrase = %s AND active = 1',
                (phrase,),
            )
            keyword = cursor.fetchone()
            if not keyword:
                abort(404)
            where += (" AND EXISTS (SELECT 1 FROM hexagon_work_keywords kw "
                      "WHERE kw.work_id = hexagon_works.id AND kw.keyword_id = %s)")
            params = (keyword['id'],)
        cursor.execute(
            f'SELECT COUNT(*) AS count FROM hexagon_works {where}', params,
        )
        total = cursor.fetchone()['count']
        cursor.execute(f"""
            SELECT id, hexagon_id, version, title, abstract, authors_json,
                   primary_subject, subjects, comments, license, license_name,
                   license_url, doi, arxiv_id, authorship_mode,
                   human_understanding, submitted_at, version_published_at,
                   metadata_source
            FROM hexagon_works
            {where}
            ORDER BY version_published_at DESC, id DESC
            LIMIT %s OFFSET %s
        """, (*params, PER_PAGE, offset))
        works = [w for w in (_decorate(r) for r in cursor.fetchall()) if w]
        if works:
            work_ids = [w['id'] for w in works]
            placeholders = ','.join(['%s'] * len(work_ids))
            cursor.execute(f"""
                SELECT kw.work_id, k.phrase, k.score, k.url
                FROM hexagon_work_keywords kw JOIN keywords k ON kw.keyword_id = k.id
                WHERE kw.work_id IN ({placeholders}) AND k.active = 1
                ORDER BY kw.work_id, k.score DESC, k.phrase ASC
            """, work_ids)
            by_work = {}
            for row in cursor.fetchall():
                by_work.setdefault(row['work_id'], []).append(row)
            for work in works:
                work['keywords'] = by_work.get(work['id'], [])
    except pymysql.err.ProgrammingError as exc:
        if exc.args and exc.args[0] == 1146:  # migration not applied yet
            return render_template('hexagon.html', unavailable=True, works=[],
                                   page=1, total_pages=0, total=0,
                                   hexagon_url=HEXAGON_BASE_URL, keyword=None), 503
        raise
    finally:
        cursor.close()
    total_pages = (total + PER_PAGE - 1) // PER_PAGE
    return render_template('hexagon.html', unavailable=False, works=works,
                           page=page, total_pages=total_pages, total=total,
                           hexagon_url=HEXAGON_BASE_URL, keyword=keyword)
