-- Schemat Communication Gateway: kolejka zadań + locki na plikach Vaulta.
--
-- Kolejka jest źródłem prawdy o tym, co system ma zrobić. Same notatki
-- żyją jako pliki .md w Vaulcie - baza ich nie przechowuje.

CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,              -- obsidian | telegram
    type        TEXT NOT NULL,              -- research | vault_query
    status      TEXT NOT NULL DEFAULT 'pending',
    text        TEXT NOT NULL,              -- treść zlecenia od użytkownika
    target_path TEXT,                       -- ścieżka w Vaulcie, jeśli znana z góry
    reply_to    TEXT,                       -- chat_id Telegrama do odesłania statusu
    result      TEXT,
    error       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

-- Pobieranie następnego zadania filtruje po statusie i sortuje po id (FIFO).
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, id);

-- Lock trzymany przez zadanie na czas edycji pliku. Ścieżka jest kluczem
-- głównym, więc próba drugiego locka na tym samym pliku jest odrzucana
-- przez bazę, a nie przez logikę aplikacji.
CREATE TABLE IF NOT EXISTS file_locks (
    path        TEXT PRIMARY KEY,
    task_id     INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    acquired_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_file_locks_task ON file_locks(task_id);
