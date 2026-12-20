"""Polite access to Hexagon (hexagonmath.org) math.CO works.

Hexagon is a separate preprint server.  Its identifiers use the same
``YYMM.NNNNN`` shape as modern arXiv identifiers, but they name different
works: Hexagon ``2612.03814`` is unrelated to arXiv ``2612.03814``.  This
module therefore never produces arXiv-shaped identifiers on its own; every
parsed work carries the explicit Hexagon namespace through ``source_id``.

Upstream interface (documented at https://hexagonmath.org/api/v1):

* ``GET /api/v1/works?subject=math.CO&limit=50[&cursor=...]`` returns
  cursor-paginated JSON, newest public version first, including
  cross-listings.  This is the primary ingestion path because it carries
  structured authors, version numbers and the licence.
* ``GET /rss/math.CO`` returns only the 50 most recent works.  It is used as
  an independent coverage check and as a degraded fallback when the JSON API
  is unavailable.

``/api/query`` and ``/search`` are disallowed by Hexagon's robots.txt and are
not used.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import math
import re
import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple
import xml.etree.ElementTree as ET

import requests


HEXAGON_BASE_URL = 'https://hexagonmath.org'
WORKS_URL = HEXAGON_BASE_URL + '/api/v1/works'
RSS_URL = HEXAGON_BASE_URL + '/rss/math.CO'
SUBJECT = 'math.CO'
PAGE_LIMIT = 50
USER_AGENT = 'arxiv.symmetricfunctions.com Hexagon metadata fetcher'
MIN_REQUEST_DELAY = 1.5
DEFAULT_RETRY_DELAYS = (15, 60)
MAX_RETRY_AFTER = 120

DC_NS = 'http://purl.org/dc/elements/1.1/'
IDENTIFIER_RE = re.compile(r'^(\d{4}\.\d{5})(?:v([1-9]\d{0,3}))?$')
SUBJECT_RE = re.compile(r'^[A-Za-z][A-Za-z-]*(?:\.[A-Za-z][A-Za-z-]*)?$')
ARXIV_ID_RE = re.compile(
    r'^(?:\d{4}\.\d{4,5}|[a-z][a-z-]*(?:\.[A-Z]{2})?/\d{7})(?:v[1-9]\d*)?$'
)
ORCID_RE = re.compile(r'^\d{4}-\d{4}-\d{4}-\d{3}[\dX]$')
TAG_RE = re.compile(r'<[^>]+>')

# Upper bounds matching database/migrate_hexagon_works.sql.  TEXT columns hold
# 65,535 bytes, i.e. at least 16,383 four-byte characters.
MAX_TITLE = 2000
MAX_ABSTRACT = 16000
MAX_COMMENTS = 8000
MAX_AUTHORS = 300
MAX_AUTHOR_NAME = 200
# authors_json is TEXT (65,535 bytes); keep the JSON under 16,000 characters
# so even four-byte characters fit.  Each author adds about 60 characters of
# JSON keys besides the name and ORCID.
MAX_AUTHORS_JSON_CHARS = 16000
AUTHOR_JSON_OVERHEAD = 60
MAX_VERSION = 9999   # identifiers carry at most four version digits
MAX_SUBJECT = 20
MAX_SHORT = 40       # authorship_mode, human_understanding
MAX_LICENSE = 64
MAX_LICENSE_NAME = 255
MAX_STATUS = 20


class HexagonFeedError(RuntimeError):
    """Raised when Hexagon cannot provide a valid response."""


class HexagonRecordError(ValueError):
    """Raised for a single malformed work; other works remain usable."""


@dataclass(frozen=True)
class HexagonAuthor:
    name: str
    orcid: Optional[str] = None
    kind: str = 'person'

    def as_dict(self) -> Dict[str, Optional[str]]:
        return {'name': self.name, 'orcid': self.orcid, 'kind': self.kind}


@dataclass
class HexagonWork:
    """One Hexagon work at its latest public version."""

    identifier: str
    version: int
    title: str
    abstract: str
    authors: List[HexagonAuthor]
    published_at: datetime
    subjects: List[str] = field(default_factory=list)
    primary_subject: Optional[str] = None
    submitted_at: Optional[datetime] = None
    comments: Optional[str] = None
    license: Optional[str] = None
    license_name: Optional[str] = None
    license_url: Optional[str] = None
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None
    authorship_mode: Optional[str] = None
    human_understanding: Optional[str] = None
    status: str = 'published'
    metadata_source: str = 'api'

    @property
    def version_id(self) -> str:
        return f'{self.identifier}v{self.version}'

    @property
    def source_id(self) -> str:
        """Namespaced identifier that cannot be mistaken for an arXiv ID."""
        return f'hexagon:{self.version_id}'


def hexagon_urls(identifier: str, version: int) -> Dict[str, str]:
    """Canonical Hexagon links built only from a validated identifier."""
    base, _ = parse_identifier(identifier)
    version_id = f'{base}v{int(version)}'
    return {
        # Same forms as the RSS permalink guid and item link; /abs/<id>
        # redirects to these.
        'stable': f'{HEXAGON_BASE_URL}/{base}',
        'record': f'{HEXAGON_BASE_URL}/{version_id}',
        'pdf': f'{HEXAGON_BASE_URL}/pdf/{version_id}',
        'bibtex': f'{HEXAGON_BASE_URL}/api/bibtex/{version_id}',
    }


def parse_identifier(value) -> Tuple[str, Optional[int]]:
    """Split a Hexagon identifier such as ``2612.03814v2``.

    Accepts an optional ``hexagon:`` namespace prefix.  Rejects anything that
    is not a bare Hexagon identifier (including URLs and old-style IDs).
    """
    if not isinstance(value, str):
        raise HexagonRecordError(f'Invalid Hexagon identifier: {value!r}')
    candidate = value.strip()
    if candidate.lower().startswith('hexagon:'):
        candidate = candidate[len('hexagon:'):]
    match = IDENTIFIER_RE.match(candidate)
    if not match:
        raise HexagonRecordError(f'Invalid Hexagon identifier: {value!r}')
    version = int(match.group(2)) if match.group(2) else None
    return match.group(1), version


def parse_timestamp(value) -> datetime:
    """Parse Hexagon timestamps into naive UTC datetimes.

    The API mixes ``2026-12-18 09:08:31`` (UTC) with ISO 8601
    ``2026-12-16T09:14:38.760Z`` values.
    """
    if not isinstance(value, str) or not value.strip():
        raise HexagonRecordError(f'Invalid Hexagon timestamp: {value!r}')
    text = value.strip()
    if text.endswith('Z'):
        text = text[:-1] + '+00:00'
    try:
        parsed = datetime.fromisoformat(text.replace(' ', 'T', 1))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value.strip())
        except (TypeError, ValueError) as exc:
            raise HexagonRecordError(f'Invalid Hexagon timestamp: {value!r}') from exc
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed.replace(microsecond=0)


def _clean_text(value) -> Optional[str]:
    if not isinstance(value, str):
        return None
    cleaned = ' '.join(value.split())
    return cleaned or None


def _clean_block(value) -> Optional[str]:
    """Keep paragraph breaks but normalise other whitespace."""
    if not isinstance(value, str):
        return None
    paragraphs = [' '.join(part.split()) for part in re.split(r'\n\s*\n', value)]
    cleaned = '\n\n'.join(part for part in paragraphs if part)
    return cleaned or None


def _cap(value: Optional[str], limit: int) -> Optional[str]:
    if value is None or len(value) <= limit:
        return value
    return value[:limit - 1].rstrip() + '…'


def _list_field(raw: dict, key: str, identifier: str) -> list:
    value = raw.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise HexagonRecordError(f'{identifier}: {key} is not a list')
    return value


def _clean_subjects(primary, cross_lists) -> List[str]:
    subjects = []
    for value in [primary, *(cross_lists or [])]:
        if (isinstance(value, str) and len(value.strip()) <= MAX_SUBJECT
                and SUBJECT_RE.match(value.strip())):
            if value.strip() not in subjects:
                subjects.append(value.strip())
    return subjects


def _clean_https_url(value) -> Optional[str]:
    if isinstance(value, str) and value.startswith('https://') and len(value) <= 512:
        if not any(ch.isspace() or ch in '"<>' for ch in value):
            return value
    return None


def _clean_arxiv_id(value) -> Optional[str]:
    if isinstance(value, str) and len(value.strip()) <= 20 and ARXIV_ID_RE.match(value.strip()):
        return value.strip()
    return None


def _clean_doi(value) -> Optional[str]:
    if isinstance(value, str):
        doi = value.strip()
        if doi.startswith('10.') and '/' in doi and len(doi) <= 100:
            return doi
    return None


def _clean_author(raw) -> Optional[HexagonAuthor]:
    if not isinstance(raw, dict):
        return None
    name = _cap(_clean_text(raw.get('name')), MAX_AUTHOR_NAME)
    if not name:
        return None
    orcid = raw.get('orcid')
    orcid = orcid.strip() if isinstance(orcid, str) and ORCID_RE.match(orcid.strip()) else None
    kind = raw.get('contributorKind')
    kind = kind if kind in {'person', 'organization'} else 'person'
    return HexagonAuthor(name=name, orcid=orcid, kind=kind)


def _bounded_authors(authors) -> List[HexagonAuthor]:
    """Keep authors in order while the stored JSON stays within its column."""
    kept, budget = [], MAX_AUTHORS_JSON_CHARS
    for author in authors:
        cost = len(author.name) + len(author.orcid or '') + AUTHOR_JSON_OVERHEAD
        if len(kept) >= MAX_AUTHORS or cost > budget:
            break
        kept.append(author)
        budget -= cost
    return kept


def parse_api_work(raw) -> HexagonWork:
    """Validate one item from ``/api/v1/works``."""
    if not isinstance(raw, dict):
        raise HexagonRecordError('Hexagon work is not a JSON object')
    identifier, embedded_version = parse_identifier(raw.get('identifier'))
    version = raw.get('versionNumber')
    if (isinstance(version, bool) or not isinstance(version, int)
            or not 1 <= version <= MAX_VERSION):
        raise HexagonRecordError(f'{identifier}: invalid versionNumber {version!r}')
    if embedded_version is not None and embedded_version != version:
        raise HexagonRecordError(f'{identifier}: identifier/version mismatch')
    # ``id`` is ``hexagon:<identifier>v<version>`` and must agree when present.
    if raw.get('id') is not None:
        id_base, id_version = parse_identifier(raw.get('id'))
        if id_base != identifier or (id_version is not None and id_version != version):
            raise HexagonRecordError(f'{identifier}: id {raw.get("id")!r} disagrees')

    title = _cap(_clean_text(raw.get('title')), MAX_TITLE)
    if not title:
        raise HexagonRecordError(f'{identifier}: missing title')
    abstract = _cap(_clean_block(raw.get('abstract')), MAX_ABSTRACT) or ''
    # An author-less record is kept (and shown without authors) rather than
    # dropped: a skipped work would be lost once the checkpoint moves on.
    authors = _bounded_authors(
        a for a in (_clean_author(x) for x in _list_field(raw, 'authors', identifier)) if a)
    published_at = parse_timestamp(raw.get('publishedAt'))
    submitted_at = None
    if raw.get('createdAt'):
        submitted_at = parse_timestamp(raw.get('createdAt'))

    status = _clean_text(raw.get('status')) or 'published'
    if raw.get('withdrawnAt'):
        status = 'withdrawn'
    details = raw.get('licenseDetails') if isinstance(raw.get('licenseDetails'), dict) else {}
    subjects = _clean_subjects(
        raw.get('subject'), _list_field(raw, 'crossListSubjects', identifier))

    return HexagonWork(
        identifier=identifier,
        version=version,
        title=title,
        abstract=abstract,
        authors=authors,
        published_at=published_at,
        subjects=subjects,
        primary_subject=subjects[0] if subjects else None,
        submitted_at=submitted_at,
        comments=_cap(_clean_block(raw.get('comments')), MAX_COMMENTS),
        license=_cap(_clean_text(raw.get('license')) or _clean_text(details.get('value')),
                     MAX_LICENSE),
        license_name=_cap(_clean_text(details.get('name')), MAX_LICENSE_NAME),
        license_url=_clean_https_url(details.get('url')),
        doi=_clean_doi(raw.get('doi')),
        arxiv_id=_clean_arxiv_id(raw.get('arxivId')),
        authorship_mode=_cap(_clean_text(raw.get('authorshipMode')), MAX_SHORT),
        human_understanding=_cap(_clean_text(raw.get('humanUnderstanding')), MAX_SHORT),
        status=status[:MAX_STATUS],
        metadata_source='api',
    )


@dataclass
class WorksPage:
    works: List[HexagonWork]
    errors: List[str]
    next_cursor: Optional[str]
    has_more: bool
    oldest_published_at: Optional[datetime]
    total: Optional[int] = None
    seen_ids: List[str] = field(default_factory=list)
    unlabelled: int = 0


def parse_works_page(payload) -> WorksPage:
    """Parse one cursor page; malformed items are reported, not fatal."""
    if not isinstance(payload, dict) or not isinstance(payload.get('works'), list):
        raise HexagonFeedError('Hexagon works response has no "works" list')
    page = payload.get('page')
    # A silently changed envelope must not look like the end of the listing,
    # or one page would pass for a complete walk.
    if not isinstance(page, dict) or not isinstance(page.get('has_more'), bool):
        raise HexagonFeedError('Hexagon works response has no valid "page" object')
    cursor = page.get('next_cursor')
    cursor = cursor if isinstance(cursor, str) and cursor else None
    if page['has_more'] and cursor is None:
        raise HexagonFeedError('Hexagon says more works follow but gives no cursor')
    total = page.get('total')
    total = total if isinstance(total, int) and not isinstance(total, bool) \
        and total >= 0 else None
    works, errors, timestamps, seen_ids, unlabelled = [], [], [], [], 0
    for raw in payload['works']:
        label = raw.get('identifier') if isinstance(raw, dict) else None
        if isinstance(label, str):
            seen_ids.append(label.strip())
        else:
            unlabelled += 1
        try:
            work = parse_api_work(raw)
        except Exception as exc:  # one odd item must not stop the walk
            message = str(exc) if isinstance(exc, HexagonRecordError) else \
                f'{label!r}: {type(exc).__name__}: {exc}'
            errors.append(message)
            # Bad items still count towards the paging stop test.
            try:
                timestamps.append(parse_timestamp(raw.get('publishedAt')))
            except (HexagonRecordError, AttributeError):
                pass
            continue
        works.append(work)
        timestamps.append(work.published_at)
    return WorksPage(
        works=works,
        errors=errors,
        next_cursor=cursor,
        has_more=page['has_more'],
        oldest_published_at=min(timestamps) if timestamps else None,
        total=total,
        seen_ids=seen_ids,
        unlabelled=unlabelled,
    )


def _html_to_text(value: Optional[str]) -> str:
    if not value:
        return ''
    # ElementTree has already decoded the XML layer, so ``value`` is HTML in
    # which a literal ``<`` (common in TeX) is still ``&lt;``.  Strip tags
    # before unescaping, and unescape exactly once.
    text = re.sub(r'(?i)</p\s*>|<br\s*/?>', '\n\n', value)
    text = TAG_RE.sub('', text)
    return _clean_block(html.unescape(text)) or ''


def _rss_identifier(guid: Optional[str], link: Optional[str]) -> Tuple[str, Optional[int]]:
    prefix = HEXAGON_BASE_URL + '/'
    if not guid or not guid.strip().startswith(prefix):
        raise HexagonRecordError(f'Unexpected Hexagon RSS guid: {guid!r}')
    base, guid_version = parse_identifier(guid.strip()[len(prefix):])
    version = guid_version
    if link and link.strip().startswith(prefix):
        tail = link.strip()[len(prefix):]
        if tail.startswith('abs/'):
            tail = tail[len('abs/'):]
        link_base, link_version = parse_identifier(tail)
        if link_base != base:
            raise HexagonRecordError(f'{base}: RSS link names {link_base}')
        version = link_version or version
    return base, version


def parse_rss(content: bytes) -> Tuple[List[HexagonWork], List[str]]:
    """Parse ``/rss/math.CO`` into works with the fields RSS provides.

    RSS omits the licence, ORCIDs and arXiv cross-links, and joins authors
    into one ``dc:creator`` string (split on commas here, which is lossy for
    organisation names containing commas).
    """
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise HexagonFeedError(f'Invalid Hexagon RSS: {exc}') from exc
    channel = root.find('channel')
    if root.tag != 'rss' or channel is None:
        raise HexagonFeedError('Hexagon RSS has no channel')
    works, errors = [], []
    for item in channel.findall('item'):
        try:
            identifier, version = _rss_identifier(item.findtext('guid'), item.findtext('link'))
            title = _cap(_clean_text(item.findtext('title')), MAX_TITLE)
            if not title:
                raise HexagonRecordError(f'{identifier}: missing title')
            creators = ', '.join(
                el.text for el in item.findall(f'{{{DC_NS}}}creator') if el.text
            )
            authors = [HexagonAuthor(name=n) for n in
                       (_clean_text(part) for part in creators.split(',')) if n]
            if not authors:
                raise HexagonRecordError(f'{identifier}: missing authors')
            subjects = _clean_subjects(None, [el.text for el in item.findall('category')])
            works.append(HexagonWork(
                identifier=identifier,
                version=version or 1,
                title=title,
                abstract=_cap(_html_to_text(item.findtext('description')), MAX_ABSTRACT) or '',
                authors=authors[:MAX_AUTHORS],
                published_at=parse_timestamp(item.findtext('pubDate')),
                subjects=subjects,
                primary_subject=subjects[0] if subjects else None,
                metadata_source='rss',
            ))
        except HexagonRecordError as exc:
            errors.append(str(exc))
    return works, errors


def rss_identifiers(content: bytes) -> List[str]:
    """Base identifiers announced in the RSS feed, newest first."""
    works, _ = parse_rss(content)
    return [work.identifier for work in works]


class HexagonRequester:
    """Serialize Hexagon requests with a delay floor and bounded retries."""

    def __init__(
        self,
        retry_delays: Optional[Sequence[int]] = None,
        session: Optional[requests.Session] = None,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self.retry_delays = tuple(DEFAULT_RETRY_DELAYS if retry_delays is None else retry_delays)
        self.session = session or requests.Session()
        self.sleep = sleep
        self.monotonic = monotonic
        self.last_request_at = None

    def get(self, url: str, params: Optional[Dict[str, str]] = None) -> requests.Response:
        last_error = None
        for attempt in range(len(self.retry_delays) + 1):
            self._wait_for_rate_limit()
            retry_after = None
            try:
                response = self.session.get(
                    url, params=params, headers={'User-Agent': USER_AGENT}, timeout=60,
                )
                self.last_request_at = self.monotonic()
                if response.status_code == 200:
                    return response
                last_error = HexagonFeedError(
                    f'Hexagon request returned HTTP {response.status_code}: {url}'
                )
                if response.status_code != 429 and response.status_code < 500:
                    raise last_error
                retry_after = _retry_after_seconds(response.headers.get('Retry-After'))
            except requests.RequestException as exc:
                self.last_request_at = self.monotonic()
                last_error = HexagonFeedError(f'Hexagon request failed: {exc}')
            if attempt < len(self.retry_delays):
                delay = self.retry_delays[attempt]
                if retry_after is not None:
                    if retry_after > MAX_RETRY_AFTER:
                        break
                    delay = max(delay, retry_after)
                print(f'  Hexagon temporarily unavailable; retrying in {delay} seconds '
                      f'({attempt + 1}/{len(self.retry_delays)}).')
                self.sleep(delay)
        raise last_error or HexagonFeedError('Hexagon request failed')

    def get_json(self, url: str, params: Optional[Dict[str, str]] = None):
        response = self.get(url, params=params)
        try:
            return response.json()
        except ValueError as exc:
            raise HexagonFeedError(f'Hexagon returned invalid JSON: {url}') from exc

    def _wait_for_rate_limit(self):
        if self.last_request_at is None:
            return
        elapsed = self.monotonic() - self.last_request_at
        if elapsed < MIN_REQUEST_DELAY:
            self.sleep(MIN_REQUEST_DELAY - elapsed)


def _retry_after_seconds(value) -> Optional[int]:
    if value is None:
        return None
    try:
        return max(0, int(str(value).strip()))
    except ValueError:
        return None


@dataclass
class FetchResult:
    works: List[HexagonWork]
    errors: List[str]
    pages: int
    truncated: bool
    failure: Optional[str] = None

    @property
    def complete(self) -> bool:
        """True only when the walk reached its stop point without failing."""
        return not self.truncated and self.failure is None

    @property
    def newest_published_at(self) -> Optional[datetime]:
        return max((w.published_at for w in self.works), default=None)


def fetch_works_since(
    since: Optional[datetime],
    requester: HexagonRequester,
    max_pages: int,
    grow_budget: bool = False,
) -> FetchResult:
    """Walk ``/api/v1/works`` from the top until ``since`` is passed.

    ``since`` is an inclusive naive-UTC bound; ``None`` walks the full
    history up to ``max_pages``.

    Upstream sorts on the raw ``publishedAt`` string, and that string comes
    in two formats (``YYYY-MM-DD HH:MM:SS`` and ``YYYY-MM-DDTHH:MM:SS.sssZ``).
    Because ``T`` sorts above a space, the order is chronological by UTC
    *date* but not by time within a date.  The walk therefore stops only
    after a page reaches a date strictly before ``since``'s date.

    A failure on the first page raises.  A later failure returns what was
    walked with ``failure`` set; ``truncated`` means the page budget ran out.
    Neither result is ``complete``.

    A full walk (``since is None``) must see at least as many distinct works
    as the first page's ``total``; a shortfall is a failure.  With
    ``grow_budget`` the page budget is raised to cover that total.
    """
    if max_pages < 1:
        raise ValueError('max_pages must be positive')
    works: Dict[str, HexagonWork] = {}
    errors: List[str] = []
    cursor = None
    seen_cursors = set()
    seen_ids = set()
    unlabelled = 0
    expected_total = None
    pages = 0

    def result(truncated=False, failure=None):
        return FetchResult(list(works.values()), errors, pages, truncated, failure)

    while pages < max_pages:
        params = {'subject': SUBJECT, 'limit': str(PAGE_LIMIT)}
        if cursor:
            params['cursor'] = cursor
        try:
            page = parse_works_page(requester.get_json(WORKS_URL, params=params))
        except HexagonFeedError as exc:
            if pages == 0:
                raise
            return result(failure=f'page {pages + 1}: {exc}')
        pages += 1
        if pages == 1 and page.total is not None:
            expected_total = page.total
            if grow_budget:
                max_pages = max(max_pages, math.ceil(page.total / PAGE_LIMIT) + 10)
        errors.extend(page.errors)
        seen_ids.update(page.seen_ids)
        unlabelled += page.unlabelled
        for work in page.works:
            if since is not None and work.published_at < since:
                continue
            current = works.get(work.identifier)
            if current is None or work.version > current.version:
                works[work.identifier] = work
        reached = since is not None and page.oldest_published_at is not None \
            and page.oldest_published_at.date() < since.date()
        if reached or not page.has_more:
            seen = len(seen_ids) + unlabelled
            if since is None and expected_total is not None and seen < expected_total:
                return result(failure=f'full walk saw {seen} of {expected_total} works')
            return result()
        if page.next_cursor in seen_cursors:
            return result(failure=f'page {pages}: Hexagon pagination repeated a cursor')
        seen_cursors.add(page.next_cursor)
        cursor = page.next_cursor
    return result(truncated=True)


def fetch_rss(requester: HexagonRequester) -> Tuple[List[HexagonWork], List[str]]:
    return parse_rss(requester.get(RSS_URL).content)


def fetch_work(identifier: str, requester: HexagonRequester) -> HexagonWork:
    """Fetch the latest public version of one work by its stable identifier."""
    base, _ = parse_identifier(identifier)
    payload = requester.get_json(f'{WORKS_URL}/{base}')
    if not isinstance(payload, dict) or not isinstance(payload.get('work'), dict):
        raise HexagonFeedError(f'Hexagon work response for {base} has no "work" object')
    work = parse_api_work(payload['work'])
    if work.identifier != base:
        raise HexagonFeedError(f'Hexagon returned {work.identifier} for {base}')
    return work
