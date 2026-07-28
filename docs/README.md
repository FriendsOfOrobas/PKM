# PKM Gateway - backend, Krok 3 roadmapy

Communication Gateway: normalizuje zapytania z Obsidiana i Telegrama do
wspólnego formatu (`VaultTask`), kolejkuje je i pilnuje locków na plikach,
żeby dwa kanały nigdy nie pisały równolegle do tej samej notatki.

To jeszcze nie zawiera Manager Agenta / CrewAI (Krok 4) ani Vector Store
(Krok 5) - to jest warstwa fundamentowa, na której te elementy staną.

## Struktura

```
pms-backend/
  main.py                  - FastAPI app, routing, endpointy pomocnicze
  requirements.txt
  .env.example              - skopiuj do .env i uzupełnij
  app/
    config.py                - wczytywanie ustawień ze zmiennych środowiskowych
    models.py                 - VaultTask, statusy, typy zadań
    queue_manager.py          - Lock/Queue Manager na SQLite (WAL)
    gateway.py                 - normalizacja żądań -> enqueue
    channels/
      obsidian.py              - POST /webhook/obsidian
      telegram.py               - POST /webhook/telegram
```

## Uruchomienie lokalne

```bash
cd pms-backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # uzupełnij TELEGRAM_ALLOWED_CHAT_ID itd.
uvicorn main:app --reload --port 8000
```

## Szybki test bez Obsidiana/Telegrama

```bash
curl -X POST http://localhost:8000/webhook/obsidian \
  -H "Content-Type: application/json" \
  -d '{"text": "Przeszukaj informacje o operatorze pochodnej"}'
# -> {"task_id": 1, "status": "pending"}

curl http://localhost:8000/tasks/1
curl http://localhost:8000/tasks/pending/next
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
