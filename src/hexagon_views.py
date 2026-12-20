"""Public listing of Hexagon (hexagonmath.org) math.CO works at /hexagon.

Hexagon works live in ``hexagon_works`` and are rendered separately from
arXiv papers.  Their identifiers are always shown with the ``hexagon:``
prefix and every link points to hexagonmath.org, never to this site's
``/paper/<arxiv_id>`` route.  The one exception is an arXiv ID that the
Hexagon submitter declared; Hexagon does not verify it, so it is labelled as
declared and links to arxiv.org, not to a record on this site.
"""

import json

from flask import Blueprint, render_template, request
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
    cursor = get_db_connection().cursor()
    try:
        cursor.execute(
            "SELECT COUNT(*) AS count FROM hexagon_works WHERE status = 'published'"
        )
        total = cursor.fetchone()['count']
        cursor.execute("""
            SELECT id, hexagon_id, version, title, abstract, authors_json,
                   primary_subject, subjects, comments, license, license_name,
                   license_url, doi, arxiv_id, authorship_mode,
                   human_understanding, submitted_at, version_published_at,
                   metadata_source
            FROM hexagon_works
            WHERE status = 'published'
            ORDER BY version_published_at DESC, id DESC
            LIMIT %s OFFSET %s
        """, (PER_PAGE, offset))
        works = [w for w in (_decorate(r) for r in cursor.fetchall()) if w]
    except pymysql.err.ProgrammingError as exc:
        if exc.args and exc.args[0] == 1146:  # migration not applied yet
            return render_template('hexagon.html', unavailable=True, works=[],
                                   page=1, total_pages=0, total=0,
                                   hexagon_url=HEXAGON_BASE_URL), 503
        raise
    finally:
        cursor.close()
    total_pages = (total + PER_PAGE - 1) // PER_PAGE
    return render_template('hexagon.html', unavailable=False, works=works,
                           page=page, total_pages=total_pages, total=total,
                           hexagon_url=HEXAGON_BASE_URL)
