"""Fixture-based tests for the Hexagon (hexagonmath.org) math.CO integration."""

from contextlib import redirect_stdout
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

    def test_stops_once_the_checkpoint_is_passed(self):
        requester = self.requester()
        result = hexagon_feed.fetch_works_since(datetime(2026, 12, 17), requester, 20)
        self.assertEqual(sorted(w.identifier for w in result.works),
                         ['2612.03640', '2612.03814'])
        self.assertEqual(result.pages, 1)
        self.assertFalse(result.truncated)
        self.assertEqual(requester.calls[0][1],
                         {'subject': 'math.CO', 'limit': '50'})

    def test_full_history_follows_cursors(self):
        requester = self.requester()
        result = hexagon_feed.fetch_works_since(None, requester, 20)
        self.assertEqual(len(result.works), 4)
        self.assertEqual(result.pages, 2)
        self.assertEqual(requester.calls[1][1]['cursor'], 'cursor-page-2')
        self.assertEqual(len(result.errors), 1)

    def test_page_budget_reports_truncation(self):
        result = hexagon_feed.fetch_works_since(None, self.requester(), 1)
        self.assertTrue(result.truncated)

    def test_repeated_cursor_is_an_error(self):
        looping = fixture_json('works_page1.json')
        requester = FixtureRequester(pages={None: looping, 'cursor-page-2': looping})
        with self.assertRaises(HexagonFeedError):
            hexagon_feed.fetch_works_since(None, requester, 5)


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
        cursor = RecordingCursor(fetchone_values=[(7, 4)])
        action, _ = fetch_hexagon.upsert_work(cursor, page1_works()[1])  # v3
        self.assertEqual(action, 'kept-newer')
        self.assertEqual(len(cursor.queries), 1)

    def test_rss_refresh_keeps_api_only_metadata(self):
        rss_work = parse_rss(fixture_bytes('rss_math.CO.xml'))[0][1]  # 2612.03814v1
        cursor = RecordingCursor(fetchone_values=[(7, 1)])
        action, _ = fetch_hexagon.upsert_work(cursor, rss_work)
        self.assertEqual(action, 'updated')
        query, params = cursor.queries[-1]
        for column in fetch_hexagon.API_ONLY_COLUMNS + ('authors_json',):
            self.assertNotIn(f'{column} =', query)
        self.assertIn('metadata_source = %s', query)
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
        self.assertEqual(counts, {'inserted': 2, 'updated': 0, 'kept-newer': 0, 'errors': 1})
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


class FetchFlowTests(unittest.TestCase):
    def test_api_failure_falls_back_to_rss_and_stores(self):
        requester = FixtureRequester(fail_api=True, rss=fixture_bytes('rss_math.CO.xml'))
        conn = RecordingConnection(RecordingCursor(fetchone_values=[(datetime(2026, 12, 17),)]))
        out = io.StringIO()
        with redirect_stdout(out), \
                mock.patch.object(fetch_hexagon, 'store_works',
                                  return_value={'inserted': 3, 'updated': 0,
                                                'kept-newer': 0, 'errors': 0}) as store, \
                mock.patch.object(fetch_hexagon, 'stored_identifiers',
                                  return_value={'2612.03900', '2612.03814', '2612.03640'}):
            fetch_hexagon.fetch_recent(requester=requester, connect=lambda: conn)
        stored = store.call_args.args[1]
        self.assertEqual({w.metadata_source for w in stored}, {'rss'})
        self.assertIn('Falling back to the Hexagon RSS feed', out.getvalue())
        self.assertIn('all 3 announced works are stored', out.getvalue())
        self.assertTrue(conn.closed)

    def test_checkpoint_overlap_and_coverage_warning(self):
        requester = FixtureRequester(
            pages={None: fixture_json('works_page1.json')},
            rss=fixture_bytes('rss_math.CO.xml'))
        conn = RecordingConnection(RecordingCursor(
            fetchone_values=[(datetime(2026, 12, 18, 0, 0),)]))
        out = io.StringIO()
        with redirect_stdout(out), \
                mock.patch.object(fetch_hexagon, 'store_works',
                                  return_value={'inserted': 2, 'updated': 0,
                                                'kept-newer': 0, 'errors': 0}) as store, \
                mock.patch.object(fetch_hexagon, 'stored_identifiers',
                                  return_value={'2612.03814', '2612.03640'}):
            fetch_hexagon.fetch_recent(requester=requester, connect=lambda: conn)
        # Checkpoint 2026-12-18 minus one day of overlap keeps both 12-18 works.
        self.assertEqual(sorted(w.identifier for w in store.call_args.args[1]),
                         ['2612.03640', '2612.03814'])
        self.assertIn('1 missing of 3 announced works: hexagon:2612.03900', out.getvalue())
        self.assertIn('Skipped malformed Hexagon work', out.getvalue())

    def test_both_sources_failing_is_fatal(self):
        requester = FixtureRequester(fail_api=True, rss=None)
        conn = RecordingConnection(RecordingCursor(fetchone_values=[(None,)]))
        with redirect_stdout(io.StringIO()), self.assertRaises(HexagonFeedError):
            fetch_hexagon.fetch_recent(requester=requester, connect=lambda: conn)
        self.assertTrue(conn.closed)

    def test_dry_run_never_connects(self):
        requester = FixtureRequester(pages={
            None: fixture_json('works_page1.json'),
            'cursor-page-2': fixture_json('works_page2.json'),
        })
        connect = mock.Mock()
        out = io.StringIO()
        with redirect_stdout(out):
            fetch_hexagon.fetch_recent(days=3650, dry_run=True, requester=requester,
                                       connect=connect)
        connect.assert_not_called()
        self.assertIn('hexagon:2612.03640v3', out.getvalue())
        self.assertIn('database not touched', out.getvalue())

    def test_cli_reports_failure_with_exit_status(self):
        with mock.patch.object(fetch_hexagon, 'fetch_recent',
                               side_effect=HexagonFeedError('down')), \
                mock.patch.dict(os.environ, {'ARXIV_UPDATE_LOCK_HELD': '1'}), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(fetch_hexagon.main(['--recent']), 1)
        self.assertIn('Fatal error: down', out.getvalue())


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
        cursor = self.FakeCursor(fetchone_values=[{'count': 3}],
                                 fetchall_values=[rows, [{'arxiv_base_id': '2612.25267'}]])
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
        # A Hexagon identifier must never be presented as an arXiv paper.
        for wrong in ('/paper/2612.03814', 'arxiv.org/abs/2612.03814',
                      'arxiv.org/pdf/2612.03814', '/paper/2612.03640'):
            self.assertNotIn(wrong, page)
        # Hexagon's declared arXiv twin links to the local arXiv record.
        self.assertIn('href="/paper/2612.25267"', page)
        twin_lookup = cursor.queries[-1]
        self.assertIn('FROM papers WHERE arxiv_base_id IN', ' '.join(twin_lookup[0].split()))
        self.assertEqual(twin_lookup[1], ('2612.25267',))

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
        self.assertIn('No Hexagon works have been fetched yet.', page)


