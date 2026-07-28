-- PKM storage schema.
--
-- Notes are the only first-class entity. Tags and links are derived
-- relationships; both cascade away when their note disappears.

-- NOCASE makes titles case-insensitively unique, which in turn makes
-- [[wikilink]] resolution case-insensitive for free. SQLite's NOCASE only
-- folds ASCII, so "Łódź" and "łódź" remain two distinct titles.
CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL COLLATE NOCASE UNIQUE,
    content    TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS note_tags (
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    tag_id  INTEGER NOT NULL REFERENCES tags(id)  ON DELETE CASCADE,
    PRIMARY KEY (note_id, tag_id)
);

CREATE INDEX IF NOT EXISTS idx_note_tags_tag ON note_tags(tag_id);

-- A [[wikilink]] may point at a note that does not exist yet, so the target
-- title is the source of truth and target_id is a resolved cache.
CREATE TABLE IF NOT EXISTS links (
    source_id    INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    target_title TEXT NOT NULL,
    target_id    INTEGER REFERENCES notes(id) ON DELETE SET NULL,
    PRIMARY KEY (source_id, target_title)
);

CREATE INDEX IF NOT EXISTS idx_links_target_id    ON links(target_id);
CREATE INDEX IF NOT EXISTS idx_links_target_title ON links(target_title);

-- External-content FTS index; `notes` stays the single copy of the data.
-- remove_diacritics 2 makes "milosc" match "miłość".
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    title,
    content,
    content='notes',
    content_rowid='id',
    tokenize="unicode61 remove_diacritics 2"
);

CREATE TRIGGER IF NOT EXISTS notes_fts_ai AFTER INSERT ON notes BEGIN
    INSERT INTO notes_fts(rowid, title, content)
    VALUES (new.id, new.title, new.content);
END;

CREATE TRIGGER IF NOT EXISTS notes_fts_ad AFTER DELETE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, content)
    VALUES ('delete', old.id, old.title, old.content);
END;

CREATE TRIGGER IF NOT EXISTS notes_fts_au AFTER UPDATE ON notes BEGIN
    INSERT INTO notes_fts(notes_fts, rowid, title, content)
    VALUES ('delete', old.id, old.title, old.content);
    INSERT INTO notes_fts(rowid, title, content)
    VALUES (new.id, new.title, new.content);
END;
