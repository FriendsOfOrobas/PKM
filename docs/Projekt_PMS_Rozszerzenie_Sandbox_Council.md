# Rozszerzenie Architektury: Sandbox Pomysłów + Council of Four

Dokument uzupełniający `Projekt_PMS.md`. Opisuje trzeci tor pracy systemu —
obok głównego potoku research/vault-management — przeznaczony do
brainstormowania nowych projektów i ich rozwoju od pomysłu do decyzji
"budujemy to".

Nie zastępuje istniejącej architektury (Gateway, Manager Agent, Vault
Manager, Defragmenter) — dokłada się do niej jako dwie nowe, niezależne
Crew oraz nowa komenda w istniejącym bocie Telegram.

---

## 1. TL;DR

* **Sandbox/** — nowy folder w Vault, odseparowany od głównej bazy wiedzy,
  na surowe pomysły projektów (jeden plik lub podfolder na pomysł).
* **Overview Crew** — nowa, lekka Crew (2 agentów) uruchamiana na żądanie
  lub cyklicznie, analizująca zawartość `Sandbox/` i generująca dla
  każdego pomysłu `OVERVIEW.md` (streszczenie, stack technologiczny,
  ocena wykonalności) i `README.md` (szkielet dokumentacji projektu).
* **Council of Four** — trzecia Crew, uruchamiana komendą `/council <nazwa_pomysłu>`
  w istniejącym bocie Telegram. Cztery agenty-persony prowadzą dyskusję
  o pomyśle w czasie zbliżonym do rzeczywistego, Ty jesteś piątym
  uczestnikiem i możesz się dopisywać do wątku w dowolnym momencie.
* **Build Handoff** — po Twojej akceptacji ustaleń Council komendą
  `/council build`, ustalenia trafiają do Manager Agenta głównego potoku,
  który deleguje do Vault Managera (zapis ustaleń, struktura projektu w
  Vault) i opcjonalnie do nowego Builder Agenta (szkielet repo/kodu).

---

## 2. Struktura Vault (dodatek)

```
Vault/
  Sandbox/
    <nazwa-pomyslu-1>/
      RAW.md              - Twoje surowe notatki/brainstorm
      OVERVIEW.md          - generowany przez Overview Crew
      README.md            - generowany przez Overview Crew
      council/
        transcript.md       - log dyskusji Council of Four
        decisions.md         - ustalenia zaakceptowane przez Ciebie
```

Pomysł "dojrzewa" liniowo: `RAW.md` → `OVERVIEW.md`/`README.md` →
`council/transcript.md` → `council/decisions.md` → (opcjonalnie) osobne
repozytorium z kodem.

---

## 3. Overview Crew

Osobna, lekka CrewAI Crew — nie korzysta z hierarchicznego Managera
głównego potoku, żeby nie stała w kolejce za researchem.

* **Idea Scanner Agent** — czyta `Sandbox/<pomysł>/RAW.md`, wyciąga
  kluczowe założenia, cel, potencjalny stack.
* **Overview Writer Agent** — na tej podstawie pisze `OVERVIEW.md`
  (streszczenie, ocena wykonalności, ryzyka, pytania otwarte) oraz
  szkielet `README.md` w standardowym formacie (opis, instalacja, użycie
  — wypełniony na tyle, na ile pozwala materiał źródłowy).

**Wyzwalanie:**
- ręcznie: nowa komenda Telegram `/overview <nazwa_pomysłu>`,
- automatycznie: `cron` co noc, tylko dla plików `RAW.md` zmienionych od
  ostatniego uruchomienia (ten sam wzorzec przyrostowy co Defragmenter).

---

## 4. Council of Four

### 4.1 Persony agentów

| Agent | Charakter | Rola w dyskusji |
|---|---|---|
| **Analityk** | drobiazgowy, techniczny, skupiony na szczegółach implementacji | wychwytuje niespójności, pyta o edge case'y |
| **Entuzjasta** | szybki, generuje dużo wariantów i skojarzeń | poszerza przestrzeń pomysłów, proponuje nietypowe podejścia |
| **Akademik-Realista** | rygorystyczny, odwołuje się do istniejących rozwiązań i literatury | ocenia wykonalność, wskazuje na co już ktoś wpadł |
| **Pragmatyk** | myśli w kategoriach "co da się zrobić w tydzień", zna się na inżynierii | układa to w konkretny, realistyczny plan działania |

Każdy agent ma osobny system prompt definiujący styl wypowiedzi i zakres
odpowiedzialności — to zwykłe persony na tym samym modelu (przez
OpenRouter), nie cztery różne modele.

### 4.2 Ty jako piąty uczestnik

* Transkrypt dyskusji leci na bieżąco na Telegram (jedna wiadomość na
  turę agenta albo grupowane co rundę — do ustalenia w implementacji).
* W dowolnym momencie wysyłasz wiadomość do bota — trafia do wątku jako
  Twoja tura i agenci się do niej odnoszą w kolejnej rundzie.
* Dyskusja toczy się rundami (np. każdy agent raz na rundę), nie w
  pełnym czasie rzeczywistym token-po-tokenie — prościej to utrzymać
  spójne i czytelne na Telegramie.

### 4.3 Dlaczego osobna Crew, nie Manager Agent

Główny potok (Manager Agent + Lock/Queue Manager) jest zaprojektowany pod
asynchroniczne, kolejkowane zadania bez człowieka w pętli. Council of
Four wymaga synchronicznej, wieloturowej rozmowy z Tobą — to inny wzorzec
przepływu, więc dostaje własny, prostszy orchestrator (pętla rund, bez
blokad na plikach, bo nic jeszcze nie zapisuje do Vault aż do decyzji).

### 4.4 Komendy Telegram (dodatek do istniejącego bota)

```
/overview <nazwa_pomysłu>     - uruchamia Overview Crew dla pomysłu
/council <nazwa_pomysłu>      - startuje nową rundę dyskusji Council of Four
/council build                - zamyka dyskusję, ustalenia -> Manager Agent
```

Te komendy trafiają do tego samego webhooka `telegram.py` co dziś —
routing po prefiksie tekstu decyduje, czy zadanie idzie do głównej
kolejki (`VaultTask`), czy do nowego, lżejszego handlera Council/Overview.

---

## 5. Build Handoff

Po `/council build`:

1. `council/decisions.md` zostaje zapisany w Vault (jako zwykły plik —
   Vault Manager go widzi i może go zaindeksować w Vector Store jak
   każdą inną notatkę).
2. Ustalenia trafiają jako nowe zadanie do głównej kolejki
   (`VaultTask`, nowy typ `TaskType.BUILD_SCAFFOLD`).
3. Manager Agent deleguje do nowego **Builder Agenta** — tworzy strukturę
   repo/kodu na podstawie `decisions.md` (na razie: szkielet plików i
   `README.md`, bez pisania właściwej logiki — to osobny krok roadmapy).

---

## 6. Dopisek do roadmapy (kontynuacja numeracji z `Projekt_PMS.md`)

### Krok 8: Sandbox + Overview Crew
- [ ] Dodaj folder `Sandbox/` w Vault i wzorzec `RAW.md`.
- [ ] Zaimplementuj Idea Scanner Agent + Overview Writer Agent (osobna Crew).
- [ ] Dodaj komendę `/overview` w `telegram.py`.
- [ ] (opcjonalnie) `cron` do przyrostowego generowania overview co noc.

### Krok 9: Council of Four
- [ ] Zdefiniuj 4 system prompty (Analityk, Entuzjasta, Akademik-Realista, Pragmatyk).
- [ ] Napisz prosty orchestrator rundowy (bez Process.hierarchical — zwykła pętla).
- [ ] Dodaj komendę `/council <nazwa>` + obsługę Twoich wiadomości jako 5. uczestnika.
- [ ] Zapisuj `council/transcript.md` na bieżąco.

### Krok 10: Build Handoff
- [ ] Komenda `/council build` zamykająca dyskusję i zapisująca `decisions.md`.
- [ ] Nowy `TaskType.BUILD_SCAFFOLD` w `models.py`.
- [ ] Builder Agent generujący szkielet repo na podstawie ustaleń.
