import pytest

from book_funcs import (
    get_books, get_catalog_books, insert_book, insert_phys_book, validate_isbn,
)
from conftest import isbn13
from loan_funcs import issue_book, return_book


@pytest.mark.parametrize("isbn,expected", [
    ("9780306406157", True),
    ("9780306406158", False),
    ("123", False),
    ("978030640615A", False),
    ("", False),
    (" 9780306406157 ", False),
])
def test_isbn_validation(isbn, expected):
    assert validate_isbn(isbn) is expected


def test_insert_book_trims_isbn(db_path):
    book_id = insert_book(" 9780306406157 ", "Книга", path=db_path)
    assert book_id is not None


def test_duplicate_isbn_rejected(db_path):
    assert insert_book(isbn13(10), "Первая", path=db_path)
    assert insert_book(isbn13(10), "Вторая", path=db_path) is None


@pytest.mark.parametrize("year,publication_year", [
    (3000, 3001),
    (-5001, 2000),
    (2002, 2001),
    (2000, -5001),
])
def test_invalid_book_years(db_path, year, publication_year):
    assert insert_book(isbn13(12), "Книга", year=year,
                       publication_year=publication_year, path=db_path) is None


def test_multiple_physical_copies(db_path, db, book_factory):
    book_id, copies = book_factory(copies=4)
    assert len(set(copies)) == 4
    assert db.execute("SELECT COUNT(*) FROM book_copies WHERE book_id=?",
                      (book_id,)).fetchone()[0] == 4


def test_add_copy_to_nonexistent_book_fails(db_path):
    assert insert_phys_book(999999, path=db_path) is None


def test_get_books_selected_columns(db_path, book_factory):
    book_factory("Тест", "Автор")
    rows = get_books(path=db_path, to_get=("name", "author"))
    assert rows == [{"name": "Тест", "author": "Автор"}]
    assert get_books(path=db_path, to_get=("password_hash",)) is None


def test_catalog_excludes_loaned_lost_retired_copies(
    seeded, db, db_path, future_due,
):
    book_id = seeded["book"]
    assert issue_book(book_id, seeded["reader"], seeded["librarian"],
                      future_due, path=db_path) is not None
    rows = get_catalog_books(path=db_path)
    row = next(row for row in rows if row["book_id"] == book_id)
    assert row["available_copies"] == 1
    db.execute("UPDATE book_copies SET status='lost' WHERE book_copy_id=?",
               (seeded["copies"][1],))
    db.commit()
    rows = get_catalog_books(path=db_path)
    row = next(row for row in rows if row["book_id"] == book_id)
    assert row["available_copies"] == 0


def test_catalog_count_restored_after_return(seeded, db_path, future_due):
    loan = issue_book(seeded["book"], seeded["reader"], seeded["librarian"],
                      future_due, path=db_path)
    assert loan is not None
    assert return_book(loan, seeded["librarian"], path=db_path)
    row = next(row for row in get_catalog_books(path=db_path)
               if row["book_id"] == seeded["book"])
    assert row["available_copies"] == 2


def test_book_title_stored_as_data_not_sql(db_path, db):
    title = "'; DROP TABLE users; --"
    ident = insert_book(isbn13(19), title, path=db_path)
    assert ident is not None
    assert db.execute("SELECT name FROM books WHERE book_id=?",
                      (ident,)).fetchone()[0] == title
