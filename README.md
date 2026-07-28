# PMS - AI-Driven PKM & Research Swarm

Samodzielnie hostowany system zarządzania wiedzą: Obsidian jako interfejs,
Raspberry Pi jako serwer 24/7, flota agentów AI robiąca research i porządek w
notatkach.

Źródłem prawdy są pliki `.md` w Vaulcie Obsidiana. Baza SQLite trzyma tylko
kolejkę zadań i blokady na plikach - nie przechowuje notatek.

## Stan prac

| Krok | Zakres | Stan |
| ---- | ------ | ---- |
| 1 | Obsidian: wtyczki, struktura folderów | do zrobienia |
| 2 | Raspberry Pi: system, Python, Cloudflare Tunnel | do zrobienia |
| 3 | **Communication Gateway** | **gotowe** |
| 4 | Hierarchical Crew: Manager + agenci | następny |
| 5 | Embeddings & Vector Store (Chroma) | do zrobienia |
| 6 | Defragmenter i klasteryzacja | do zrobienia |
| 7 | Automatyczne kopie zapasowe Vaulta | do zrobienia |
| 8-10 | Sandbox, Council of Four, Build Handoff | do zrobienia |

Pełny opis kroków: [`docs/Projekt_PMS.md`](docs/Projekt_PMS.md) §9 oraz
[`docs/Projekt_PMS_Rozszerzenie_Sandbox_Council.md`](docs/Projekt_PMS_Rozszerzenie_Sandbox_Council.md) §6.

## Co już działa

Communication Gateway - jeden punkt wejścia dla Obsidiana i Telegrama:

- **Normalizacja** obu kanałów do wspólnego `VaultTask`
- **Kolejka FIFO** na SQLite z niepodzielnym pobieraniem zadania, więc dwóch
  odbiorców nigdy nie dostanie tego samego
- **Locki na plikach** z wyłącznością wymuszaną przez bazę; status końcowy
  zadania zwalnia jego blokady, żeby padnięty agent nie zostawił notatki
  zablokowanej na zawsze
- **Uwierzytelnianie obu kanałów**, z odmową obsługi przy braku konfiguracji
  zamiast wpuszczania wszystkich

## Układ repozytorium

```text
pms-backend/     Communication Gateway (Krok 3)
docs/            architektura, roadmapa, decyzje implementacyjne
deploy/          unit systemd, skrypt wdrożeniowy, konfiguracja Pi
.github/         CI i pipeline wdrożeniowy
```

## Szybki start

```bash
cd pms-backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # uzupełnij sekrety kanałów
pytest                    # 117 testów
uvicorn main:app --reload --port 8000
```

Dokumentacja API: <http://127.0.0.1:8000/docs>

## Dokumentacja

- [`docs/Projekt_PMS.md`](docs/Projekt_PMS.md) - architektura całego systemu
- [`docs/Projekt_PMS_Rozszerzenie_Sandbox_Council.md`](docs/Projekt_PMS_Rozszerzenie_Sandbox_Council.md) - Sandbox i Council of Four
- [`docs/README.md`](docs/README.md) - Krok 3: uruchomienie i podłączenie kanałów
- [`docs/Gateway_Implementacja.md`](docs/Gateway_Implementacja.md) - decyzje i pułapki w kodzie gateway'a
- [`deploy/README.md`](deploy/README.md) - wdrożenie na Raspberry Pi

## Zanim to wyjdzie poza localhost

Gateway ma uwierzytelnianie kanałów, ale **nie ma autoryzacji użytkowników** -
kto zna sekret, ten może kolejkować zadania. To wystarcza dla jednoosobowego
systemu za Cloudflare Tunnel i jest świadomym wyborem, nie przeoczeniem.

Unit systemd binduje na loopback i zakłada tunel przed spodem. Wystawienie
portu na LAN bez dodatkowej warstwy uwierzytelnienia daje każdemu w sieci
prawo zapisu do kolejki.
