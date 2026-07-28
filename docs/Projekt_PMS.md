# Architektura Systemu: AI-Driven PKM & Research Swarm

Dokumentacja architektoniczna gotowa do zapisania w pliku Markdown (`.md`). Opisuje kompletny ekosystem do zautomatyzowanego researchu, tworzenia i defragmentacji bazy wiedzy w oparciu o Obsidian, Raspberry Pi oraz flotę agentów AI.

---

## 1. TL;DR (Skrót dla zabieganych)

* **Interfejs (GUI):** **Obsidian** na PC i telefonie. Służy do pisania, czytania wyrenderowanego LaTeXa i podglądu grafu połączeń.
* **Drugi kanał wejścia:** **Telegram Bot** – pozwala odpytywać system i zlecać research bez otwierania Obsidiana, z dowolnego miejsca.
* **Mózg i Serwer (Backend):** **Raspberry Pi** działające 24/7. Trzyma pliki, wykonuje skrypty w Pythonie (CrewAI), zarządza flotą agentów i wersjonowaniem Git.
* **Communication Gateway:** Pojedynczy punkt wejścia normalizujący zapytania z Obsidiana i Telegrama do wspólnego formatu, serializujący je w kolejce — zapobiega konfliktom równoległego zapisu na tych samych plikach.
* **Orkiestracja (Hierarchical Crew):** Jeden **Manager Agent** na górze deleguje zadania do agentów-pracowników (Research Agent, Vault Manager) w oparciu o `Process.hierarchical` z CrewAI, zamiast sztywno kodowanej kolejności wywołań.
* **LLM Gateway:** **OpenRouter API** – udostępnia darmowe i tanie modele (DeepSeek R1, Llama 3.3, Gemini) dla agentów.
* **Bezpieczny Dostęp:** **Cloudflare Tunnel** – szyfrowane połączenie między Obsidianem/Telegramem a Raspberry Pi bez otwierania portów na routerze.
* **Pamięć semantyczna:** Trwały **Vector Store** (Chroma, lokalny plik na RPi) zasilany przez wspólny Embeddings Service — jedno źródło prawdy dla wykrywania duplikatów i klasteryzacji, aktualizowane przyrostowo (tylko zmienione pliki).
* **Automatyzacja:**
  * **Manager Agent:** Odbiera znormalizowane zadanie z Gateway, deleguje do właściwego agenta, pilnuje kolejności i progu zatwierdzeń.
  * **Research Agent:** Przeszukuje sieć, zbiera teorie i formatuje LaTeX.
  * **Vault Manager:** Sprawdza istniejące notatki przez Vector Store, zapobiega dublom, aktualizuje pliki i wstawia Wikilinki `[[...]]`.
  * **Defragmenter Agent:** Działa w tle (Cron Job), aktualizuje embeddingi tylko dla zmienionych plików, klastruje pojęcia, porządkuje foldery i buduje notatki-indeksy (MOC).

---

## 2. Stos Technologiczny (Tech Stack)

| Warstwa | Technologia | Rola w systemie |
| :--- | :--- | :--- |
| **Klient (GUI)** | Obsidian (PC / Android / iOS) | Interfejs użytkownika, renderowanie Markdown + LaTeX, Graph View |
| **Drugi kanał** | Telegram Bot API | Odpytywanie i zlecanie zadań spoza Obsidiana |
| **Serwer / Backend** | Raspberry Pi 4/5 (Linux OS) | Centralny serwer danych, wykonywanie agentów, repozytorium Git |
| **Communication Gateway** | FastAPI + SQLite (kolejka/locki) | Normalizacja zapytań z obu kanałów, serializacja zapisów, blokady na plikach |
| **Agent Framework** | Python + CrewAI (`Process.hierarchical`) | Manager Agent deleguje zadania do agentów-pracowników |
| **Pamięć semantyczna** | Chroma (lokalny Vector Store) + Embeddings Service | Wykrywanie duplikatów, dane wejściowe do klasteryzacji |
| **API Gateway (LLM)** | OpenRouter API | Jeden klucz do wielu modeli LLM |
| **Tunelowanie** | Cloudflare Tunnel (`cloudflared`) | Szyfrowane połączenie przez świat (HTTPS / Webhook) |
| **Wersjonowanie** | Git + Obsidian Git | Kopie zapasowe, historia zmian, odporność na błędy agenta |
| **API Serwera** | FastAPI (Python) | Lekki serwer na RPi odbierający zapytania z Obsidiana i Telegrama |

