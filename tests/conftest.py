import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

import pytest

from book_funcs import insert_book, insert_phys_book
from sql_funcs import init_db
from user_funcs import hash_password, register


PASSWORD = "StrongPass9!"


def isbn13(sequence: int) -> str:
    prefix = f"978{sequence:09d}"
    checksum = sum(int(char) * (1 if i % 2 == 0 else 3)
                   for i, char in enumerate(prefix))
    return prefix + str((-checksum) % 10)


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "isolated_library.db"
    init_db(str(path))
    return str(path)


@pytest.fixture
def db(db_path):
    with closing(sqlite3.connect(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn


@pytest.fixture
def reader_factory(db_path):
    def create(username="reader1", password=PASSWORD):
        user_id, error = register(username, password, password, path=db_path)
        assert error is None, f"Не удалось создать читателя {username}: {error}"
        assert user_id is not None
        return user_id
    return create


@pytest.fixture
def librarian_factory(db_path):
    def create(username="librarian1", password=PASSWORD):
        with closing(sqlite3.connect(db_path)) as conn:
            user_id = conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'librarian')",
                (username, hash_password(password)),
            ).lastrowid
            conn.commit()
            return user_id
    return create


@pytest.fixture
def book_factory(db_path):
    state = {"count": 0}

    def create(name="Тестовая книга", author="Тестовый автор", copies=1):
        state["count"] += 1
        book_id = insert_book(
            isbn13(state["count"]), name, "Описание", author,
            2000, 2020, path=db_path,
        )
        assert book_id is not None
        copy_ids = []
        for _ in range(copies):
            copy_id = insert_phys_book(book_id, path=db_path)
            assert copy_id is not None
            copy_ids.append(copy_id)
        return book_id, copy_ids

    return create


@pytest.fixture
def future_due():
    return (datetime.now(timezone.utc) + timedelta(days=15)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


@pytest.fixture
def past_due():
    return (datetime.now(timezone.utc) - timedelta(days=15)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


@pytest.fixture
def seeded(db_path, reader_factory, librarian_factory, book_factory):
    librarian = librarian_factory()
    reader = reader_factory()
    other_reader = reader_factory("reader2")
    book, copies = book_factory("Дюна", "Фрэнк Герберт", copies=2)
    return {"db_path": db_path, "librarian": librarian, "reader": reader,
            "other_reader": other_reader, "book": book, "copies": copies}
