"""Kolejka i locki na prawdziwym pliku SQLite."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor

from app import queue_manager
from app.db import Database
from app.models import NewTask, TaskSource, TaskStatus, TaskType


def add(conn: sqlite3.Connection, text: str = "zadanie") -> int:
    task = queue_manager.enqueue(
        conn,
        NewTask(source=TaskSource.OBSIDIAN, type=TaskType.RESEARCH, text=text),
    )
    return task.id


class TestEnqueue:
    def test_new_task_is_pending(self, conn):
        task = queue_manager.enqueue(
            conn,
            NewTask(source=TaskSource.TELEGRAM, type=TaskType.VAULT_QUERY, text="co mam o X"),
        )
        assert task.id > 0
        assert task.status is TaskStatus.PENDING
        assert task.source is TaskSource.TELEGRAM
        assert task.type is TaskType.VAULT_QUERY
        assert task.created_at == task.updated_at

    def test_optional_fields_round_trip(self, conn):
        task = queue_manager.enqueue(
            conn,
            NewTask(
                source=TaskSource.OBSIDIAN,
                type=TaskType.RESEARCH,
                text="tekst",
                target_path="Notatki/operator.md",
                reply_to="424242",
            ),
        )
        stored = queue_manager.get_task(conn, task.id)
        assert stored.target_path == "Notatki/operator.md"
        assert stored.reply_to == "424242"

    def test_missing_task_is_none(self, conn):
        assert queue_manager.get_task(conn, 9999) is None


class TestListing:
    def test_lists_newest_first(self, conn):
        add(conn, "pierwsze")
        add(conn, "drugie")
        assert [t.text for t in queue_manager.list_tasks(conn)] == ["drugie", "pierwsze"]

    def test_filters_by_status(self, conn):
        add(conn, "zostaje pending")
        claimed = queue_manager.next_pending(conn)
        done = queue_manager.list_tasks(conn, status=TaskStatus.IN_PROGRESS)
        assert [t.id for t in done] == [claimed.id]

    def test_limit_and_offset(self, conn):
        for i in range(5):
            add(conn, f"zadanie {i}")
        assert len(queue_manager.list_tasks(conn, limit=2, offset=2)) == 2

    def test_count_by_status(self, conn):
        assert queue_manager.count_by_status(conn, TaskStatus.PENDING) == 0
        add(conn)
        assert queue_manager.count_by_status(conn, TaskStatus.PENDING) == 1


class TestNextPending:
    def test_returns_none_on_empty_queue(self, conn):
        assert queue_manager.next_pending(conn) is None

    def test_claims_oldest_first(self, conn):
        first = add(conn, "pierwsze")
        add(conn, "drugie")
        assert queue_manager.next_pending(conn).id == first

    def test_claiming_marks_in_progress(self, conn):
        add(conn)
        claimed = queue_manager.next_pending(conn)
        assert claimed.status is TaskStatus.IN_PROGRESS
        assert queue_manager.get_task(conn, claimed.id).status is TaskStatus.IN_PROGRESS

    def test_a_claimed_task_is_not_handed_out_twice(self, conn):
        add(conn)
        queue_manager.next_pending(conn)
        assert queue_manager.next_pending(conn) is None

    def test_concurrent_consumers_never_share_a_task(self, database: Database):
        """Wyścig, dla którego next_pending jest jednym UPDATE ... RETURNING."""
        with database.connect() as conn:
            for i in range(40):
                add(conn, f"zadanie {i}")

        def claim() -> int | None:
            with database.connect() as own_conn:
                task = queue_manager.next_pending(own_conn)
                return task.id if task else None

        with ThreadPoolExecutor(max_workers=8) as pool:
            claimed = [task_id for task_id in pool.map(lambda _: claim(), range(40)) if task_id]

        assert len(claimed) == 40
        assert len(set(claimed)) == 40, "to samo zadanie trafiło do dwóch odbiorców"


class TestSetStatus:
    def test_updates_status(self, conn):
        task_id = add(conn)
        updated = queue_manager.set_status(conn, task_id, TaskStatus.DONE, result="gotowe")
        assert updated.status is TaskStatus.DONE
        assert updated.result == "gotowe"

    def test_records_error(self, conn):
        task_id = add(conn)
        updated = queue_manager.set_status(conn, task_id, TaskStatus.FAILED, error="padło")
        assert updated.error == "padło"

    def test_existing_result_survives_a_later_update(self, conn):
        task_id = add(conn)
        queue_manager.set_status(conn, task_id, TaskStatus.IN_PROGRESS, result="częściowy")
        updated = queue_manager.set_status(conn, task_id, TaskStatus.DONE)
        assert updated.result == "częściowy"

    def test_missing_task_is_none(self, conn):
        assert queue_manager.set_status(conn, 9999, TaskStatus.DONE) is None

    def test_finishing_a_task_releases_its_locks(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", task_id)
        queue_manager.set_status(conn, task_id, TaskStatus.DONE)
        assert queue_manager.is_locked(conn, "Notatki/a.md") is False

    def test_failing_a_task_also_releases_its_locks(self, conn):
        """Zadanie, które padło, nie może zostawić notatki zablokowanej."""
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", task_id)
        queue_manager.set_status(conn, task_id, TaskStatus.FAILED, error="boom")
        assert queue_manager.is_locked(conn, "Notatki/a.md") is False

    def test_in_progress_keeps_the_lock(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", task_id)
        queue_manager.set_status(conn, task_id, TaskStatus.IN_PROGRESS)
        assert queue_manager.is_locked(conn, "Notatki/a.md") is True


class TestLocks:
    def test_acquire_and_release(self, conn):
        task_id = add(conn)
        assert queue_manager.acquire_lock(conn, "Notatki/a.md", task_id) is True
        assert queue_manager.is_locked(conn, "Notatki/a.md") is True
        assert queue_manager.release_lock(conn, "Notatki/a.md", task_id) is True
        assert queue_manager.is_locked(conn, "Notatki/a.md") is False

    def test_second_task_cannot_lock_the_same_file(self, conn):
        first = add(conn)
        second = add(conn)
        assert queue_manager.acquire_lock(conn, "Notatki/a.md", first) is True
        assert queue_manager.acquire_lock(conn, "Notatki/a.md", second) is False

    def test_different_files_do_not_collide(self, conn):
        task_id = add(conn)
        assert queue_manager.acquire_lock(conn, "Notatki/a.md", task_id) is True
        assert queue_manager.acquire_lock(conn, "Notatki/b.md", task_id) is True

    def test_a_task_cannot_release_someone_elses_lock(self, conn):
        owner = add(conn)
        intruder = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", owner)
        assert queue_manager.release_lock(conn, "Notatki/a.md", intruder) is False
        assert queue_manager.is_locked(conn, "Notatki/a.md") is True

    def test_releasing_an_absent_lock_is_false(self, conn):
        task_id = add(conn)
        assert queue_manager.release_lock(conn, "Notatki/brak.md", task_id) is False

    def test_get_lock_reports_the_owner(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", task_id)
        assert queue_manager.get_lock(conn, "Notatki/a.md").task_id == task_id

    def test_release_task_locks_clears_all_of_them(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", task_id)
        queue_manager.acquire_lock(conn, "Notatki/b.md", task_id)
        assert queue_manager.release_task_locks(conn, task_id) == 2
        assert queue_manager.list_locks(conn) == []

    def test_deleting_a_task_cascades_to_its_locks(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/a.md", task_id)
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        assert queue_manager.count_locks(conn) == 0

    def test_stale_locks_are_swept(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/stary.md", task_id)
        conn.execute(
            "UPDATE file_locks SET acquired_at = ? WHERE path = ?",
            ("2020-01-01T00:00:00Z", "Notatki/stary.md"),
        )
        assert queue_manager.release_stale_locks(conn, max_age_seconds=3600) == 1
        assert queue_manager.count_locks(conn) == 0

    def test_fresh_locks_survive_the_sweep(self, conn):
        task_id = add(conn)
        queue_manager.acquire_lock(conn, "Notatki/swiezy.md", task_id)
        assert queue_manager.release_stale_locks(conn, max_age_seconds=3600) == 0
        assert queue_manager.count_locks(conn) == 1
