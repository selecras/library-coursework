import sqlite3

import pytest

from user_funcs import delete_user, get_users_search


def test_search_by_username_prefix(db_path, reader_factory):
    alice = reader_factory("alice")
    reader_factory("albert")
    reader_factory("malice")
    rows, pages, error = get_users_search(1, "ali", path=db_path)
    assert error is None and pages == 1
    assert rows == [{"user_id": alice, "username": "alice"}]


def test_search_by_numeric_id_prefix(db_path, reader_factory):
    first = reader_factory("reader1")
    for i in range(2, 15):
        reader_factory(f"reader{i}")
    rows, pages, err = get_users_search(1, "1", mode="id", page_size=20,
                                        path=db_path)
    assert err is None
    assert {r["user_id"] for r in rows} == {1, 10, 11, 12, 13, 14}
    assert pages == 1


def test_numeric_username_not_confused_with_id(db_path, reader_factory):
    first = reader_factory("1225")
    second = reader_factory("reader_1225")
    name_rows, _, err = get_users_search(1, "1225", mode="username",
                                          path=db_path)
    id_rows, _, err2 = get_users_search(1, str(second), mode="id",
                                        path=db_path)
    assert err is None and err2 is None
    assert name_rows == [{"user_id": first, "username": "1225"}]
    assert id_rows == [{"user_id": second, "username": "reader_1225"}]


def test_search_pagination_no_duplicates(db_path, reader_factory):
    ids = [reader_factory(f"match{i:02d}") for i in range(12)]
    pages = []
    for page in (1, 2, 3):
        rows, total, err = get_users_search(page, "match", page_size=5,
                                            path=db_path)
        assert err is None and total == 3
        pages.extend(row["user_id"] for row in rows)
    assert pages == ids


def test_search_beyond_last_page(db_path, reader_factory):
    reader_factory("reader1")
    rows, pages, err = get_users_search(100, "reader", path=db_path)
    assert err is None and rows == [] and pages == 1


def test_search_empty_text_returns_no_results(db_path, reader_factory):
    reader_factory("reader1")
    rows, pages, err = get_users_search(1, "", path=db_path)
    assert (rows, pages, err) == ([], 0, None)


def test_search_escape_literal_underscore(db_path, reader_factory):
    reader_factory("alex_12")
    reader_factory("alexx12")
    rows, total, err = get_users_search(1, "alex_", path=db_path)
    assert err is None and total == 1
    assert [row["username"] for row in rows] == ["alex_12"]


def test_search_escape_literal_percent(db_path, reader_factory):
    reader_factory("alex123")
    rows, total, err = get_users_search(1, "alex%", path=db_path)
    assert err is None and rows == [] and total == 0


def test_search_escape_literal_backslash(db_path, reader_factory):
    reader_factory("alex123")
    rows, total, err = get_users_search(1, "alex\\", path=db_path)
    assert err is None and rows == [] and total == 0


def test_search_filters_librarians_and_soft_deleted(
    db_path, librarian_factory, reader_factory
):
    librarian_factory("matchlib")
    visible_id = reader_factory("matchreader")
    deleted_id = reader_factory("matchdeleted")
    assert delete_user(deleted_id, path=db_path) == (True, None)
    rows, pages, err = get_users_search(1, "match", path=db_path)
    assert err is None and pages == 1
    assert rows == [{"user_id": visible_id, "username": "matchreader"}]


@pytest.mark.parametrize("mode", ["invalid", "", "login", "ID"])
def test_search_invalid_mode(db_path, mode):
    data, pages, err = get_users_search(1, "user", mode=mode, path=db_path)
    assert data is None and pages == 0 and isinstance(err, ValueError)


@pytest.mark.parametrize("page,page_size,error_type", [
    (0, 5, ValueError), (-1, 5, ValueError), (1, 0, ValueError),
    (1, 51, ValueError), ("1", 5, TypeError), (1, "5", TypeError),
])
def test_search_invalid_pagination(db_path, page, page_size, error_type):
    data, pages, err = get_users_search(page, "user", page_size=page_size,
                                        path=db_path)
    assert data is None and pages == 0 and isinstance(err, error_type)


def test_search_rejects_non_string_query(db_path):
    rows, pages, err = get_users_search(1, 12345, path=db_path)
    assert rows is None and pages == 0 and isinstance(err, TypeError)


def test_search_handles_database_error(tmp_path):
    rows, pages, err = get_users_search(
        1, "user", path=str(tmp_path / "missing" / "db.sqlite")
    )
    assert rows is None and pages == 0 and isinstance(err, sqlite3.Error)
