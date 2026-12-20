"""Fixture-based tests for the Hexagon (hexagonmath.org) math.CO integration."""

from contextlib import redirect_stdout
from dataclasses import replace
from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest import mock

import pymysql
import requests


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests' / 'fixtures' / 'hexagon'
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'tests'))

import fetch_hexagon  # noqa: E402
import hexagon_feed  # noqa: E402
from hexagon_feed import (  # noqa: E402
    HexagonFeedError, HexagonRecordError, HexagonRequester, hexagon_urls,
    parse_identifier, parse_rss, parse_timestamp, parse_works_page,
)


def fixture_json(name):
    return json.loads((FIXTURES / name).read_text(encoding='utf-8'))


def fixture_bytes(name):
    return (FIXTURES / name).read_bytes()


PAPERS_TABLE = re.compile(r'\bpapers\b', re.IGNORECASE)


class FakeResponse:
    def __init__(self, status_code=200, payload=None, content=b'', headers=None):
        self.status_code = status_code
        self._payload = payload
        self.content = content
        self.headers = headers or {}

    def json(self):
        if self._payload is None:
            raise ValueError('no json')
        return self._payload


class FixtureRequester:
    """Serves fixtures by URL and cursor; records every request."""

    def __init__(self, pages=None, rss=None, work=None, fail_api=False):
        self.pages = pages or {}
        self.rss = rss
        self.work = work
        self.fail_api = fail_api
        self.calls = []

    def get_json(self, url, params=None):
        self.calls.append((url, dict(params or {})))
        if self.fail_api:
            raise HexagonFeedError('Hexagon request returned HTTP 503: ' + url)
        if url == hexagon_feed.WORKS_URL:
            return self.pages[(params or {}).get('cursor')]
        return self.work

    def get(self, url, params=None):
        self.calls.append((url, dict(params or {})))
        if self.rss is None:
            raise HexagonFeedError('RSS unavailable')
        return FakeResponse(content=self.rss)


class RecordingCursor:
    """Minimal pymysql cursor double that records SQL."""

    def __init__(self, fetchone_values=None, fail_on=None):
        self.fetchone_values = list(fetchone_values or [])
        self.fetchall_values = []
        self.queries = []
        self.lastrowid = 41
        self.rowcount = 1
        self.fail_on = fail_on or {}

    def execute(self, query, params=None):
        self.queries.append((' '.join(query.split()), params))
        for needle, exc in self.fail_on.items():
            if needle(query, params):
                raise exc

    def fetchone(self):
        return self.fetchone_values.pop(0) if self.fetchone_values else None

    def fetchall(self):
        return self.fetchall_values.pop(0) if self.fetchall_values else []

    def close(self):
        pass


class RecordingConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def page1_works():
    return parse_works_page(fixture_json('works_page1.json')).works


class IdentifierAndTimestampTests(unittest.TestCase):
    def test_identifier_forms(self):
        self.assertEqual(parse_identifier('2612.03814'), ('2612.03814', None))
        self.assertEqual(parse_identifier('hexagon:2612.03814v12'), ('2612.03814', 12))
        for bad in ('2612.3814', '2612.03814v0', 'math/0601001', None,
                    'https://hexagonmath.org/2612.03814', '2612.03814 v1'):
            with self.subTest(bad=bad), self.assertRaises(HexagonRecordError):
                parse_identifier(bad)

    def test_links_are_built_from_the_identifier(self):
        self.assertEqual(hexagon_urls('2612.03814', 2), {
            'stable': 'https://hexagonmath.org/2612.03814',
            'record': 'https://hexagonmath.org/2612.03814v2',
            'pdf': 'https://hexagonmath.org/pdf/2612.03814v2',
            'bibtex': 'https://hexagonmath.org/api/bibtex/2612.03814v2',
        })

    def test_mixed_timestamp_formats_become_naive_utc(self):
        expected = datetime(2026, 12, 16, 9, 14, 38)
        for raw in ('2026-12-16 09:14:38', '2026-12-16T09:14:38.760Z',
                    'Wed, 16 Dec 2026 09:14:38 GMT', '2026-12-16T10:14:38+01:00'):
            with self.subTest(raw=raw):
                self.assertEqual(parse_timestamp(raw), expected)
        with self.assertRaises(HexagonRecordError):
            parse_timestamp('yesterday')


