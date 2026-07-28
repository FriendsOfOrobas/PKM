# Architecture

## Shape

```
app/
  main.py         application factory, router wiring, lifespan
  config.py       environment-driven settings
  db.py           connection lifecycle, schema bootstrap
  schema.sql      tables, indexes, FTS index and its triggers
  models.py       pydantic request/response schemas and input normalisation
  repository.py   every SQL statement in the project
  text.py         pure helpers: wikilink parsing, FTS query construction
  deps.py         FastAPI dependencies
  routers/        HTTP layer only
```

The rule that keeps this navigable: **SQL lives in `repository.py` and nowhere
else**, and routers translate between HTTP and the repository without knowing
about the database.

## Why SQLite

The target is a Raspberry Pi serving one person. A single file gives us
transactions, full-text search and a trivially copyable backup, with no second
process to supervise. WAL mode lets reads proceed during writes, which is more
than enough concurrency here.

Every dependency is pure Python, so deployment never needs a compiler on the
Pi — the reason `uvicorn[standard]` sits behind an optional `speedups` extra
rather than in the default install.

## Connection handling

`Database.connect()` opens a connection per request, commits on success and
rolls back on exception. SQLite connections are cheap to open and this sidesteps
cross-thread reuse entirely, since FastAPI runs synchronous handlers in a
threadpool. `foreign_keys` is enabled per connection because SQLite defaults it
off, and a 5-second `busy_timeout` absorbs brief writer contention.

In-memory databases get a shared-cache URI plus one held-open connection,
because an in-memory database is destroyed when its last connection closes.

## The link graph

Wikilinks are extracted from note content and stored in `links` keyed by
`(source_id, target_title)`. The **title is the source of truth** and
`target_id` is a resolved cache that may be `NULL`.

This is what makes forward references work: writing `[[Not yet written]]`
records the intent immediately, and creating that note later resolves the link
without rescanning anything. The transitions:

| Event                    | Effect                                             |
| ------------------------ | -------------------------------------------------- |
| Note content edited      | Outgoing links rewritten from the new content       |
| Note created             | Pending links naming that title resolve to it       |
| Note renamed             | Links naming the old title unresolve; links naming the new title resolve |
| Note deleted             | `target_id` cleared by `ON DELETE SET NULL`; the link row survives |
| Link source deleted      | Link rows removed by `ON DELETE CASCADE`            |

Titles use `COLLATE NOCASE`, so titles are case-insensitively unique and link
resolution is case-insensitive for free. SQLite's `NOCASE` only folds ASCII, so
`Łódź` and `łódź` remain distinct titles.

## Search

An external-content FTS5 table indexes `notes`; `notes` stays the only copy of
the data and three triggers keep the index in sync on insert, update and delete.

User input never reaches FTS5 as syntax. `build_fts_query` wraps each term in a
quoted phrase and joins with `AND`, so `OR`, `NEAR(`, `*` and a stray `"` are
searched for literally instead of changing the query — or crashing it. Tokens
with no alphanumeric characters are dropped, because they tokenize to nothing
and would make FTS5 reject the whole expression.

`remove_diacritics 2` folds accents, so `gesla` finds `gęślą`. It cannot fold
`ł`: U+0142 is a distinct letter with no Unicode decomposition, not an `l` with
a combining mark. `milosc` therefore does not find `miłość`. Fixing this needs
a custom tokenizer or a normalised shadow column; see the roadmap.

Results are ranked by `bm25`, which returns lower scores for better matches, so
the API orders ascending.

## Testing

Tests run against a real SQLite file in `tmp_path`, not a mock. The pure helpers
in `text.py` are tested directly, which is where the awkward input cases live.
The suite deliberately covers the transitions above — rename, delete, forward
reference — because they are the parts most likely to break silently.
