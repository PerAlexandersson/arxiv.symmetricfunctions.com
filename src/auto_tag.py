#!/usr/bin/env python3
"""
auto_tag.py - Tag papers with keywords from the keywords table.

Loads all active keywords, tokenizes paper titles/abstracts using the same
pipeline as extract_keywords.py, and writes matches to the paper_keywords table.

Usage:
    python3 auto_tag.py                    # last 180 days (6 months)
    python3 auto_tag.py --days 30          # last 30 days
    python3 auto_tag.py --since 2025-01-01 # since a specific date
    python3 auto_tag.py --all              # all papers (slow)
    python3 auto_tag.py --hexagon --all    # all stored Hexagon works
"""

import argparse
import sys
from datetime import date, timedelta

import pymysql
from config import DB_CONFIG

# Reuse tokenization from extract_keywords
from extract_keywords import tokenize
from site_stats import mark_index_cache_dirty


def _mark_index_cache_dirty_after_tagging(count):
    """Best-effort cache invalidation for command-line retagging."""
    if count <= 0:
        return
    try:
        mark_index_cache_dirty()
        print("Homepage cache rebuild scheduled.")
    except Exception as e:
        print(f"Warning: could not schedule cache rebuild: {e}", file=sys.stderr)


def load_keywords(cursor):
    """Load all active keywords and aliases as {phrase: keyword_id}."""
    cursor.execute("SELECT id, phrase FROM keywords WHERE active = 1")
    rows = cursor.fetchall()
    if rows and isinstance(rows[0], dict):
        phrase_to_id = {r['phrase']: r['id'] for r in rows}
    else:
        phrase_to_id = {phrase: kid for kid, phrase in rows}

    # Also load aliases so they match papers to the canonical keyword
    cursor.execute("""
        SELECT ka.alias, ka.keyword_id
        FROM keyword_aliases ka
        JOIN keywords k ON ka.keyword_id = k.id
        WHERE k.active = 1
    """)
    alias_rows = cursor.fetchall()
    if alias_rows and isinstance(alias_rows[0], dict):
        for r in alias_rows:
            phrase_to_id[r['alias']] = r['keyword_id']
    else:
        for alias, kid in alias_rows:
            phrase_to_id[alias] = kid

    print(f"  {len(phrase_to_id)} active keywords+aliases loaded.")
    return phrase_to_id


def extract_matching_keyword_ids(text, phrase_to_id, max_ngram):
    """Return set of keyword_ids matched in text."""
    tokens = tokenize(text)
    matched = set()
    n = len(tokens)
    for size in range(1, max_ngram + 1):
        for i in range(n - size + 1):
            phrase = ' '.join(tokens[i:i + size])
            if phrase in phrase_to_id:
                matched.add(phrase_to_id[phrase])
    return matched


def tag_papers(cursor, papers, phrase_to_id, max_ngram):
    """Tag a list of (id, title, abstract) rows. Returns count of tags inserted."""
    if not papers:
        return 0

    paper_ids = [p[0] for p in papers]

    # Clear existing automatic tags for these papers so re-runs are clean.
    # Manual/system keyword links are curated metadata and must survive retagging.
    placeholders = ','.join(['%s'] * len(paper_ids))
    cursor.execute(
        f"DELETE FROM paper_keywords WHERE source = 'auto' AND paper_id IN ({placeholders})",
        paper_ids
    )

    rows_to_insert = []
    for paper_id, title, abstract in papers:
        text = (title or '') + ' ' + (abstract or '')
        matched_ids = extract_matching_keyword_ids(text, phrase_to_id, max_ngram)
        for kid in matched_ids:
            rows_to_insert.append((paper_id, kid))

    if rows_to_insert:
        cursor.executemany(
            """
            INSERT IGNORE INTO paper_keywords (paper_id, keyword_id, source)
            VALUES (%s, %s, 'auto')
            """,
            rows_to_insert
        )

    return len(rows_to_insert)


