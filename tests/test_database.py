import sqlite3

import pytest

from sql_funcs import insert_any_sql, select_records, validate_sql_columns
from user_funcs import hash_password


def test_required_tables_and_active_loan_index(db):
    tables = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    assert {"users", "books", "book_copies", "loans"} <= tables
    indexes = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='index'"
    )}
    assert "unique_active_loan" in indexes


def test_schema_rejects_invalid_role(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO users (username, password_hash, role) "
                   "VALUES ('invalidrole', 'hash', 'admin')")


def test_schema_rejects_bad_isbn(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO books (name, isbn) VALUES (?, ?)",
                   ("Тест", "123"))


def test_schema_rejects_duplicate_username(db, reader_factory):
    reader_factory("duplicateuser")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                   ("duplicateuser", "dummy_hash"))


def test_validate_sql_columns_whitelist():
    assert validate_sql_columns(("username",), ("abc",), "users", "select")
    assert validate_sql_columns(("password_hash",), ("x",), "users", "select") is None
    assert validate_sql_columns(("username", "username"), ("a", "a"),
                                "users") is None
    assert validate_sql_columns(("username",), ("a",), "no_table") is None
    assert validate_sql_columns(("username",), (), "users") is None
    assert validate_sql_columns(("username",), ("a",), "users", "delete") is None


def test_select_records_one_all_and_not_found(db_path, reader_factory):
    reader_factory("alphauser")
    row, err = select_records(("username",), ("alphauser",),
                              "users", path=db_path)
    assert err is None and row["username"] == "alphauser"
    rows, err = select_records(("username",), ("alphauser",),
                               "users", fetch="all", path=db_path)
    assert err is None and len(rows) == 1
    absent, err = select_records(("username",), ("nobody",),
                                 "users", path=db_path)
    assert absent is None and err is None


def test_select_records_rejects_private_password_hash(db_path, reader_factory):
    reader_factory("alphauser")
    result, error = select_records(("password_hash",), ("abc",),
                                   "users", path=db_path)
    assert result is None and isinstance(error, PermissionError)


def test_select_records_blocks_sql_injection(db_path, reader_factory):
    reader_factory("reader1")
    rows, err = select_records(("username",), ("' OR 1=1 --",),
                               "users", path=db_path)
    assert rows is None and err is None


def test_insert_any_sql_rejects_unknown_column(db_path):
    result = insert_any_sql(("role", "evil_column"), ("reader", "x"),
                            "users", path=db_path)
    assert result is None


def test_insert_any_sql_inserts_valid_user(db_path, db):
    user_id = insert_any_sql(
        ("username", "password_hash", "role"),
        ("inserteduser", hash_password("StrongPass9!"), "reader"),
        "users", path=db_path,
    )
    assert user_id is not None
    assert db.execute("SELECT role FROM users WHERE user_id=?",
                      (user_id,)).fetchone()[0] == "reader"


def test_foreign_key_rejects_orphan_copy(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO book_copies (book_id) VALUES (?)", (999999,))
