#!/usr/bin/env python3
"""
fetch_hexagon.py - Fetch Hexagon (hexagonmath.org) math.CO works.

Hexagon works are stored in their own ``hexagon_works`` table and never in
``papers``: Hexagon identifiers look like arXiv identifiers but name
different works, so sharing a table would let one overwrite the other.
Apply ``database/migrate_hexagon_works.sql`` and
``database/migrate_hexagon_keywords.sql`` before the first real run.

Checkpoint: ``hexagon_fetch_state.complete_through`` records how far back
the listing is known to be complete.  Only a complete JSON-API walk that
starts at or before the stored checkpoint moves it forward.  An RSS fallback,
a page-budget truncation, a mid-walk failure or a storage error stores what
it can but leaves the checkpoint alone, so the next run re-walks the gap.
Such degraded runs exit with status 2; fatal failures exit with status 1.

Usage:
    # Resume from the stored checkpoint (full history if there is none)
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
    HexagonRequester,
    HexagonWork,
    fetch_rss,
    fetch_work,
    fetch_works_since,
)


# Re-walk one day before the checkpoint: Hexagon's publishedAt may be set
# before a work becomes visible in the listing.
CHECKPOINT_OVERLAP = timedelta(days=1)
# 100 pages of 50 = 5,000 works; at ~150 math.CO works a day that is about
# a month of catch-up before a run reports truncation.
DEFAULT_RECENT_PAGES = 100
# A full walk grows this budget to cover Hexagon's reported total.
DEFAULT_HISTORY_PAGES = 200
# A complete walk may advance the checkpoint despite this many per-record
# problems (malformed or unstorable works).  They are named in the run
# status, the run exits 2, and the weekly --all walk retries them.  More
# problems than this suggest a systematic fault, so the checkpoint holds.
MAX_TOLERATED_RECORD_PROBLEMS = 5
# Upstream timestamps this far in the future are not trusted for the
# checkpoint.
FUTURE_SLACK = timedelta(minutes=10)

EXIT_OK = 0
EXIT_FATAL = 1
EXIT_DEGRADED = 2
MISSING_TABLE_HINT = (
    'Hexagon tables are missing; apply database/migrate_hexagon_works.sql '
    'and database/migrate_hexagon_keywords.sql'
)


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class FetchAlreadyRunning(RuntimeError):
    """Raised when another Hexagon fetch owns the lock."""


class HexagonTableMissing(RuntimeError):
    """Raised when the migration that creates the Hexagon tables is not applied."""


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
    return tuple(getattr(exc, 'args', ())[:1]) == (1146,)


def _authors_json(work: HexagonWork) -> str:
    return json.dumps([a.as_dict() for a in work.authors], ensure_ascii=False)


# Columns the RSS feed does not carry.  An RSS row never overwrites them.
RSS_PRESERVED_COLUMNS = (
    'comments', 'license', 'license_name', 'license_url', 'doi', 'arxiv_id',
    'authorship_mode', 'human_understanding', 'submitted_at', 'status',
)


def upsert_work(cursor, work: HexagonWork) -> Tuple[str, int]:
    """Insert or refresh one work.  Returns ``(action, row id)``.

    Touches only ``hexagon_works``; the arXiv ``papers`` table is never read
    or written here, so an identical-looking identifier cannot affect an
    arXiv record.  A stored newer version is never replaced by an older one,
    and RSS never replaces API metadata for the same version.
    """
    cursor.execute(
        'SELECT id, version, metadata_source FROM hexagon_works '
        'WHERE hexagon_id = %s FOR UPDATE',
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

    row_id, stored_version, stored_source = row[0], row[1], row[2]
    if work.version < stored_version:
        return 'kept-newer', row_id
    if (work.metadata_source == 'rss' and work.version == stored_version
            and stored_source == 'api'):
        return 'unchanged', row_id  # RSS adds nothing to the API record

    assignments, params = ['version = %s'], [work.version]
    for column, value in values.items():
        if work.metadata_source == 'rss' and column in RSS_PRESERVED_COLUMNS:
            continue
        assignments.append(f'{column} = %s')
        params.append(value)
    cursor.execute(
        f"UPDATE hexagon_works SET {', '.join(assignments)} WHERE id = %s",
        (*params, row_id),
    )
    # PyMySQL reports changed rows (not matched rows), so a refresh that
    # rewrote identical values counts as unchanged.
    if cursor.rowcount == 0:
        return 'unchanged', row_id
    return 'updated', row_id


def store_works(conn, works: Iterable[HexagonWork]) -> dict:
    """Store works transactionally; one bad work is skipped, not fatal.

    ``failed`` lists the source IDs that could not be stored.
    """
    counts = {'inserted': 0, 'updated': 0, 'unchanged': 0, 'kept-newer': 0, 'errors': 0,
              'failed': []}
    cursor = conn.cursor()
    try:
        from auto_tag import load_keywords, tag_hexagon_works
        phrase_to_id = load_keywords(cursor)
        max_ngram = max((len(p.split()) for p in phrase_to_id), default=0)
        for work in works:
            cursor.execute('SAVEPOINT hexagon_one_work')
            try:
                action, row_id = upsert_work(cursor, work)
                tag_hexagon_works(cursor, [row_id], phrase_to_id, max_ngram)
                cursor.execute('RELEASE SAVEPOINT hexagon_one_work')
                counts[action] += 1
                if action in ('inserted', 'updated'):
                    print(f'  {action.capitalize()}: {work.source_id} - {work.title[:60]}')
            except Exception as exc:
                if _is_missing_table(exc):
                    raise HexagonTableMissing(MISSING_TABLE_HINT) from exc
                cursor.execute('ROLLBACK TO SAVEPOINT hexagon_one_work')
                cursor.execute('RELEASE SAVEPOINT hexagon_one_work')
                counts['errors'] += 1
                counts['failed'].append(work.source_id)
                print(f'  Error processing {work.source_id}: {exc}')
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
    return counts


def read_complete_through(conn) -> Optional[datetime]:
    """The time back to which the stored listing is known to be complete."""
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT complete_through FROM hexagon_fetch_state WHERE id = 1')
        row = cursor.fetchone()
        return row[0] if row else None
    except Exception as exc:
        if _is_missing_table(exc):
            raise HexagonTableMissing(MISSING_TABLE_HINT) from exc
        raise
    finally:
        cursor.close()


def record_run(conn, complete_through: Optional[datetime], status: str):
    """Persist the checkpoint and a one-line run status."""
    cursor = conn.cursor()
    try:
        cursor.execute(
            'INSERT INTO hexagon_fetch_state '
            '(id, complete_through, last_run_at, last_run_status) '
            'VALUES (1, %s, %s, %s) '
            'ON DUPLICATE KEY UPDATE complete_through = VALUES(complete_through), '
            'last_run_at = VALUES(last_run_at), last_run_status = VALUES(last_run_status)',
            (complete_through, _utcnow().replace(microsecond=0), status[:255]),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()


def next_checkpoint(old: Optional[datetime], since: Optional[datetime],
                    walk_complete: bool, newest: Optional[datetime],
                    now: Optional[datetime] = None) -> Optional[datetime]:
    """Advance only after a complete walk that leaves no gap behind it.

    The checkpoint never moves past ``now``: a future-dated upstream record
    would otherwise make every later run skip real works.
    """
    contiguous = since is None or (old is not None and since <= old)
    if not walk_complete or not contiguous:
        return old
    if newest is not None and now is not None:
        newest = min(newest, now)
    candidates = [t for t in (old, newest) if t is not None]
    return max(candidates) if candidates else old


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
    try:
        stored = stored_identifiers(conn, ids)
    except Exception as exc:
        print(f'  WARNING: Could not check Hexagon RSS coverage: {exc}')
        return
    missing = [i for i in ids if i not in stored]
    if missing:
        preview = ', '.join(f'hexagon:{i}' for i in missing[:10])
        suffix = ' ...' if len(missing) > 10 else ''
        print(f'  WARNING: Hexagon RSS coverage found {len(missing)} missing of '
              f'{len(ids)} announced works: {preview}{suffix}')
    else:
        print(f'  Hexagon RSS coverage: all {len(ids)} announced works are stored.')


def _print_summary(counts):
    print(f"\nHexagon: {counts['inserted']} inserted, {counts['updated']} updated, "
          f"{counts['unchanged']} unchanged, {counts['kept-newer']} kept newer stored "
          f"version, {counts['errors']} errors.")


def _print_dry_run(works: List[HexagonWork]):
    for work in sorted(works, key=lambda w: w.published_at, reverse=True):
        authors = ', '.join(a.name for a in work.authors)
        print(f'  {work.source_id}  {work.published_at:%Y-%m-%d %H:%M}  '
              f'[{work.license or "licence unknown"}]  {work.title[:60]}  — {authors[:60]}')
    print(f'\nDry run: {len(works)} valid works; database not touched.')


def fetch_recent(days=None, all_history=False, max_pages=None, dry_run=False,
                 requester=None, connect=get_db_connection):
    """Fetch new and revised works; fall back to RSS if the JSON API fails.

    Returns a dict with storage counts plus ``complete`` (bool),
    ``problems`` (list of strings) and ``complete_through``; ``None`` for a
    dry run.
    """
    if days is not None and days < 1:
        raise ValueError('days must be positive')
    requester = requester or HexagonRequester()
    run_started = _utcnow()
    conn = None if dry_run else connect()
    try:
        old_checkpoint = None if conn is None else read_complete_through(conn)
        if days is not None:
            since = _utcnow() - timedelta(days=days)
        elif all_history:
            since = None
        elif conn is None:
            since = _utcnow() - timedelta(days=1)  # dry run default window
        elif old_checkpoint is not None:
            since = old_checkpoint - CHECKPOINT_OVERLAP
        else:
            since = None  # no checkpoint yet: walk the full history
        if max_pages is None:
            max_pages = DEFAULT_RECENT_PAGES if since is not None else DEFAULT_HISTORY_PAGES
        since_text = f'since {since.isoformat(sep=" ")} UTC' if since else '(full history)'
        print(f'Fetching Hexagon math.CO works {since_text} (at most {max_pages} pages)...')

        problems = []       # problems that hold the checkpoint
        record_problems = []  # per-record problems, tolerated in small numbers
        record_problem_count = 0
        rss_works = None
        result = None
        try:
            result = fetch_works_since(since, requester, max_pages,
                                       grow_budget=since is None)
        except Exception as api_error:
            problems.append(f'API failed ({type(api_error).__name__}: {api_error})')
            print(f'WARNING: Hexagon API fetch failed: {api_error}')
            print('Falling back to the Hexagon RSS feed (50 newest works only); '
                  'the checkpoint stays put so the next run re-walks the gap.')
            rss_works, rss_errors = fetch_rss(requester)
            for error in rss_errors:
                print(f'  WARNING: Skipped malformed Hexagon RSS item: {error}')
            works = rss_works
        else:
            works = result.works
            print(f'Hexagon API returned {len(works)} works in {result.pages} pages.')
            for error in result.errors:
                print(f'  WARNING: Skipped malformed Hexagon work: {error}')
                record_problems.append(f'skipped {error}')
                record_problem_count += 1
            if result.truncated:
                problems.append(f'stopped after {result.pages} pages before the checkpoint')
                print(f'  WARNING: Stopped after {result.pages} pages before reaching the '
                      f'checkpoint; rerun with a larger --max-pages.')
            newest = result.newest_published_at
            if newest is not None and newest > run_started + FUTURE_SLACK:
                print(f'  WARNING: Hexagon lists a work published in the future ({newest} '
                      f'UTC); the checkpoint is capped at the run start.')
            if result.failure:
                problems.append(f'API failed mid-walk ({result.failure})')
                print(f'  WARNING: Hexagon API failed mid-walk: {result.failure}')

        if dry_run:
            _print_dry_run(works)
            return None

        counts = store_works(conn, works)
        failed = counts.pop('failed', [])
        _print_summary(counts)
        if counts['errors']:
            record_problems.append('not stored: ' + (', '.join(failed) or
                                                    f"{counts['errors']} works"))
            record_problem_count += counts['errors']
        if record_problem_count > MAX_TOLERATED_RECORD_PROBLEMS:
            problems.append(f'{record_problem_count} works skipped or not stored')

        walk_complete = result is not None and result.complete and not problems
        new_checkpoint = next_checkpoint(
            old_checkpoint, since, walk_complete,
            result.newest_published_at if result is not None else None,
            now=run_started)
        problems.extend(record_problems)
        status = 'complete' if not problems else 'degraded: ' + '; '.join(problems)
        record_run(conn, new_checkpoint, status)
        if new_checkpoint != old_checkpoint:
            print(f'  Checkpoint advanced to {new_checkpoint} UTC.')
        else:
            print(f'  Checkpoint unchanged ({old_checkpoint or "none"}).')

        report_rss_coverage(conn, requester, rss_works)
        return dict(counts, complete=not problems, problems=problems,
                    complete_through=new_checkpoint)
    finally:
        if conn is not None:
            conn.close()


def fetch_one(identifier, dry_run=False, requester=None, connect=get_db_connection):
    """Fetch one work; the listing checkpoint is not affected."""
    requester = requester or HexagonRequester()
    work = fetch_work(identifier, requester)
    if dry_run:
        _print_dry_run([work])
        return None
    conn = connect()
    try:
        counts = store_works(conn, [work])
        counts.pop('failed', None)
        _print_summary(counts)
        return dict(counts, complete=not counts['errors'],
                    problems=['work could not be stored'] if counts['errors'] else [])
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Fetch Hexagon math.CO works',
        epilog='Exit status: 0 complete, 1 fatal error, 2 degraded run '
               '(stored what it could; a failed or partial walk keeps the '
               'checkpoint, a few skipped works do not).')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--recent', action='store_true', help='Resume from the stored checkpoint')
    mode.add_argument('--all', action='store_true', help='Walk the whole math.CO listing')
    mode.add_argument('--identifier', help='Fetch one work, e.g. 2612.03814')
    parser.add_argument('--days', type=int, help='Look-back window instead of the checkpoint '
                        '(--recent only)')
    parser.add_argument('--max-pages', type=int, help='Page budget, 50 works per page '
                        '(--recent and --all)')
    parser.add_argument('--dry-run', action='store_true', help='Do not touch the database')
    args = parser.parse_args(argv)
    if args.days is not None and not args.recent:
        parser.error('--days can only be used with --recent')
    if args.max_pages is not None and args.identifier:
        parser.error('--max-pages cannot be used with --identifier')
    if args.days is not None and args.days < 1:
        parser.error('--days must be positive')
    if args.max_pages is not None and args.max_pages < 1:
        parser.error('--max-pages must be positive')

    try:
        with fetch_lock():
            if args.identifier:
                outcome = fetch_one(args.identifier, dry_run=args.dry_run)
            else:
                outcome = fetch_recent(days=args.days, all_history=args.all,
                                       max_pages=args.max_pages, dry_run=args.dry_run)
    except Exception as exc:
        print(f'Fatal error: {exc}')
        return EXIT_FATAL
    if outcome is not None and not outcome['complete']:
        print('Hexagon fetch degraded: ' + '; '.join(outcome['problems']))
        return EXIT_DEGRADED
    return EXIT_OK


if __name__ == '__main__':
    sys.exit(main())
