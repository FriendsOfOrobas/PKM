# PKM

Self-hosted personal knowledge management service. A small FastAPI application
over SQLite, sized to run comfortably on a Raspberry Pi.

## What it does

- **Notes** — markdown content with a unique, case-insensitive title
- **Tags** — normalised to lowercase, many-to-many, with usage counts
- **Wikilinks** — `[[Another note]]` and `[[Another note|alias]]` are parsed out
  of note content and turned into a link graph with backlinks. A link may point
  at a note that does not exist yet; it resolves automatically the moment that
  note is created.
- **Full-text search** — SQLite FTS5 with diacritic folding, so `gesla` matches
  `gęślą`. Note that `ł` has no Unicode decomposition and is therefore *not*
  folded: `milosc` will not find `miłość`. User input is always matched
  literally, so typing `*` or `NEAR` searches for those characters rather than
  changing the shape of the query.

## Requirements

Python 3.11+. Everything else is either stdlib or a pure-Python dependency, so
no compiler is needed on the target device.

## Running locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pkm                       # or: uvicorn app.main:app --reload
```

Interactive API docs are then at <http://127.0.0.1:8000/docs>.

### Configuration

All configuration is environment variables:

| Variable      | Default        | Meaning                                   |
| ------------- | -------------- | ----------------------------------------- |
| `PKM_DB_PATH` | `data/pkm.db`  | SQLite file; `:memory:` for a scratch DB  |
| `PKM_HOST`    | `127.0.0.1`    | Bind address                              |
| `PKM_PORT`    | `8000`         | Bind port                                 |
| `PKM_RELEASE` | `dev`          | Reported by `/health`; set to the git SHA |

## API

| Method   | Path                 | Purpose                                  |
| -------- | -------------------- | ---------------------------------------- |
| `GET`    | `/health`            | Liveness + release + note count          |
| `POST`   | `/notes`             | Create a note                            |
| `GET`    | `/notes`             | List notes, `?tag=`, `?limit=`, `?offset=` |
| `GET`    | `/notes/{id}`        | Fetch one note                           |
| `PATCH`  | `/notes/{id}`        | Partial update                           |
| `DELETE` | `/notes/{id}`        | Delete                                   |
| `GET`    | `/notes/{id}/links`  | Outgoing links and backlinks             |
| `GET`    | `/search?q=`         | Full-text search                         |
| `GET`    | `/tags`              | Tags in use, with counts                 |

## Tests

```bash
pytest                      # or: pytest --cov=app
ruff check . && ruff format --check .
mypy app
```

## Deploying to a Raspberry Pi

CI builds a wheel and ships it over SSH to the Pi, where it is installed into a
virtualenv and served by systemd. See [`deploy/README.md`](deploy/README.md)
for the one-time Pi setup and the repository secrets the workflow needs.

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — how the pieces fit together
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — what is built, what is next, open questions