---

## 3. Konfiguracja Klienta: Obsidian

Obsidian jest traktowany wyłącznie jako interfejs do wizualizacji i pisania.

### Wymagane Wtyczki (Plugins):
1. **Obsidian Git / Remotely Save:** Do ciągłej synchronizacji bazy plików z Raspberry Pi.
2. **LaTeX Suite:** Skróty klawiszowe do błyskawicznego wpisywania wzorów matematycznych.
3. **Smart Connections:** Do lokalnego wyszukiwania semantycznego na podstawie embeddingów.
4. **Shell Commands / Templater:** Do wysyłania komend/webhooków z czatu bezpośrednio do FastAPI na Raspberry Pi.

### Drugi kanał: Telegram Bot
* Bot rozpoznaje tylko wiadomości z autoryzowanego `chat_id` (Twojego), reszta jest ignorowana.
* Krótkie zapytania ("pokaż co mam o X") trafiają od razu do Vector Store — bez odpalania pełnego Crew.
* Zadania researchowe ("sprawdź informacje o X") trafiają do tej samej kolejki co zadania z Obsidiana.
* Bot wysyła zwrotnie status ("Zapisano: `[[Operator liniowy]]`, dodano 3 wikilinki"), nie całą treść notatki.

---

## 4. Architektura Sieci i Serwera (Raspberry Pi)

Raspberry Pi jest podłączone do Internetu przez Cloudflare Tunnel. Dzięki temu nie trzeba otwierać portów w DMZ.

```
Obsidian (PC/tel.)        Telegram Bot
        \                     /
         \  HTTP / Webhook   /
          \   (szyfrowane)  /
           v                v
           Cloudflare Tunnel
                   |
                   v
   RASPBERRY PI (Lokalny Serwer)
   ---------------------------------
   FastAPI Server (Port 8000)
                   |
                   v
   Communication Gateway (Lock / Queue Manager)
                   |
                   v
   Manager Agent (CrewAI, Process.hierarchical)
             |                  |
             v                  v
   Agent Researchu      Agent Vault Manager
             |                  |
             v                  v
     OpenRouter API      Vector Store (Chroma)
                                 |
                                 v
                       Folder z Notatkami .md
```

---

## 5. Architektura Floty Agentów (Multi-Agent Swarm, Hierarchical Crew)

Praca agentów opiera się na **CrewAI** z procesem hierarchicznym: jeden Manager Agent na górze, poniżej wyspecjalizowani agenci-pracownicy. Manager sam decyduje, komu zlecić zadanie i w jakiej kolejności — nie trzeba tego kodować ręcznie jako sztywny pipeline.

### Agent 0: Manager Agent (nadrzędny)
* **Rola:** Odbiera znormalizowane zadanie z Communication Gateway (niezależnie czy przyszło z Obsidiana czy Telegrama).
* **Zadanie:**
  1. Analizuje typ zadania (proste zapytanie do Vault vs. pełny research).
  2. Deleguje do Agenta Researchu i/lub Agenta Vault Manager, w razie potrzeby przekazując wynik jednego jako wejście drugiego.
  3. Pilnuje progu bezpieczeństwa — jeśli zadanie oznacza dużą zmianę (wiele plików, duże nadpisanie), wstrzymuje wykonanie i wysyła prośbę o potwierdzenie przez Telegram.
  4. Zamyka zadanie i przekazuje sygnał do Gateway o zwolnieniu locka na pliku.

### Agent 1: Research Agent
* **Rola:** Odbiera pytanie użytkownika (np. *"Przeszukaj informacje o operatorze pochodnej"*), przekazane przez Managera.
* **Narzędzia:** Tavily API / ArXiv / DuckDuckGo.
* **Zadanie:** Zbiera wiedzę, ekstrahuje czystą teorię, przykłady i zapisuje wzory w składni LaTeX (`$ ... $` oraz `$$ ... $$`).

