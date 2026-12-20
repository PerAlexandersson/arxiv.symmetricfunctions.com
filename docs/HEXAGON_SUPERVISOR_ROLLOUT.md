# Hexagon math.CO — production rollout for the host supervisor

Prepared 2026-12-20 by the Claude worker in Docker.
Per authorized the rollout on 2026-12-18: migration, deploy, first fetch and
cron.

## Why a supervisor is needed

Docker's `/ssh-agent` socket refuses connections, so SSH from Docker to
`symmetricf@ns12.inleed.net:2020` fails with `publickey`. There is no
constrained deploy bridge for arxiv.symmetricfunctions.com; the
`symmetricfunctions-deploy` bridge is for the other site. Run everything
below from the host checkout
`/home/paxinum/Dropbox/webpages/arxiv.symmetricfunctions.com`, with the host
SSH agent. Alternatively, restore the Docker agent mount and hand the work
back to the worker.

Never print `.env`, `.env.production` or DB passwords. The remote commands
below read them only through `. ~/domains/.../.env` inside the remote shell.

## 0. Preconditions (local)

```bash
cd /home/paxinum/Dropbox/webpages/arxiv.symmetricfunctions.com
git status --short          # must be empty
git log -1 --oneline        # the "Hexagon second review" commit or later on main
python3 -m unittest discover -s tests   # 259 tests, OK (4 skipped)
./check_js_syntax.sh
```

Be aware that the deploy ships **all of `main`**. Besides the Hexagon commits,
it ships one runtime commit not yet on production:

- `4a63699` — TeX residue cleaning of author names at ingestion. It also adds
  `src/clean_author_names.py`.
- Deploying that code is fine. Do **not** run `clean_author_names.py --apply`:
  it still awaits Per's separate go.

The deploy must also avoid the arXiv cron, which runs at 06:30 server time
Tuesday through Saturday and takes `~/.cache/arxiv-cron/` locks.

## 1. Preflight (remote, read-only)

```bash
ssh -p 2020 symmetricf@ns12.inleed.net 'echo ok; crontab -l; ls ~/logs | head; pgrep -af "fetch_arxiv|cron_update|fetch_hexagon" || echo idle'
```

Save the `crontab -l` output in the backup directory from step 2. Confirm that
`~/logs` exists; if it does not, `mkdir -p ~/logs`.

## 2. Backup (remote)

Follow the earlier pattern, e.g. `pre-doi-review-20261008T080327Z`:

```bash
ssh -p 2020 symmetricf@ns12.inleed.net '
  set -eu; umask 077
  TS=$(date -u +%Y%m%dT%H%M%SZ); B=~/domains/arxiv.symmetricfunctions.com/backups/pre-hexagon-$TS
  mkdir -p "$B"; cd ~/domains/arxiv.symmetricfunctions.com
  tar --exclude=.env -czf "$B/code-config.tar.gz" src public_html passenger_wsgi.py requirements.txt cron_update.sh
  crontab -l > "$B/crontab.txt"
  set -a; . ./.env; set +a
  MYSQL_PWD="$DB_PASSWORD" mysqldump --single-transaction --host="${DB_HOST:-localhost}" \
    --user="$DB_USER" "$DB_NAME" | gzip > "$B/database.sql.gz"
  gzip -t "$B/database.sql.gz" && ls -l "$B" && echo "$B"'
```

Record the backup path in HANDOFF.md.

## 3. Migration (remote, additive)

`database/migrate_hexagon_works.sql` only creates `hexagon_works` and
`hexagon_fetch_state`, with `IF NOT EXISTS`. It does not touch existing tables.

```bash
scp -P 2020 database/migrate_hexagon_works.sql \
  symmetricf@ns12.inleed.net:domains/arxiv.symmetricfunctions.com/tmp/
ssh -p 2020 symmetricf@ns12.inleed.net '
  set -eu; cd ~/domains/arxiv.symmetricfunctions.com; set -a; . ./.env; set +a
  q() { MYSQL_PWD="$DB_PASSWORD" mariadb --host="${DB_HOST:-localhost}" --user="$DB_USER" \
        --database="$DB_NAME" --batch --skip-column-names "$@"; }
  q -e "SELECT COUNT(*) FROM papers"
  q < tmp/migrate_hexagon_works.sql
  q -e "SHOW TABLES LIKE \"hexagon%\"; SELECT COUNT(*) FROM papers"
  rm tmp/migrate_hexagon_works.sql'
```

Expected: both tables listed, and the `papers` count unchanged.

## 4. Deploy

```bash
./sync_to_prod.sh
```

This is code and config only. It restarts Passenger and refreshes the SymCat
labels.

## 5. Post-deploy checks

```bash
ssh -p 2020 symmetricf@ns12.inleed.net '
  cd ~/domains/arxiv.symmetricfunctions.com/src
  for py in ~/virtualenv/domains/arxiv.symmetricfunctions.com/3.9/bin/python3 \
            ~/virtualenv/domains/arxiv.symmetricfunctions.com/3.11/bin/python3; do
    $py -m py_compile hexagon_feed.py fetch_hexagon.py hexagon_views.py && echo "$py compiles"
  done
  ~/virtualenv/domains/arxiv.symmetricfunctions.com/3.9/bin/python3 fetch_hexagon.py --recent --days 1 --dry-run | tail -3'
for p in / /hexagon /api/v1/status "/static/pages.css?v=4"; do
  curl -s -o /dev/null -w "%{http_code} $p\n" "https://arxiv.symmetricfunctions.com$p"; done
```

