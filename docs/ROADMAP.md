# Roadmap

## Status

This is a working foundation, not a finished product. What exists today:

- Notes with unique case-insensitive titles, markdown content, timestamps
- Tags, normalised to lowercase, with usage counts
- A wikilink graph with backlinks and forward references that resolve later
- FTS5 full-text search that treats user input as literal text
- 87 tests, ruff, mypy in strict mode
- CI on Python 3.11/3.12/3.13, plus a wheel build smoke-tested from a clean install
- SSH deploy to a Raspberry Pi with a health check and automatic rollback

## Provenance

The design above was **not** derived from the project's earlier design
discussions. Those live in claude.ai Project knowledge, which a Claude Code
session cannot read, so the domain model here is a conventional PKM core chosen
because almost any PKM needs it. Treat it as a starting point to reconcile
against the real plan, not as a decision that has been made.

Reconciling means answering, at minimum:

- Are notes really the only first-class entity, or are there tasks, sources,
  people, daily notes?
- Is markdown-in-SQLite right, or should files on disk be the source of truth
  with SQLite as an index? This is the decision that is expensive to reverse.
- Is this single-user, or does it need accounts and authorisation?
- Does it need to sync with or import from an existing vault (Obsidian, Logseq,
  Notion)?

## Next, in rough order

### Authentication

There is none. The systemd unit binds to loopback and the deploy notes assume a
reverse proxy, so nothing is exposed by default — but the moment it is reachable
from the LAN, anyone on the LAN has full read/write access. A single API token
checked by middleware would be enough for one user and is maybe an hour of work.

### Polish-aware search

`ł` is not folded (see the architecture notes). The pragmatic fix is a shadow
column holding a normalised copy of title and content, indexed instead of the
originals, with the same normalisation applied to queries. That keeps stock
SQLite with no custom tokenizer.

### Ranking that reflects structure

`bm25` treats title and content equally. Weighting titles higher, and possibly
boosting notes with more backlinks, would put the obviously-right note first.

### Graph endpoints

`/notes/{id}/links` covers one note. A whole-graph endpoint and orphan/dangling
reports are the natural next step, and are what makes a link graph useful rather
than decorative.

### Import and export

A vault is only trustworthy if you can get your data out. Export to a directory
of markdown files with YAML front matter, and import back, in that order.

### Backups on the Pi

`deploy/README.md` documents the correct `.backup` command but nothing runs it.
A timer writing rotated snapshots to another disk is small and worth doing
before the database holds anything you would miss.

### Revision history

Notes are overwritten in place. A `note_versions` table appending the previous
content on update is cheap insurance against a bad edit.

## Deliberately out of scope for now

- A web UI. The API is the product until the data model settles; a UI built on
  a model that is about to change is wasted work.
- Multi-device sync. Real conflict resolution is a large project, and a single
  Pi reachable over the LAN or a tunnel covers most of the need.