### Agent 2: Vault Manager (Zarządzający Bazą)
* **Rola:** Integruje zebraną wiedzę z istniejącymi plikami, na zlecenie Managera.
* **Narzędzia:** Zapytanie semantyczne do Vector Store (Chroma) zamiast tylko dopasowania nazwy pliku.
* **Zadanie:**
  1. Odpytuje Vector Store, czy istnieje notatka podobna semantycznie do danego pojęcia (nie tylko po nazwie).
  2. Jeśli podobieństwo niskie -> Tworzy nowy plik `operator_pochodnej.md`.
  3. Jeśli podobieństwo wysokie -> Łączy nową wiedzę ze starą (aktualizuje sekcje).
  4. Dodaje Wikilinki `[[...]]` do powiązanych notatek (np. `[[Przestrzenie Banacha]]`), budując siatkę dla Grafu w Obsidianie.

### Agent 3: Defragmenter & Clustering Agent (Praca Tłowa / Cron Job)
* **Rola:** Odpalany co noc lub raz w tygodniu, poza hierarchią Crew (nie wymaga interaktywnych zatwierdzeń).
* **Zadanie:**
  1. Wylicza embeddingi tylko dla nowych/zmienionych notatek od ostatniego przebiegu i dopisuje je do Vector Store.
  2. Uruchamia algorytm klasteryzacji (np. Cosine Similarity / HDBSCAN w Pythonie) na całym Vector Store.
  3. Przenosi tematyczne notatki do odpowiednich katalogów (np. `/Matematyka/Operatory/`).
  4. Generuje plik MOC (Map of Content), np. `Index_Analiza_Operatorowa.md`, zawierający zbiorczy opis i listę odnośników.

---

## 6. Warstwa Komunikacji: Communication Gateway

Nowy komponent łączący dwie funkcje: **middleman** między kanałami wejścia a Crew, oraz **Lock/Queue Manager** chroniący przed równoległym zapisem.

* **Normalizacja:** Niezależnie skąd przyszło zapytanie (Obsidian POST, Telegram webhook), Gateway zamienia je na jeden wewnętrzny format zadania (`VaultTask`).
* **Kolejkowanie:** Zadania trafiają do kolejki (SQLite na start, do rozważenia Redis przy większym ruchu) i są przetwarzane jedno po drugim przez Manager Agenta — brak równoległych zapisów do tego samego pliku.
* **Locki na plikach:** Przed edycją pliku Manager bierze lock na jego ścieżce; Obsidian Git czeka lub ponawia synchronizację, jeśli plik jest właśnie zablokowany.
* **Logowanie i retry:** Gateway jest jedynym miejscem, gdzie widać historię wszystkich zadań — ułatwia debugowanie i pozwala ponowić zadanie, które się nie powiodło, bez grzebania w kodzie agentów.

---

## 7. Warstwa Pamięci: Embeddings & Vector Store

Wcześniej embeddingi liczone były ad-hoc przez Vault Manager (dedupe) i osobno przez Defragmenter (klasteryzacja) — dublowanie pracy. Teraz to jeden współdzielony komponent:

* **Vector Store:** Chroma, lokalny plik na dysku RPi (lekki, bez osobnego serwera bazy danych).
* **Embeddings Service:** cienka warstwa nad modelem embeddingowym — domyślnie lokalny model z HuggingFace (`sentence-transformers`, działa bez API na RPi), z fallbackiem do API OpenRouter przy większym obciążeniu.
* **Aktualizacja przyrostowa:** Zamiast przeliczać cały Vault co noc, Defragmenter aktualizuje tylko pliki zmienione od ostatniego przebiegu (po hashu treści lub `mtime`).
* **Współdzielenie:** Vault Manager czyta z Vector Store przy sprawdzaniu duplikatów, Defragmenter go zapisuje/aktualizuje — jedno źródło prawdy zamiast dwóch niezależnych obliczeń.

---

## 8. Przepływ Danych (Data Flow Lifecycle)