Expected:
- Both Pythons compile the files. **Python 3.9 has not been executed anywhere
  yet**: the code was only parsed with `feature_version=(3,9)`. The dry run is
  the first real 3.9 execution.
- The dry run ends with `Dry run: N valid works; database not touched.`
- All four URLs return 200. `/hexagon` says "No Hexagon works have been fetched
  yet."
- The live `pages.css` SHA-256 matches the local `src/static/pages.css`.

## 6. First fetch (the full-history top-up)

With no checkpoint, `--recent` walks the whole math.CO listing. That is the
top-up of older submissions: 1,810 works on 2026-12-20, about 37 pages at
1.5 s per page, so roughly a minute. The page budget grows to the API's
`page.total`, and the run fails (exit 2, checkpoint not set) if it sees fewer
works than that total.

```bash
ssh -p 2020 symmetricf@ns12.inleed.net '
  cd ~/domains/arxiv.symmetricfunctions.com/src
  ~/virtualenv/domains/arxiv.symmetricfunctions.com/3.9/bin/python3 fetch_hexagon.py --recent \
    >> ~/logs/hexagon-update.log 2>&1; echo "exit=$?"
  grep -v "^  Inserted\|^  Updated" ~/logs/hexagon-update.log | tail -6'
```

Expected:
- exit 0.
- `Hexagon API returned ~1850 works in ~38 pages`.
- `0 errors`.
- `Checkpoint advanced to <today> UTC`.
- `RSS coverage: all 50 announced works are stored`.

What each other exit code means:
- **Exit 2 with "skipped …"** — up to five malformed works were named. The
  checkpoint still moved; record the IDs.
- **Exit 2 for any other reason** — the checkpoint is held. Read the log, then
  rerun once.
- **Exit 1** — fatal, for example a missing table or both sources down. Stop
  and report.

Run `--recent` a second time. It should re-walk about one day, with almost
everything `unchanged`, `Checkpoint unchanged`, and exit 0.

## 7. Verify the result

```bash
curl -s https://arxiv.symmetricfunctions.com/hexagon | grep -c 'paper paper--hexagon'   # 20
curl -s 'https://arxiv.symmetricfunctions.com/hexagon?page=2' -o /dev/null -w '%{http_code}\n'
```

Also confirm three things in the database:
- `SELECT COUNT(*) FROM papers` equals the step 3 value.
- `SELECT status, COUNT(*) FROM hexagon_works GROUP BY status` is about
  1,840 published and about 9 withdrawn.
- `SELECT * FROM hexagon_fetch_state` shows `complete`.

Then look at the page in a browser, in light and dark mode. Each card should
have:
- the purple left border and lavender tint;
- the HEXAGON badge;
- a purple `hexagon:IDvN` identifier;
- a "no human author claimed" or "human + AI text" chip where it applies;
- HEXAGON, PDF and BIB links to hexagonmath.org;
- an `ARXIV (DECLARED)` link to arxiv.org only where the submitter declared an
  arXiv ID. It never links to `/paper/`.

## 8. Cron

Append these two lines unchanged; do not alter the existing entries:

```
# Hexagon math.CO: daily resume from the checkpoint; exit 2 = degraded (logged).
50 6 * * * cd ~/domains/arxiv.symmetricfunctions.com/src && ~/virtualenv/domains/arxiv.symmetricfunctions.com/3.9/bin/python3 fetch_hexagon.py --recent >> ~/logs/hexagon-update.log 2>&1
# Hexagon math.CO: weekly full walk (withdrawals, declared arXiv IDs, retries).
20 5 * * 0 cd ~/domains/arxiv.symmetricfunctions.com/src && ~/virtualenv/domains/arxiv.symmetricfunctions.com/3.9/bin/python3 fetch_hexagon.py --all >> ~/logs/hexagon-update.log 2>&1
```

To add them, use `crontab -l > /tmp/c && cat >> /tmp/c` followed by
`crontab /tmp/c`. Confirm with `crontab -l` that the diff is exactly these
lines.

Timing:
- 06:50 daily is after the 06:30 arXiv fetch.
- The Hexagon lock, `~/.cache/arxiv-cron/hexagon.lock`, is separate from
  the arXiv lock.
- The two Hexagon entries do not overlap: `--all` takes about a minute on
  Sunday at 05:20.

## 9. Record

- In `CRONJOBS.md`, change "pending installation" to "installed <date>".
  This file is gitignored and local-only, but it already lists both lines.
- In `HANDOFF.md`, add a "Deployed" entry with:
  - the backup path;
  - the deployed commit;
  - the before/after `papers` counts;
  - the first-fetch summary lines;
  - the cron diff;
  - the URL checks.
- Commit `HANDOFF.md` to main and push.
- Leave `hexagon-update.log` in place.

## Rollback

1. Remove the two Hexagon cron lines.
2. Restore the code from `code-config.tar.gz` in the backup directory and
   `touch passenger_wsgi.py tmp/restart.txt`.
   - Without the code, `/hexagon` simply 404s.
   - With the code but without the tables, it shows the 503 "not available
     yet" page.
3. The two new tables are independent of everything else and may stay.
   Dropping them (`DROP TABLE hexagon_works, hexagon_fetch_state`) needs
   Per's explicit go.

## Report back to Per

- Status of each step.
- Exit codes.
- The first-fetch counts.
- Any skipped IDs.
- Whether 3.9 ran cleanly.
- Anything that deviated from "Expected".