class ApiParsingTests(unittest.TestCase):
    def test_page_keeps_valid_works_and_reports_bad_ones(self):
        page = parse_works_page(fixture_json('works_page1.json'))
        self.assertEqual([w.identifier for w in page.works],
                         ['2612.03814', '2612.03640', '2612.03482'])
        self.assertEqual(len(page.errors), 1)
        self.assertIn('2612.3640', page.errors[0])
        self.assertTrue(page.has_more)
        self.assertEqual(page.next_cursor, 'cursor-page-2')
        self.assertEqual(page.oldest_published_at, datetime(2026, 12, 16, 9, 14, 38))

    def test_identity_version_and_attribution_are_preserved(self):
        first, revised, twin = page1_works()
        self.assertEqual(first.source_id, 'hexagon:2612.03814v1')
        self.assertEqual(first.title, 'Wall thresholds for spherical Bruhat intervals')
        self.assertEqual(first.abstract,
                         'Let $\\mu\\leq\\lambda$ be dominant coweights.\n\n'
                         'We prove $0<\\alpha<1$ bounds.')
        self.assertEqual([(a.name, a.orcid) for a in first.authors],
                         [('Ada Example', '0000-0002-1825-0097'), ('Bo Sample', None)])
        self.assertEqual(first.subjects, ['math.RT', 'math.CO'])
        self.assertEqual(first.primary_subject, 'math.RT')
        self.assertEqual((first.license, first.license_url),
                         ('CC BY 4.0', 'https://creativecommons.org/licenses/by/4.0/'))
        self.assertEqual(first.submitted_at, datetime(2026, 12, 18, 8, 18, 55))

        self.assertEqual(revised.source_id, 'hexagon:2612.03640v3')
        self.assertEqual(revised.subjects, ['math.CO', 'math.PR'])
        self.assertEqual(revised.authors[0].kind, 'organization')
        self.assertEqual(revised.license, 'HEX 1.0')
        self.assertEqual(revised.authorship_mode, 'no-human-author-claimed')

        self.assertEqual(twin.arxiv_id, '2612.25267')
        self.assertEqual(twin.doi, '10.1000/example.42')

    def test_disagreeing_namespaced_id_is_rejected(self):
        raw = fixture_json('works_page1.json')['works'][0]
        raw['id'] = 'hexagon:2612.03814v2'
        with self.assertRaises(HexagonRecordError):
            hexagon_feed.parse_api_work(raw)

    def test_withdrawn_status_is_recorded(self):
        raw = dict(fixture_json('works_page1.json')['works'][0], withdrawnAt='2026-12-19 00:00:00')
        self.assertEqual(hexagon_feed.parse_api_work(raw).status, 'withdrawn')

    def test_malformed_page_is_a_feed_error(self):
        for payload in ({}, {'works': None}, [], 'oops'):
            with self.subTest(payload=payload), self.assertRaises(HexagonFeedError):
                parse_works_page(payload)

    def test_odd_field_types_skip_only_that_work(self):
        payload = fixture_json('works_page1.json')
        payload['works'][0]['authors'] = 5
        payload['works'][1]['crossListSubjects'] = 'math.PR'
        page = parse_works_page(payload)
        self.assertEqual([w.identifier for w in page.works], ['2612.03482'])
        self.assertEqual(len(page.errors), 3)
        self.assertIn('authors is not a list', ' '.join(page.errors))
        # Skipped works still count for the paging stop test.
        self.assertEqual(page.oldest_published_at, datetime(2026, 12, 16, 9, 14, 38))

    def test_unexpected_exception_in_one_item_is_contained(self):
        payload = fixture_json('works_page1.json')
        real = hexagon_feed.parse_api_work

        def flaky(raw):
            if raw.get('identifier') == '2612.03814':
                raise TypeError('surprise')
            return real(raw)
        with mock.patch.object(hexagon_feed, 'parse_api_work', side_effect=flaky):
            page = parse_works_page(payload)
        self.assertEqual(len(page.works), 2)
        self.assertIn("'2612.03814': TypeError: surprise", page.errors)

    def test_long_values_are_capped_to_column_sizes(self):
        raw = dict(fixture_json('works_page1.json')['works'][0],
                   authorshipMode='m' * 60, license='L' * 100,
                   status='s' * 30, subject='math.' + 'X' * 30,
                   abstract='a ' * 20000)
        work = hexagon_feed.parse_api_work(raw)
        self.assertEqual(len(work.authorship_mode), hexagon_feed.MAX_SHORT)
        self.assertEqual(len(work.license), hexagon_feed.MAX_LICENSE)
        self.assertEqual(len(work.status), hexagon_feed.MAX_STATUS)
        self.assertLessEqual(len(work.abstract), hexagon_feed.MAX_ABSTRACT)
        self.assertEqual(work.subjects, ['math.CO'])  # over-long subject dropped

    def test_single_work_is_unwrapped_and_checked(self):
        requester = FixtureRequester(work=fixture_json('work_2612.03482.json'))
        work = hexagon_feed.fetch_work('hexagon:2612.03482v1', requester)
        self.assertEqual(work.source_id, 'hexagon:2612.03482v1')
        self.assertEqual(requester.calls[0][0],
                         'https://hexagonmath.org/api/v1/works/2612.03482')
        with self.assertRaises(HexagonFeedError):
            hexagon_feed.fetch_work('2612.03483', requester)


class PaginationTests(unittest.TestCase):
    def requester(self):
        return FixtureRequester(pages={
            None: fixture_json('works_page1.json'),
            'cursor-page-2': fixture_json('works_page2.json'),
        })

    def interleaved(self):
        return FixtureRequester(pages={
            None: fixture_json('works_interleaved_p1.json'),
            'il-2': fixture_json('works_interleaved_p2.json'),
            'il-3': fixture_json('works_interleaved_p3.json'),
        })

    def test_stops_once_a_page_reaches_an_earlier_date(self):
        requester = self.requester()
        result = hexagon_feed.fetch_works_since(datetime(2026, 12, 17), requester, 20)
        self.assertEqual(sorted(w.identifier for w in result.works),
                         ['2612.03640', '2612.03814'])
        self.assertEqual(result.pages, 1)
        self.assertTrue(result.complete)
        self.assertEqual(requester.calls[0][1],
                         {'subject': 'math.CO', 'limit': '50'})

    def test_string_sorted_upstream_order_does_not_hide_works(self):
        # Page 1 already holds a 12-17 18:00 item, earlier than ``since``,
        # but page 2 still has a 12-17 22:00 work inside the window.
        requester = self.interleaved()
        result = hexagon_feed.fetch_works_since(datetime(2026, 12, 17, 20, 0), requester, 20)
        self.assertEqual(sorted(w.identifier for w in result.works),
                         ['2612.04001', '2612.04003', '2612.04004'])
        self.assertEqual(result.pages, 2)
        self.assertTrue(result.complete)
        self.assertNotIn('il-3', [c[1].get('cursor') for c in requester.calls])

    def test_full_history_follows_cursors(self):
        requester = self.requester()
        result = hexagon_feed.fetch_works_since(None, requester, 20)
        self.assertEqual(len(result.works), 4)
        self.assertEqual(result.pages, 2)
        self.assertEqual(requester.calls[1][1]['cursor'], 'cursor-page-2')
        self.assertEqual(len(result.errors), 1)
        self.assertEqual(result.newest_published_at, datetime(2026, 12, 18, 9, 8, 31))

    def test_page_budget_reports_truncation(self):
        result = hexagon_feed.fetch_works_since(None, self.requester(), 1)
        self.assertTrue(result.truncated)
        self.assertFalse(result.complete)

    def test_repeated_cursor_returns_partial_failure(self):
        looping = fixture_json('works_page1.json')
        requester = FixtureRequester(pages={None: looping, 'cursor-page-2': looping})
        result = hexagon_feed.fetch_works_since(None, requester, 5)
        self.assertFalse(result.complete)
        self.assertIn('repeated a cursor', result.failure)
        self.assertEqual(len(result.works), 3)

    def test_mid_walk_failure_keeps_walked_pages(self):
        requester = FixtureRequester(pages={None: fixture_json('works_page1.json')})
        original = requester.get_json

        def failing(url, params=None):
            if (params or {}).get('cursor'):
                raise HexagonFeedError('HTTP 503')
            return original(url, params)
        requester.get_json = failing
        result = hexagon_feed.fetch_works_since(None, requester, 5)
        self.assertEqual(len(result.works), 3)
        self.assertEqual(result.failure, 'page 2: HTTP 503')
        self.assertFalse(result.complete)

    def test_first_page_failure_raises(self):
        with self.assertRaises(HexagonFeedError):
            hexagon_feed.fetch_works_since(None, FixtureRequester(fail_api=True), 5)


