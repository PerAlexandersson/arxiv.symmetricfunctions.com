Synthetic Hexagon fixtures for `tests/test_hexagon_feed.py`.

Field names, nesting and value formats copy the live responses observed on
2026-12-18 from `https://hexagonmath.org/api/v1/works?subject=math.CO`,
`/api/v1/works/{identifier}` and `/rss/math.CO`, including both timestamp
formats the API mixes (`YYYY-MM-DD HH:MM:SS` and ISO 8601 with `Z`) and the
double-escaped HTML in RSS descriptions. Titles, abstracts and people are
invented. `2612.03814` deliberately has the shape of an arXiv identifier.

`works_interleaved_p*.json` reproduce upstream's ordering: the list is
sorted on the raw `publishedAt` string, so within one UTC date the ISO
items (`...T...Z`) come before later space-format items. A time-based stop
on page 1 would miss `2612.04004` on page 2.
