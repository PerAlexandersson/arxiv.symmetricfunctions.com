#!/usr/bin/env python3
"""Clean TeX residue such as ``M{ü}cksch`` from stored author names.

New papers are cleaned at ingestion by ``utils.clean_author_name``; this
script repairs rows stored before that.  It lists the changes by default and
writes them only with ``--apply``.

When the cleaned name already exists as another author (the unique key on
``authors.name`` uses an accent-insensitive collation), the two authors are
merged: paper links and watches move to the existing author, and the old row
is deleted.

Usage:
    python3 clean_author_names.py            # dry run
    python3 clean_author_names.py --apply
"""

import argparse

from fetch_arxiv import get_db_connection
from utils import clean_author_name, slugify


def find_changes(cursor):
    """Return (author_id, old_name, new_name) for names that clean differently."""
    cursor.execute("SELECT id, name FROM authors")
    changes = []
    for author_id, name in cursor.fetchall():
        if not any(ch in name for ch in '{}\\~'):
            continue
        cleaned = clean_author_name(name)
        if cleaned and cleaned != name:
            changes.append((author_id, name, cleaned))
    return changes


def apply_change(cursor, author_id, new_name):
    """Rename one author, merging into an existing author with that name."""
    cursor.execute(
        "SELECT id FROM authors WHERE name = %s AND id <> %s", (new_name, author_id)
    )
    row = cursor.fetchone()
    if row is None:
        cursor.execute(
            "UPDATE authors SET name = %s, slug = %s WHERE id = %s",
            (new_name, slugify(new_name), author_id),
        )
        return 'renamed'
    target = row[0]
    cursor.execute(
        "INSERT IGNORE INTO paper_authors (paper_id, author_id, author_order) "
        "SELECT paper_id, %s, author_order FROM paper_authors WHERE author_id = %s",
        (target, author_id),
    )
    cursor.execute(
        "INSERT IGNORE INTO user_watched_authors (user_id, author_id, created_at) "
        "SELECT user_id, %s, created_at FROM user_watched_authors WHERE author_id = %s",
        (target, author_id),
    )
    cursor.execute("DELETE FROM authors WHERE id = %s", (author_id,))
    return f'merged into author {target}'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--apply', action='store_true', help='write the changes')
    args = parser.parse_args()

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            changes = find_changes(cursor)
            for author_id, old, new in changes:
                action = apply_change(cursor, author_id, new) if args.apply else 'would rename'
                print(f'{author_id}: {old!r} -> {new!r} ({action})')
        if args.apply:
            conn.commit()
        print(f'{len(changes)} author name(s) {"cleaned" if args.apply else "to clean"}.')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