class RssTests(unittest.TestCase):
    def test_rss_items_keep_identity_version_and_text(self):
        works, errors = parse_rss(fixture_bytes('rss_math.CO.xml'))
        self.assertEqual([w.source_id for w in works],
                         ['hexagon:2612.03900v1', 'hexagon:2612.03814v1',
                          'hexagon:2612.03640v3'])
        self.assertEqual(len(errors), 1)
        self.assertIn('evil.example', errors[0])
        new = works[0]
        self.assertEqual([a.name for a in new.authors], ['Ada Lovelace', 'Emmy Noether'])
        self.assertEqual(new.abstract,
                         "For $0<\\alpha<1$ we settle Gu's conjecture.\n\nSecond paragraph.")
        self.assertEqual(new.subjects, ['math.IT', 'math.CO'])
        self.assertEqual(new.published_at, datetime(2026, 12, 18, 10, 0, 0))
        self.assertEqual(new.metadata_source, 'rss')
        self.assertIsNone(new.license)

    def test_invalid_rss_is_a_feed_error(self):
        for content in (b'<html></html>', b'not xml'):
            with self.subTest(content=content), self.assertRaises(HexagonFeedError):
                parse_rss(content)


class RequesterTests(unittest.TestCase):
    def make(self, responses, delays=(15, 60)):
        session = mock.Mock()
        session.get.side_effect = responses
        sleeps = []
        clock = iter(range(0, 1000, 10))
        requester = HexagonRequester(retry_delays=delays, session=session,
                                     sleep=sleeps.append, monotonic=lambda: next(clock))
        return requester, session, sleeps

    def test_retries_transient_errors_then_succeeds(self):
        requester, session, sleeps = self.make([
            FakeResponse(503), requests.ConnectionError('reset'),
            FakeResponse(200, payload={'works': []}),
        ])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(requester.get_json('https://hexagonmath.org/api/v1/works'),
                             {'works': []})
        self.assertEqual(session.get.call_count, 3)
        self.assertEqual(sleeps, [15, 60])
        headers = session.get.call_args.kwargs['headers']
        self.assertIn('arxiv.symmetricfunctions.com', headers['User-Agent'])

    def test_client_errors_are_not_retried(self):
        requester, session, _ = self.make([FakeResponse(404)])
        with self.assertRaises(HexagonFeedError):
            requester.get('https://hexagonmath.org/api/v1/works/2612.00000')
        self.assertEqual(session.get.call_count, 1)

    def test_long_retry_after_gives_up_instead_of_waiting(self):
        requester, session, sleeps = self.make(
            [FakeResponse(429, headers={'Retry-After': '3600'})])
        with self.assertRaises(HexagonFeedError):
            requester.get('https://hexagonmath.org/rss/math.CO')
        self.assertEqual(sleeps, [])

    def test_requests_are_spaced(self):
        session = mock.Mock()
        session.get.return_value = FakeResponse(200, content=b'x')
        sleeps = []
        times = iter([0.0, 0.5, 0.5])
        requester = HexagonRequester(retry_delays=(), session=session,
                                     sleep=sleeps.append, monotonic=lambda: next(times))
        requester.get('https://hexagonmath.org/rss/math.CO')
        requester.get('https://hexagonmath.org/rss/math.CO')
        self.assertEqual(sleeps, [hexagon_feed.MIN_REQUEST_DELAY - 0.5])


