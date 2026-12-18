#!/usr/bin/env python3
"""
fetch_hexagon.py - Fetch Hexagon (hexagonmath.org) math.CO works.

Hexagon works are stored in their own ``hexagon_works`` table and never in
``papers``: Hexagon identifiers look like arXiv identifiers but name
different works, so sharing a table would let one overwrite the other.
Apply ``database/migrate_hexagon_works.sql`` before the first real run.

Usage:
    # Resume from the newest stored Hexagon version (full history if empty)
    python fetch_hexagon.py --recent

    # Explicit look-back window instead of the stored checkpoint
    python fetch_hexagon.py --recent --days 3

    # Walk the whole math.CO listing (bounded by --max-pages)
    python fetch_hexagon.py --all

    # One work by its stable Hexagon identifier
    python fetch_hexagon.py --identifier 2612.03814

    # Fetch and validate without touching the database
    python fetch_hexagon.py --recent --days 1 --dry-run
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
from typing import Iterable, List, Optional, Tuple

from hexagon_feed import (
    HexagonFeedError,
    HexagonRecordError,
    HexagonRequester,
    HexagonWork,
    fetch_rss,
    fetch_work,
    fetch_works_since,
)


CHECKPOINT_OVERLAP = timedelta(days=1)
DEFAULT_RECENT_PAGES = 20      # 1,000 works; roughly ten days of math.CO
DEFAULT_HISTORY_PAGES = 100    # 5,000 works for an empty table or --all


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FetchAlreadyRunning(RuntimeError):
    """Raised when another Hexagon fetch owns the lock."""


class HexagonTableMissing(RuntimeError):
    """Raised when the migration that creates hexagon_works is not applied."""


@contextmanager
def fetch_lock():
    """Prevent overlapping Hexagon fetches (cron, CLI)."""
    if os.environ.get('ARXIV_UPDATE_LOCK_HELD') == '1':
        yield
        return
    lock_dir = Path(
        os.environ.get('ARXIV_CRON_LOCK_DIR', Path.home() / '.cache/arxiv-cron')
    ).expanduser()
    lock_dir.mkdir(parents=True, exist_ok=True)
    with (lock_dir / 'hexagon.lock').open('a+') as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise FetchAlreadyRunning('Another Hexagon fetch is already running') from exc
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def get_db_connection():
    import pymysql
    from config import DB_CONFIG, validate_config
    validate_config()
    return pymysql.connect(**DB_CONFIG)


def _is_missing_table(exc) -> bool:
    return getattr(exc, 'args', (None,))[0] == 1146


def _authors_json(work: HexagonWork) -> str:
    return json.dumps([a.as_dict() for a in work.authors], ensure_ascii=False)


# Columns that only the JSON API provides.  An RSS fallback row leaves the
# stored values in place instead of erasing them.
API_ONLY_COLUMNS = (
    'comments', 'license', 'license_name', 'license_url', 'doi', 'arxiv_id',
    'authorship_mode', 'human_understanding', 'submitted_at',
)


def upsert_work(cursor, work: HexagonWork) -> Tuple[str, int]:
    """Insert or refresh one work.  Returns ``(action, row id)``.

    Touches only ``hexagon_works``; the arXiv ``papers`` table is never read
    or written here, so an identical-looking identifier cannot affect an
    arXiv record.  A stored newer version is never replaced by an older one.
    """
    cursor.execute(
        'SELECT id, version FROM hexagon_works WHERE hexagon_id = %s FOR UPDATE',
        (work.identifier,),
    )
    row = cursor.fetchone()
    values = {
        'title': work.title,
        'abstract': work.abstract,
        'authors_json': _authors_json(work),
        'primary_subject': work.primary_subject,
        'subjects': ' '.join(work.subjects),
        'comments': work.comments,
        'license': work.license,
        'license_name': work.license_name,
        'license_url': work.license_url,
        'doi': work.doi,
        'arxiv_id': work.arxiv_id,
        'authorship_mode': work.authorship_mode,
        'human_understanding': work.human_understanding,
        'status': work.status,
        'submitted_at': work.submitted_at,
        'version_published_at': work.published_at,
        'metadata_source': work.metadata_source,
    }
    if row is None:
        columns = ['hexagon_id', 'version', *values]
        cursor.execute(
            f"INSERT INTO hexagon_works ({', '.join(columns)}) "
            f"VALUES ({', '.join(['%s'] * len(columns))})",
            (work.identifier, work.version, *values.values()),
        )
        return 'inserted', cursor.lastrowid

    row_id, stored_version = row[0], row[1]
    if work.version < stored_version:
        return 'kept-newer', row_id

    assignments, params = ['version = %s'], [work.version]
    for column, value in values.items():
        if work.metadata_source == 'rss' and column in API_ONLY_COLUMNS:
            continue
        if (work.metadata_source == 'rss' and column == 'authors_json'
                and work.version == stored_version):
            continue  # RSS author lists are lossy; keep the API list.
        assignments.append(f'{column} = %s')
        params.append(value)
    cursor.execute(
        f"UPDATE hexagon_works SET {', '.join(assignments)} WHERE id = %s",
        (*params, row_id),
    )
    return 'updated', row_id


def store_works(conn, works: Iterable[HexagonWork]) -> dict:
    """Store works transactionally; one bad work is skipped, not fatal."""
    counts = {'inserted': 0, 'updated': 0, 'kept-newer': 0, 'errors': 0}
    cursor = conn.cursor()
    try:
        for work in works:
            cursor.execute('SAVEPOINT hexagon_one_work')
            try:
                action, _ = upsert_work(cursor, work)
                cursor.execute('RELEASE SAVEPOINT hexagon_one_work')
                counts[action] += 1
                if action != 'kept-newer':
                    print(f'  {action.capitalize()}: {work.source_id} - {work.title[:60]}')
            except Exception as exc:
                if _is_missing_table(exc):
                    raise HexagonTableMissing(
                        'hexagon_works is missing; apply database/migrate_hexagon_works.sql'
                    ) from exc
                cursor.execute('ROLLBACK TO SAVEPOINT hexagon_one_work')
                cursor.execute('RELEASE SAVEPOINT hexagon_one_work')
                counts['errors'] += 1
                print(f'  Error processing {work.source_id}: {exc}')
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
    return counts


def latest_checkpoint(conn) -> Optional[datetime]:
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT MAX(version_published_at) FROM hexagon_works')
        row = cursor.fetchone()
        return row[0] if row else None
    except Exception as exc:
        if _is_missing_table(exc):
            raise HexagonTableMissing(
                'hexagon_works is missing; apply database/migrate_hexagon_works.sql'
            ) from exc
        raise
    finally:
        cursor.close()


def stored_identifiers(conn, identifiers: List[str]) -> set:
    if not identifiers:
        return set()
    cursor = conn.cursor()
    try:
        placeholders = ','.join(['%s'] * len(identifiers))
        cursor.execute(
            f'SELECT hexagon_id FROM hexagon_works WHERE hexagon_id IN ({placeholders})',
            tuple(identifiers),
        )
        return {row[0] for row in cursor.fetchall()}
    finally:
        cursor.close()


def report_rss_coverage(conn, requester, rss_works=None):
    """Warn when an RSS-announced work is absent after ingestion."""
    try:
        if rss_works is None:
            rss_works, _ = fetch_rss(requester)
    except Exception as exc:
        print(f'  WARNING: Could not check the Hexagon math.CO RSS feed: {exc}')
        return
    ids = [work.identifier for work in rss_works]
    if not ids:
        print('  Hexagon RSS coverage: feed is empty.')
        return
    missing = [i for i in ids if i not in stored_identifiers(conn, ids)]
    if missing:
        preview = ', '.join(f'hexagon:{i}' for i in missing[:10])
        suffix = ' ...' if len(missing) > 10 else ''
        print(f'  WARNING: Hexagon RSS coverage found {len(missing)} missing of '
              f'{len(ids)} announced works: {preview}{suffix}')
    else:
        print(f'  Hexagon RSS coverage: all {len(ids)} announced works are stored.')


def _print_summary(counts):
    print(f"\nHexagon: {counts['inserted']} inserted, {counts['updated']} updated, "
          f"{counts['kept-newer']} kept newer stored version, {counts['errors']} errors.")


def _print_dry_run(works: List[HexagonWork]):
    for work in sorted(works, key=lambda w: w.published_at, reverse=True):
        authors = ', '.join(a.name for a in work.authors)
        print(f'  {work.source_id}  {work.published_at:%Y-%m-%d %H:%M}  '
              f'[{work.license or "licence unknown"}]  {work.title[:60]}  — {authors[:60]}')
    print(f'\nDry run: {len(works)} valid works; database not touched.')


def fetch_recent(days=None, all_history=False, max_pages=None, dry_run=False,
                 requester=None, connect=get_db_connection):
    """Fetch new and revised works; fall back to RSS if the JSON API fails."""
    requester = requester or HexagonRequester()
    conn = None if dry_run else connect()
    try:
        since = None
        if days is not None:
            if days < 1:
                raise ValueError('days must be positive')
            since = _utcnow() - timedelta(days=days)
        elif not all_history and conn is not None:
            checkpoint = latest_checkpoint(conn)
            if checkpoint is not None:
                since = checkpoint - CHECKPOINT_OVERLAP
        elif not all_history:
            since = _utcnow() - timedelta(days=1)
        if max_pages is None:
            max_pages = DEFAULT_RECENT_PAGES if since is not None else DEFAULT_HISTORY_PAGES
        print(f'Fetching Hexagon math.CO works '
              f'{"since " + since.isoformat(sep=" ") + " UTC" if since else "(full history)"} '
              f'(at most {max_pages} pages)...')

        rss_works = None
        try:
            result = fetch_works_since(since, requester, max_pages)
            works = result.works
            print(f'Hexagon API returned {len(works)} works in {result.pages} pages.')
            for error in result.errors:
                print(f'  WARNING: Skipped malformed Hexagon work: {error}')
            if result.truncated:
                print(f'  WARNING: Stopped after {max_pages} pages before reaching the '
                      f'checkpoint; rerun with a larger --max-pages to close the gap.')
        except (HexagonFeedError, HexagonRecordError) as api_error:
            print(f'WARNING: Hexagon API fetch failed: {api_error}')
            print('Falling back to the Hexagon RSS feed (50 newest works only)...')
            rss_works, rss_errors = fetch_rss(requester)
            for error in rss_errors:
                print(f'  WARNING: Skipped malformed Hexagon RSS item: {error}')
            works = rss_works
            if since is not None and works and min(w.published_at for w in works) > since:
                print('  WARNING: The RSS window does not reach the checkpoint; '
                      'some works may be missing until the API recovers.')

        if dry_run:
            _print_dry_run(works)
            return None
        counts = store_works(conn, works)
        _print_summary(counts)
        report_rss_coverage(conn, requester, rss_works)
        return counts
    finally:
        if conn is not None:
            conn.close()


def fetch_one(identifier, dry_run=False, requester=None, connect=get_db_connection):
    requester = requester or HexagonRequester()
    work = fetch_work(identifier, requester)
    if dry_run:
        _print_dry_run([work])
        return None
    conn = connect()
    try:
        counts = store_works(conn, [work])
        _print_summary(counts)
        return counts
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Fetch Hexagon math.CO works')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--recent', action='store_true', help='Resume from the stored checkpoint')
    mode.add_argument('--all', action='store_true', help='Walk the whole math.CO listing')
    mode.add_argument('--identifier', help='Fetch one work, e.g. 2612.03814')
    parser.add_argument('--days', type=int, help='Look-back window instead of the checkpoint')
    parser.add_argument('--max-pages', type=int, help='Page budget (50 works per page)')
    parser.add_argument('--dry-run', action='store_true', help='Do not touch the database')
    args = parser.parse_args(argv)

    try:
        with fetch_lock():
            if args.identifier:
                fetch_one(args.identifier, dry_run=args.dry_run)
            else:
                fetch_recent(days=args.days, all_history=args.all,
                             max_pages=args.max_pages, dry_run=args.dry_run)
    except Exception as exc:
        print(f'Fatal error: {exc}')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
