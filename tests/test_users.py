from contextlib import closing
import sqlite3

import pytest

import user_funcs
from user_funcs import (
    DeletionError, LoginError, RegisterError, delete_user, get_current_user,
    login, register, validate_password, validate_username,
    verify_password, hash_password,
)
from loan_funcs import issue_book


@pytest.mark.parametrize("username,expected", [
    ("abc", True), ("user_12", True), ("a.b-c", True),
    ("ab", False), ("a" * 17, False), ("_start", False),
    ("-start", False), (".start", False), ("name!", False),
    ("имя", False), ("", False),
])
def test_username_validation(username, expected):
    assert validate_username(username) is expected


@pytest.mark.parametrize("password,expected", [
    ("StrongPass9!", True), ("Short1!", False),
    ("alllowercase9!", False), ("ALLUPPERCASE9!", False),
    ("NoDigitsHere!", False), ("NoSpecial123", False),
    ("White Space9!", False), ("", False),
    ("Valid123!" + "A" * 55, True),
    ("Valid123!" + "A" * 56, False),
])
def test_password_validation(password, expected):
    assert validate_password(password) is expected


def test_hash_and_verify_password():
    hashed = hash_password("StrongPass9!")
    assert hashed and hashed != "StrongPass9!"
    assert verify_password(hashed, "StrongPass9!") is True
    assert verify_password(hashed, "Incorrect9!") is False
    assert verify_password("not-an-argon2-hash", "StrongPass9!") is False


def test_registration_normalizes_username(db_path, db):
    uid, err = register("  User.Name  ", "StrongPass9!", "StrongPass9!",
                        path=db_path)
    assert err is None and uid is not None
    row = db.execute("SELECT username, role, password_hash FROM users "
                     "WHERE user_id=?", (uid,)).fetchone()
    assert row["username"] == "user.name" and row["role"] == "reader"
    assert row["password_hash"] != "StrongPass9!"


def test_duplicate_registration_normalized(db_path, reader_factory):
    reader_factory("sameuser")
    uid, err = register(" SameUser ", "StrongPass9!", "StrongPass9!",
                        path=db_path)
    assert uid is None and err is RegisterError.USERNAME_TAKEN


@pytest.mark.parametrize("username,password,repeat,error", [
    ("user1", "StrongPass9!", "WrongPass9!", RegisterError.PASSWORDS_NOT_MATCH),
    ("ab", "StrongPass9!", "StrongPass9!", RegisterError.INVALID_USERNAME),
    ("user1", "weak", "weak", RegisterError.INVALID_PASSWORD),
])
def test_invalid_registration(db_path, db, username, password, repeat, error):
    uid, got_error = register(username, password, repeat, path=db_path)
    assert uid is None and got_error is error
    assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_registration_db_failure(tmp_path):
    wrong_path = str(tmp_path / "not_created" / "test.db")
    uid, err = register("username1", "StrongPass9!", "StrongPass9!",
                        path=wrong_path)
    assert uid is None and err is RegisterError.DATABASE_ERROR


def test_login_correct_password_and_case_insensitive_username(db_path):
    uid, err = register("UserName1", "StrongPass9!", "StrongPass9!",
                        path=db_path)
    assert err is None
    got_uid, got_err = login(" USERNAME1 ", "StrongPass9!", path=db_path)
    assert got_uid == uid and got_err is None


def test_login_wrong_and_missing_user(db_path, reader_factory):
    reader_factory("reader1")
    for username, password in [("reader1", "WrongPassword9!"),
                               ("nonexistent", "StrongPass9!")]:
        uid, err = login(username, password, path=db_path)
        assert uid is None and err is LoginError.WRONG_LOGIN_OR_PASSWORD


def test_soft_delete_blocks_login(db_path, reader_factory, db):
    uid = reader_factory("deleteduser")
    success, err = delete_user(uid, path=db_path)
    assert success and err is None
    assert db.execute("SELECT deleted_at FROM users WHERE user_id=?",
                      (uid,)).fetchone()[0] is not None
    got_uid, got_err = login("deleteduser", "StrongPass9!", path=db_path)
    assert got_uid is None and got_err is LoginError.WRONG_LOGIN_OR_PASSWORD


def test_cannot_delete_reader_with_active_loans(seeded, future_due):
    loan_id = issue_book(seeded["book"], seeded["reader"],
                         seeded["librarian"], future_due, path=seeded["db_path"])
    assert loan_id is not None
    success, err = delete_user(seeded["reader"], path=seeded["db_path"])
    assert success is False and err is DeletionError.ACTIVE_LOANS


def test_delete_nonexistent_user(db_path):
    success, err = delete_user(99999, path=db_path)
    assert success is False and err is DeletionError.UNKNOWN_ERROR


def test_get_current_user_reads_session_and_ignores_deleted(
    db_path, reader_factory, monkeypatch
):
    uid = reader_factory("sessionuser")
    original_select = user_funcs.select_records
    monkeypatch.setattr(
        user_funcs, "select_records",
        lambda fields, values, table, **kw: original_select(
            fields, values, table, path=db_path, **kw
        ),
    )
    assert get_current_user({}) is None
    data = get_current_user({"user_id": uid})
    assert data["user_id"] == uid and data["username"] == "sessionuser"
    assert data["role"] == "reader"
    assert delete_user(uid, path=db_path) == (True, None)
    assert get_current_user({"user_id": uid}) is None