class StorageTests(unittest.TestCase):
    def assert_never_touches_papers(self, cursor):
        for query, _ in cursor.queries:
            self.assertIsNone(PAPERS_TABLE.search(query), query)

    def test_new_work_is_inserted_under_its_hexagon_identity(self):
        cursor = RecordingCursor(fetchone_values=[None])
        action, row_id = fetch_hexagon.upsert_work(cursor, page1_works()[0])
        self.assertEqual((action, row_id), ('inserted', 41))
        query, params = cursor.queries[-1]
        self.assertTrue(query.startswith('INSERT INTO hexagon_works'))
        self.assertEqual(params[:2], ('2612.03814', 1))
        authors = json.loads(params[4])
        self.assertEqual(authors[0], {'name': 'Ada Example',
                                      'orcid': '0000-0002-1825-0097', 'kind': 'person'})
        self.assertIn('CC BY 4.0', params)
        self.assert_never_touches_papers(cursor)

    def test_older_version_never_replaces_a_newer_one(self):
        cursor = RecordingCursor(fetchone_values=[(7, 4, 'api')])
        action, _ = fetch_hexagon.upsert_work(cursor, page1_works()[1])  # v3
        self.assertEqual(action, 'kept-newer')
        self.assertEqual(len(cursor.queries), 1)

    def test_rss_never_rewrites_the_same_api_version(self):
        rss_work = parse_rss(fixture_bytes('rss_math.CO.xml'))[0][1]  # 2612.03814v1
        cursor = RecordingCursor(fetchone_values=[(7, 1, 'api')])
        self.assertEqual(fetch_hexagon.upsert_work(cursor, rss_work), ('unchanged', 7))
        self.assertEqual(len(cursor.queries), 1)

    def test_identical_refresh_counts_as_unchanged(self):
        work = hexagon_feed.parse_api_work(fixture_json('work_2612.03482.json')['work'])
        cursor = RecordingCursor(fetchone_values=[(7, work.version, 'api')])
        cursor.rowcount = 0  # MariaDB changed no values
        action, row_id = fetch_hexagon.upsert_work(cursor, work)
        self.assertEqual((action, row_id), ('unchanged', 7))
        self.assertTrue(cursor.queries[-1][0].startswith('UPDATE hexagon_works'))

    def test_rss_newer_version_keeps_api_only_fields_and_status(self):
        rss_work = parse_rss(fixture_bytes('rss_math.CO.xml'))[0][2]  # 2612.03640v3
        cursor = RecordingCursor(fetchone_values=[(7, 2, 'api')])
        action, _ = fetch_hexagon.upsert_work(cursor, rss_work)
        self.assertEqual(action, 'updated')
        query, params = cursor.queries[-1]
        for column in fetch_hexagon.RSS_PRESERVED_COLUMNS:
            self.assertNotIn(f' {column} =', query)
        self.assertIn('status', fetch_hexagon.RSS_PRESERVED_COLUMNS)
        self.assertIn('title = %s', query)
        self.assertEqual(params[0], 3)
        self.assertEqual(params[-1], 7)

    def test_one_bad_work_is_rolled_back_alone(self):
        works = page1_works()
        boom = pymysql.err.DataError(1406, 'Data too long')
        cursor = RecordingCursor(fail_on={
            lambda q, p: q.lstrip().startswith('INSERT') and p and p[0] == '2612.03640': boom,
        })
        conn = RecordingConnection(cursor)
        with redirect_stdout(io.StringIO()):
            counts = fetch_hexagon.store_works(conn, works)
        self.assertEqual(counts, {'inserted': 2, 'updated': 0, 'unchanged': 0,
                                  'kept-newer': 0, 'errors': 1,
                                  'failed': ['hexagon:2612.03640v3']})
        self.assertIn(('ROLLBACK TO SAVEPOINT hexagon_one_work', None), cursor.queries)
        self.assertEqual(conn.commits, 1)
        self.assert_never_touches_papers(cursor)

    def test_missing_table_aborts_with_migration_hint(self):
        missing = pymysql.err.ProgrammingError(1146, "Table 'hexagon_works' doesn't exist")
        cursor = RecordingCursor(fail_on={lambda q, p: 'hexagon_works' in q: missing})
        conn = RecordingConnection(cursor)
        with self.assertRaises(fetch_hexagon.HexagonTableMissing):
            fetch_hexagon.store_works(conn, page1_works())
        self.assertEqual((conn.commits, conn.rollbacks), (0, 1))


class CheckpointRuleTests(unittest.TestCase):
    T = datetime(2026, 12, 18, 9, 0)

    def test_rules(self):
        nxt = fetch_hexagon.next_checkpoint
        day = fetch_hexagon.CHECKPOINT_OVERLAP
        newer = self.T.replace(hour=12)
        # Complete, contiguous walk advances to the newest work seen.
        self.assertEqual(nxt(self.T, self.T - day, True, newer), newer)
        # Never moves backwards.
        self.assertEqual(nxt(self.T, self.T - day, True, self.T.replace(hour=1)), self.T)
        # Degraded walks never move it.
        self.assertEqual(nxt(self.T, self.T - day, False, newer), self.T)
        # A --days window that starts after the checkpoint would leave a gap.
        self.assertEqual(nxt(self.T, self.T + day, True, newer), self.T)
        self.assertIsNone(nxt(None, self.T, True, newer))
        # A complete full-history walk establishes the first checkpoint.
        self.assertEqual(nxt(None, None, True, newer), newer)


COUNTS = {'inserted': 0, 'updated': 0, 'unchanged': 0, 'kept-newer': 0, 'errors': 0}


def state_write(cursor):
    """Parameters of the last hexagon_fetch_state write."""
    writes = [p for q, p in cursor.queries if q.startswith('INSERT INTO hexagon_fetch_state')]
    return writes[-1] if writes else None


def full_pages():
    return {None: fixture_json('works_page1.json'),
            'cursor-page-2': fixture_json('works_page2.json')}


