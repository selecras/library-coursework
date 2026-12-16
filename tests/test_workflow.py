from book_funcs import get_catalog_books
from loan_funcs import get_user_loans, issue_book, return_book
from user_funcs import delete_user, login


def test_complete_issue_return_and_delete_flow(seeded, future_due):
    s = seeded
    user_id, err = login("reader1", "StrongPass9!", path=s["db_path"])
    assert err is None and user_id == s["reader"]

    loan_id = issue_book(s["book"], s["reader"], s["librarian"],
                         future_due, path=s["db_path"])
    assert loan_id is not None

    row = next(row for row in get_catalog_books(path=s["db_path"])
               if row["book_id"] == s["book"])
    assert row["available_copies"] == 1

    loans, err = get_user_loans(s["reader"], path=s["db_path"])
    assert err is None and len(loans["loaned"]) == 1
    assert loans["loaned"][0]["loan_id"] == loan_id
    assert delete_user(s["reader"], path=s["db_path"])[0] is False

    assert return_book(loan_id, s["librarian"], path=s["db_path"])
    loans, err = get_user_loans(s["reader"], path=s["db_path"])
    assert err is None and len(loans["loaned"]) == 0
    assert len(loans["returned"]) == 1

    row = next(row for row in get_catalog_books(path=s["db_path"])
               if row["book_id"] == s["book"])
    assert row["available_copies"] == 2
    assert delete_user(s["reader"], path=s["db_path"]) == (True, None)
