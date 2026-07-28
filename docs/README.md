# PKM Gateway - backend, Krok 3 roadmapy

Communication Gateway: normalizuje zapytania z Obsidiana i Telegrama do
wspólnego formatu (`VaultTask`), kolejkuje je i pilnuje locków na plikach,
żeby dwa kanały nigdy nie pisały równolegle do tej samej notatki.

To jeszcze nie zawiera Manager Agenta / CrewAI (Krok 4) ani Vector Store
(Krok 5) - to jest warstwa fundamentowa, na której te elementy staną.

## Struktura

```text
pms-backend/
  main.py                  - FastAPI app, routing, endpointy pomocnicze
  requirements.txt
  requirements-dev.txt     - testy i lintery
  pyproject.toml           - konfiguracja pytest/ruff/mypy (nie jest to pakiet)
  .env.example             - skopiuj do .env i uzupełnij
  app/
    config.py              - wczytywanie ustawień ze zmiennych środowiskowych
    models.py              - VaultTask, statusy, typy zadań
    db.py                  - połączenia do SQLite, bootstrap schematu
    schema.sql             - tabele tasks i file_locks
    queue_manager.py       - Lock/Queue Manager na SQLite (WAL)
    gateway.py             - normalizacja żądań -> enqueue
    deps.py                - zależności FastAPI
    text.py                - parsowanie [[wikilinków]], dla Vault Managera
    channels/
      obsidian.py          - POST /webhook/obsidian
      telegram.py          - POST /webhook/telegram
  tests/                   - 117 testów
```

Decyzje implementacyjne i pułapki, na które warto uważać przy zmianach,
opisuje `Gateway_Implementacja.md`.

## Uruchomienie lokalne

```bash
cd pms-backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt    # sam runtime: requirements.txt
cp .env.example .env   # uzupełnij TELEGRAM_ALLOWED_CHAT_ID itd.
uvicorn main:app --reload --port 8000
```

Dokumentacja API po uruchomieniu: <http://127.0.0.1:8000/docs>

## Testy

```bash
cd pms-backend
pytest
ruff check . && ruff format --check .
python -m mypy app main.py
```

## Szybki test bez Obsidiana/Telegrama

Webhook wymaga sekretu z `.env` - bez nagłówka dostaniesz 401, a przy pustym
`OBSIDIAN_WEBHOOK_SECRET` cały kanał odpowiada 503.

```bash
curl -X POST http://localhost:8000/webhook/obsidian \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: $OBSIDIAN_WEBHOOK_SECRET" \
  -d '{"text": "Przeszukaj informacje o operatorze pochodnej"}'
# -> 201 {"task_id": 1, "status": "pending"}

curl http://localhost:8000/tasks/1
curl http://localhost:8000/tasks/pending/next   # pobiera i ustawia in_progress
curl -X POST http://localhost:8000/tasks/1/status/done \
  -H "Content-Type: application/json" -d '{"result": "gotowe"}'
```

## Podłączenie Telegrama (kiedy dojdziesz do tego kroku)

1. Załóż bota przez `@BotFather`, zapisz token do `.env` (`TELEGRAM_BOT_TOKEN`).
2. Wyślij do bota dowolną wiadomość, odczytaj swój `chat_id` przez
   `https://api.telegram.org/bot<TOKEN>/getUpdates`, wpisz do `.env`
   (`TELEGRAM_ALLOWED_CHAT_ID`).
3. Ustaw webhook (dopiero gdy Cloudflare Tunnel już działa i masz publiczny URL):
   `https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://twoja-domena/webhook/telegram`

## Podłączenie Obsidiana

We wtyczce `Templater`/`Shell Commands` skonfiguruj POST na
`https://twoja-domena/webhook/obsidian` z nagłówkiem
`X-Webhook-Secret: <wartość z OBSIDIAN_WEBHOOK_SECRET>` i body
`{"text": "<treść z Inbox.md>"}`.

## Co dalej (kolejne kroki roadmapy)

- **Krok 4:** Manager Agent w CrewAI (`Process.hierarchical`) pobierający
  zadania przez `queue_manager.next_pending()` zamiast przez HTTP -
  endpointy `/tasks/pending/next` i `/tasks/{id}/status/{status}` w
  `main.py` są tymczasowe, do ręcznych testów Gateway bez Crew.
- **Krok 5:** Vector Store (Chroma) + Embeddings Service, podłączone do
  Vault Managera zamiast dopasowania po nazwie pliku.
- Endpoint `is_locked`/`acquire_lock`/`release_lock` w `queue_manager.py`
  jest już gotowy do użycia przez agenta Vault Manager przy zapisie pliku.