class FetchFlowTests(unittest.TestCase):
    def run_fetch(self, requester, checkpoint, store_counts=None, stored_ids=(), **kwargs):
        cursor = RecordingCursor(fetchone_values=[(checkpoint,)])
        conn = RecordingConnection(cursor)
        out = io.StringIO()
        with redirect_stdout(out), \
                mock.patch.object(fetch_hexagon, 'store_works',
                                  return_value=dict(COUNTS, **(store_counts or {}))) as store, \
                mock.patch.object(fetch_hexagon, 'stored_identifiers',
                                  return_value=set(stored_ids)):
            outcome = fetch_hexagon.fetch_recent(requester=requester,
                                                 connect=lambda: conn, **kwargs)
        stored = store.call_args.args[1] if store.called else None
        return outcome, stored, cursor, conn, out.getvalue()

    def test_overlap_reaches_one_day_behind_the_checkpoint(self):
        requester = FixtureRequester(pages={None: fixture_json('works_page1.json')},
                                     rss=fixture_bytes('rss_math.CO.xml'))
        outcome, stored, cursor, _, out = self.run_fetch(
            requester, datetime(2026, 12, 18, 5, 0),
            stored_ids={'2612.03814', '2612.03640'})
        # 2612.03640 (12-18 01:14) is only inside the window thanks to the overlap.
        self.assertEqual(sorted(w.identifier for w in stored), ['2612.03640', '2612.03814'])
        self.assertIn('since 2026-12-17 05:00:00 UTC', out)
        # The fixture's one malformed work is reported (exit 2) but, being a
        # single record, does not hold the checkpoint.
        self.assertFalse(outcome['complete'])
        self.assertEqual(state_write(cursor)[0], datetime(2026, 12, 18, 9, 8, 31))
        self.assertEqual(state_write(cursor)[2],
                         "degraded: skipped Invalid Hexagon identifier: '2612.3640'")
        self.assertIn('1 missing of 3 announced works: hexagon:2612.03900', out)
        self.assertIn('Skipped malformed Hexagon work', out)

    def test_api_failure_falls_back_to_rss_without_moving_the_checkpoint(self):
        old = datetime(2026, 12, 11, 23, 16)
        requester = FixtureRequester(fail_api=True, rss=fixture_bytes('rss_math.CO.xml'))
        outcome, stored, cursor, conn, out = self.run_fetch(
            requester, old, store_counts={'inserted': 3},
            stored_ids={'2612.03900', '2612.03814', '2612.03640'})
        self.assertEqual({w.metadata_source for w in stored}, {'rss'})
        self.assertIn('Falling back to the Hexagon RSS feed', out)
        self.assertFalse(outcome['complete'])
        self.assertEqual(state_write(cursor)[0], old)
        self.assertTrue(state_write(cursor)[2].startswith('degraded: API failed'))
        self.assertIn('all 3 announced works are stored', out)
        self.assertTrue(conn.closed)

    def test_truncation_and_many_record_errors_hold_the_checkpoint(self):
        old = datetime(2026, 12, 1)
        rss = fixture_bytes('rss_math.CO.xml')
        outcome, _, cursor, _, _ = self.run_fetch(
            FixtureRequester(pages=full_pages(), rss=rss), old, max_pages=1)
        self.assertFalse(outcome['complete'])
        self.assertEqual(state_write(cursor)[0], old)
        self.assertIn('stopped after 1 pages', outcome['problems'][0])

        # One unstorable work (plus the fixture's malformed one) is reported
        # but cannot pin the checkpoint for ever.
        outcome, _, cursor, _, _ = self.run_fetch(
            FixtureRequester(pages=full_pages(), rss=rss), old,
            store_counts={'inserted': 2, 'errors': 1, 'failed': ['hexagon:2612.03640v3']})
        self.assertFalse(outcome['complete'])
        self.assertEqual(state_write(cursor)[0], datetime(2026, 12, 18, 9, 8, 31))
        self.assertIn('not stored: hexagon:2612.03640v3', state_write(cursor)[2])

        # Beyond the tolerance a systematic fault is assumed and it holds.
        outcome, _, cursor, _, _ = self.run_fetch(
            FixtureRequester(pages=full_pages(), rss=rss), old,
            store_counts={'inserted': 0, 'errors': fetch_hexagon.MAX_TOLERATED_RECORD_PROBLEMS})
        self.assertFalse(outcome['complete'])
        self.assertEqual(state_write(cursor)[0], old)
        self.assertIn('works skipped or not stored', outcome['problems'][0])

    def test_days_window_advances_only_when_it_covers_the_checkpoint(self):
        rss = fixture_bytes('rss_math.CO.xml')
        outcome, _, cursor, _, _ = self.run_fetch(
            FixtureRequester(pages=full_pages(), rss=rss), datetime(2020, 1, 1), days=3650)
        self.assertEqual(state_write(cursor)[0], datetime(2026, 12, 18, 9, 8, 31))
        # A one-day window starting after an old checkpoint would leave a gap.
        old = datetime(2026, 12, 1)
        _, _, cursor, _, _ = self.run_fetch(
            FixtureRequester(pages=full_pages(), rss=rss), old, days=1)
        self.assertEqual(state_write(cursor)[0], old)

    def test_no_checkpoint_walks_full_history(self):
        requester = FixtureRequester(pages=full_pages(), rss=fixture_bytes('rss_math.CO.xml'))
        outcome, stored, cursor, _, out = self.run_fetch(requester, None)
        self.assertIn('(full history)', out)
        self.assertEqual(len(stored), 4)
        self.assertEqual(state_write(cursor)[0], datetime(2026, 12, 18, 9, 8, 31))

    def test_both_sources_failing_is_fatal(self):
        requester = FixtureRequester(fail_api=True, rss=None)
        conn = RecordingConnection(RecordingCursor(fetchone_values=[(None,)]))
        with redirect_stdout(io.StringIO()), self.assertRaises(HexagonFeedError):
            fetch_hexagon.fetch_recent(requester=requester, connect=lambda: conn)
        self.assertTrue(conn.closed)

    def test_dry_run_never_connects(self):
        requester = FixtureRequester(pages=full_pages())
        connect = mock.Mock()
        out = io.StringIO()
        with redirect_stdout(out):
            fetch_hexagon.fetch_recent(days=3650, dry_run=True, requester=requester,
                                       connect=connect)
        connect.assert_not_called()
        self.assertIn('hexagon:2612.03640v3', out.getvalue())
        self.assertIn('database not touched', out.getvalue())

    def test_cli_exit_status(self):
        env = {'ARXIV_UPDATE_LOCK_HELD': '1'}
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(fetch_hexagon, 'fetch_recent',
                                  side_effect=HexagonFeedError('down')), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fetch_hexagon.main(['--recent']), fetch_hexagon.EXIT_FATAL)
        self.assertIn('Fatal error: down', out.getvalue())
        degraded = dict(COUNTS, complete=False, problems=['API failed (x)'])
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(fetch_hexagon, 'fetch_recent', return_value=degraded), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fetch_hexagon.main(['--recent']), fetch_hexagon.EXIT_DEGRADED)
        self.assertIn('degraded: API failed (x)', out.getvalue())
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(fetch_hexagon, 'fetch_recent',
                                  return_value=dict(COUNTS, complete=True, problems=[])):
            self.assertEqual(fetch_hexagon.main(['--recent']), fetch_hexagon.EXIT_OK)

    def test_cli_rejects_ignored_flag_combinations(self):
        for argv in (['--all', '--days', '3'], ['--identifier', '2612.03814', '--days', '1'],
                     ['--identifier', '2612.03814', '--max-pages', '2'],
                     ['--recent', '--days', '0']):
            with self.subTest(argv=argv), mock.patch('sys.stderr', io.StringIO()), \
                    self.assertRaises(SystemExit) as raised:
                fetch_hexagon.main(argv)
            self.assertEqual(raised.exception.code, 2)