@unittest.skipUnless(os.getenv('HEXAGON_TEST_DB_HOST'), 'opt-in temporary-table MariaDB test')
class HexagonDatabaseTests(unittest.TestCase):
    """Runs the real SQL against MariaDB using connection-local temporary tables."""

    def test_storage_is_idempotent_and_leaves_arxiv_records_alone(self):
        from config import DB_CONFIG
        conn = pymysql.connect(**dict(DB_CONFIG, host=os.environ['HEXAGON_TEST_DB_HOST']))
        self.addCleanup(conn.close)
        migration = (ROOT / 'database' / 'migrate_hexagon_works.sql').read_text()
        create = migration[migration.index('CREATE TABLE IF NOT EXISTS'):].replace(
            'CREATE TABLE IF NOT EXISTS', 'CREATE TEMPORARY TABLE', 1)
        with conn.cursor() as cur:
            cur.execute('''CREATE TEMPORARY TABLE papers (
                id INT AUTO_INCREMENT PRIMARY KEY, arxiv_id VARCHAR(20) UNIQUE,
                arxiv_base_id VARCHAR(20) UNIQUE, title TEXT)''')
            cur.execute("INSERT INTO papers (arxiv_id, arxiv_base_id, title) "
                        "VALUES ('2612.03814v1', '2612.03814', 'The arXiv paper')")
            cur.execute(create)
        conn.commit()

        works = page1_works()
        with redirect_stdout(io.StringIO()):
            first = fetch_hexagon.store_works(conn, works)
            second = fetch_hexagon.store_works(conn, works)
            rss = parse_rss(fixture_bytes('rss_math.CO.xml'))[0]
            third = fetch_hexagon.store_works(conn, rss)
        self.assertEqual(first['inserted'], 3)
        self.assertEqual(second, {'inserted': 0, 'updated': 3, 'kept-newer': 0, 'errors': 0})
        self.assertEqual(third, {'inserted': 1, 'updated': 2, 'kept-newer': 0, 'errors': 0})

        with conn.cursor() as cur:
            cur.execute('SELECT arxiv_id, title FROM papers')
            self.assertEqual(cur.fetchall(), (('2612.03814v1', 'The arXiv paper'),))
            cur.execute('SELECT hexagon_id, version, license, metadata_source, authors_json '
                        'FROM hexagon_works ORDER BY hexagon_id')
            rows = {r[0]: r[1:] for r in cur.fetchall()}
        self.assertEqual(sorted(rows), ['2612.03482', '2612.03640', '2612.03814', '2612.03900'])
        # RSS refresh kept the API licence and the structured author list.
        self.assertEqual(rows['2612.03814'][:3], (1, 'CC BY 4.0', 'rss'))
        self.assertIn('0000-0002-1825-0097', rows['2612.03814'][3])
        self.assertEqual(rows['2612.03900'][1], None)
        self.assertEqual(fetch_hexagon.latest_checkpoint(conn), datetime(2026, 12, 18, 10, 0))


if __name__ == '__main__':
    unittest.main()