1. **Inicjalizacja:** Użytkownik wpisuje pytanie w Obsidianie (`Inbox.md` / Templater) lub wysyła wiadomość do bota na Telegramie.
2. **Zapytanie:** Żądanie trafia przez Cloudflare Tunnel do FastAPI na Raspberry Pi.
3. **Normalizacja i kolejka:** Communication Gateway zamienia żądanie na `VaultTask`, bierze lock (jeśli dotyczy konkretnego pliku) i wstawia do kolejki.
4. **Delegacja:** Manager Agent (CrewAI, hierarchical) pobiera zadanie z kolejki i deleguje do Research Agenta i/lub Vault Managera.
5. **Egzekucja:**
   * Agent Researchu robi query do OpenRoutera i przeszukuje sieć.
   * Agent Vault Manager sprawdza Vector Store i przetwarza pliki Markdown bezpośrednio na dysku Raspberry Pi.
6. **Zatwierdzenie (warunkowe):** Jeśli zmiana przekracza próg bezpieczeństwa, Manager wysyła prośbę o potwierdzenie na Telegram i czeka na odpowiedź.
7. **Synchronizacja:** RPi wykonuje automatyczny `git commit -m "AI Update"`, Gateway zwalnia lock na pliku, Obsidian na telefonie/PC pobiera zaktualizowane pliki.
8. **Wizualizacja:** Obsidian automatycznie rysuje nowe połączenia na grafie dzięki wstawionym Wikilinkom `[[...]]`.

---

## 9. Plan Wdrożenia (Implementation Roadmap)

### Krok 1: Przygotowanie Obsidiana (PC & Mobile)
- [ ] Zainstaluj Obsidiana na komputerze i telefonie.
- [ ] Zainstaluj wtyczki: `LaTeX Suite`, `Obsidian Git` (lub `Remotely Save`), `Templater`, `Smart Connections`.
- [ ] Utwórz strukturę folderów: `/Inbox`, `/Notatki`, `/MOC`, `/Skrypty`.

### Krok 2: Przygotowanie Raspberry Pi
- [ ] Zainstaluj system Linux (Raspberry Pi OS 64-bit / Ubuntu Server).
- [ ] Zainstaluj Pythona 3.11+, Gita i Docker.
- [ ] Zainstaluj Cloudflare Tunnel client (`cloudflared`).
- [ ] Skonfiguruj Cloudflare Tunnel, przekierowując subdomenę (np. `https://pkm.twojadomena.pl`) na lokalny port `8000`.

### Krok 3: Communication Gateway (Backend, punkt startowy)
- [ ] Stwórz projekt FastAPI z endpointami `/webhook/obsidian` i `/webhook/telegram`.
- [ ] Zaimplementuj Lock/Queue Manager na SQLite (tabela zadań + locki na ścieżkach plików).
- [ ] Zaimplementuj normalizację żądań do wspólnego modelu `VaultTask`.
- [ ] Załóż bota na Telegramie (BotFather), skonfiguruj webhook, dodaj autoryzację po `chat_id`.

### Krok 4: Hierarchical Crew (Manager + agenci)
- [ ] Załóż konto na **OpenRouter API** i pobierz klucz.
- [ ] Zdefiniuj Manager Agenta z `Process.hierarchical` w CrewAI.
- [ ] Zdefiniuj Agenta Researchu i Agenta Vault Managera jako agentów-pracowników.
- [ ] Podłącz próg zatwierdzeń przez Telegram dla dużych zmian.

### Krok 5: Embeddings & Vector Store
- [ ] Skonfiguruj lokalny Vector Store (Chroma) na dysku RPi.
- [ ] Podłącz Embeddings Service (lokalny model HuggingFace + fallback OpenRouter).
- [ ] Podłącz Vault Managera do zapytań semantycznych zamiast dopasowania po nazwie pliku.

### Krok 6: Skrypt Klasteryzacji (Defragmentacja)
- [ ] Napisz skrypt Pythona aktualizujący embeddingi przyrostowo (tylko zmienione pliki).
- [ ] Dodaj prostą grupującą logikę tworzącą foldery i pliki zbiorcze (MOC).
- [ ] Dodaj zadanie do systemu `cron` na Raspberry Pi, aby uruchamiało się co noc.

### Krok 7: Automatyzacja Kopii Zapasowej (BHP)
- [ ] Skonfiguruj `cron` na RPi do wykonywania `git add . && git commit -m "Auto backup" && git push` co 15 minut.