def one_work(identifier='2612.04101', published='2026-12-18 08:00:00', **extra):
    raw = dict(fixture_json('works_page1.json')['works'][0])
    raw.update(identifier=identifier, id=f'hexagon:{identifier}v1', versionNumber=1,
               publishedAt=published, **extra)
    return raw


def envelope(works, has_more=False, cursor=None, total=None):
    page = {'limit': 50, 'next_cursor': cursor, 'has_more': has_more}
    if total is not None:
        page['total'] = total
    return {'works': works, 'page': page}


class SecondReviewTests(unittest.TestCase):
    """Regressions for the second (2026-12-20) review."""

    def test_changed_page_envelope_is_an_error_not_the_end(self):
        works = [one_work()]
        for payload in ({'works': works},
                        {'works': works, 'page': {'has_more': 'yes'}},
                        {'works': works, 'page': {'has_more': True}},
                        {'works': works, 'page': {'has_more': True, 'cursor': 'renamed'}}):
            with self.assertRaises(HexagonFeedError):
                parse_works_page(payload)
        # On the first page that sends the run to the RSS fallback.
        with self.assertRaises(HexagonFeedError):
            hexagon_feed.fetch_works_since(
                None, FixtureRequester(pages={None: {'works': works}}), 5)

    def test_full_walk_shortfall_against_total_is_a_failure(self):
        requester = FixtureRequester(pages={None: envelope([one_work()], total=3)})
        result = hexagon_feed.fetch_works_since(None, requester, 5)
        self.assertFalse(result.complete)
        self.assertIn('saw 1 of 3', result.failure)
        # An incremental walk is not compared with the listing total.
        result = hexagon_feed.fetch_works_since(datetime(2026, 12, 18), requester, 5)
        self.assertTrue(result.complete)

    def test_full_walk_budget_grows_to_cover_the_total(self):
        pages = {None: envelope([one_work('2612.04101')], True, 'c2', total=3),
                 'c2': envelope([one_work('2612.04102')], True, 'c3', total=3),
                 'c3': envelope([one_work('2612.04103')], total=3)}
        result = hexagon_feed.fetch_works_since(None, FixtureRequester(pages=pages), 1,
                                                grow_budget=True)
        self.assertTrue(result.complete)
        self.assertEqual(result.pages, 3)
        result = hexagon_feed.fetch_works_since(None, FixtureRequester(pages=pages), 1)
        self.assertTrue(result.truncated)

    def test_oversized_names_and_versions_cannot_poison_storage(self):
        many = [{'name': 'N' * 70000, 'orcid': None}] + \
            [{'name': f'Author {i} ' + 'x' * 150} for i in range(299)]
        work = hexagon_feed.parse_api_work(one_work(authors=many))
        self.assertEqual(len(work.authors[0].name), hexagon_feed.MAX_AUTHOR_NAME)
        self.assertLessEqual(len(fetch_hexagon._authors_json(work)),
                             hexagon_feed.MAX_AUTHORS_JSON_CHARS)
        with self.assertRaises(HexagonRecordError):
            hexagon_feed.parse_api_work(dict(one_work(), id=None, versionNumber=70000))

    def test_author_less_work_is_kept(self):
        work = hexagon_feed.parse_api_work(one_work(authors=[]))
        self.assertEqual(work.authors, [])

    def test_future_timestamp_cannot_push_the_checkpoint_ahead(self):
        now = datetime(2026, 12, 18, 12, 0)
        future = datetime(2027, 6, 1)
        self.assertEqual(fetch_hexagon.next_checkpoint(None, None, True, future, now=now), now)
        old = datetime(2026, 12, 1)
        pages = {None: envelope([one_work(published='2027-06-01 00:00:00'),
                                 one_work('2612.04102', published='2026-11-29 00:00:00')])}
        cursor = RecordingCursor(fetchone_values=[(old,)])
        out = io.StringIO()
        with redirect_stdout(out), \
                mock.patch.object(fetch_hexagon, 'store_works', return_value=dict(COUNTS)), \
                mock.patch.object(fetch_hexagon, 'stored_identifiers', return_value=set()), \
                mock.patch.object(fetch_hexagon, '_utcnow', return_value=now):
            fetch_hexagon.fetch_recent(requester=FixtureRequester(pages=pages, rss=None),
                                       connect=lambda: RecordingConnection(cursor))
        self.assertEqual(state_write(cursor)[0], now)
        self.assertIn('published in the future', out.getvalue())

    def test_missing_table_check_tolerates_exceptions_without_args(self):
        self.assertFalse(fetch_hexagon._is_missing_table(RuntimeError()))
        self.assertTrue(fetch_hexagon._is_missing_table(
            pymysql.err.ProgrammingError(1146, 'missing')))

    def test_rss_coverage_db_error_is_a_warning(self):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(
                fetch_hexagon, 'stored_identifiers', side_effect=pymysql.err.OperationalError(2013)):
            fetch_hexagon.report_rss_coverage(
                None, None, parse_rss(fixture_bytes('rss_math.CO.xml'))[0])
        self.assertIn('Could not check Hexagon RSS coverage', out.getvalue())


class HexagonPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_routes import app_module, FakeConnection, FakeCursor
        cls.app_module = app_module
        cls.FakeConnection = FakeConnection
        cls.FakeCursor = FakeCursor

    def setUp(self):
        self.app_module.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        self.client = self.app_module.app.test_client()

    def row(self, work):
        return {
            'id': 1, 'hexagon_id': work.identifier, 'version': work.version,
            'title': work.title, 'abstract': work.abstract,
            'authors_json': json.dumps([a.as_dict() for a in work.authors]),
            'primary_subject': work.primary_subject, 'subjects': ' '.join(work.subjects),
            'comments': work.comments, 'license': work.license,
            'license_name': work.license_name, 'license_url': work.license_url,
            'doi': work.doi, 'arxiv_id': work.arxiv_id,
            'authorship_mode': work.authorship_mode,
            'human_understanding': work.human_understanding,
            'submitted_at': work.submitted_at,
            'version_published_at': work.published_at,
            'metadata_source': work.metadata_source,
        }

    def test_listing_marks_and_links_hexagon_works(self):
        rows = [self.row(w) for w in page1_works()]
        cursor = self.FakeCursor(fetchone_values=[{'count': 3}], fetchall_values=[rows])
        with mock.patch('hexagon_views.get_db_connection',
                        return_value=self.FakeConnection(cursor)):
            response = self.client.get('/hexagon')
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('class="hexagon-badge', page)
        self.assertIn('hexagon:2612.03814v1', page)
        self.assertIn('href="https://hexagonmath.org/2612.03814v1"', page)
        self.assertIn('href="https://hexagonmath.org/pdf/2612.03640v3"', page)
        self.assertIn('href="https://creativecommons.org/licenses/by/4.0/"', page)
        self.assertIn('hexagonmath.org perpetual, non-exclusive license', page)
        self.assertIn('href="https://orcid.org/0000-0002-1825-0097"', page)
        self.assertIn('No human author claimed', page)
        # The source ID and the declaration are visible without expanding.
        collapsed = re.sub(r'(?s)<details.*?</details>', '', page)
        self.assertIn('class="hexagon-id"', collapsed)
        self.assertIn('no human author claimed</span>', collapsed)
        # A Hexagon identifier must never be presented as an arXiv paper.
        for wrong in ('/paper/2612.03814', 'arxiv.org/abs/2612.03814',
                      'arxiv.org/pdf/2612.03814', '/paper/2612.03640'):
            self.assertNotIn(wrong, page)
        # Hexagon's declared (unverified) arXiv twin goes to arxiv.org and is
        # labelled as declared; it never routes to a record on this site, and
        # the view does not read the papers table at all.
        self.assertNotIn('href="/paper/', page)
        self.assertIn('href="https://arxiv.org/abs/2612.25267"', page)
        self.assertIn('ARXIV (DECLARED)', page)
        self.assertFalse(any('papers' in q for q, _ in cursor.queries))

    def test_missing_table_shows_unavailable_page(self):
        cursor = self.FakeCursor()
        missing = pymysql.err.ProgrammingError(1146, "Table 'hexagon_works' doesn't exist")
        cursor.execute = mock.Mock(side_effect=missing)
        with mock.patch('hexagon_views.get_db_connection',
                        return_value=self.FakeConnection(cursor)):
            response = self.client.get('/hexagon')
        self.assertEqual(response.status_code, 503)
        self.assertIn('not available yet', response.get_data(as_text=True))

    def test_navigation_links_to_hexagon(self):
        cursor = self.FakeCursor(fetchone_values=[{'count': 0}], fetchall_values=[[]])
        with mock.patch('hexagon_views.get_db_connection',
                        return_value=self.FakeConnection(cursor)):
            page = self.client.get('/hexagon').get_data(as_text=True)
        self.assertIn('href="/hexagon"', page)
        self.assertIn('arXiv++ &amp; Hexagonmath Combinatorics', page)
        nav = page.split('class="nav-icons"', 1)[1]
        self.assertEqual(re.findall(r'<a href="([^"]+)"', nav)[:2], ['/', '/hexagon'])
        self.assertIn('No Hexagon works have been fetched yet.', page)

    def test_keyword_tags_filter_hexagon_and_preserve_pagination(self):
        cursor = self.FakeCursor(
            fetchone_values=[{'id': 12, 'phrase': 'bruhat interval'}, {'count': 21}],
            fetchall_values=[[self.row(page1_works()[0])], [
                {'work_id': 1, 'phrase': 'bruhat interval', 'score': 8, 'url': None},
            ]],
        )
        with mock.patch('hexagon_views.get_db_connection',
                        return_value=self.FakeConnection(cursor)):
            response = self.client.get('/hexagon?keyword=bruhat+interval')
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('href="/hexagon?keyword=bruhat+interval" class="kw-tag', page)
        self.assertIn('/hexagon?keyword=bruhat+interval&amp;page=2', page)
        self.assertIn('tagged with bruhat interval', page)
        self.assertIn('arXiv works with this keyword', page)
        self.assertTrue(any('kw.keyword_id = %s' in q and params == (12,)
                            for q, params in cursor.queries))


