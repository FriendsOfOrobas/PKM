# Gateway - decyzje implementacyjne

Uzupełnienie `Projekt_PMS.md` o to, jak Krok 3 został faktycznie zbudowany i
dlaczego tak. Architektura całego systemu jest tam, nie tutaj.

## Kształt katalogu

```text
pms-backend/
  main.py            fabryka aplikacji, endpointy pomocnicze
  app/
    config.py        ustawienia ze zmiennych środowiskowych
    db.py            cykl życia połączeń, bootstrap schematu
    schema.sql       tabele tasks i file_locks
    models.py        VaultTask, statusy, typy, kontrakty webhooków
    queue_manager.py całe SQL projektu
    gateway.py       normalizacja: klasyfikacja + walidacja ścieżek
    deps.py          zależności FastAPI
    text.py          parsowanie [[wikilinków]] (dla Vault Managera, Krok 4)
    channels/        wyłącznie uwierzytelnianie i kształt body
```

Reguła, która to trzyma w kupie: **SQL mieszka w `queue_manager.py` i nigdzie
indziej**, a kanały tłumaczą HTTP na wywołanie gateway'a, nie znając bazy.

## Kolejka: dlaczego jeden UPDATE, a nie SELECT plus UPDATE

`next_pending()` to pojedyncze `UPDATE ... WHERE id = (SELECT ...) RETURNING *`.
Kuszące jest napisanie tego jako `SELECT` najstarszego oczekującego, a potem
`UPDATE` na jego id - i to jest klasyczna pułapka: między jednym a drugim
inny odbiorca zdąży wziąć to samo zadanie. Przy jednej instrukcji SQLite
serializuje pisarzy i wyścig nie istnieje.

Test `test_concurrent_consumers_never_share_a_task` puszcza 8 wątków na 40
zadań i sprawdza, że każde wyszło dokładnie raz.

## Locki: wyłączność po stronie bazy

`file_locks.path` jest kluczem głównym, więc drugi lock na tym samym pliku
odbija się o `IntegrityError`, a nie o sprawdzenie w Pythonie. Znowu chodzi o
okno między "sprawdź czy wolne" a "zajmij".

Dwie własności warte zapamiętania:

- **Zwolnienie tylko przez właściciela.** `release_lock(path, task_id)` kasuje
  wiersz tylko wtedy, gdy `task_id` się zgadza - zadanie nie może odblokować
  cudzego pliku.
- **Status końcowy zwalnia locki.** `set_status()` na `done` albo `failed`
  kasuje wszystkie locki zadania. Bez tego agent, który padł, zostawiłby
  notatkę zablokowaną na zawsze.

Dodatkowo `release_stale_locks()` sprząta blokady starsze niż zadany czas -
do wywołania z crona razem z Defragmenterem, jako ostatnia siatka
bezpieczeństwa.

## Połączenia i WAL

Połączenie otwierane jest na każde żądanie i zamykane po nim. SQLite otwiera
połączenia tanio, a to omija problem współdzielenia jednego połączenia między
wątkami puli FastAPI.

WAL jest tu potrzebny nie dla wydajności, tylko dlatego, że gateway czyta
kolejkę po HTTP w tym samym czasie, gdy agent ją zapisuje. `busy_timeout`
5 s absorbuje krótkie kolizje pisarzy.

## Klasyfikacja treści

`classify_text()` to celowo prosta heurystyka na słowach kluczowych. Manager
Agent (Krok 4) i tak podejmie ostateczną decyzję - tutaj chodzi tylko o to,
żeby krótkie "pokaż co mam o X" nie odpalało pełnego researchu.

Dwie rzeczy, które wyszły dopiero w testach:

- **Dopasowanie po granicy słowa.** Marker Vaulta `szukaj` siedzi w środku
  `przeszukaj`, czyli w przykładzie researchu wprost z `Projekt_PMS.md`.
  Zwykłe `in` klasyfikowałoby go odwrotnie.
- **`ł` nie ma dekompozycji unikodowej.** `unicodedata.normalize("NFKD", ...)`
  rozłoży `ś` i `ć`, ale nie `ł` - U+0142 to osobna litera, nie `l` ze
  znakiem łączącym. Bez ręcznego odwzorowania `znajdź` i `znajdz` trafiłyby w
  różne gałęzie.

## Bezpieczeństwo

Gateway stoi za Cloudflare Tunnel, czyli jest wystawiony na świat. Stąd:

- **Kanał bez sekretu odmawia obsługi (503), zamiast wpuszczać wszystkich.**
  Brak konfiguracji to stan błędu, nie tryb otwarty.
- **Porównania sekretów przez `secrets.compare_digest`**, nie przez `==`.
- **`safe_vault_path()` odrzuca ścieżki bezwzględne i `..`.** Agenci będą pod
  tą ścieżką zapisywać pliki, więc ucieczka z Vaulta musi odpaść na wejściu.
- **Telegram: obcy `chat_id` dostaje 200 i jest ignorowany.** Telegram ponawia
  dostarczenie przy każdej odpowiedzi spoza 2xx, więc odrzucanie błędem
  zrobiłoby pętlę retry z cudzych wiadomości.

## Co jest tymczasowe

Endpointy `/tasks/...` i `/locks/...` w `main.py` to obwodnica do ręcznego
przeklikania kolejki bez działającej Crew. W Kroku 4 Manager Agent woła
`queue_manager` bezpośrednio z Pythona i te trasy znikają.

`GET /tasks/pending/next` zmienia stan mimo GET-a - zachowane dla zgodności z
curl-em z `docs/README.md`. `POST` pod tym samym adresem robi to samo i jest
poprawniejszy semantycznie.