def tag_hexagon_works(cursor, work_ids, phrase_to_id, max_ngram):
    """Reapply tags to current stored Hexagon text, locking the selected works."""
    if not work_ids:
        return 0
    placeholders = ','.join(['%s'] * len(work_ids))
    cursor.execute(f"""
        SELECT id, title, abstract FROM hexagon_works
        WHERE id IN ({placeholders}) ORDER BY id FOR UPDATE
    """, work_ids)
    works = cursor.fetchall()
    cursor.execute(
        f'DELETE FROM hexagon_work_keywords WHERE work_id IN ({placeholders})', work_ids
    )
    rows = []
    for work in works:
        if isinstance(work, dict):
            work_id, title, abstract = work['id'], work['title'], work['abstract']
        else:
            work_id, title, abstract = work
        text = (title or '') + ' ' + (abstract or '')
        rows.extend((work_id, kid) for kid in
                    extract_matching_keyword_ids(text, phrase_to_id, max_ngram))
    if rows:
        cursor.executemany(
            'INSERT IGNORE INTO hexagon_work_keywords (work_id, keyword_id) VALUES (%s, %s)',
            rows,
        )
    return len(rows)


def main():
    parser = argparse.ArgumentParser(
        description='Tag papers with curated keywords.'
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--days', type=int, default=180,
                       help='Tag papers from last N days (default: 180)')
    group.add_argument('--since', metavar='YYYY-MM-DD',
                       help='Tag papers published on or after this date')
    group.add_argument('--all', action='store_true',
                       help='Tag all papers (slow for large DBs)')
    parser.add_argument('--max-ngram', type=int, default=4,
                        help='Max n-gram length to match (default: 4)')
    parser.add_argument('--batch', type=int, default=1000,
                        help='Papers per DB commit batch (default: 1000)')
    parser.add_argument('--hexagon', action='store_true',
                        help='Tag stored Hexagon works using the same keywords and aliases')
    args = parser.parse_args()

    conn = pymysql.connect(**DB_CONFIG)
    cursor = conn.cursor()

    print("Loading keywords...")
    phrase_to_id = load_keywords(cursor)
    if not phrase_to_id:
        print("No active keywords found. Add some via the admin UI first.")
        sys.exit(0)

    max_ngram = max(len(p.split()) for p in phrase_to_id)
    print(f"  Max keyword length: {max_ngram} words")

    # Build date filter using the appropriate source's publication date.
    table, date_column, columns = ('hexagon_works', 'version_published_at', 'id') \
        if args.hexagon else ('papers', 'published_date', 'id, title, abstract')
    select = f'SELECT {columns} FROM {table}'
    source = 'Hexagon works' if args.hexagon else 'papers'
    if args.all:
        cursor.execute(f'{select} ORDER BY {date_column}')
        date_desc = f'all {source}'
    elif args.since:
        since_date = args.since
        cursor.execute(
            f'{select} WHERE {date_column} >= %s ORDER BY {date_column}',
            (since_date,)
        )
        date_desc = f'{source} since {since_date}'
    else:
        since_date = (date.today() - timedelta(days=args.days)).isoformat()
        cursor.execute(
            f'{select} WHERE {date_column} >= %s ORDER BY {date_column}',
            (since_date,)
        )
        date_desc = f'{source} from last {args.days} days (since {since_date})'

    papers = cursor.fetchall()
    total = len(papers)
    print(f"Tagging {total:,} {date_desc}...")

    total_tags = 0
    for i in range(0, total, args.batch):
        batch = papers[i:i + args.batch]
        if args.hexagon:
            tags = tag_hexagon_works(cursor, [row[0] for row in batch], phrase_to_id, max_ngram)
        else:
            tags = tag_papers(cursor, batch, phrase_to_id, max_ngram)
        conn.commit()
        total_tags += tags
        print(f"  {min(i + args.batch, total):,} / {total:,} {source} — {total_tags:,} tags so far")

    cursor.close()
    conn.close()
    if not args.hexagon:
        _mark_index_cache_dirty_after_tagging(total)
    print(f"Done. {total_tags:,} keyword tags applied to {total:,} {source}.")


if __name__ == '__main__':
    main()
