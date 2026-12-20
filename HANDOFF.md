# Handoff

## Deployed — Hexagonmath navigation and keyword tags, 2026-12-20

Per requested moving the Hexagon icon beside Home, mentioning Hexagonmath in
the title, and enabling curated keyword tags for Hexagon abstracts. The host
supervisor deployed `0fcb44b` and mobile wrapping fix `15be5bd`. The title
now includes both sources, and the second navigation icon opens Hexagonmath.
`hexagon_work_keywords` uses the existing active keyword and alias matcher;
fetch, retag, and keyword merges maintain the separate junction. The Hexagon
tag links filter its listing, preserve filters through pagination, and provide
cross-links to the corresponding arXiv keyword pages.

- Local checks: 262 tests (five opt-in skips), all 57 Hexagon tests with Docker
  MariaDB, JavaScript syntax, and the local additive migration and backfill.
  The local backfill matched 6,002 tags to 1,650 of 1,810 Hexagon works without
  changing the 264,560 arXiv tags.
- Production backup (verified tar and gzip):
  `/home/symmetricf/domains/arxiv.symmetricfunctions.com/backups/pre-hexagon-keywords-20261220T125805Z`.
  Includes database, original runtime files and the mobile stylesheet backup.
  The new additive migration created `hexagon_work_keywords`; the Python 3.9
  backfill applied 6,393 tags to 1,680 of 1,817 works. All 86,727 arXiv papers
  and 298,176 arXiv keyword links were preserved. Changed Python files compiled
  under production Python 3.9 and 3.11.
- A real production resume under Python 3.9 inserted 11 works, updated two,
  left 154 unchanged and had zero errors. All 50 RSS works were covered.
  Final checkpoint 2026-12-20 12:53:33 UTC (`complete`), 1,828 stored works,
  6,416 keyword tags on 1,691 works, and 640 distinct active tag IDs. ArXiv
  paper and tag totals still match.
- Chrome verified the title, icon order, opening an abstract, following its
  keyword tag, 20 matching cards, filtered pagination, and the arXiv keyword
  cross-link. The mobile fix wraps Hexagon metadata, verified at a 390px dark
  viewport with no horizontal overflow. Live `pages.css?v=5` matched the source.

The production cron remains the installed daily resume and weekly full fetch.
All scoped code and deployment work is complete; ownership released.

## Completed — stored-author cleanup and ingestion safeguards, 2026-12-20

Per authorized cleanup of the 24 previewed records. The host supervisor
verified three ambiguous records against their papers' title pages:

- `Â\' Sopena` is a duplicate credit for Eric Sopena; the paper has three
  authors. [arXiv:1705.01744v2](https://arxiv.org/pdf/1705.01744v2).
- `J\''{u}rgen Kritschgau` is Jürgen Kritschgau.
  [arXiv:1810.05324v2](https://arxiv.org/html/1810.05324v2).
- `Octavio A. Agust\'ın Aquino` is Octavio A. Agustín-Aquino.
  [arXiv:2610.02806v1](https://arxiv.org/html/2610.02806v1).

The verified exact metadata corrections in `src/utils.py` (commit `285042b`)
are deployed, with regression cases in `tests/test_author_names.py`. The
260-test suite passed (four opt-in skips), both production Pythons compiled the
candidate, and the deployed source hash matched the clean checkout. Only the
updated utility module was uploaded and Passenger was restarted.

Backup: `/home/symmetricf/domains/arxiv.symmetricfunctions.com/backups/pre-author-cleanup-20261220T123949Z`.
The protected database dump passed gzip integrity and the old utility module
is retained. `author-cleanup-receipt.txt` records the transaction.

The audited transaction used the existing cleanup functions and committed
all 24 changes (three renames, 21 merges). Each target's paper-link and follower
sets were verified before commit. The paper count stayed 86,727; the author
count changed from 49,634 to 49,613, and paper-author links from 195,048 to
195,047 because the verified duplicate Sopena credit was consolidated. All
follower subscriptions were preserved. A fresh dry run found zero candidates.
The live API returned the exact verified author lists for all three reviewed
papers. The homepage, Hexagon page and API status all returned HTTP 200.

The host registry exposes no Serena `initial_instructions` tool, so the project
guide and focused source review were used. Ownership of `src/utils.py`,
`tests/test_author_names.py`, this handoff and the production correction is
released.

## Deployed — Hexagon math.CO feed, 2026-12-20

The host supervisor completed the rollout authorized on December 18, deploying
`5964bd5` from a clean `main` checkout. The production URL is
https://arxiv.symmetricfunctions.com/hexagon.

- Verified backup (tar and gzip integrity, private permissions):
  `/home/symmetricf/domains/arxiv.symmetricfunctions.com/backups/pre-hexagon-20261220T105345Z`.
  Includes code, crontab, database dump and the applied migration.
- The additive migration created `hexagon_works` and `hexagon_fetch_state`.
  The arXiv `papers` count was 86,727 before migration, after migration and
  after both Hexagon fetches.
- Deploy completed with the existing server environment configuration and the
  matching static `.htaccess` retained. All requirements were already installed;
  Passenger restarted, 2,647 SymCat labels refreshed, and nine deployed runtime
  files matched their local SHA-256 hashes. Author-name cleaning at ingestion
  (`4a63699`) is live. Stored-author cleanup was subsequently completed above.
- Local unit tests: 259, four opt-in skips; JavaScript syntax check passed.
  Both production Python 3.9 and 3.11 compiled the Hexagon modules. Python 3.9
  dry run found 156 valid works, exit 0.
- First Python 3.9 fetch: 1,817 works in 37 pages, 1,817 inserted, zero errors,
  all 50 RSS works covered, exit 0. Checkpoint advanced to
  2026-12-20 10:53:22 UTC. Resume: 156 works in five pages, all unchanged,
  zero errors, checkpoint unchanged, exit 0. The database shows `complete`,
  1,808 published and nine withdrawn works, with 21 declared arXiv twins.
- `/`, `/hexagon`, `/hexagon?page=2`, `/api/v1/status` and `/static/pages.css?v=4`
  returned HTTP 200. Live CSS matched local source. Chrome verified 20 cards,
  proper light and dark styling, namespaced IDs, authorship chips and Hexagon
  record/PDF/BIB links. A declared twin on page 12 links correctly to arxiv.org.
- Installed both requested cron entries at 12:00 CET, daily at 06:50 (`--recent`),
  weekly Sundays at 05:20 (`--all`), using Python 3.9 and
  `~/logs/hexagon-update.log`. The exact four-line addition was verified against
  the backup (`crontab.txt` to `crontab-installed.txt`). Existing cron entries
  were preserved. `CRONJOBS.md` is updated. The first scheduled execution is
  pending; both manual fetches succeeded.

All rollout steps completed. Recovery and cron receipts are in the backup
directory. Ownership of the production rollout, this handoff and local cron
documentation is released.

## Development and local verification — Hexagon math.CO feed, 2026-12-18 (updated 12-20)

**Supervisor runbook: `docs/HEXAGON_SUPERVISOR_ROLLOUT.md`** (backup, migration,
deploy, first full-history fetch, two cron lines, checks, rollback).

Second Fable review (2026-12-20) of `b01ad10..869eb09`, all fixed on main:
- A changed page envelope (no `page`, non-bool `has_more`, `has_more` without
  a cursor) is now an error, not "end of listing".
- A full walk must see `page.total` works, and its page budget grows to cover
  the total.
- The checkpoint never moves past the run start, so a future `publishedAt`
  cannot poison it.
- Author names are capped at 200 characters, `authors_json` at 16,000, and
  `versionNumber` at 9999. Author-less works are kept, not dropped.
- One policy for per-record problems (malformed or unstorable): up to five
  are named in `last_run_status` and give exit 2, but the checkpoint advances
  (the weekly `--all` retries them). More than five hold the checkpoint.
- The declared arXiv twin is unverified upstream, so it is now
  "ARXIV (DECLARED)" to arxiv.org, never `/paper/`. The view no longer reads
  `papers`.
- `hexagon:IDvN` and a "no human author claimed" or "human + AI text" chip are
  visible without expanding.
- Cards have a lavender tint; abstracts keep paragraph breaks; padding matches
  arXiv cards.
- `_is_missing_table` tolerates exceptions without args. An RSS-coverage DB
  error is now a warning.
- Upstream changes the arXiv twin, withdrawal and probably other fields without
  a new `publishedAt`, so a weekly `--all` cron is added.
  The list does carry `status` (9 `withdrawn` seen), so the weekly walk covers
  withdrawals. The earlier "no withdrawnAt" note is moot.

Verification before production rollout: 259 tests pass (4 opt-in skips). With
`HEXAGON_TEST_DB_HOST=db`, all 55 Hexagon tests pass on MariaDB. The files parsed
at Python 3.9. A live local `--all` saw 1,810 of 1,810 works over
37 pages: 206 inserted, 26 updated, 1,578 unchanged, 0 errors. A resume then
found 160 unchanged. Of the stored works, 1,244 say "no human author claimed",
539 are mixed and 27 are human-written.

Per authorized the rollout on 2026-12-18. `hexagon-feed` (7fb0409, 41e5946)
is fast-forwarded into `main` and pushed. The local migration is applied, and a
local first fetch stored 1,604 works with the checkpoint set. Docker's
`/ssh-agent` socket refused connections, and the site has no constrained
deployment bridge. The host supervisor subsequently completed the production
rollout documented above. Ownership released for every file below.
Files: `src/hexagon_feed.py`, `src/fetch_hexagon.py`, `src/hexagon_views.py`,
`src/templates/hexagon.html`, `src/app.py`, `src/templates/base.html`,
`src/static/pages.css`, `database/migrate_hexagon_works.sql`,
`database/schema.sql`, `tests/test_hexagon_feed.py`, `tests/fixtures/hexagon/`,
`README.md`, `CLAUDE.md`, this entry.

What works:
- **Ingestion:** `fetch_hexagon.py` walks the documented JSON API
  (`/api/v1/works?subject=math.CO`, cursor pages of 50, cross-listings
  included). Works go to the new `hexagon_works` table, never `papers`.
- **Identity:** Hexagon IDs share arXiv's `YYMM.NNNNN` shape but name
  different works; Hexagon 2612.03482 declares arXiv twin 2612.25267. They are
  always shown as `hexagon:IDvN` with a Hexagon badge, and the view never routes
  a Hexagon ID to `/paper/`. Record, PDF and BibTeX links go to hexagonmath.org.
  The only arXiv link is Hexagon's declared twin: `/paper/<twin>` when stored
  here, otherwise arxiv.org.
- **Stored:** stable ID, version, authors with ORCID, subjects, licence (name
  and URL), comments, DOI, declared arXiv twin, Hexagon's text-origin
  declarations, and submitted/version-published times in UTC. Values are capped
  to the column sizes.
- **Versions:** an older version never replaces a newer one. RSS never rewrites
  an API row of the same version, and never overwrites status or API-only fields.
- **Checkpoint:** `hexagon_fetch_state.complete_through` moves only after a
  complete API walk that starts at or before it; `--recent` re-walks from one
  day before it.
- **Degraded runs:** an RSS fallback, the page budget (100 pages, about a month
  at today's volume), a mid-walk failure or a storage error stores what it can,
  leaves the checkpoint and exits 2. A fatal error exits 1. A malformed upstream
  item (including wrong field types) is skipped with a warning, as in
  `fetch_arxiv.py`.
- **Before the migration:** `/hexagon` returns a 503 "not available yet" page,
  and the fetcher stops with a migration hint.

Review: Fable reviewed 7fb0409. Fixed in the follow-up commit:
1. Paging stop. Upstream sorts on the raw `publishedAt` string, so the walk now
   stops only after a page reaches an earlier UTC date.
2. Degraded runs no longer move the checkpoint.
3. Parsing no longer stops on odd field types.
4. Column caps.
5. RSS refresh no longer overwrites status or API rows.
6. Non-zero exit on degraded runs.
7. Ignored CLI flag combinations are rejected.

Mutation checks confirm the new tests fail when 1, 2, the one-day overlap or
RSS status preservation is broken. Withdrawals: superseded by the weekly
`--all` walk (see the 12-20 update above).

Verification:
- **Tests:** 250 Python tests pass, four opt-in skips. With
  `HEXAGON_TEST_DB_HOST=db`, all 46 Hexagon tests pass on MariaDB temporary
  tables. The DB tests cover: full walk; API outage and RSS fallback with the
  checkpoint held; resume one day before the checkpoint; a colliding `papers` row
  left untouched; capped values storing cleanly.
- **Live run into temporary tables:** full history stored 1,566 works from 32
  pages with zero errors. A checkpoint resume walked 5 pages and updated 164.
  RSS coverage was complete both times.

Upstream limitations (observed 2026-12-18):
- **RSS:** returns only 50 items, about 8 to 10 hours of math.CO volume
  (150 or more works a day), so RSS alone loses works. It lacks licence, ORCID,
  arXiv twin and submission time, and joins authors in one comma-separated
  `dc:creator`, which the parser splits lossily.
- **Ordering:** the list is sorted on the `publishedAt` string, not on time.
  Within a UTC date, ISO-format items come before later space-format ones.
- **API format:** OpenAPI documents parameters but not the work schema; the
  parser was checked against live responses. `publishedAt` mixes
  `YYYY-MM-DD HH:MM:SS` and ISO `...T...Z`, and is the latest version's time, so
  v1's publication time is not exposed; `createdAt` is shown as "submitted". The
  single-work endpoint wraps `{"work": ...}`; the list does not, and has no
  `withdrawnAt`.
- **Titles and licences:** API titles can carry TeX accents (`R\'enyi`) where RSS
  has Unicode. Licences seen: CC BY 4.0, CC BY-SA 4.0, CC0 1.0, HEX 1.0,
  HEX NOAI 1.0.
- **Endpoints:** robots.txt disallows `/search` and `/api/query`; neither is
  used. `/abs/<id>` redirects (307) to `/<id>`, so links use `/<id>`.

Not included (follow-ups): keyword tagging, search, author pages, feeds, lists
and `/api/v1` for Hexagon works; mixing them into the main arXiv listing;
storing Hexagon's `tools` field; a per-ID re-check of stored works that
vanish from a complete `--all` walk.

Follow-up commit after the merge: a refresh that rewrites identical values
now counts as "unchanged" (PyMySQL reports changed rows), so the log no longer
shows about 165 spurious "updated" works per run. 251 tests pass.

Local rollout (2026-12-18, local MariaDB `db`): migration applied; first
`--recent` stored 1,604 works, 0 errors, checkpoint 2026-12-18 22:38:08 UTC,
RSS coverage complete. A second run walked from one day earlier: 168 unchanged,
checkpoint held, exit 0. `/hexagon` renders 20 cards with a next-page link.
Four Hexagon IDs equal stored arXiv base IDs, and those `papers` rows stayed
untouched (82,505 papers before and after). 21 works declare an arXiv twin.

Production rollout completed by the host supervisor using
`docs/HEXAGON_SUPERVISOR_ROLLOUT.md`. The deploy also ships `4a63699`
(author-name cleaning at ingestion); its
stored-author cleanup was subsequently authorized and completed above.

## Completed — production DOI corrections, 2026-12-16

Released HANDOFF.md and docs/DOI_REPAIR_2026-12-16.md. All 11 remaining
cases resolved. Five transfers, two full journal DOIs selected and four
partial matches declined. Corrected three related publication links and
removed the erroneous Homotopy Covers note. Verified 15 receipts, 20
public records and pages, and zero pending. The 215 original proposals
ended with 155 approvals and 60 rejections, including two supplanted
proceedings DOIs. No code change or deployment. Private evidence and CSV
in /home/dev/.codex/review-evidence/arxiv-doi-20261216-repair/.

## Completed — production DOI queue, 2026-12-16

Released HANDOFF.md and docs/DOI_QUEUE_REVIEW_2026-12-16.txt.
Reviewed all 215 via the dedicated API. Verified 150 approvals, 54
rejections, all 204 receipts and read-backs, and the 11 unchanged pending
records. Five need assignment review, four involve related versions and two
have full article DOIs preferable to the proposed proceedings versions.
No admin actions, reassignments, runtime edits or deployment.
Evidence, decisions and read-backs in /home/dev/.codex/review-evidence/arxiv-doi-20261216/.
See plan.json, receipts/, after/, pending.json and DOI-review-2026-12-16.csv.

## Deployed ingestion fix — TeX residue in author names, 2026-12-10 and 12-20

arXiv lists 2612.15027's author as `Paul M{ü}cksch`. `utils.clean_author_name` (decodes TeX accents/letters,
drops braces) now runs at ingestion (4a63699, pushed); 204 tests pass. Stored names need
`src/clean_author_names.py` (dry run; `--apply` renames or merges). Local DB was unreachable from Docker, so
the dry run is untested on data. The ingestion fix was deployed on December 20.
The stored-author dry run and reviewed transactional cleanup completed on
December 20, as recorded above.

## Restored — production CSS and JavaScript, 2026-12-01

Apache returned HTTP 500 for `/static/` and logged `SecRuleEngine not allowed
here` in its archived December error log. The static `.htaccess` was dated
October 10 and matched the local deployment template before the repair. Removed
the rejected ModSecurity overrides from the private `deployment/static_htaccess`
template and installed only that file. Retained the existing MIME and compression
directives. Previous configuration saved on the host in
`~/.local/state/arxiv-symmetricfunctions/code-backups/static-20261201.Tjhxtb/`.

All four live CSS files and the main JavaScript file return HTTP 200 with the
correct media types and source checksums. Homepage, admin login, and status API
return HTTP 200. Verification includes static asset requests, which the November
30 DOI deployment smoke check omitted. Ownership released for the private
deployment template and this entry.

## Deployed — Crossref rate limits in the production cron, 2026-11-30

Production's November 28 arXiv fetch processed 213 records. The DOI stage
then hit HTTP 429 on 35 lookups, which remain eligible for retry. The scheduled
fetch still runs at 06:30 server time Tuesday through Saturday.

The DOI client supplies Crossref's `mailto` parameter and spaces batch requests
by at least 1.1 seconds. Scheduled DOI lookups retry a 429 once after a short
`Retry-After` or a five-second fallback. A repeated 429 or a wait over 60 seconds
defers the rest of the batch and leaves the cron failure visible. The web lookup
remains single-attempt.

Deployed `src/doi_lookup.py` from `9f8fefa` at 23:42 CET on the shared host,
under the cron lock. Verified the production checksum, compiled with the cron
Python 3.9 and Passenger Python 3.11, and requested a Passenger restart. The
previous file is in the host-private backup directory
`~/.local/state/arxiv-symmetricfunctions/code-backups/doi-9f8fefa.uTixTA/`.
The cron wrapper checksum and schedule match the preflight. There were no
configuration or database writes and no manual cron run.

Verification: 197 Python tests passed, including three rate-limit regressions;
two opt-in database tests skipped. Cron shell syntax and whitespace checks pass.
The deployed client returned three works in a read-only Crossref query using
the cron interpreter. Homepage, search, paper and status APIs, and admin login
responded successfully. The December 1 run completed at 06:38 CET with all
250 DOI lookups and zero request errors.
Ownership released for `src/doi_lookup.py`, `tests/test_doi_lookup.py`, and this
entry.

## Done: DOI queue identity review — 2026-11-06

SymCat worker releases this opening and `docs/DOI_QUEUE_REVIEW_2026-11-06.txt`.
Reviewed all 62 candidates: 44 approved, 12 rejected, six pending solely for
assignment/shared-publication handling. All 56 receipts and read-backs verified;
final IDs: 55958, 55960, 56175, 56264, 56405, 56531.
Fresh Crossref evidence for all 62; full-text follow-up cached as papers 816--818.
Evidence/receipts: `/home/dev/.codex/review-evidence/arxiv-doi-20261106/`.
Exact wrong-assignment corrections: reflective tilings DOI belongs to 1905.09268,
not 1906.03759; lower trace bounds DOI belongs to 1905.03031, not 2009.03296;
reversal-model DOI belongs to 1903.08774, not 1808.02653. Dedicated API cannot
reassign. Shared Young-Fibonacci and partial Cayley publication associations
also cannot be represented by its single-DOI ownership model. Details in report.
Found final tree-ranking DOI 10.1109/TCBB.2022.3229827; rejected queued Research
Square version. Inserting the replacement needs editorial metadata capability.
Clean intake; no application/configuration changes, admin repairs or deployment.
Whitespace and receipt checks pass; no runtime build needed.


## Done: DOI queue review — 2026-11-02

Reviewed all 19 pending candidates: 9 approved, 8 rejected, 2 deferred.
Fresh-snapshot checks, all 17 receipts and status read-backs passed; approved
DOIs have verified provenance. Final live queue is exactly 55958 and 55960,
the prior Young–Fibonacci shared-publication cases. No arbitrary sole assignment.
Report: `docs/DOI_QUEUE_REVIEW_2026-11-02.txt`; evidence/receipts:
`/home/dev/.codex/review-evidence/arxiv-doi-20261102/`.
Clean intake; only scoped API decisions and review documentation changed.
No application/configuration changes, reassignment, or deployment; no runtime
build required. Whitespace and receipt audit pass. Ownership released for this
opening and the report.


## Full-text follow-up — DOI matches resolved, shared-DOI policy pending

2026-10-23: approved 55979 after comparing the supplied Liu–Hu journal PDF
with the cached preprint's theorem, four lemmas, and final construction.
Fresh snapshot, receipt and read-back verify the DOI/provenance. Totals now
21 approved, 12 rejected, 2 pending. Full text confirms that 55958 and 55960
both contribute to the combined Young–Fibonacci journal article, but the API
prohibits one DOI on two paper records. Need explicit shared-publication
handling before recording both matches; no arbitrary sole owner, rejection,
admin bypass, or application change. Final queue IDs: 55958 and 55960 only.

The two supplied PDFs plus the requested Lascoux paper are in paper-cache
(397, 398, 396), with searchable text. Byte comparisons passed before removing
the three exact temp originals; cached copies remain recoverable. No PDFs
committed or publicly uploaded. Details in `docs/DOI_QUEUE_REVIEW_2026-10-23.txt`;
follow-up receipt/read-back and `fulltext-final-queue.json` in the existing
evidence directory. Ownership released for this opening and the report.

## Reviewed — pending DOI queue, 2026-10-23

Reviewed all 35 candidates under explicit user authority: 20 approved,
12 rejected, 3 deferred. Fresh snapshot guards and post-decision read-backs
pass for all 32 writes. Final live queue contains exactly 55958, 55960, 55979.
No admin repairs, configuration/scoring changes, or deployment. Ownership
released for this opening and `docs/DOI_QUEUE_REVIEW_2026-10-23.txt`.

The two Young–Fibonacci preprints appear consolidated into one journal paper;
the remaining Ramsey–Turan candidate has changed author lists. Requested two
journal PDFs from the user (not university credentials). Keep these pending
until publication identity/ownership is resolved; uncertainty is not rejection.
Detailed decisions/sources: `docs/DOI_QUEUE_REVIEW_2026-10-23.txt`.
Evidence/receipts: `/home/dev/.codex/review-evidence/arxiv-doi-20261023/`.
Verified all 35 Crossref lookups, all 32 intent/receipt/after records, final
queue, and whitespace. No runtime changes, so no application build required.

## Verified — scoped DOI-review credential rotation, 2026-10-23

Rotated only the dedicated DOI-review credential under explicit user authority.
Persistent client token (mode 600):
`/home/dev/.codex/secrets/arxiv-symmetricfunctions/doi-review-token`.
Its `.server.env` companion is also mode 600; parent secret directories are
mode 700. `/home/dev/.codex` is the persistent Docker codex-state volume.
This supersedes the older `/home/dev/.config/...` credential guidance below.
Set `DOI_REVIEW_TOKEN_FILE` to the new token path when using
`src/doi_review_client.py`; never print the file or paste its contents into chat.

Initial checkout clean at a032b01; execution gate clean at 652cb12. SSH,
private-file checks, and exact pre-change local/remote config comparison pass.
Generated the pair with the existing client, retained the existing reviewer
actor, and updated the permitted review settings in private `.env.production`
and production `.env`. All bytes outside the two permitted value spans were
verified unchanged; resulting local/remote files match exactly, mode 600.
No other configuration or code was deployed. Requested Passenger restart via
the existing WSGI/restart markers. Authenticated HTTPS GET of the DOI queue
returned successfully with one requested row; no review decisions submitted.

Private recoverable pre-change backups, verified before replacement:
- Local: `/home/dev/.codex/secrets/arxiv-symmetricfunctions/backups/20261023T093552Z/.env.production`
- Production: `/home/symmetricf/.local/state/arxiv-symmetricfunctions/credential-backups/20261023T093552Z/.env`
Both backup files are mode 600 in private mode-700 directories. They contain
private configuration; do not print or commit them. The old client token was
missing, so restoring old server config alone would not restore client access.

Verification: 14 DOI API/client tests pass, one optional DB test skipped;
LF/CRLF byte-preservation checks pass; live authenticated queue read passes.
No token or digest values were logged. Temporary orchestration script (no
embedded secrets): `/tmp/doi-review-rotate-20261023.py`; do not rerun its apply
mode. Ownership released; any DOI approval/rejection needs separate authority.

## Verified deployment — Retag keyword fetch, 2026-10-10

At the user's request, deployed clean checkpoint d783962 with sync_to_prod.sh,
after SymCat published its generated keyword feed. Production configuration
matched the local deployment configuration before transfer. Recoverable code
backup: ~/domains/arxiv.symmetricfunctions.com/backups/pre-keyword-ui-20261010T091000Z/code.tar.gz
(archive verified; existing secrets were not included). No database migration.

Preflight: 196 Python tests (two optional skips), six keyword tests including
MariaDB temporary-table idempotence/rollback, 12 Node tests, and clean Git pass.
Deployment restarted Passenger and refreshed the label cache from 2,227 to
2,232. Homepage and public status API return HTTPS 200. Authenticated live
/admin/retag shows the new fetch button and separate retag form; its JS matches
the checkout. Nine selected production runtime/template/static/configuration
files match local checksums. The production interpreter fetched and validated
the live SymCat feed: 1,051 normalized phrases. No keyword import or paper
retag action was submitted; all keyword data remains under admin control.

Log: /tmp/arxiv-keywords-deploy.log; checks:
/tmp/arxiv-keywords-deploy-{tests,db-tests,node}.log. Only this handoff changed
after deployment; ownership released. Includes the earlier bookmark CSRF fix.

## Completed — Fetch SymCat keywords on Retag, 2026-10-10

Added an authenticated, CSRF-protected POST /admin/retag/fetch-keywords and
Fetch latest SymCat keywords button beside the existing retag workflow.
The consumer validates the fixed published site-keywords.json feed before DB
access, normalizes through the existing tagger and adds new terms in a single
transaction. Existing/inactive keywords, aliases, scores, URLs and ignored/math
classifications are preserved. New unique references use full URLs; ambiguous
references remain unset. Fetch reports counts; paper retagging stays separate.
No schedules, label-cache behavior or production data changed.

Producer: ../symmetricfunctions.com/gather.lua and merge_meta.lua. Its generated
feed contains 1,126 records / 1,051 normalized phrases, all accepted by this
consumer. SymCat must publish the new feed before this button works on the
live arXiv site; a missing/invalid feed produces an error without DB access.

Verification: 196 Python tests pass (two opt-in DB skips), then all six keyword
tests pass with SYMCAT_TEST_DB_HOST=db using connection-local temporary tables,
including idempotence, alias/exclusion preservation and transaction rollback.
Twelve Node tests, new JS syntax, rendered Retag page and git diff --check pass.
Auth/CSRF rejection and no automatic retagging are covered. Logs:
/tmp/arxiv-keywords-{tests,db-tests,routes,node}.log.

Owned/released: src/symcat_keywords.py, src/admin.py, src/templates/admin/retag.html,
src/static/admin-retag.js, tests/test_symcat_keywords.py, tests/test_routes.py,
README.md, CLAUDE.md, suggestions/symcat-keyword-import-provenance.txt, HANDOFF.md.
External venv recreated with existing setup_venv.sh after Docker rebuild.
No production writes or deployment. See provenance suggestion before adding
source-driven deletions or overwriting curated mappings.

## Previous scope — bookmark CSRF recovery

Completed and ownership released (2026-10-09): bookmark CSRF recovery. AJAX
CSRF failures now return JSON with a fresh session-bound token and no-store;
csrfJsonFetch updates the page/forms and retries exactly once only after that
explicit pre-write rejection. Other errors never trigger a retry. Ordinary
HTML forms retain their existing error response; CSRF protection remains on.
utils.js cache version bumped to 12. Files: src/app.py, src/static/utils.js,
src/templates/base.html, tests/test_routes.py, tests/csrf_fetch.test.cjs,
HANDOFF.md. No other site touched.

Evidence: live tokenless POST returned HTML 400 (no account/list write).
A two-hour-old token reproduced the failure locally with CSRF enabled; regression
verifies rejection before DB access and exactly one commit after renewal. Token
expiry is a likely cause of the reported old-tab error, not confirmed from the
user's individual request. Missing/invalid token, normal forms, retry limit,
object/FormData payloads, login expiry and non-retryable failures are covered.
Verification: 186 Python tests (one skip), 12 Node tests, git diff --check passed.
No deployment in this task; fix ready for publication. Reloading the live page
is the immediate workaround for an expired token.

## Previous scope

Completed and ownership released (2026-10-08): resolved all 125 deferred DOI
candidates: 40 approved, 85 rejected, zero pending. Root applied 124 ordinary
decisions through the snapshot-bound bearer API and one admin reassignment:
Levit–Mandrescu DOI 10.1016/j.dam.2025.01.022 moved from the distinct Revisited
paper 2405.13176 to 2209.00308. Former-owner candidate 51206 is now rejected;
the existing SSRN rejection is unchanged. No runtime/scoring/deployment changes.

Verification: every decision and paper DOI/provenance reconciled against
production; 124 new audit rows match reasons/tokens/DOIs/paper IDs. Admin
before/after snapshots and public MCP confirm the one transfer. No skipped or
failed writes. Final authenticated pending queue empty. Production: 35,841
approved, 3,502 rejected, 447 review events. Other existing owners unchanged.

Report: docs/DOI_DEFERRED_REVIEW_2026-10-08.md. Durable evidence/plans/receipts:
/home/dev/.local/state/arxiv-symmetricfunctions/reviews/2026-10-08-deferred/.
Original cheap-agent proposals include corrected DOI/source and version errors;
use final-plan.json and execution receipts, not initial proposals. Root full-text
comparison resolved the last narrowed-publication case (55824).

Separate follow-up findings in the report: the Roman-domination DOI appears to
belong to 2604.12029 rather than current owner 2603.02831; the Sun DOI has an
extra owner 2111.04538 alongside the matching 1803.10051. These assignments were
not changed in this pending-candidate pass; exact owner/candidate snapshots are
in additional-owner-before.json. Released HANDOFF.md, the new report, and
suggestions/doi-review-evidence-quality.md. No other site touched.

## Earlier checkpoints

Completed and ownership released (2026-10-08): deployed clean checkpoint
58ad92e, then reviewed all 448 pending DOI candidates with three inexpensive
agent batches and root evidence review. Applied through the credentialed API:
209 approved, 114 rejected; 125 uncertain identity/version cases left pending.
All 323 decisions have matching audit rows and verified paper DOI/provenance.
All 448 candidate states and existing conflicting DOI owners reconciled against
production. No skipped writes, errors, reassignment, or reopening of old decisions.

Production now: 125 pending, 35,802 approved, 3,416 rejected; 323 review events.
Ten live runtime/schema files matched the tested checkout after deployment;
public routes and authenticated/unauthorized API smoke checks passed. Host
backup: backups/pre-doi-scoring-20261008 (code/config and consistent DB dump).
Deployment log: /tmp/arxiv-doi-scoring-deploy.log.

Review methodology, limitations and examples: docs/DOI_PENDING_REVIEW_2026-10-08.md.
Durable local evidence, final per-case plan, intents, receipts, after snapshots
and reconciliation result (outside Git; no credentials):
/home/dev/.local/state/arxiv-symmetricfunctions/reviews/2026-10-08-pending/.
Initial agent proposals were corrected before writes. Deferred cases require
additional primary evidence; they are not rejection labels or calibration truth.
Released HANDOFF.md, review report and suggestions/doi-review-evidence-quality.md;
no other site touched. Runtime unchanged since verified deployment.

Completed and ownership released (2026-10-08): Unicode/version fixes committed
and pushed as `8a62b32`, deployed in checkpoint 58ad92e. Styled Latin/Greek normalization fixed;
explicit precursor/FPSAC markers require automatic-approval review except for
proceedings-article DOIs. Discovery/backfill pass version context. AI review
evidence now includes comments/editor notes and richer conflicting-paper data.
README/API/OpenAPI and reason-prefix guidance are synchronized.

All eight user-authorized production assignment repairs completed through the
existing authenticated admin HTTP API at 10:00:43–10:00:55 UTC. Seven rejected
candidates approved; He–Wheeler DOI moved from Free boundary 2512.02267 to
Periodic 2310.03527, with wrong-owner candidate 55169 rejected. Three precursor
rejections and their full-paper owners unchanged. All eight now verified.
Candidate IDs, source evidence and API limitations: `docs/DOI_REPAIR_2026-10-08.md`.
No deployment, bulk rescore or local DB sync; stored legacy scores preserved.

Verification: 183 Python tests pass (one optional DB skip), then all 12 DOI API
tests pass against MariaDB temporary tables; OpenAPI YAML/diff checks pass.
Live before/after snapshots cover 15 papers/14 candidates: exactly nine paper
and nine candidate rows changed as planned, all other inspected rows identical.
Eight public DOI assignments plus cleared wrong owner independently verified
via MCP. Existing admin endpoints do not write doi_review_events; durable
source-backed plan, intents, receipts, snapshots and script are under
/home/dev/.local/state/arxiv-symmetricfunctions/repairs/2026-10-08-high-rejections/.
Logs: /tmp/arxiv-doi-repair-tests.log and /tmp/arxiv-doi-repair-db-tests.log.
All owned source, tests, guides, audit/repair notes, suggestion and handoff released.

Completed and ownership released (2026-10-08): audited all 11 historical
rejections scoring >=93 on title/authors. Eight have strong evidence of valid
publication matches; three correctly distinguish FPSAC precursors from full
journal papers despite scoring 100. Six apparent valid matches share the old
0.600 score and exact rejection timestamp, suggesting a batch operation whose
reason is not recorded. The He–Wheeler Periodic DOI is currently verified on
their distinct Free boundary paper; publisher/arXiv evidence indicates a wrong
assignment requiring an editorial correction pass. No assignments were changed.

Read `docs/DOI_HIGH_SCORE_REJECTIONS.md` for all candidate IDs, source links,
timestamps, limitations and recommended follow-ups. Found a reproducible
normalization bug: styled capital M is removed because casefold precedes NFKD.
Proposals: distinguish work/version/conflict labels, add precursor review
guards, compare both DOI claimants, fix styled-character normalization before
calibrating. Raising the cutoff alone cannot solve these exceptions.

Verification: recomputed sample scores, read-only local DB inspection,
all 11 live public records plus competing He–Wheeler record checked through MCP,
primary-source publication evidence checked for every case. Six Crossref work
requests succeeded; three returned 500 and two 429; publisher evidence used
instead. Diff check passed. No runtime edits, database writes or deployment.
Evidence: `/tmp/arxiv-high-rejects{,-db,-crossref}.json`. Released ownership of
this handoff, the audit note and `suggestions/doi-version-and-label-review.md`.

Completed and ownership released (2026-10-08, not deployed): clear author
identity contradictions now deduct 50 points in addition to proportional
missing/added penalties. Named constants make these parameters explicit.
Pure additions/omissions keep the approved 20/N and 15/N costs. Incomplete
names and plausible name-form variants are paired conservatively and do not
receive the extra contradiction deduction; they still get no exact identity
credit and remain ineligible for automatic approval. A V. first initial is
no longer discarded as a generational suffix. The admin tooltip/help explain
the added deduction; README and the API guide are synchronized.

Known wrong coauthor example: 82.5→32.5; one replacement among five authors
scores 43; a wholly different sole author scores 15. Five→six and five→four
pure author changes remain 97 and 96. Correct hypercube metadata still scores
100 in the regression fixture. No queue values or DOI decisions were changed.

Exploratory assessment: 400 locally verified/current-DOI and 400 rejected
candidates, read-only. Compared extra 30/40/50-point deductions. The choice
of 50 enforces the desired low-score treatment of clear contradictions; it is
not claimed statistically optimal. Name-form checks reduce 24/400 verified
pairs flagged by strict matching to two apparent identity contradictions;
35/400 rejected pairs have such contradictions. The two verified cases need
source review and were not altered. Historical labels are noisy; both parts
of the diagnostic split were inspected, so this is not a blind validation.
Overall score bands and IDF weighting remain unvalidated/unimplemented.
Details and aggregate comparison: `docs/DOI_AUTHOR_TUNING.md`.

Verification: 179 Python tests OK (one opt-in MariaDB skip), including eight
JS behavior cases; JS syntax and diff checks pass. Regressions cover initials,
name variants, one-to-one uncertainty pairing and stronger contradiction scores.
Evidence: `/tmp/arxiv-author-penalty-sample.json`,
`/tmp/arxiv-author-tuning-results.json`, `/tmp/arxiv-author-tuning-tests.log`.
Released: title_matching.py, admin.py, DOI template, scoring tests, README/API
guide, tuning note, two DOI suggestions and this handoff. No deployment or
other-site edits occurred. Production still has the earlier DOI API activation.

Assessment completed and ownership released (2026-10-08): title rarity and
score-band calibration proposal recorded in `suggestions/doi-score-calibration.md`.
Read-only local snapshot: 82,505 titles, 19,030 normalized tokens; document
frequencies include graphs 16,054, Ehrhart 239, tensegrities 7, McNeil 1.
Counts are per title using the existing normalizer, not full-text frequency.
Potential label strata: 3,046 approved/current verified DOI pairs, 40 arXiv
pairs, 32,468 automatic pairs and 3,309 rejected candidates. These are not
independent clean labels; rejection/current-assignment inconsistencies need
curation. Result artifact: `/tmp/arxiv-title-frequency-inspection.json`.

Proposal: capped/smoothed title IDF, versioned frequency snapshots, proportional
weighted edits and held-out validation of desired bands. No runtime code or
score policy changed. The known wrong coauthor example remains 82.5 with an
approval guard; simple numeric rescaling cannot make 60–100 reliably mean
likely without handling such contradictions. No production/database writes,
queue review or deployment occurred. This checkpoint owns only the suggestion
and handoff; all ownership released.

Completed and ownership released (2026-10-08, not deployed): proportional
match scoring and runner-up handling are implemented. This supersedes the
older weighted title/author policy described in earlier checkpoints below.

Author identities now match one-to-one by surname (including structured
compound surnames) and full first name or compatible initial; author order
and middle initials do not matter. Different spelled-out first names do not
match just because their initials agree. Maximum matching handles shared
surnames/ambiguous initials without reusing an author. Missing authors deduct
20 × missing/N points; additions deduct 15 × added/N, where N is the original
arXiv author count. Five→four costs four points; five→six costs three. Replacing
an author costs both and blocks automatic discovery approval. Absent author
lists also require review. Exact titles no longer erase coauthor differences.

Title score is 100 × (1 − word-edit-distance/max-word-count), retaining existing
normalization and exact spacing equivalence. Insertions, deletions and
substitutions count; repeated words and part numbers remain meaningful. The
old substring boost is removed. Existing asymmetric year deductions remain;
unknown years cost seven points, absent journal metadata five. Final scores
are bounded to 0–100 and stored as 0–1 in the compatibility field `confidence`.

Search results share `rank_crossref_matches` across routine DOI lookup,
bibliography backfill and BibTeX lookup. Distinct DOI runner-up >=80 within
five points deducts 8 × (1 − gap/5) from the leader; ties cost eight. Ambiguity
requires review even under a lower auto-approval threshold. Same-DOI hits
are deduplicated; adjusted score never silently promotes the runner-up.
Isolated DOI evidence checks have no runner-up context. No queue rescore,
DOI decision, production mutation or deployment occurred.

Admin initial/AJAX views label match score as e.g. 92.6/100, preserving tenths
near thresholds. Tooltip shows title agreement, matched/missing/added authors,
author deduction and other score inputs; old stored values remain unchanged.
JS cache version is 6. README, API/OpenAPI docs, CLAUDE and the author-guard
suggestion are synchronized. The score-refresh suggestion remains outstanding.

Verification: all 175 Python tests OK (one optional MariaDB skip), including
the eight JS behavior cases; standalone JS syntax, changed Python AST, OpenAPI
YAML, server-rendered DOI template and diff checks pass. Added regressions cover
five→four/six authors, initials/compound names/duplicate surnames, proportional
title edits, runner-up thresholds and no automatic writes on ties. Public site
metadata confirmed the known hypercube collision (2501.19029 vs 2401.01769);
the wrong-author fixture now scores 82.5 and cannot auto-approve. Crossref's
live endpoint returned HTTP 500 for that DOI; the regression uses the confirmed
site author lists with synthetic date/journal fields. Logs:
`/tmp/arxiv-proportional-tests.log`. No other site touched; all task ownership
is released. Production still has only the earlier DOI API activation.

Completed and ownership released (2026-10-08, not yet deployed): the user's
asymmetric publication-year policy is implemented in `src/doi_lookup.py`.
Relative to the first arXiv submission year: publication 0–4 years later has
no deduction, each additional year deducts one percentage point, and each year
before arXiv deducts two. This interprets the user's last sentence as the
publication-before-upload case, as indicated by their parenthetical example.
Year-only granularity follows available Crossref metadata. The existing date
selection and missing-date deduction (seven points) are retained. Deductions
are not capped at ten points; the final confidence is clamped to [0,1].

With the preceding Unicode fix, fresh evaluations of both 2208.03788v4 and
2212.04556v2 now score 1.000. This supersedes the previous checkpoint's 0.90
and 0.95 fresh-score results described below. Existing stored candidate scores,
statuses and DOI assignments were not changed. No production deployment was
requested or performed for these two follow-ups; production remains at the
DOI API activation recorded below.

Verification: 161 Python tests OK (one opt-in MariaDB skip), including year
boundaries, both date directions, uncapped deductions, score floor, missing
years and first-submission date precedence; diff check passes. Full suite also
runs all seven JavaScript behavior tests. Log: `/tmp/arxiv-year-policy-tests.log`.
README, API guide and admin help describe the new rule. The score-refresh
suggestion records the still-outstanding distinction between old stored scores
and fresh evaluations. All ownership released for doi_lookup.py, its tests,
README, docs/DOI_REVIEW_API.md, admin/dois.html, the suggestion and this handoff.

Completed and ownership released (2026-10-08, not yet deployed): fixed
Crossref title normalization for MathJax `\unicode{x003BD}` (nu), including
decimal escapes and the duplicated plain-text/MathML Greek symbol in
`10.1002/jgt.23188`. Standalone/different/repeated mathematical symbols are
preserved. The public arXiv paper title was already correct; the bug affected
Crossref comparison and its normalized admin display. Fresh confidence for
2212.04556v2 is now 0.95, versus stored 0.926; both title and author similarity
are 1.0. No stored score or DOI decision was changed.

McNeil (2208.03788v4, candidate 55815, DOI 10.64785/mc.31.1.1) already has
exact title and author similarity. Its 0.90 is entirely the existing date
penalty: arXiv 2022, journal 2026. The scoring weights remain 80% title/authors,
10% date proximity, 10% journal metadata. Admin initial/AJAX score tooltips now
explain stored confidence versus current title/author similarity; help/README
also document the distinction. DOI JS cache version is 5.

Verification: 158 Python tests OK (one opt-in MariaDB skip); seven JavaScript
behavior tests, JS syntax and diff checks pass. The two live Crossref records
were fetched read-only and reproduce both cases; bounded evidence lives in
`/tmp/arxiv-doi-matching-cases.json` and `/tmp/crossref-2208.03788.json`,
`/tmp/crossref-2212.04556.json`. Test log: `/tmp/arxiv-title-fix-tests.log`.
No deployment, production metadata mutation, queue rescore or review decision
was performed. Suggested future versioned score refresh is recorded in
`suggestions/doi-score-refresh.md`, not implemented as an implicit batch write.

Released paths: title_matching.py, admin.py, DOI JS/template, README,
tests/test_doi_lookup.py, tests/test_routes.py, tests/test_admin_assets.py,
tests/admin_doi_filter.test.cjs, the suggestion and this handoff.

Deployed and ownership released (2026-10-08): DOI review API/client and 93%
automatic matching are live. Source implementation `b48ee1c`, deployed from
clean checkpoint `2d95752`; the user explicitly authorized deployment.
Docker SSH worked, so no host bridge or additional worker was needed.

Before activation, retained production code/config and a consistent database
dump under
`~/domains/arxiv.symmetricfunctions.com/backups/pre-doi-review-20261008T080327Z/`
(`code-config.tar.gz`, `database.sql.gz`, private permissions). Applied only
`database/migrate_doi_review_events.sql`, then added the dedicated digest/actor
to private `.env.production` and ran `./sync_to_prod.sh` successfully. Existing
production configuration matched local before editing. Passenger restarted,
and the standard deployment refreshed the SymCat snapshot to 2,227 labels.

Live verification: homepage, public API status, admin login and OpenAPI all
return 200. OpenAPI and the eight changed runtime/API/cron files checked match
local SHA-256. Unauthenticated review GET and POST return 401/no-store;
authenticated queue and single-candidate evidence reads succeed. No actual
review decision was submitted. Candidate counts before and after match:
455 pending, 35,579 approved, 3,309 rejected. The new audit table remains empty.
The single scheduled update entry has no threshold override, so its next run
uses 0.93. Admin lookup also uses 0.93 (previously 0.85). Existing pending
candidates were not bulk-approved.

API: `/api/v1/doi-review/candidates`, individual evidence, and single-candidate
decisions. Dedicated hashed bearer authentication is separate from admin
cookies and FETCH_SECRET. Decisions require a current evidence snapshot and
reason; reassignment, skipped papers and stale evidence require review.
Assignment and audit commit atomically; identical retries are idempotent.
Public metadata API/MCP remain read-only. `src/doi_review_client.py` previews
decisions unless `--apply` is supplied. Usage: `docs/DOI_REVIEW_API.md`.

Agent credential (mode 600, outside the synced workspace):
`/home/dev/.config/arxiv-symmetricfunctions/doi-review-token`.
Set `DOI_REVIEW_TOKEN_FILE` to that path for the client. Its `.server.env`
companion contains the deployed digest/actor. No secret values were printed
or committed. Rotation requires a new token pair plus private server config
and restart; keep `.env.production` aligned because deployment uploads it.

Verification before deployment: 154 Python tests OK (one opt-in skip); separate
12-test MariaDB API suite passed using connection-local temporary tables;
six JavaScript behavior tests, JS/shell syntax, OpenAPI/security and diff checks
passed. Logs: `/tmp/arxiv-review-full-final.log`,
`/tmp/arxiv-review-mariadb-final.log`, `/tmp/arxiv-doi-review-deploy.log`.
Live check script: `/tmp/arxiv-doi-review-smoke.py` (contains no credential).
No other site was edited or deployed. All task file ownership is released.

Ownership released (2026-10-03): source-derived keyword compatibility is
implemented, verified, committed, and pushed. No application database write,
tagging, deployment, or production mutation occurred. Generated corpus text
remains under `/papers/math-co`, outside this repository.

Erik-source compatibility is verified on the paper-cache runner's 12-paper
pilot. The prototype now recognizes `arxiv-source`, verifies both registered
plain text and its checksum-recorded NDJSON, and consumes NDJSON records for
section-aware body evidence while keeping the embedded abstract out of body
matches. It suppresses bibliography records, reference/acknowledgment sections,
source citation keys, figures/tables and filenames, and contact boilerplate.
The v2 scan processed all 12 current-version papers (4,796,888 verified input
bytes) in 1.281 s: 1,871 records yielded 1,574 analyzed paragraphs and 290
suppressed records (264 references, 11 abstracts, 11 figures/tables, two
structural sections, two boilerplate). It produced 137 body-only matches to
curated keywords and 243 capped novel phrases, with useful section-backed
examples including `cyclic flat`, `noncrossing partition lattice`, and
`lattice polytope`; generic tags such as `group`, `sequence`, and `polynomial`
still require review. Output is outside Git at
`/home/dev/.cache/arxiv.symmetricfunctions.com/fulltext-keyword-prototype-20261003T0735Z/source-pilot-v2`.

Ownership released (2026-10-02): the bounded full-text keyword prototype and a
fresh production-to-local database baseline are complete. Production and the
paper-cache corpus were read-only throughout; no keyword, tag, or other
database row was written after the local database replacement.

Before replacement, local had the legacy list schema and 80,447 papers, 1,110
keywords, 58 aliases, 258,469 automatic `paper_keywords`, three users, 11 list
categories, 180 memberships, 41,554 DOI-bearing papers, and 30,428 DOI
candidates (28,192 approved and 2,236 rejected). It was backed up to
`/home/dev/.cache/arxiv.symmetricfunctions.com/fulltext-keyword-prototype-20261002T193531Z/local-before.sql.gz`
(37,504,520 bytes, SHA-256
`72595a00f1eb37391639389d045255ad55f2cc4e0f8de9477ea0de2aff7e4158`).
The fresh retained production dump has all 19 table definitions, is 39,617,016
bytes, and has SHA-256
`c44dac545079a34f832023a2c334ecbf63aa425f75a4a824686aa114dc23f445`.

Local now matches independent pre- and post-dump production snapshots exactly:
82,505 papers, 1,199 keywords, 67 aliases, 264,560 automatic and no other
`paper_keywords`, three users, 12 list categories, 309 memberships, 10 watched
keywords, 15 watched authors, 48,965 DOI-bearing papers, and 39,205 DOI
candidates (35,556 approved, 340 pending, 3,309 rejected). DOI paper statuses
are 13,434 arXiv, 32,468 auto, 3,063 verified, five skipped, and 33,535 null.
There are zero duplicate/null base IDs and zero keyword, alias, author,
category, DOI-candidate, or normalized-list orphans; 45 normalized DOI values
are deliberately or historically shared. The normalized invariant snapshots
all have SHA-256
`aeacc08968f2e6133f25f8514aaa76c35ae92ac52be041a878cafed9f040a672`.

`src/fulltext_keyword_prototype.py` joins normalized base IDs and imports the
existing tokenizer, n-gram generator, and usefulness filter. It requires paper
and byte bounds, verifies artifact SHA-256, checkpoints each paper in SQLite,
invalidates stale text/metadata/config checkpoints, and writes deterministic
per-paper and aggregate dry-run evidence outside the repository. It separates
title/abstract matches, existing tags, body-only matches, and novel repeated
body phrases. Reference/bibliography, contents, acknowledgments, structured
placeholders, and common boilerplate are suppressed with counts; section/page
and a supporting passage are retained when available.

Current coverage is 82,505 database papers and 82,357 paper-cache metadata
records with an overlap of 81,758. The cache has 7,282 searchable texts (4,699
structured and 2,583 PDF-derived); 7,280 join to the database, for 8.824%
database coverage. The only text IDs absent from the database are `2107.08508`
and `2210.11412`. Of the text artifacts, 6,299 match the current archived arXiv
version and 983 are stale. There are 747 database IDs absent from archive
metadata and 599 archive metadata IDs absent from the database, so source and
database membership must not be compared by raw totals alone.

The verified stratified sample is under the same cache directory at
`sample-verified/`: 20 structured and 20 PDF papers (36 current-version and four
stale), 6,803,347 input bytes, 5,034 paragraphs, and 178 structurally suppressed
paragraphs. It completed in 2.427 seconds (16.484 papers/s, 2.674 MiB/s), found
498 body-only matches to existing curated keywords across 38 papers (none
already tagged), and retained 876 capped repeated novel phrases. Strong leads
include `theta divisor`, `abel-jacobi map`, `r-domino tableau`, and
`finite index subgroup`; broad existing tags such as `sequence` and `group`,
and generic phrases such as `hand side`, show why human review remains
necessary. At this rate the 7,280-paper text overlap is roughly a 7--11 minute
scan, excluding review.

If body evidence is persisted later, use a separate evidence table keyed by
paper/keyword plus origin and artifact provenance; include corpus/release,
versioned arXiv ID, artifact SHA-256, section/page, passage, detector version,
and review status. Do not overload `paper_keywords.source`, because title,
abstract, and multiple body observations may coexist while `paper_keywords`
should remain the reviewed effective tag.

The exact safe next bounded command, which reuses the 40 verified checkpoints,
is:

```bash
source activate_venv.sh
nice -n 10 python3 src/fulltext_keyword_prototype.py \
  --corpus-root /papers/math-co --db-host db \
  --output-dir /home/dev/.cache/arxiv.symmetricfunctions.com/fulltext-keyword-prototype-20261002T193531Z/sample-verified \
  --selection sequential --max-papers 500 --max-input-mib 512
```

Verification: all 137 Python tests, focused five-test prototype suite, Python
compilation, CLI help and output-location guard, checkpoint reuse, artifact
integrity checks during the sample, and `git diff --check` pass. Existing
`src/extract_keywords.py` and paper-cache source files were not modified.

Deployed and ownership released (2026-09-20): host supervisor removed the
confusing conflict hide filter in `f76e743`, committed/pushed and deployed once
with `sync_to_prod.sh` (exit 0). All candidates remain visible with explicit
DOI-conflict warnings in initial and AJAX views. Removed the checkbox,
hidden-row notice and unused toggle CSS. Old saved hide preferences are ignored.
Review actions and database contents are unchanged. Cache version is 4.

All 132 Python tests, six JavaScript behavior tests, JS syntax and diff checks
pass. Production template and both static JS/CSS copies match local SHA-256;
the live `admin-dois.js?v=4` response matches
`97d1d7288c0bda8fdbc2eaf7b1aa77bb78a39a62327ab10ffcd483c73cc0ad37`.
Homepage, API status and admin login return HTTP 200. Behavior was tested with
the production-script DOM fixture, not an authenticated live browser; no live
approve/reject actions were exercised. Reload existing tabs for the new assets.
Rollback code/assets (no database or `.env`) are preserved on production at
`~/domains/arxiv.symmetricfunctions.com/backups/pre-visible-doi-deploy-20260920-f76e743.tar.gz`.

### Previous deployments (superseded conflict-filter UX below)

Deployed and ownership released (2026-09-20): the host supervisor fixed the
DOI conflict-filter empty-view problem in `43b35e4`, committed/pushed and
deployed once using `sync_to_prod.sh` (exit 0). Live read-only diagnosis found
two pending candidates, both attached
to existing papers and both conflicting with another paper's DOI assignment;
the browser's saved “Show already assigned” filter can hide both while counts
correctly stay at two. No candidate approval, rejection, or DB cleanup is part
of this fix. No database contents were changed.

Implementation verified: a per-page live notice explains hidden conflict rows
and that tab/banner totals include them. “Show hidden entries” enables and
persists the existing filter without approving/rejecting candidates. The notice
updates on checkbox changes and AJAX table refreshes, and clears on empty
results. DOI asset cache version is now 3. All 132 Python tests pass (including
the Node behavior harness); its six focused JavaScript cases, JS syntax check,
and `git diff --check` pass. Live homepage, API status, and admin login return
HTTP 200. Remote template and both static copies match the local SHA-256;
the live `admin-dois.js?v=3` response has SHA-256
`0ac8eb74b25b02cdf8c10fea82c8f0125f3abc9e8cc4b51114c1a3b2cca7a860`.
Production approve/reject actions were not exercised; behavior was checked
through the local production-script DOM fixture, not an authenticated live
browser. Reload existing admin tabs to load the new template and asset.
Prior code/assets were preserved at the production host's
`~/domains/arxiv.symmetricfunctions.com/backups/pre-filter-deploy-20260920-43b35e4.tar.gz`.

Deployed and verified by host supervisor (2026-09-20): application fix
`b3dd09a` from source checkpoint `84474be` is live. The user explicitly
authorized deployment; `./sync_to_prod.sh` completed with exit 0 using host
SSH, production Python 3.11.16, unchanged installed dependency requirements,
and a Passenger restart. SymCat's cached label snapshot refreshed to 2,129.
No SQL migration, database import/content update, or paper fetch was run.

Postflight: homepage, `/api/v1/status`, and `/admin/login` return HTTP 200.
Both live JavaScript responses (`?v=2`) match the local SHA-256 values:
`admin-attention.js` =
`03f5a1e138d9bad04116f42a3397acdb23a120d593f0ac27826198a5a56c12ea`;
`admin-dois.js` =
`5b6fdb85344220cb6c37a8964ec0804b5c143e097f9e102efacc75ffd88cdedf`.
Remote source/static copies and both changed templates match local hashes too.
Authenticated approve/reject actions were not repeated on production: that
would mutate live DOI-review state. Existing regression tests cover the UI
refresh behavior; users should reload an already-open admin tab.

A private-permission code/assets rollback archive was saved on the host at
`~/domains/arxiv.symmetricfunctions.com/backups/pre-banner-deploy-20260920-b3dd09a.tar.gz`
before upload. It contains prior source, static files, Passenger configuration,
requirements, and cron script; it does not contain a database dump or `.env`.
The earlier Docker preflight failure made no remote changes; deployment was
performed once from the host. Supervisor releases this handoff; no active
deployment or source ownership remains.

Ownership released (2026-09-20): repaired the stale DOI-review attention
banner. The banner now re-fetches after DOI approve/reject actions and lookup
runs, and an empty action queue clears the prior rendered message. Both changed
JavaScript assets have new cache versions. The 131-test suite, JavaScript
syntax checks, Python compilation, a focused DOM simulation, and
`git diff --check` pass. No deployment or database mutation was performed.

Ownership released (2026-09-16): the saved-list migration, application rollout,
and Python 3.11 runtime upgrade are complete. No worker owns these files.

Ownership released (2026-09-15): the complete 414-row pending DOI admin review,
guarded local application, and production merge are finished. No worker owns
the DOI admin-review state or this handoff entry.

Ownership released (2026-09-15): the remaining six-month DOI queue top-up,
Luna review, production merge, and postflight verification are complete. No
worker owns the DOI top-up state or this handoff entry.

Public read-only REST access and a repository-local MCP adapter for agent
review of recent combinatorics papers. The deployed range/category filters
support the date-range paper-scout consumer in `tools/paper-cache-mcp`.

Ownership released (2026-09-15): the rate-limited ingestion repair is deployed,
verified, committed, and pushed. No worker currently owns the fetch/cron files.

Ownership released (2026-09-15): the admin attention banner and DOI/cron audit
are deployed, verified, committed, and pushed. No worker owns these files.

Ownership released (2026-09-15): Crossref failure-state handling is deployed,
verified, committed, and pushed. No worker owns these files.

Ownership released (2026-09-15): the six-month DOI priority policy is deployed,
verified, committed, and pushed. No worker owns these files.

Ownership released (2026-09-15): the production-to-local DOI comparison helper
no longer places a database password in local process arguments or failure
exceptions. No worker owns these files.

Ownership released (2026-09-15): the reviewed 2,000-paper DOI top-up is merged
to production and verified. No worker owns the top-up or DOI-review state.

## Status

- The saved-list/backend audit release is live. Before migration, production
  had 81,564 papers, three users, 12 list categories, 282 memberships, and zero
  unmappable rows. The remote and local gzip-verified backup is
  `pre-list-normalization-20260915T204535Z.sql.gz`, SHA-256
  `bf93d67020e8e5f7013a90c4f53b91ad314e33acb16cc521821f580bbb453ede`.
  The migration committed 282 normalized memberships, retained 282 immediate
  rollback rows in `user_lists_legacy_20260915`, and has zero foreign-key
  orphans. Deployed checksums match commit `0f5398a`; the homepage, API status,
  and login page return HTTP 200, security headers are present, and the SymCat
  cache contains 2,112 labels. A disposable production route test passed save,
  membership reporting, list rendering, rename, remove, and delete, then
  cleaned itself up; final counts remain three users, 12 categories, and 282
  memberships.
- Python 3.11.16 now exists at the expected cPanel virtualenv, all pinned
  requirements are installed there, the application imports successfully, and
  the generated `.htaccess` plus deploy default point to 3.11. However,
  cPanel now reports Python 3.11 with application status `started` while live
  Passenger workers still expose a 3.9 `VIRTUAL_ENV` and execute
  `3.9/bin/python3.9_bin`. CloudLinux's supported restart and full stop/start
  commands, followed by termination of only the exact verified stale arXiv
  workers, still caused Passenger to spawn fresh 3.9 workers. A temporary
  application-group directive returned HTTP 500 and was immediately reverted;
  production is back to HTTP 200 on the cached 3.9 worker, with 282 memberships
  and zero orphans. The CloudLinux property command also returned `Specified
  directory already used`. Ask Inleed to reload/detach the Passenger application
  group or vhost for `arxiv.symmetricfunctions.com`; after that, verify both
  HTTP health and the worker's `VIRTUAL_ENV`, not only the cPanel display.
  A support request describing this evidence and asking for an application-group
  or vhost reload was sent to `support@inleed.se` on 2026-09-15 from the shared
  agent mailbox, with replies directed to the user's Gmail address. Await their
  response before attempting further worker recycling. On 2026-09-16 Emil at
  Inleed asked whether `.htaccess` still hardcoded 3.9. We replied in Swedish
  with the exact 3.11 Passenger directives, selector state, and fresh-worker
  3.9 evidence, and repeated the server-side reload request. Await the next
  support response.
  The host-side reload subsequently took effect: all observed arXiv Passenger
  workers now use the Python 3.11 virtualenv, and `pip check`, homepage, API,
  and login checks pass. Production has three users, 12 categories, 283 current
  memberships, and zero orphans. The one row beyond the 282-row migration
  snapshot was newly saved at 2026-09-16 10:31:39, confirming post-migration
  writes work; the retained rollback table correctly remains at 282 rows.
- The backend audit repair is complete locally. Paper menus show a checked
  state for every list already containing the paper and can add/remove several
  memberships without closing. Custom-list deletion is supported and now
  explicitly says that only saved links, not papers, are removed; Starred
  remains protected. Saved memberships now use category/paper foreign keys,
  so list renames and arXiv revisions no longer require fragile string rewrites.
  The guarded migration preserved all 282 local memberships with zero orphans,
  is safe to rerun, retains an immediate rollback table, and passed a separate
  legacy-schema rehearsal. The pre-migration local backup is
  `/home/paxinum/.cache/arxiv.symmetricfunctions.com/backups/local-user-lists-pre-normalize-20260915.sql`
  (mode 600).
- List pages are paginated at 50 papers and use batched author/keyword queries
  rather than `GROUP_CONCAT`. Authenticated template state uses one query and
  logs failures. Web import no longer performs network requests, schema DDL,
  author backfills, or a full cache rebuild; SymCat labels use a persistent
  snapshot refreshed explicitly by admin/deploy. Browser responses add frame,
  base-URI, and object-source protection, and direct dependencies are pinned.
  The deploy script selects/verifies the cPanel interpreter, generates its
  Passenger path, checks the normalized production schema before upload, and
  refreshes the label snapshot explicitly. The host currently offers only
  Python 3.9.23; the system Python is 3.6.8, so a supported runtime upgrade
  remains hosting-controlled and is recorded under `suggestions/`.
- Verification: 129 unit tests, Python 3.9 grammar parsing, Python compilation,
  JavaScript/Bash syntax, whitespace, and `pip check` pass. The complete pinned
  dependency set resolves under the actual remote Python 3.9.23 interpreter.
  Real MariaDB checks passed for all 282 migrated rows, authenticated list page
  rendering, list membership reporting, and create/save/remove/delete behavior.
  The production deploy preflight was exercised read-only and stopped at the
  expected legacy-schema guard; no production files or data were changed.
- The 414-row DOI admin queue is completely reviewed and merged to production.
  A fresh read-only triage supplied 26 deterministic approvals/replacements and
  74 stale-conflict rejections; three read-only evidence lanes then covered all
  314 remaining records exactly once. Their raw recommendations were 45
  approvals and 269 rejections. Supervisor adjudication rejected six
  near-title false matches (including an SSRN copy, k-CSP part V versus VII,
  completely simple versus completely 0-simple semigroups, a companion
  exercise sheet, different drug families, and strong versus super-stable
  roommates) and approved the deliberately shared JNT Part I/II publication
  after checking that the publisher article contains both sections. The signed
  final plan therefore made 62 direct approvals, four independently confirmed
  DOI replacements, and 348 rejections. Six concise false-match notes were
  added, and the two temporary JNT notes were replaced with definitive
  reciprocal publication notes.
- The local review plan SHA-256 is
  `7f1ff0de349432106b803bb067c4d725acb3bee994981924ee0ab1cf1311f300`;
  its rollback rehearsal passed before local commit. The exact production plan
  updated 72 paper rows, inserted four replacement candidates, and updated all
  414 reviewed candidate rows. Its internal SHA-256 is
  `47ae94b5525a2eb28be7762000d3b620e1541072bd883ff575c691f86812d7a6`;
  its full production rollback rehearsal also passed before commit. Production
  now has 81,564 papers, 48,758 DOI-bearing papers, 35,381 approved candidates,
  3,305 rejected candidates, zero pending candidates, zero candidate orphans,
  790 public editor notes, and exactly 42 shared normalized DOI owner sets. The
  only new shared set is the documented JNT combined publication. The
  180-day-age/180-day-recheck eligible queue remains zero, users/lists/keywords
  were preserved, and the homepage plus `/api/v1/status` both return HTTP 200.
- Review plans, evidence artifacts, adjudications, receipts, and merge results
  are under
  `/home/paxinum/.cache/arxiv.symmetricfunctions.com/doi-admin-review-20260915T172500Z/`.
  The fresh pre-review local backup is
  `backups/local-pre-admin-review-20260915T193700Z.sql.gz` with SHA-256
  `243de5767ee39fced1f9039c001acd78e4a4fb52e5a274d8a440cf5e43fdd176`.
  The fresh pre-merge production backup is retained remotely as
  `~/domains/arxiv.symmetricfunctions.com/backups/pre-doi-admin-review-20260915T194300Z.sql.gz`
  and locally under `.cache/arxiv.symmetricfunctions.com/backups/`, with
  SHA-256
  `299652e47e228cdc5939cb222d9ab4e6ac7e1fcea8f552f98b731d3459da3d0c`.
- The remaining six-month DOI queue has been cleared and merged to production.
  The guarded run made 14,657 Crossref queries, including retries and records
  reopened after collision correction; it found 7,715 candidates and
  auto-approved 6,025. Luna parity-review lanes and a separate collision audit
  covered all 1,690 lower-confidence candidates: the reconciled plans approved
  734, rejected 568, and retained 388 for admin review. Two auto-approved Part
  I/II candidates were also reopened for admin, so production now has 414
  pending candidates including the 24 that predated this run. Collision review
  cleared 55 false assignments in total. The ambiguous restricted-signed-
  sumsets Part I/II records have reciprocal public editor notes and no journal
  DOI assignment; their two candidates remain pending. The hypercube
  same-title collision was resolved from authoritative author/abstract data:
  DOI `10.1137/24M1670093` remains on arXiv `2401.01769`, while the distinct
  arXiv `2501.19029` assignment was cleared/rejected and given an editor note.
- Four concurrent Crossref lanes initially produced 16 retryable request
  errors. The guard stopped the affected runs, all 16 papers remained eligible,
  and a cooldown followed by three disjoint year lanes completed without any
  further request errors. The final 180-day-age/180-day-recheck eligible count
  is zero. Production has 81,564 papers, 48,692 DOI-bearing papers, 35,315
  approved candidates, 2,953 rejected candidates, 414 pending candidates, no
  candidate orphans, and the original 41 shared normalized DOI owner sets.
- The signed production plan performed 14,666 paper updates, 7,715 candidate
  inserts, and 26 candidate updates while preserving all production papers,
  users, lists, and keywords. Its internal SHA-256 is
  `c0112001f1548e8ee011db2e0e4313ce9775038fdadd4d5071f2314caf33a09c`.
  The full rollback rehearsal passed before the exact plan committed. The fresh
  pre-merge production backup is retained remotely as
  `~/domains/arxiv.symmetricfunctions.com/backups/pre-doi-remaining-topup-20260915T171300Z.sql.gz`
  and locally under `.cache/arxiv.symmetricfunctions.com/backups/` with SHA-256
  `cbcae7b5be4264578957c32922731f98f1e2f9df6789f9248cf717db8f7eca61`.
  The run plans, review artifacts, receipts, and logs are under
  `.cache/arxiv.symmetricfunctions.com/doi-topup-remaining-20260915T135307Z/`;
  the initial local backup has SHA-256
  `0eee6ebd6224b92e3fcb9e1dcabc1ea5bc278b2b3ca52f691625ee89ad1fa1fe`.
  Independent production SQL postflight matches the committed receipt, and the
  homepage plus `/api/v1/status` both return HTTP 200.
- A guarded 2,000-paper DOI top-up is complete in production. Local was first
  replaced from a fresh production snapshot after preserving its prior state.
  Four committed 500-paper runs queried exactly 2,000 papers under the 180-day
  minimum-age/180-day recheck policy, found 524 candidates, auto-approved 332,
  and encountered zero Crossref request errors or 429 responses. Two disjoint
  Luna review lanes covered all 195 pending candidates after the run. Their
  recommendations were reconciled with a separate collision audit and an
  independent check of the Cullis-determinant mismatch; the atomic local review
  transaction approved 76 as verified, rejected 95, cleared/rejected two false
  automatic assignments, and retained 24 ambiguous candidates for admin review.
  The review plan SHA-256 is
  `aa51af5b0160df018a44fdc376bbcbabdb89fdead47fdcfe390aac7043a2af7b`;
  the application receipt SHA-256 is
  `22ba7926d35d47f2a83a805cf3af12dddd7eba8569dd742b747c7cc6fadbe811`.
  Both live-migration safeguards passed: the production plan internal digest is
  `0f57cef3a2334491ffd966f72b59e8b84419078698cef4d9aa9abbc529d877ab`,
  and its rollback rehearsal completed before the exact plan was committed.
  Production postflight has 81,564 papers, 41,988 DOI-bearing papers, 28,610
  approved, 2,333 rejected, and 24 pending candidates. The eligible queue is
  14,639; the existing 41 shared normalized DOI values are unchanged, no new
  shared DOI remains from the top-up, and the homepage plus REST status return
  HTTP 200.
- Recovery artifacts for that top-up are outside Dropbox under
  `/home/paxinum/.cache/arxiv.symmetricfunctions.com/`. The pre-top-up local
  backup is `backups/local-pre-topup-20260915T112054Z.sql.gz` (SHA-256
  `19c13a1a7164b3e90490b8d93dce3660e9ff2a395f2daf0b4341d816f6d40ae9`),
  the production seed is `backups/production-topup-seed-20260915T112054Z.sql.gz`
  (SHA-256
  `4f10bfffaa6c42eb91f386b4ca121ebd69618b6d2a5f365c9fc198c11c1f5227`),
  and the pre-review local backup is
  `backups/local-pre-agent-review-20260915T123700Z.sql.gz` (SHA-256
  `4ee117905830c6e1bae8d41eeb98a64a9c7c446e86cbde2e4ed0115cd40f708b`).
  The fresh pre-merge production backup is retained both remotely as
  `~/domains/arxiv.symmetricfunctions.com/backups/pre-doi-topup-20260915T123850Z.sql.gz`
  and locally as `backups/pre-doi-topup-20260915T123850Z.sql.gz` (SHA-256
  `70a58340ee5d59539e28d7590340be8758a569ac1212f579050288d73f4b7f98`).
- A read-only top-up preflight found production ahead of the current local
  database: 81,564 versus 80,447 papers, 30,443 versus 30,428 DOI candidates,
  and 282 versus 180 saved-list rows. A DOI-state dry run found 1,817 paper
  updates, 283 candidate inserts, 3,016 candidate updates, and two
  production-only papers relative to the local snapshot. Therefore any manual
  DOI top-up should first preserve the current local database as a dated backup
  and replace the working local database with a fresh production snapshot.
  This preflight established the backup-and-replace workflow used by the
  completed top-up above.
- The DOI-state comparison helper now sources database credentials only on the
  production host and reports SSH/query failures without embedding the command
  or credential. The credential previously appeared in local diagnostic output
  and should be rotated separately. The repaired dry run completed successfully,
  Bash syntax and whitespace checks pass, and all 118 tests pass.
- The routine DOI queue now has a 180-day minimum paper age and a 250-paper
  batch size. Due work is ordered by explicit bands: journal-reference papers,
  never-checked papers aged 6--24 months, older never-checked papers, then due
  rechecks. Stable within-band ordering prevents random churn. The pre-top-up
  production projection under this policy was 16,639 eligible papers: 250 with a
  journal reference, 8,954 other never-checked papers aged 6--24 months, and
  7,435 older never-checked papers; no rechecks are due. Another 4,879 DOI-less
  papers are younger than six months. Local MariaDB returned journal-reference
  records for the first ten queue positions. All 117 tests and syntax/whitespace
  checks pass. Commit `507ae2e` is pushed and deployed. Production imports the
  250/180 defaults under Python 3.9, returns journal-reference papers in the
  first five queue positions, and has the unchanged Tuesday--Saturday wrapper
  cron with no overrides. Deployed checksums match and the homepage remains 200.
  No DOI scan or database write was run during deployment; the new policy takes
  effect at the next scheduled run.
- An earlier pre-policy production breakdown found that all 20,345 then-eligible
  papers have never been DOI-checked: 5,006 are from 2026, 6,042 from 2025,
  5,180 from 2024, and 4,117 from 2023. None are 180-day rechecks. The 30-day
  minimum-age rule excludes 1,173 recent DOI-less papers but imposes no maximum
  age; the pre-2023 corpus was processed previously, while the 2023--2026 cohort
  accumulated after routine DOI discovery stopped.
- Crossref request errors are now distinct from successful empty searches. A
  failed/429 request leaves `doi_checked_at` unchanged so the paper remains
  eligible, and the main DOI command returns nonzero after committing successful
  work from the batch, allowing the cron failure marker and admin banner to
  report the problem. The bibliography backfill path honors the same distinction,
  and the admin-triggered lookup returns an explicit 502 on partial request
  failure. All 116 tests plus Python, Bash, JavaScript, and whitespace checks
  pass. Commit `477541a` is pushed and deployed; a Python 3.9 production-side
  simulated failure returned the distinct error state, deployed checksums match,
  and the homepage remains HTTP 200. No DOI scan or database write was run.
- The pre-repair production DOI audit found that DOI discovery is the second
  stage of the main update wrapper, not a separate live cron entry. The live
  scan had not run since 2026-08-25; three Crossref candidates remained pending
  manual review. There were 20,345 papers eligible for automated DOI checking,
  versus
  the wrapper default of 50 per run, so throughput needs a separate deliberate
  tuning decision rather than an unreviewed production backfill.
- An admin-only attention endpoint and asynchronously loaded compact banner are
  implemented locally. They flag a missing, failed, incomplete, or stale update;
  a skipped/incomplete DOI stage; pending DOI matches; and a configurable large
  DOI-check backlog. The wrapper now records explicit DOI-stage start/completion
  markers, and the Cron admin page exposes those markers and failures. All 113
  unit tests, Python compilation, Bash syntax, JavaScript syntax, and diff
  whitespace checks pass. Commit `66f8293` is pushed and deployed. Production
  originally returned the expected three notices (latest DOI stage skipped,
  three manual matches, and 20,345 eligible checks); the endpoint is
  admin-authenticated, its JavaScript asset and homepage return 200, and
  deployed checksums match.
- The database migration and REST application are live.
- A rate-limit-resilient recent-fetch repair was deployed on 2026-09-15 in
  commit `e49cac9`. Routine fetches now resume inclusively
  from `MAX(published_date)`, ingest full current metadata through arXiv's
  OAI-PMH `math:math:CO` set, retain one shared throttled Atom fallback, and
  compare the result with the current math.CO RSS announcement. Cron, CLI,
  secret HTTP, and admin fetches share one nonblocking lock. The cron wrapper
  records explicit failures and can skip DOI discovery with `DOI_BATCH=0` for
  fetch-only recovery. The complete unit suite passes (109 tests), Python 3.9
  grammar parsing passes, Bash syntax passes, and a cached live OAI sample of
  437 records parses with exact v1--v7 revisions and no missing core metadata.
- Production source checksums match the committed files and import successfully
  under Python 3.9.23. The cron entry now runs the locked wrapper at 06:30 on
  Tuesday--Saturday; the 03:00 backup entry is unchanged. Before catch-up, the
  2026-09-15 daily production backup passed `gzip -t`.
- The fetch-only production catch-up processed 437 OAI records without a
  per-paper error and added 186 missing papers. Paper count rose from 81,378 to
  81,564, latest publication advanced from 2026-09-10 to 2026-09-14, all 190
  IDs in the current math.CO RSS feed are stored, and formerly missing
  `2609.13214` resolves through the public API. DOI discovery was deliberately
  skipped for this recovery run. The timestamped wrapper log records a clean
  completion, and no fetch-related process remains.
- The REST API lives under `/api/v1` with OpenAPI documentation.
- The optional MCP server lives under `mcp_server/` and calls the REST API.
- arXiv base IDs and revisions are now modeled separately by the fetcher.
- The complete unit suite passes (104 tests on 2026-08-22). Focused API/MCP
  Python files pass Ruff, the OpenAPI 3.1 document validates, and the MCP 2.x
  client discovers all five tools plus the review prompt.
- GitHub commit `5818238` contains the implementation and was deployed on
  2026-08-16.
- The authenticated logout control has been moved out of the wrapping icon row
  and placed beside the displayed user name. The authenticated-header regression
  test and complete unit suite pass. Commits `f37af87` and `ce65aa0` are pushed
  and deployed; the latter bumps the shared stylesheet URL to avoid stale browser
  caches.
- The paper-scout API extension adds inclusive `published_before`
  filtering, repeatable category parameters with any-category semantics, and
  echoed filter metadata on `/api/v1/papers`. The Python API client now encodes
  repeated query parameters correctly. This is read-only and needs no database
  migration.
- Commit `20b52b4` contains the paper-scout API extension. It was deployed on
  2026-08-22 with the repository SSH/SCP deploy script; no database migration
  or write was performed.
- A local cross-repository HTTP smoke test reached the new route, but the local
  MariaDB service was stopped and the route returned its expected 503 response.
  The database-backed filter SQL and Flask parameter handling are covered by
  the passing tests. The subsequent production postflight exercised the new
  filters end to end.

## Production migration

Applied `database/migrate_arxiv_identity.sql` on 2026-08-16 after a read-only
audit. The verified server-side backup is:

```text
backups/pre-rest-api-20260816T161157Z.sql.gz
sha256 ca01e59a7a6bd68bc4a2d772667d2649a3d07e52f92eb9c1fecf9132f786feea
```

The audit found 80,542 physical rows representing 80,421 logical papers. The
migration retained the newest revision's arXiv metadata, authors, and
categories; carried editorial metadata forward; and removed 121 redundant
revision rows. Postflight checks show:

- 80,421 paper rows and 80,421 distinct non-null base IDs;
- zero saved-list orphans;
- the unique base-ID and three cursor indexes are present;
- the existing homepage still returns HTTP 200.

## Live verification

- `/api/v1/`, `/status`, `/papers`, `/keywords`, and `/openapi.yaml` return 200.
- Cursor continuation returned a disjoint second page.
- Modern and actual legacy IDs (`math/0001175`) resolve through paper detail.
- REST search returned results in roughly 0.1 seconds in smoke tests.
- The MCP 2.x client called `get_status` and `list_recent_papers` successfully
  against the live REST API.
- The homepage and HTML search return 200, and the recent Passenger log has no
  traceback or error.
- After the header deployment, the homepage and `/api/v1/status` still return
  200, production serves `shared.css?v=3`, and the deployed authenticated
  template contains the new `site-session`/`site-logout-form` structure.
- After the paper-scout API deployment, the live OpenAPI document reports API
  version 1.1.0 and documents `published_before`. An exact one-day range for
  2026-08-01 returned only papers from that date; repeated `math.ZZ` and
  `math.CO` categories returned `math.CO` results and echoed both filters,
  confirming any-category semantics. A reversed range returned HTTP 400.
- The production homepage, status, paper-detail, and admin routes returned 200,
  and the recent Passenger log contained no traceback, exception, or error.

## Next step

Register or publish the repository-local MCP server in the desired agent
hosts, then tune the paper-scout ranking profile from real digests.

No assessment/write-back API exists yet; adding that requires an explicit
authentication and editorial-queue design.

## Live database resync, 2026-08-17

A fresh transactional production dump was downloaded and validated at
`/home/dev/.cache/arxiv.symmetricfunctions.com/backups/live-sync-20260817.sql.gz`.
It contains 18 tables, passes `gzip -t`, and has SHA-256 checksum
`0cf9925106095ef6b9e7a43fb5145aadcc9955edeb3035d4193fafbf629ac32c`.
The production preflight counts were 80,447 papers, 3 users, 180 user-list
rows, and 965 keywords.

The local import completed successfully on 2026-08-17 through the shared
MariaDB service.  Before the import, the previous local database was backed up
to
`/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-live-sync-20260817T122147Z.sql.gz`.
The backup passes `gzip -t` and has SHA-256 checksum
`0cda733d0ae6ff66659071f1a079cd7b4581da429ad88b9e3811342b81bd5ddb`.

Post-import validation found all 18 tables and matched the production counts
exactly: 80,447 papers, 3 users, 180 user-list rows, and 965 keywords.  The
local `arxiv_frontend` database is synchronized with the verified live dump.

## Local DOI queue triage, 2026-08-17

The author matcher now compares complete normalized name tokens as well as
surnames.  It handles reordered names, multiword surnames, initials, and one
added or omitted name part without treating a shared surname alone as an
identity match.  Regression tests cover examples taken from the pending queue.

The new `src/doi_triage.py` command is read-only by default.  It caches and
reports Semantic Scholar arXiv-to-DOI evidence, detects both assigned and
pending DOI conflicts, and can require a current Crossref metadata and
chronology check.  Its write modes recheck all conflicts inside the database
transaction and retain rejected candidates as an audit trail.

Three guarded passes were applied to the local database:

- 160 exact Semantic Scholar DOI agreements with strong metadata;
- 74 alternative DOIs independently linked by Semantic Scholar and confirmed
  against current Crossref metadata;
- 18 exact title-and-author matches confirmed directly against current
  Crossref metadata after the author-matcher fix.

In total, 252 papers received an automatically sourced DOI.  The pending queue
fell from 2,491 to 2,239.  Postflight validation found all 252 assignments,
zero duplicate assignments among the changed DOIs, zero remaining pending
candidates for the changed papers, and zero candidate orphans.  The complete
unit suite passes (76 tests).  Production was not changed.

The recovery checkpoints are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-triage-20260817T124907Z.sql.gz
sha256 846c84e8d032131838d35a0eac1f47d4642d9215051734cf5e745888584cb34a

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-replacements-20260817T125204Z.sql.gz
sha256 9b18ef96482dc651e4b729b4347b4da16d4317ab172e4493eb5863eb17ddb7ff

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-metadata-20260817T125523Z.sql.gz
sha256 a0471b4a08ff9db9a496e74137f6b1d8115d83b9059713eb6fb528349c32f3ac
```

The final read-only report is
`/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/final-pending-20260817.json`.
The remaining queue consists of 2,015 records without an independent DOI,
72 exact DOI links with weak metadata, 26 exact-link conflicts, 21 source
disagreements, 103 replacement records lacking sufficient Crossref support,
one replacement conflict, and one exact metadata mismatch.  These records were
left unchanged for slower review or stronger evidence.

### Continued DOI backlog reduction

The first matcher/triage batch is committed as `0f5426e`.  Subsequent guarded
local passes added registration-agency-neutral DOI metadata through DOI content
negotiation, ignored arXiv's own `10.48550/arXiv.*` preprint identifiers, used
stronger author-list coverage for independently linked records, and compared
stale DOI conflicts against the paper that already owns the DOI.  Those passes
assigned 100 more publication DOIs and rejected 585 stale conflicting
candidates without changing any existing DOI assignment.

Journal-reference validation now compares the arXiv reference with live DOI
year, volume, page/article number, and venue metadata.  It accepts changed
publication titles only when the bibliography and authors corroborate the DOI.
It also excludes repository-copy identifiers from publication DOI replacement
and recognizes the Journal of Integer Sequences as a DOI-less venue.  The
general matcher now handles extra middle initials and does not reject a valid
journal publication merely because it predates a later arXiv upload.

The final guarded local pass assigned another 42 DOIs: 35 corroborated by
journal references, four independently linked replacements, and three exact
external links exposed by the improved author matcher.  It also rejected one
additional stale conflict and marked three Journal of Integer Sequences papers
as `skipped` rather than forcing false DOIs.

Through the journal-reference pass, 394 papers received publication DOIs, 586
stale candidates were rejected, and three DOI-less papers were skipped.  The
pending queue fell from 2,491 to 1,508.  Postflight checks found all 42
assignments from the last pass, no duplicate assignments among their DOIs, no
pending candidates on processed papers, and the expected DOI-less statuses.
That round's read-only classification contains 1,375 unresolved records and
133 guarded review cases; it proposes no further automatic changes. Production
was not changed.

A final near-exact pass fixed Crossref date selection so that the publication
date closest to the arXiv year is used rather than always preferring print over
online publication.  It approved one additional live-confirmed DOI whose title
differed only by the article “the.”  The aggregate is therefore 395 DOI
assignments, 586 stale-candidate rejections, three DOI-less skips, and 1,507
pending candidates.  The final read-only classification has 1,374 unresolved
records and 133 guarded review cases and proposes no further automatic
changes.  The final complete suite passes (94 tests).

Additional recovery checkpoints are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-round2-20260817T131002Z.sql.gz
sha256 2641dbae09e4dcd46165eeaebf6bd53eff8275321002f2992a248ff15492c0bc

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-conflicts-20260817T131156Z.sql.gz
sha256 31c3e460323b39ac5f20fad9ae15cabf6e8b07fa1f6555f0d7c8238adcaeda37

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-exact-external-20260817T131617Z.sql.gz
sha256 6785a0028250ec71d445185f2ba2aa7b93d56278a760f68ac455f4ae4069c1cf

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-journal-20260817T134500Z.sql.gz
sha256 25f8b3b97ad0fd26bf113019f281b6dd6d5157f436d452dd1938d0c83d334eb2

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-doi-near-exact-20260817T133100Z.sql.gz
sha256 11378c6748b07eed572620e9987958d19aefd3e671078866f364a9dc986f1813
```

The applied reports are under
`/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/` as
`backlog-round2-applied.json`, `conflicts-applied.json`,
`exact-external-applied.json`, `journal-applied.json`, and
`near-exact-applied.json`.  The final read-only report is
`final-round4-pending.json`.  No paper/arXiv MCP server was configured
in this Docker Codex session, so the triage used the official HTTP APIs and
private local caches instead.

### Erroneous arXiv DOI correction

The arXiv metadata for `2607.14362v1`, “Measures and generalizations of dual
Littlewood identities,” supplies the unrelated DOI
`10.1007/s11401-026-0050-7`.  Live Crossref metadata identifies that DOI as a
Chinese Annals of Mathematics paper by Pengfa Xu, Naihuan Jing, and Honglian
Zhang.  The publisher record matching the title, all five authors, Forum of
Mathematics Sigma volume 14, and article e106 is
`10.1017/fms.2026.10256`.

The local paper now uses the publisher DOI with `doi_status='verified'`.  Its
candidate audit trail records the publisher DOI as approved and the erroneous
arXiv DOI as rejected.  `fetch_arxiv.py` now preserves a verified publisher
DOI when later arXiv metadata supplies a conflicting DOI.  A real local
`--arxiv-id 2607.14362` refresh confirmed that the correction survives while
the remaining metadata and tags update normally.  The complete suite passes
(95 tests).  Production was not changed.

Recovery checkpoint:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-arxiv-doi-correction-20260817T141106Z.sql.gz
sha256 a6c9708797b76a56b98958ddada0ab43cd4f0d0917d0652d36ede115ff2ea282
```

### Manual DOI backlog review, 2026-08-17

Three guarded manual-review batches were applied to the local database after
checking current Crossref/DOI-resolver metadata, arXiv comments and abstracts,
and publisher pages for ambiguous cases.  Together they resolved 170 pending
candidate rows and made 59 verified DOI assignments.  This is a net increase
of 58 DOI-bearing papers because one DOI supplied by arXiv was moved from the
wrong paper to its actual publication match.  The pending queue fell from
1,507 to 1,337, and the number of papers with a DOI rose from 40,708 to 40,766.
Production was not changed.

The review covered all previously guarded conflict, disagreement, replacement,
and live-metadata mismatch categories.  It selected full papers over extended
abstracts and withdrawn duplicates, final journal versions over conference
versions where appropriate, and actual articles over monograph-level DOIs.
It also rejected related sequels, corrigenda/errata offered for the original
paper, and DOIs belonging to supplements or appendices.  Where both records
were present locally, a publication DOI was moved from the supplement/appendix
candidate to the main arXiv paper.  The Novi Sad Journal of Mathematics article
`math/0609135` was confirmed as DOI-less rather than being forced to one of two
similarly titled articles.

One additional erroneous arXiv DOI was corrected: arXiv assigns
`10.1007/s11083-021-09585-0` to `2111.09588`, “Crowns as retracts,” but the
publisher record belongs to `2105.00711`, “A generalization of a theorem of
Erné.”  The DOI is now verified on the latter paper, and the former keeps a
rejected audit candidate.  `fetch_arxiv.py` now consults that rejected audit
trail so a later arXiv refresh cannot restore a known-bad DOI.  A real refresh
of `2111.09588` confirmed the safeguard.

The triage classifier now exposes strong-but-not-automatic matches as
`review_high_evidence`.  This intentionally remains a manual category because
corrigenda, appendices, and merged papers can score just as strongly as genuine
publication-title changes.  The final read-only report is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/final-manual-20260817.json
```

It contains 1,337 pending candidates: 85 `review_high_evidence` records and
1,252 ordinary unresolved records.  No other guarded review category remains.
Postflight checks found every one of the 59 selected DOIs on exactly one paper,
zero candidate orphans, and the expected 80,447-paper corpus.  The complete
suite passes (99 tests), `compileall` passes, and `git diff --check` is clean.

Recovery checkpoints for the manual batches are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch-20260817T150500Z.sql.gz
sha256 d2dac00a818f5d30be569d9f534755c1dd47160ea401f7f13d2cafd61b04b970

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch2-20260817T160000Z.sql.gz
sha256 861bc4abd4568f5939ccd8a89d65fbada1bfde1e267f7aa14331cb43c60025e9

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch3-20260817T161000Z.sql.gz
sha256 52d9745b399624991dcd94abd148f5c122b04d442e1876ce22380997e9a554f6
```

Five further guarded manual batches continued the same review.  Across all
eight manual batches, 532 pending rows have now been resolved and 366 verified
DOIs assigned.  The DOI-bearing-paper count rose by 365, from 40,708 to
41,073, because one DOI was moved from an incorrect paper to its true owner.
The pending queue is now 975, down from 1,507; a fresh read-only classification
places all 975 in the ordinary `unresolved` category.  Its report is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual8.json
```

The later batches caught several same-author false matches that title-only
scoring cannot safely decide: alternating runs versus alternating descents,
two versus three filled cells in signed magic rectangles, different pattern
classes, sequels, corrigenda, and later book chapters.  They also corrected
the APN preprint `2111.04197`: the queued IEEE DOI belongs to a different
solo-authored paper, while the verified publication DOI is
`10.5070/C65365555`.  The three parts of Nakanishi's *Cluster Algebras and
Scattering Diagrams* were not assigned the monograph-level DOI
`10.1142/E073`, since that identifier cannot uniquely identify any one of the
three arXiv records.  Duplicate candidate groups were resolved to the paper
whose title and abstract match the publisher record.

Production remains unchanged.  Per the user's direction, no new regression
tests were added or rerun for these database-only manual batches; each batch
was first rolled back as a guarded dry run, then committed with row-count,
unique-ownership, and DOI-count assertions.  The live database should be
backed up and updated only after the local pending queue reaches zero.

Additional recovery checkpoints are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch4-20260817T162000Z.sql.gz
sha256 ebc5dc833403a79e8f5a515e61515c576e47e25bb5bb12c1d6978c7125f1b529

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch5-20260817T170000Z.sql.gz
sha256 7c580330db622ac36284deef7537ced3558209d333797a4b377b8631c03c077d

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch6-20260817T171500Z.sql.gz
sha256 d0119d7ca8f11624ca1f4e7b3f173872678e1083e06c467e1b241996a9880233

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch7-20260817T174000Z.sql.gz
sha256 d8e1410c5780590b0d3b5ed6fc85479c3802906f5cccb525bf4387bb45400581

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch8-20260817T180500Z.sql.gz
sha256 e95c07073e1c8d86b5ffccf539498f77592bed3e7c6fdc20c42f6be3ec7e6526
```

A ninth guarded manual batch resolved another 125 pending candidate rows and
assigned 96 verified publication DOIs.  The pending queue fell from 975 to
850, and the DOI-bearing-paper count rose from 41,073 to 41,169.  The batch
was rolled back successfully as a dry run before being committed locally.
Postflight checks found all 96 selected DOIs approved on their intended
papers, all 29 explicit false candidates rejected, unique ownership for every
selected DOI, zero candidate orphans, and the unchanged 80,447-paper corpus.

This batch also resolved several competing-preprint groups.  The twisted-cubic
DOI was assigned to the later part whose abstract matches the journal article;
the moon-polyomino DOI was assigned to the preprint explicitly identified as
the updated version; and preliminary or separate records for the symmetric
design, conflict-free coloring, and centrosymmetric-involution papers were
rejected.  Other false positives included an SSRN repository copy, a FOCS
paper whose proceedings version names a different arXiv full version, and a
near-title Zagreb match that changed both the invariant and authorship.

The fresh read-only classification is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual9.json
```

All 850 remaining candidates are currently classified as `unresolved`.
Production remains unchanged, and no broad test suite was run for this
database-only batch.  The recovery checkpoint is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch9-20260817T192310Z.sql.gz
sha256 653c47b16c3d582c182d7de1d27cd98db0a2511b5696923a2e5ef1a0ded9f209
```

### Claude-assisted manual DOI batch

Six independent Claude reviewers were given ten of the strongest remaining
cases each, with read-only web search and no filesystem write tools.  Their
recommendations were reconciled locally against competing DOI candidates and
the existing policy for sequels, supplements, merged preprints, and repository
copies before any database change.

The guarded tenth batch assigned 48 verified DOIs and rejected 20 false or
competing candidates.  One exact owner (`1908.02384`) was restored from an
earlier score-based rejection, and the DOI for a graph-decomposition paper was
assigned to `2103.10808` instead of three related later preprints.  Merged
publications covering two separate arXiv parts were left without a unique DOI
owner, and a computations-only report was not treated as the journal article.

Three rejected false matches also exposed exact local papers that had no DOI
candidate row.  After a separate guarded dry run, their publication DOIs were
recorded directly with approved audit entries:

- `2307.03880`, “A matrix realization of spectral bounds”;
- `2303.02349`, “New Upper Bounds on the Size of Permutation Codes under
  Kendall tau-Metric”;
- `1811.11035`, “Finding perfect matchings in random regular graphs in linear
  time.”

In total this round added 51 verified publication DOIs.  The pending queue fell
from 850 to 783, and the DOI-bearing-paper count rose from 41,169 to 41,220.
Both write phases were rolled back successfully as guarded dry runs before
being committed locally.  Postflight checks found unique ownership for every
selected DOI, all intended audit statuses, zero candidate orphans, and the
unchanged 80,447-paper corpus.  All six Claude child processes exited normally.
Production remains unchanged, and no broad test suite was run for this
database-only round.

The fresh read-only classification is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual10.json
```

All 783 remaining candidates are currently classified as `unresolved`.  The
recovery checkpoint is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch10-20260817T194652Z.sql.gz
sha256 953b26dc0c52400a5f28ac0cb5699e151b2ba6d9a1c1b06a9d26b48d7b7bceba
```

An eleventh Claude-assisted batch used eight parallel ten-case reviewers plus
an independent second review of one initially uncertain publication-title
change.  After local reconciliation, the guarded batch assigned 62 verified
publication DOIs and rejected 19 false candidates.  Two rejected false matches
exposed exact local owners without candidate rows, so their DOIs were recorded
separately on `2303.04462` and `1901.07200`.  The pending queue fell from 783 to
702, and the DOI-bearing-paper count rose from 41,220 to 41,284.

The public `editor_note` field now explains eight non-binary cases from batches
ten and eleven: merged arXiv parts, a computations-only supporting report, a
companion paper, and two related but distinct cyclic-automorphism preprints.
Existing notes are preserved when these annotations are applied.  Both DOI
write phases and the note phase were rolled back successfully as guarded dry
runs before being committed locally.

Postflight checks found the intended candidate statuses, unique ownership for
the newly selected DOIs, zero candidate orphans, all eight notes present, and
the unchanged 80,447-paper corpus.  The fresh read-only classification is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual11.json
```

All 702 remaining candidates are classified as `unresolved`.  Production
remains unchanged, and no broad test suite was run for this database-only
round.  The recovery checkpoint is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch11-20260818T055152Z.sql.gz
sha256 0d28f5e8290e4e6d4683416831742336f217b77f3c028f2748da92030eb125e2
```

Another parallel group of eight Claude reviewers then checked the next 80
cases.  The guarded twelfth batch assigned 40 verified DOIs and rejected 40
false candidates.
Eight false matches exposed exact local owners without candidate rows; their
DOIs were separately recorded on `2303.17278`, `2309.04892`, `2307.06752`,
`2301.09833`, `2305.20012`, `2306.10523`, `2302.08938`, and `2401.13356`.
The pending queue fell from 702 to 622, and the DOI-bearing-paper count rose
from 41,284 to 41,332.

Forty concise public `editor_note` annotations record the genuinely
non-obvious relationships encountered in this wave, including retitled
publications, companion and sequel papers, translated publications, duplicate
submissions, a retracted earlier paper, an SSRN copy, and a journal extension
of conference work.  The Research Square DOI exposed during review was not
assigned because it is a repository-copy identifier rather than a publication
DOI.  Existing notes were preserved.

All three write phases were rolled back as guarded dry runs before being
committed locally.  Postflight checks found all intended statuses, unique
ownership of every newly selected DOI, zero candidate orphans, and the
unchanged 80,447-paper corpus.  All eight Claude processes exited normally.
Production remains unchanged, and no broad test suite was run.  The fresh
read-only report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual12.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch12-20260818T060500Z.sql.gz
sha256 7305f01dcfcbfbb64418a91f1e9c3315c6c9520f48e8545edeb347ab3df59cd5
```

The thirteenth guarded batch used another eight parallel reviewers plus two
focused Opus second opinions.  Reconciliation resolved 82 pending rows: 49
verified DOI assignments and 33 rejections.  This includes approving the
already-pending candidate on the original short Kronecker-coefficient paper
and rejecting the competing long version, as well as rejecting an additional
vertex-distinguishing candidate competing with the correct edge-distinguishing
paper.  Four rejected false matches exposed exact local owners without
candidate rows; their DOIs were recorded on `1804.00068`, `1905.02387`,
`1903.07346`, and `1904.07070`.

The queue fell from 622 to 540, while the DOI-bearing-paper count rose from
41,332 to 41,385.  Forty-four further public notes document retitlings,
conference/full-paper relationships, split and merged preprints, sequels,
corrections, and competing records.  In particular, the note on `2106.07808`
explains that the suggested journal DOI publishes a theorem removed from the
current arXiv version after a flawed proof, and links the correction DOI.

All three write phases passed guarded rollback runs before local commit.
Postflight checks found the intended statuses, unique ownership for every new
DOI, zero candidate orphans, and 80,447 papers.  All Claude processes exited
normally.  Production remains unchanged, and no broad test suite was run.  The
fresh report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual13.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch13-20260818T062000Z.sql.gz
sha256 fe74df3c34883cf24418b060cf05d4f001bb47bc694b7dc745eb84d80ff3df73
```

The fourteenth eight-reviewer wave resolved another 80 rows: 43 verified DOI
assignments and 37 rejections.  Two low-confidence conference publications
covering only strict subsets of broader arXiv reports were rejected, while an
arXiv record whose authors explicitly identify a “significantly improved
version” as their publication was approved with a clarifying note.  Four false
matches exposed exact local owners; their DOIs were recorded on `1812.04987`,
`1904.02265`, `1905.01921`, and `2412.07974`.

The queue fell from 540 to 460, and the DOI-bearing-paper count rose from
41,385 to 41,432.  Fifty-one new public notes explain correction records,
retitlings, translations, narrower conference subsets, surveys, sequels,
withdrawn drafts, and alternate publication titles.  The note on `1806.04457`
also records its correct COCOON DOI after rejecting the unrelated queued DOI.

All write phases passed rollback dry runs before local commit.  Postflight
checks found the intended statuses, unique ownership for each newly assigned
DOI, zero candidate orphans, and the unchanged 80,447-paper corpus.  All eight
Claude processes exited normally.  Production remains unchanged, and no broad
test suite was run.  The fresh report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual14.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch14-20260818T064000Z.sql.gz
sha256 b4acf68bea1e4877b096da34d60bcc88839d2261fee3f3ac5332eb86c7ff6703
```

The fifteenth wave used eight ten-case reviewers and two focused Opus second
opinions.  It resolved 81 pending rows: 51 reviewed assignments, 29 reviewed
rejections, and one additional pending true-owner candidate.  A previously
score-rejected candidate on the true skew-growth-paper owner was also restored.
The shared DOI for two merged directed-hypergraph parts was assigned to neither
individual record; both now carry explanatory notes.

The queue fell from 460 to 379, and the DOI-bearing-paper count rose from
41,432 to 41,485.  Thirty-five new public notes cover split and merged papers,
expanded or subset publications, thesis/chapter mismatches, competing APN and
skew-growth records, and the two-part shared DOI.  Guarded rollback and commit
runs completed successfully.  Postflight checks found unique ownership of the
two corrected DOIs, zero candidate orphans, and 80,447 papers.  Production
remains unchanged, and no broad test suite was run.  The report and checkpoint
are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual15.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch15-20260818T070000Z.sql.gz
sha256 505b869970da4abb874f482f6e3edb5edca59bc127daf18451927a2d1e390a5d
```

The completed portion of the sixteenth review wave resolved 31 more pending
rows before the Claude account reached its session limit: 19 verified DOI
assignments and 12 rejections.  One rejected false match exposed the exact
local owner `1301.4459`, where that DOI was recorded with an approved audit
row.  Sixteen public notes explain the non-obvious retitlings, companion
papers, survey and dissertation mismatches, and competing-owner relationships.
No decision was inferred from the 13 Claude jobs that stopped without output.

The queue fell from 379 to 348, while the DOI-bearing-paper count rose from
41,485 to 41,505.  Postflight checks found 80,447 papers, zero candidate
orphans, the intended candidate statuses, and the unique corrected owner.  The
fresh report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual16-partial.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch16-partial-20260818T071000Z.sql.gz
sha256 9cf682930c721fa64e220f7d7d64a6f332a9412a44f0ee747d4c0ab2d254e0df
```

Work then continued with two parallel read-only Codex reviewers, with all
database changes still reconciled and applied by the main worker.  The guarded
seventeenth batch resolved 30 rows: 13 approvals and 17 rejections.  A false
match to the authors' earlier `s=1,2,3,4` paper exposed the correct publication
DOI for `1511.04983`; that DOI was recorded separately with an approved audit
row.  Fourteen new public notes document translations, preliminary and
conference subsets, companion or sequel papers, a combined proceedings
article, and other cases where a binary status alone would be misleading.

The queue fell from 348 to 318, and the DOI-bearing-paper count rose from
41,505 to 41,519.  All three phases passed rollback dry runs before local
commit.  Postflight found 80,447 papers, zero candidate orphans, all 30 planned
rows resolved, and the corrected DOI on `1511.04983`.  Production remains
unchanged, and no broad test suite was run for these database-only batches.
The report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual17.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch17-20260818T065113Z.sql.gz
sha256 ec43786bef35538c553abfe919821918c5a29e6723a48096b6458d839a30b4d4
```

The eighteenth guarded batch resolved another 30 rows: 15 verified DOI
assignments and 15 rejections.  Two false candidates exposed the actual
publication DOIs for `1410.7287` and `1407.4533`; both were assigned directly
with approved audit rows after publisher verification.  Twenty-seven new
public notes preserve the useful context behind retitlings, translations,
conference subsets, follow-on papers, a proceedings article covering two
preprints, and the corrected DOI records.

The queue fell from 318 to 288, and the DOI-bearing-paper count rose from
41,519 to 41,536.  The candidate, corrected-DOI, and note phases all passed
rollback dry runs before local commit.  Postflight found all 30 planned rows
resolved, the two corrected DOI assignments in place, 80,447 papers, and zero
candidate orphans.  Production remains unchanged, and no broad tests were run.
The report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual18.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch18-20260818T065508Z.sql.gz
sha256 53bd888c50fd0b3930236349ea7d92b10a8a1f4c074a6e54f3cb9eace52d13bd
```

The nineteenth guarded batch resolved 30 further rows: 16 approvals and 14
rejections.  A false match between the algebraic and bijective random-matrix
papers exposed the correct Annals of Combinatorics DOI for `1311.7690`; it was
recorded directly with an approved audit row.  Public notes were appropriate
for all 30 papers because the wave was dominated by revised titles, conference
subsets, split manuscripts, companion code, changed author attribution, and
related-but-distinct publications.

The queue fell from 288 to 258, and the DOI-bearing-paper count rose from
41,536 to 41,553.  All write phases passed rollback dry runs before local
commit.  Postflight found all planned rows resolved, the corrected DOI in
place, 80,447 papers, and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.  The report and recovery checkpoint
are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual19.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch19-20260818T065829Z.sql.gz
sha256 f723df5f4c39769a4c94120767660de95408bab086b54da5d6f793f896bd33cd
```

The twentieth guarded batch resolved another 30 rows, split evenly between 15
approvals and 15 rejections.  Three false candidates exposed the actual
publication DOIs for `1301.7602`, `1212.0177`, and `1211.1899`; all three were
assigned directly with approved audit rows.  Public notes on all 30 records
capture subset papers, conference/full-version relationships, retitlings,
later replacements, and related but distinct works.

The queue fell from 258 to 228, and the DOI-bearing-paper count rose from
41,553 to 41,571.  All phases passed rollback dry runs before local commit.
Postflight found all planned rows resolved, all three corrected DOI assignments
in place, 80,447 papers, and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.  The report and recovery checkpoint
are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual20.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch20-20260818T070308Z.sql.gz
sha256 1ddd19db83d3306e078d809f01497391c1ffe88c7caf9d091fa8f0817bb47bb7
```

The twenty-first guarded batch resolved 20 further rows: seven approvals and
13 rejections.  It also recovered the final Algorithmica DOI for `1208.5345`
and reassigned a repeated false candidate to the exact simple-cycle paper
`1205.0128`.  Twenty public notes explain a withdrawn successor, two-preprint
mergers, preliminary and extended versions, DOI-less journal appearances,
retitlings, and the corrected owner.

The queue fell from 228 to 208, and the DOI-bearing-paper count rose from
41,571 to 41,580.  Each phase passed a rollback dry run before its local
commit.  Postflight found all 20 planned rows resolved, both recovered DOI
assignments in place, 80,447 papers, and zero candidate orphans.  Production
remains unchanged, and no broad tests were run.  The report and recovery
checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual21.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch21-20260818T070614Z.sql.gz
sha256 8327cb39b3b19a793eafecf72d0266d01c5f08e57a9248bd371137a721608c0e
```

The twenty-second guarded batch resolved 20 more rows: 12 approvals and eight
rejections.  Twenty public notes document expanded or shortened publications,
changed titles, a withdrawn erroneous preprint whose article nevertheless
appeared, two publications combining pairs of preprints, and several DOI-less
journal appearances.

The queue fell from 208 to 188, and the DOI-bearing-paper count rose from
41,580 to 41,592.  Both write phases passed rollback dry runs before local
commit.  Postflight found all 20 planned rows resolved, 80,447 papers, and zero
candidate orphans.  Production remains unchanged, and no broad tests were run.
The report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual22.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch22-20260818T071015Z.sql.gz
sha256 1e3b9dd7d0837e9864610bd1b7cc1527ce1c404d3087efa07890dd6a031f537c
```

The twenty-third guarded batch resolved 30 further rows: 15 approvals and 15
rejections.  A narrow ISIT candidate exposed the full 2019 journal DOI for
`1012.5224`, which was recorded directly with an approved audit row.  Twenty-
nine public notes capture translations and retitlings, conference or handbook
versions, supporting-information records, later generalizations, merged
preprints, and DOI-less journal appearances.

The queue fell from 188 to 158, and the DOI-bearing-paper count rose from
41,592 to 41,608.  All three phases passed rollback dry runs before local
commit.  Postflight found all planned rows resolved, the corrected DOI in
place, 80,447 papers, and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.  The report and recovery checkpoint
are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual23.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch23-20260818T071419Z.sql.gz
sha256 630ea34c0344fe7dbacf8a9348ad620db930f3b46e662b1b36996173dcbc91f1
```

The twenty-fourth guarded batch resolved 20 reviewed rows: four approvals and
16 rejections.  One rejection exposed a pending candidate on the exact local
Eulerian-spline paper `0808.2349`; that candidate was independently promoted,
so the round resolved 21 queue rows and added five DOIs in total.  Twenty-one
public notes explain partial publications, thesis and supplement records,
merged preprints, related same-author papers, DOI-less venues, and the corrected
owner.

The queue fell from 158 to 137, and the DOI-bearing-paper count rose from
41,608 to 41,613.  Each successful write phase passed a rollback dry run before
local commit.  The original exact-owner helper conservatively refused to act
because the target already had its own pending candidate; no change was made by
that failed attempt, and the target candidate was then approved through a
guarded exact-owner transaction.  Postflight found all 21 rows resolved,
80,447 papers, and zero candidate orphans.  Production remains unchanged, and
no broad tests were run.  The report and recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual24.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch24-20260818T071947Z.sql.gz
sha256 1263ff008213bc1886064e0a2d6ec5842ae019211cc9ac6918d45e5b83adb598
```

The twenty-fifth guarded batch resolved 20 rows: nine approvals and 11
rejections.  Nineteen public notes record retitlings, partial or expanded
versions, and related but distinct publications.  The queue fell from 137 to
117, and the DOI-bearing-paper count rose from 41,613 to 41,622.  Rollback dry
runs passed before the local commits; postflight found 80,447 papers and zero
candidate orphans.  Production remains unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual25.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch25-20260818T072420Z.sql.gz
sha256 d38e0daa7428ba47c9cad533d10d3bac3cca56ddcd2aa7287c39d5dd145f581c
```

The twenty-sixth guarded batch resolved 10 rows: four approvals and six
rejections, with nine public notes.  The queue fell from 117 to 107, and the
DOI-bearing-paper count rose from 41,622 to 41,626.  Rollback dry runs passed;
postflight found 80,447 papers and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual26.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch26-20260818T072649Z.sql.gz
sha256 5fdbc7e55b39a861661f2c058c26b25e9af3640c79a7d0bd326714582520aea9
```

The twenty-seventh guarded batch resolved 10 rows: six approvals and four
rejections, with 10 public notes.  The first note dry run stopped on two
mistyped arXiv base IDs and rolled back without changing data; after correcting
the keys, both rollback dry runs and local commits succeeded.  The queue fell
from 107 to 97, and the DOI-bearing-paper count rose from 41,626 to 41,632.
Postflight found 80,447 papers and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual27.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch27-20260818T072852Z.sql.gz
sha256 39dce5139d3490e265d285118d85566809c7cc00225a61517b5175283a38cfe6
```

The twenty-eighth guarded batch resolved 20 rows: eight approvals and 12
rejections, with public notes on all 20 records.  The queue fell from 97 to 77,
and the DOI-bearing-paper count rose from 41,632 to 41,640.  Rollback dry runs
passed; postflight found 80,447 papers and zero candidate orphans.  Production
remains unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual28.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch28-20260818T073044Z.sql.gz
sha256 ffa15968d0619deb092517f14706ab4b939700c569ec5bfb26b368a0f90a7e14
```

The twenty-ninth guarded batch resolved 10 rows: eight approvals and two
rejections, with public notes on all 10 records.  The queue fell from 77 to 67,
and the DOI-bearing-paper count rose from 41,640 to 41,648.  Rollback dry runs
passed; postflight found 80,447 papers and zero candidate orphans.  Production
remains unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual29.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch29-20260818T073353Z.sql.gz
sha256 aa1ae8f6f1d9d18f59ef18d5ebd3fa83c62487995df9d64445082201880d233c
```

The thirtieth guarded batch resolved 20 rows: seven approvals and 13
rejections.  Public notes on all 20 records explain conference precursors,
later restricted results, revised titles, expanded publications, and related
same-author papers.  The queue fell from 67 to 47, and the DOI-bearing-paper
count rose from 41,648 to 41,655.  Both write phases passed rollback dry runs
before local commit.  Postflight found 80,447 papers, 476 papers with public
editor notes, and zero candidate orphans.  Production remains unchanged, and
no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual30.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch30-20260818T074500Z.sql.gz
sha256 f22d4de0030f24d264f641337fed942f442e6a60474354ffeee248fa7229d0af
```

The thirty-first guarded batch resolved 20 rows: 13 approvals and seven
rejections.  Two rejected suggestions exposed the correct full-article DOIs
for `math/0311037` and `math/0308045`; both corrected DOIs were recorded with
approved audit rows.  Public notes on all 20 records explain preliminary and
subset publications, expanded manuscripts, title changes, an erratum DOI, and
the two corrected assignments.

The queue fell from 47 to 27, and the DOI-bearing-paper count rose from 41,655
to 41,670.  All three write phases passed rollback dry runs before local
commit.  Postflight verified both corrected owners, 80,447 papers, 496 papers
with public editor notes, and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual31.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch31-20260818T074100Z.sql.gz
sha256 213210da11d459b4770f9d3c21c531f3829fca0402bba595692d36fdaa6c4262
```

The thirty-second guarded batch resolved 17 rows: 11 approvals and six
rejections.  One false candidate exposed the correct DOI for the 2000
Cambridge article `math/0204222`, which was recorded with an approved audit
row.  Public notes on all 17 records explain superseded manuscripts, expanded
versions, translated publications, title changes, distinct same-author work,
and the corrected assignment.

The queue fell from 27 to 10, and the DOI-bearing-paper count rose from 41,670
to 41,682.  All three write phases passed rollback dry runs before local
commit.  Postflight verified the corrected owner, 80,447 papers, 513 papers
with public editor notes, and zero candidate orphans.  Production remains
unchanged, and no broad tests were run.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual32.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch32-20260818T075100Z.sql.gz
sha256 62a96b58dab3c18f0bf3bb7eb32688d228ae391dbf2af9f193025f8fb6724a51
```

The thirty-third and final guarded batch resolved the remaining 10 rows: six
approvals and four rejections.  Ten public notes distinguish full reports from
conference subsets, a withdrawn manuscript from its short precursor, and
closely related same-author papers.  The queue fell from 10 to zero, and the
DOI-bearing-paper count rose from 41,682 to 41,688.  Both write phases passed
rollback dry runs before local commit.

The final read-only report examined zero pending candidates.  Postflight found
80,447 papers, three users, 180 user-list rows, 965 keywords, 41,688 papers
with DOIs, 523 papers with public editor notes, and zero candidate orphans.
Production remains unchanged, and no broad tests were run.  The final report
and last pre-write recovery checkpoint are:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/doi-triage/post-manual-final.json

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-manual-doi-batch33-final-20260818T075000Z.sql.gz
sha256 c8bbdd35aa04b4cdd12216bdf294a96b7025773743734b7c2e17a9bb7591883f
```

The next operation is a separate production database update.  Before that
operation, take and verify a fresh recoverable production backup, then transfer
the reviewed local database changes with production-specific safeguards.  Do
not infer authorization to perform that upload merely from this completed
local triage pass.

A separate read-only pre-production check found 207 normalized DOI values used
by more than one paper row.  Some appear to be intentional combined
publications (one article covering several arXiv records), while at least one
value is suspiciously prefix-only (`10.5802/alco`).  The queue work did not
alter these established DOI assignments.  Audit and classify these shared
values before the production update instead of applying a blanket uniqueness
rewrite, since legitimate multi-preprint publications must be preserved.

### Shared DOI audit, 2026-08-18

The read-only audit of all 207 shared normalized DOI values is complete.  A
first-pass agent review covered every group.  A disjoint second pass then
checked all 100 high-risk groups: every proposed legitimate share, every
proposed removal currently marked `verified`, the malformed DOI, and all
lower-confidence decisions.  The two passes agreed exactly on 84 of those 100
groups.  Sixteen disagreements were adjudicated using publisher records,
arXiv metadata, and the same strict paper-level policy used for the completed
candidate queue: a separately citable conference abstract, announcement, or
earlier subset does not inherit the full journal article's DOI merely because
the later work extends it.  Explicit duplicate, merger, replacement, and
genuinely superseding-manuscript cases remain shared.

The final classification is 37 intentional shared assignments, 169
one-owner collisions, and one malformed journal-level DOI (`10.5802/alco`).
Correcting the findings would remove or replace 178 paper-level DOI
assignments: 109 currently marked `auto`, 46 marked `verified`, and 23 sourced
from arXiv.  Review evidence mentions recoverable replacement DOI values in 42
groups, including the three article DOIs hidden by `10.5802/alco`.  This audit
did not mutate the database.  Post-audit read-only counts remain 80,447 papers,
41,688 DOI-bearing papers, zero pending DOI candidates, and 523 public notes.

The complete per-group decisions, evidence links, cross-check comparison, and
reproducible audit inputs are outside the repository at:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/shared-doi-audit/final-audit.json
sha256 0fcc1a6b73f19e5a0c6bc9355850cd49432732e5ebf599376f3a512b62309e79

/home/dev/.cache/arxiv.symmetricfunctions.com/shared-doi-audit/final-audit.md
sha256 ceaf80752482c794c9e072083c1944d21673b7595a89e53562f55412b093df57

/home/dev/.cache/arxiv.symmetricfunctions.com/shared-doi-audit/crosscheck-comparison.json
```

Before the production database update, apply this audit as a separate guarded
local correction pass with a fresh recoverable local backup, public notes for
non-obvious relationships, and rollback dry runs.  Recheck the 42 suggested
replacement DOI values as structured paper-to-DOI assignments rather than
extracting them mechanically from review prose.  Production remains
unchanged, and this audit does not itself authorize that later upload.

### Shared DOI corrections applied locally, 2026-08-18

The reviewed shared-DOI corrections have now been applied to the local
`arxiv_frontend` database only.  A fresh recoverable local backup was taken and
verified before any writes.  Forty-five paper rows received verified
replacement DOIs, 134 wrong DOI assignments were cleared, and 258 public notes
were added for intentional shares, withdrawn manuscripts, conference or FPSAC
precursors, announcements, split manuscripts, combined publications,
corrigenda/addenda, and other non-obvious relationships.  The old wrong DOI is
also recorded as a rejected candidate on every cleared or replaced row, while
each replacement DOI has an approved audit row.

Registry and local-owner preflight exposed three cases needing special
handling.  The Algorithmica article under DOI
`10.1007/s00453-022-00956-6` combines arXiv:1910.00863 and arXiv:2009.06720,
and the SIAM article under DOI `10.1137/140986980` combines arXiv:1407.8336
and arXiv:1407.7604; both DOI values are therefore intentionally shared, with
notes on both records.  DOI `10.5802/alco.135` was moved from the separately
published FPSAC extended abstract arXiv:2003.12661 to the full Algebraic
Combinatorics article arXiv:1910.02233, with an explanatory DOI-less note on
the abstract.  The first rollback run also caught an expected-count error that
omitted the already reviewed two-record share under
`10.1016/j.jsc.2008.08.002`; it rolled back without changes.  After correcting
the invariant and adding notes to those two records, the complete rollback run
and the identical commit both passed.

Postflight verified 80,447 papers, three users, 180 user-list rows, 965
keywords, 41,554 DOI-bearing papers, 781 papers with public notes, zero pending
DOI candidates, and zero candidate orphans.  Exactly 41 normalized DOI values
remain shared, and their complete owner sets equal the reviewed intentional
set.  The malformed journal-level value `10.5802/alco` has no remaining owner.
The homepage cache was marked dirty for rebuilding.  Production was not
queried or changed.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-shared-doi-corrections-20260818T093052Z.sql.gz
sha256 badcb36c1923452f908b791d4e39647fede869f96919c8bbd7c22f705fb8bc37

/home/dev/.cache/arxiv.symmetricfunctions.com/shared-doi-audit/correction-plan.json
sha256 d43a5c8c0a51021dfbabe553d032c2bf931f8f8a8298e8823a477cfec6aa97bc

/home/dev/.cache/arxiv.symmetricfunctions.com/shared-doi-audit/apply-committed.json
sha256 316e8d19ef325920e358009f7c3ede7c4ef750b4200cf21ce45ba44a51b812af

/home/dev/.cache/arxiv.symmetricfunctions.com/shared-doi-audit/postflight.json
sha256 0f8ecc2869a0bbf2ebd2fb33309dd9216188b953de2ce72b007179a6d72ea042
```

`src/doi_lookup.py` now excludes DOI values previously rejected for a paper
before scoring Crossref results.  This prevents a later automatic recheck from
silently re-approving these audited false matches while still allowing a
different candidate DOI to be considered.  The focused rejection-filter test
passes; no broad test suite was run.

The local DOI state is ready for the later production-table transfer.  Before
that separate operation, take and verify a fresh production backup and use the
production-specific merge safeguards.  This local correction pass does not
itself authorize a production write.

### Reviewed DOI state deployed to production, 2026-08-18

The complete reviewed DOI state has now been merged into production without
replacing tables or losing the 73 papers fetched after the local database was
synchronized.  Production had 80,520 papers at preflight, compared with the
80,447 reviewed local papers.  Its DOI-review state was still the untouched
pre-review state: 40,313 DOI-bearing papers, 2,491 pending candidates, and
three public editor notes.

A fresh consistent production dump was created on the server, verified there,
downloaded, and verified again locally before any write:

```text
~/domains/arxiv.symmetricfunctions.com/backups/pre-doi-merge-20260818T104653Z.sql.gz
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/pre-doi-merge-20260818T104653Z.sql.gz
size 30708326 bytes
sha256 0eb622c9e85d117d46abec279b661cee5d00ac986795d41392ef2dc79c358b0e
```

`database/push_local_doi_state.py` now provides the reusable production merge
workflow.  Its default mode is read-only and writes a checksummed JSON plan.
It connects through an SSH tunnel, maps papers by stable `arxiv_base_id`,
preserves production-only papers and candidates, updates only DOI/publication
review fields and candidate audit rows, preserves each paper's `updated_at`,
locks and rechecks every target, marks the homepage cache dirty, and aborts on
any precondition or postflight mismatch.  The same saved plan supports a full
rollback test and the final commit.  It also refuses to run the write modes if
the recorded backup or local desired state has changed.

The final plan contained 1,920 paper updates, 251 candidate inserts, and 2,640
candidate updates.  It preserved all 73 newer production papers and no
production-only candidate row needed reconciliation.  Its internal plan hash
is `aace4011a13dfbf9cda96202b479fa7225624b2fdaee458ef7f5e11c00437183`;
the serialized plan file hash is
`4a79595df57ac14ac5c3ac757c220853d47cd54456e28613751355bc69d4c6b8`.
The full transaction first passed its rollback test and independently returned
to the exact pre-test summary.  The identical plan was then committed.

Before the database commit, the production source was deployed so the
rejected-candidate filter and verified-publisher-DOI preservation safeguards
are active for the six-hour update cron.  The deployed matcher, title matcher,
arXiv fetcher, and cron wrapper matched their local source checksums; the
homepage and API returned HTTP 200 after deployment.

Independent postflight opened a fresh production connection and generated a
zero-change comparison plan against the reviewed local database.  Production
now has 80,520 papers, three users, 180 user-list rows, 965 keywords, 41,554
DOI-bearing papers, 781 papers with public editor notes, zero pending DOI
candidates, zero candidate orphans, and exactly 41 normalized shared DOI
values.  The malformed journal-level value `10.5802/alco` has zero owners.
The 73 newer production papers remain present, and the public homepage,
`/api/v1/status`, and its reported 80,520-paper count all passed smoke tests.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/production-doi-merge/plan-20260818T104653Z.rollback.json
sha256 bd14d43aca8cbf4484a35b334428ec91c279ac858406849764f14cadbc91eab8

/home/dev/.cache/arxiv.symmetricfunctions.com/production-doi-merge/plan-20260818T104653Z.applied.json
sha256 5a4dbd55dae44f28ef31beb1afbf0f860870e7a4971977e1163d1e8c21b5f656

/home/dev/.cache/arxiv.symmetricfunctions.com/production-doi-merge/postflight-20260818T104653Z.json
sha256 48671bc7026671d43b8a4b3f6c80b1173e7d37cf9593774df3f3b592de1122aa
```

### Keyword, tag, and backlog comparison, 2026-08-18

A read-only comparison of the auxiliary tables found no local keyword or tag
state waiting to be uploaded.  The curated `keywords` (965 rows),
`keyword_aliases` (42), legacy `tags` (15), empty `paper_tags`,
`ignored_candidates` (4,996), and `math_words` (3,385) tables have identical
content in local and production.  The `keywords.csv` candidate backlog is
also byte-for-byte identical (48,802 rows; SHA-256
`47dfdf31ee0a64d2ce95efff4169c6c84757f2c2288feb8f57427838e9b43624`).
User keyword watches, user categories, and user lists have the same counts as
well.

`paper_keywords` is a production superset by 229 rows, all belonging to the
73 papers fetched after the local snapshot; there are no local-only keyword
links to overwrite production.  `paper_categories` is likewise ahead in
production for the new papers (119 rows), with one local-only old row:
`2111.09588` → `math.CO`.  The production paper still has
`primary_category='math.CO'` but currently has no junction-row category.  This
single discrepancy was left untouched because it may reflect an arXiv refresh
with an empty category list rather than a safe local-to-production backlog
transfer.  It should be checked separately if category completeness matters.

The stable exports used for this comparison are under
`/home/dev/.cache/arxiv.symmetricfunctions.com/table-audit/`.  No keyword,
tag, or user-table production write was performed.

### Local keyword candidate triage, batch 1, 2026-08-18

The first high-frequency unreviewed keyword batch was classified locally.  The
conservative decisions promote 25 specialized topics to `keywords`, classify
16 generic mathematical terms as `math_words`, classify 35 prose fragments,
author names, and non-topic noise as `ignored_candidates`, and add one alias:
`skew diagram` → `skew young diagram`.  The local totals are now 990 curated
keywords, 43 aliases, 3,401 math words, and 5,031 ignored phrases.

The local automatic tagger was then run over all 80,447 papers.  It produced
254,420 `paper_keywords` links, including links for every promoted topic.  No
production database write was made; production remains at its previously
verified keyword state.

Recovery and reproducibility artifacts:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-keyword-triage-20260818T133801Z.sql.gz
sha256 aee3bf57e32e134d2567c4174fb25de17a0a166ed2212e32d942282e45ba893c

/home/dev/.cache/arxiv.symmetricfunctions.com/keyword-triage/batch1-plan.json
sha256 b3cd0153a95958410386729f713fc30a4e204d2b33f1ccd4af6672541657d47f
```

The remaining 39,458 unreviewed CSV phrases were deliberately left unchanged
for subsequent batches.  The next useful pass should review the next
frequency tier and continue to leave ambiguous phrases out of the curated
keyword table.

### Local keyword candidate triage, agent batch 2, 2026-08-18

Three read-only review agents and the main worker classified the next candidate
sets.  Their recommendation files were checked before any database write:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/keyword-triage/agent-a.json
sha256 5df198e99a2fecc920bd7781b7887a049ef620eef2826da891caad3b0ed58435

/home/dev/.cache/arxiv.symmetricfunctions.com/keyword-triage/agent-b.json
sha256 82b1f2aee83762a86503c2cc1594fe0e2fc61c5e3eba3b58d6e75a27905a3257

/home/dev/.cache/arxiv.symmetricfunctions.com/keyword-triage/agent-c.json
sha256 90ddccfe0512a95f15e4a3a4431bc1b8dfbfa45161fc3c4427ab304e9b367dc2

/home/dev/.cache/arxiv.symmetricfunctions.com/keyword-triage/agent-root.json
sha256 5e2aaf1c0902b05336b1726c12d71f5dfff4111958e7c63e02bbaf24a1c6919a
```

The agent filters were not completely identical, so 317 unique phrases were
available after merging.  Fifteen overlapping recommendations disagreed.  The
merged plan records each conflict and uses the more conservative explicit
raw-position decision (precedence: root, C, B, A).  The resulting local batch
added 120 keywords, 15 aliases, 68 `math_words`, and 114 ignored candidates.
No production database write was made.

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/keyword-triage/batch2-merged.json
sha256 d2958000c721000be3ad3786937c3ba27defd2970049f8f0f36fab5adda52d5d

/home/dev/.cache/arxiv.symmetricfunctions.com/backups/local-pre-keyword-triage-batch2-20260818T135221Z.sql.gz
sha256 895f91c9cb54d4a54d9956cdc51478b3a3c57cd5cd9b1495bd47d94424be2d7d
```

After the transaction, local totals are 1,110 keywords, 58 aliases, 3,469
math words, and 5,145 ignored candidates.  The automatic tagger was rerun for
all 80,447 papers and produced 258,469 automatic `paper_keywords` links.  The
remaining unreviewed CSV backlog is 39,141 phrases; its next entry is
`leftmost`.  The local database is therefore ahead of production for these
keyword tables and must be reviewed before any future guarded production
migration.

### Production keyword sync, 2026-08-18

The reviewed local keyword state has now been merged into the live database.
Before the write, a fresh production dump was made on the server, downloaded,
and checksummed locally:

```text
~/domains/arxiv.symmetricfunctions.com/backups/pre-keyword-sync-20260818T135729Z.sql.gz
/home/dev/.cache/arxiv.symmetricfunctions.com/backups/pre-keyword-sync-20260818T135729Z.sql.gz
sha256 d4d131bc4fefc192a2465143d2fd530da403a97a3ef58af53b2e112fc6250e6d
size 30992582 bytes
```

The guarded transaction upserted the local `keywords`, `keyword_aliases`,
`math_words`, and `ignored_candidates` state.  It replaced only automatic
`paper_keywords` links for papers present in the reviewed local snapshot;
production-only papers and non-automatic links were preserved.  The saved
plan is:

```text
/home/dev/.cache/arxiv.symmetricfunctions.com/production-keyword-sync/plan-20260818T135951Z.json
sha256 e79495323584977fcf30a93f0a724dd4329575df7f9dc98e0cb9785e08fd44e4
```

Production changed from 965 keywords, 42 aliases, 3,385 math words, 4,996
ignored candidates, and 253,719 automatic paper-keyword links to 1,110, 58,
3,469, 5,145, and 258,698 respectively.  The additional 229 automatic links
belong to the 73 papers fetched only in production.  An independent comparison
joined links by stable arXiv identifier and keyword phrase: the 258,469 local
links match production exactly on all shared papers, with no normalized
difference.  The homepage cache was marked dirty, and the homepage plus
`/api/v1/status` both returned HTTP 200 after the sync.