@unittest.skipUnless(os.getenv('HEXAGON_TEST_DB_HOST'), 'opt-in temporary-table MariaDB test')
class HexagonDatabaseTests(unittest.TestCase):
    """Runs the real SQL against MariaDB using connection-local temporary tables."""

    def setUp(self):
        from config import DB_CONFIG
        self.conn = pymysql.connect(**dict(DB_CONFIG, host=os.environ['HEXAGON_TEST_DB_HOST']))
        self.addCleanup(self.conn.close)
        migration = (ROOT / 'database' / 'migrate_hexagon_works.sql').read_text()
        statements = [part[part.index('CREATE TABLE IF NOT EXISTS'):]
                      for part in re.split(r';[ \t]*$', migration, flags=re.MULTILINE)
                      if 'CREATE TABLE IF NOT EXISTS' in part]
        self.assertEqual(len(statements), 2)
        with self.conn.cursor() as cur:
            cur.execute("""CREATE TEMPORARY TABLE papers (
                id INT AUTO_INCREMENT PRIMARY KEY, arxiv_id VARCHAR(20) UNIQUE,
                arxiv_base_id VARCHAR(20) UNIQUE, title TEXT)""")
            cur.execute("INSERT INTO papers (arxiv_id, arxiv_base_id, title) "
                        "VALUES ('2612.03814v1', '2612.03814', 'The arXiv paper')")
            for statement in statements:
                cur.execute(statement.replace('CREATE TABLE IF NOT EXISTS',
                                              'CREATE TEMPORARY TABLE', 1))
            cur.execute('CREATE TEMPORARY TABLE keywords (id INT PRIMARY KEY, phrase VARCHAR(255), active INT)')
            cur.execute('CREATE TEMPORARY TABLE keyword_aliases (alias VARCHAR(255), keyword_id INT)')
            cur.execute('CREATE TEMPORARY TABLE hexagon_work_keywords (work_id INT, keyword_id INT, PRIMARY KEY (work_id, keyword_id))')
            cur.execute('CREATE TEMPORARY TABLE paper_keywords (paper_id INT, keyword_id INT, PRIMARY KEY (paper_id, keyword_id))')
            cur.execute("INSERT INTO keywords VALUES (11,'bruhat interval',1),(12,'root system',1),(13,'bound',0)")
            cur.execute("INSERT INTO keyword_aliases VALUES ('dominant coweight',12)")
            cur.execute('INSERT INTO paper_keywords VALUES (1,13)')
        self.conn.commit()

        conn = self.conn

        class KeepOpen:
            def __getattr__(self, name):
                return getattr(conn, name)

            def close(self):
                pass
        self.keep_open = KeepOpen()

    def fetch(self, requester, **kwargs):
        out = io.StringIO()
        with redirect_stdout(out):
            outcome = fetch_hexagon.fetch_recent(requester=requester,
                                                 connect=lambda: self.keep_open, **kwargs)
        return outcome, out.getvalue()

    def query(self, sql):
        with self.conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchall()

    def test_fallback_then_resume_keeps_the_gap_and_arxiv_rows(self):
        rss = fixture_bytes('rss_math.CO.xml')

        # 1. First run: no checkpoint, so the whole history is walked.
        outcome, out = self.fetch(FixtureRequester(pages=full_pages(), rss=rss))
        # Only the fixture's single malformed work is reported.
        self.assertEqual(len(outcome['problems']), 1, out)
        self.assertEqual(outcome['inserted'], 4)
        checkpoint = datetime(2026, 12, 18, 9, 8, 31)
        self.assertEqual(fetch_hexagon.read_complete_through(self.conn), checkpoint)

        # 2. API down: RSS stores its newest work but the checkpoint holds,
        # and same-version RSS items leave the API rows untouched.
        outcome, out = self.fetch(FixtureRequester(fail_api=True, rss=rss))
        self.assertFalse(outcome['complete'])
        self.assertEqual((outcome['inserted'], outcome['unchanged']), (1, 2))
        self.assertEqual(fetch_hexagon.read_complete_through(self.conn), checkpoint)
        self.assertEqual(self.query('SELECT MAX(version_published_at) FROM hexagon_works'),
                         ((datetime(2026, 12, 18, 10, 0),),))
        status = self.query('SELECT last_run_status FROM hexagon_fetch_state')[0][0]
        self.assertTrue(status.startswith('degraded: API failed'))

        # 3. API back: resume one day before the stored checkpoint, not
        # before the newest (RSS-inserted) row.
        outcome, out = self.fetch(FixtureRequester(pages=full_pages(), rss=rss))
        self.assertIn('since 2026-12-17 09:08:31 UTC', out)
        self.assertEqual(len(outcome['problems']), 1, out)
        self.assertEqual(fetch_hexagon.read_complete_through(self.conn), checkpoint)

        rows = {r[0]: r[1:] for r in self.query(
            'SELECT hexagon_id, version, license, metadata_source, title, status, authors_json '
            'FROM hexagon_works')}
        self.assertEqual(sorted(rows), ['2612.01001', '2612.03482', '2612.03640',
                                        '2612.03814', '2612.03900'])
        self.assertEqual(rows['2612.03814'][:5],
                         (1, 'CC BY 4.0', 'api', 'Wall thresholds for spherical Bruhat intervals',
                          'published'))
        self.assertIn('0000-0002-1825-0097', rows['2612.03814'][5])
        self.assertEqual(rows['2612.03900'][1:3], (None, 'rss'))
        self.assertEqual(self.query('SELECT arxiv_id, title FROM papers'),
                         (('2612.03814v1', 'The arXiv paper'),))

    def test_capped_values_fit_the_columns(self):
        raw = dict(fixture_json('works_page1.json')['works'][0],
                   authorshipMode='m' * 60, humanUnderstanding='h' * 60,
                   license='L' * 100, status='s' * 30, title='T ' * 3000)
        work = hexagon_feed.parse_api_work(raw)
        with redirect_stdout(io.StringIO()):
            counts = fetch_hexagon.store_works(self.conn, [work])
        self.assertEqual(counts['errors'], 0)
        self.assertEqual(counts['inserted'], 1)

    def test_keyword_tags_match_abstract_aliases_and_follow_stored_version(self):
        work = page1_works()[0]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fetch_hexagon.store_works(self.conn, [work])['inserted'], 1)
        self.assertEqual(self.query('SELECT keyword_id FROM hexagon_work_keywords ORDER BY keyword_id'), ((11,), (12,)))
        newer = replace(work, version=2, title='New title', abstract='No matching phrases.')
        with redirect_stdout(io.StringIO()):
            self.assertEqual(fetch_hexagon.store_works(self.conn, [newer])['updated'], 1)
            self.assertEqual(fetch_hexagon.store_works(self.conn, [work])['kept-newer'], 1)
        self.assertEqual(self.query('SELECT keyword_id FROM hexagon_work_keywords'), ())
        self.assertEqual(self.query('SELECT paper_id, keyword_id FROM paper_keywords'), ((1, 13),))


if __name__ == '__main__':
    unittest.main()
