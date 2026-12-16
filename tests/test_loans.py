import sqlite3

import pytest

from loan_funcs import (
    get_user_loans, issue_book, return_book, validate_date,
)
from user_funcs import delete_user


@pytest.mark.parametrize("date", [
    "", "2026-99-01 00:00:00", "2026-12-01", None, "bad date",
])
def test_validate_date_invalid(date):
    assert validate_date(date) is None


def test_issue_success_and_one_active_loan(seeded, db, future_due):
    s = seeded
    loan = issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"])
    assert isinstance(loan, int)
    saved = db.execute("SELECT * FROM loans WHERE loan_id=?", (loan,)).fetchone()
    assert saved["book_copy_id"] in s["copies"]
    assert saved["reader_id"] == s["reader"]
    assert saved["returned_at"] is None


def test_issue_two_copies_then_out_of_stock(seeded, future_due):
    s = seeded
    ids = [issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"]) for _ in range(3)]
    assert ids[0] and ids[1] and ids[0] != ids[1]
    assert ids[2] is None


@pytest.mark.parametrize("bad_date", [
    "nonsense", "1900-01-01 00:00:00", "2020-01-01 00:00:00",
])
def test_issue_rejects_invalid_or_past_date(seeded, bad_date):
    s = seeded
    assert issue_book(s["book"], s["reader"], s["librarian"],
                      bad_date, path=s["db_path"]) is None


def test_issue_rejects_wrong_librarian(seeded, future_due):
    s = seeded
    assert issue_book(s["book"], s["reader"], s["other_reader"],
                      future_due, path=s["db_path"]) is None
    assert issue_book(s["book"], s["reader"], 999999,
                      future_due, path=s["db_path"]) is None


def test_issue_rejects_librarian_as_reader(seeded, future_due):
    s = seeded
    assert issue_book(s["book"], s["librarian"], s["librarian"],
                      future_due, path=s["db_path"]) is None


def test_issue_rejects_nonexistent_book_or_reader(seeded, future_due):
    s = seeded
    assert issue_book(99999, s["reader"], s["librarian"],
                      future_due, path=s["db_path"]) is None
    assert issue_book(s["book"], 99999, s["librarian"],
                      future_due, path=s["db_path"]) is None


def test_issue_rejects_deleted_reader(seeded, future_due):
    s = seeded
    assert delete_user(s["reader"], path=s["db_path"]) == (True, None)
    assert issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"]) is None


def test_issue_ignores_non_available_copy(seeded, db, future_due):
    s = seeded
    db.execute("UPDATE book_copies SET status='lost' WHERE book_copy_id=?",
               (s["copies"][0],))
    db.execute("UPDATE book_copies SET status='retired' WHERE book_copy_id=?",
               (s["copies"][1],))
    db.commit()
    assert issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"]) is None


def test_return_success_and_cannot_return_twice(seeded, db, future_due):
    s = seeded
    loan = issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"])
    assert return_book(loan, s["librarian"], path=s["db_path"]) is True
    assert return_book(loan, s["librarian"], path=s["db_path"]) is False
    saved = db.execute("SELECT returned_at, returned_to FROM loans "
                       "WHERE loan_id=?", (loan,)).fetchone()
    assert saved["returned_at"] is not None
    assert saved["returned_to"] == s["librarian"]


def test_return_rejects_reader_permissions(seeded, future_due):
    s = seeded
    loan = issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"])
    assert return_book(loan, s["other_reader"], path=s["db_path"]) is False
    assert return_book(999999, s["librarian"], path=s["db_path"]) is False


def test_return_frees_copy_for_other_user(seeded, future_due):
    s = seeded
    for _ in range(2):
        assert issue_book(s["book"], s["reader"], s["librarian"],
                          future_due, path=s["db_path"]) is not None
    assert issue_book(s["book"], s["other_reader"], s["librarian"],
                      future_due, path=s["db_path"]) is None
    loans, err = get_user_loans(s["reader"], path=s["db_path"])
    assert err is None
    assert return_book(loans["loaned"][0]["loan_id"], s["librarian"],
                       path=s["db_path"])
    assert issue_book(s["book"], s["other_reader"], s["librarian"],
                      future_due, path=s["db_path"]) is not None


def test_get_user_loans_active_and_returned(seeded, future_due):
    s = seeded
    first = issue_book(s["book"], s["reader"], s["librarian"],
                       future_due, path=s["db_path"])
    second = issue_book(s["book"], s["reader"], s["librarian"],
                        future_due, path=s["db_path"])
    assert return_book(first, s["librarian"], path=s["db_path"])
    result, err = get_user_loans(s["reader"], path=s["db_path"])
    assert err is None
    assert {i["loan_id"] for i in result["loaned"]} == {second}
    assert {i["loan_id"] for i in result["returned"]} == {first}
    for loan in result["loaned"] + result["returned"]:
        assert {"name", "author", "loaned_at", "due_at"} <= loan.keys()


def test_get_user_loans_empty_for_new_user(seeded):
    data, err = get_user_loans(seeded["other_reader"], path=seeded["db_path"])
    assert err is None and data == {"loaned": [], "returned": []}


def test_get_user_loans_handles_database_error(tmp_path):
    bad_path = str(tmp_path / "missing_directory" / "db.sqlite")
    data, error = get_user_loans(1, path=bad_path)
    assert data is None and isinstance(error, sqlite3.Error)


def test_partial_unique_index_blocks_duplicate_active_loan(seeded, db, future_due):
    s = seeded
    assert issue_book(s["book"], s["reader"], s["librarian"],
                      future_due, path=s["db_path"]) is not None
    copy_id = s["copies"][0]
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO loans (book_copy_id, reader_id, issued_by, due_at) "
                   "VALUES (?, ?, ?, ?)",
                   (copy_id, s["other_reader"], s["librarian"], future_due))
