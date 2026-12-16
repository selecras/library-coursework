"""HTTP/JSON маршруты Flask и разграничение ролей.

Эти тесты автоматически пропускаются, если зависимости Flask/Flask-WTF
не установлены в окружении. На машине разработчика их нужно установить.
"""

import importlib
import sqlite3
from contextlib import closing

import pytest

from book_funcs import insert_book, insert_phys_book, get_catalog_books
from loan_funcs import get_user_loans, issue_book, return_book
from user_funcs import get_users_search, login, register, RegisterError


@pytest.fixture
def app_env(monkeypatch, db_path):
    pytest.importorskip("flask")
    pytest.importorskip("flask_wtf")
    monkeypatch.setenv("FLASK_SECRET_KEY", "test-secret-only-not-for-production")
    app_module = importlib.import_module("app")
    app = app_module.app
    app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    def current_user(session):
        uid = session.get("user_id")
        if uid is None:
            return None
        with closing(sqlite3.connect(db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT user_id, username, role, created_at FROM users "
                "WHERE user_id=? AND deleted_at IS NULL", (uid,),
            ).fetchone()
            return dict(row) if row else None

    monkeypatch.setattr(app_module, "get_current_user", current_user)
    monkeypatch.setattr(
        app_module, "get_users_search",
        lambda page, input_text, mode: get_users_search(
            page, input_text, mode, path=db_path
        ),
    )
    monkeypatch.setattr(app_module, "get_user_loans",
                        lambda user_id: get_user_loans(user_id, path=db_path))
    monkeypatch.setattr(app_module, "authenticate_user",
                        lambda username, password: login(username, password,
                                                          path=db_path))
    monkeypatch.setattr(app_module, "register",
                        lambda username, password, repeat: register(
                            username, password, repeat, path=db_path
                        ))
    monkeypatch.setattr(app_module, "issue_book",
                        lambda book, reader, librarian, date: issue_book(
                            book, reader, librarian, date, path=db_path
                        ))
    monkeypatch.setattr(app_module, "return_book",
                        lambda loan, librarian: return_book(loan, librarian,
                                                           path=db_path))
    monkeypatch.setattr(app_module, "insert_book",
                        lambda isbn, name, description, author, year, pub_year:
                        insert_book(isbn, name, description, author, year, pub_year,
                                    path=db_path))
    monkeypatch.setattr(app_module, "insert_phys_book",
                        lambda book_id: insert_phys_book(book_id, path=db_path))
    monkeypatch.setattr(app_module, "get_catalog_books",
                        lambda: get_catalog_books(path=db_path))
    yield app_module
    app.config.update(TESTING=False, WTF_CSRF_ENABLED=True)


@pytest.fixture
def client(app_env):
    return app_env.app.test_client()


def authorize(client, user_id):
    with client.session_transaction() as sess:
        sess["user_id"] = user_id


def test_api_search_unauthorized_json(client):
    resp = client.get("/api/readers?reader_search=reader")
    assert resp.status_code == 401
    assert resp.is_json and resp.get_json()["success"] is False


def test_api_search_reader_forbidden(client, reader_factory):
    authorize(client, reader_factory())
    resp = client.get("/api/readers?reader_search=reader")
    assert resp.status_code == 403 and resp.is_json
    assert resp.get_json()["success"] is False


def test_api_search_librarian_success(client, reader_factory, librarian_factory):
    user_id = reader_factory("alex_reader")
    authorize(client, librarian_factory())
    resp = client.get("/api/readers?mode=username&reader_search=alex&page=1")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True and payload["pages_total"] == 1
    assert payload["users"] == [{"user_id": user_id, "username": "alex_reader"}]


def test_api_search_invalid_argument_returns_400(client, librarian_factory):
    authorize(client, librarian_factory())
    resp = client.get("/api/readers?mode=invalid&reader_search=alex")
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_api_loans_unauthorized(client):
    assert client.get("/api/readers/1/loans").status_code == 401


def test_api_loans_reader_forbidden(client, reader_factory):
    authorize(client, reader_factory())
    assert client.get("/api/readers/1/loans").status_code == 403


def test_api_loans_librarian_active_only(client, seeded, future_due):
    s = seeded
    active = issue_book(s["book"], s["reader"], s["librarian"],
                        future_due, path=s["db_path"])
    returned = issue_book(s["book"], s["reader"], s["librarian"],
                          future_due, path=s["db_path"])
    assert return_book(returned, s["librarian"], path=s["db_path"])
    authorize(client, s["librarian"])
    resp = client.get(f"/api/readers/{s['reader']}/loans")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["success"] is True
    assert [item["loan_id"] for item in data["loaned"]] == [active]
    assert {"loan_id", "name", "author", "due_at"} <= data["loaned"][0].keys()


def test_api_loans_db_error_returns_500(client, app_env, librarian_factory,
                                         monkeypatch):
    authorize(client, librarian_factory())
    monkeypatch.setattr(app_env, "get_user_loans",
                        lambda user_id: (None, sqlite3.OperationalError("db offline")))
    resp = client.get("/api/readers/3/loans")
    assert resp.status_code == 500
    assert resp.get_json()["success"] is False
    assert "db offline" not in resp.get_data(as_text=True)


def test_api_search_db_error_returns_500(client, app_env, librarian_factory,
                                          monkeypatch):
    authorize(client, librarian_factory())
    monkeypatch.setattr(app_env, "get_users_search",
                        lambda *args: (None, 0, sqlite3.OperationalError("secret")))
    resp = client.get("/api/readers?reader_search=reader")
    assert resp.status_code == 500
    assert resp.get_json()["success"] is False
    assert "secret" not in resp.get_data(as_text=True)


def test_registration_success_json(client):
    resp = client.post("/registration", data={
        "username": "newreader", "password": "StrongPass9!",
        "password_repeat": "StrongPass9!",
    })
    assert resp.status_code == 201
    assert resp.get_json()["success"] is True


def test_registration_invalid_password_json(client):
    resp = client.post("/registration", data={
        "username": "newreader", "password": "weak",
        "password_repeat": "weak",
    })
    assert resp.status_code == 422
    assert resp.get_json()["success"] is False


def test_registration_duplicate_json(client):
    payload = {"username": "sameuser", "password": "StrongPass9!",
               "password_repeat": "StrongPass9!"}
    assert client.post("/registration", data=payload).status_code == 201
    resp = client.post("/registration", data=payload)
    assert resp.status_code == 409 and resp.get_json()["success"] is False


def test_login_and_profile(client, reader_factory):
    uid = reader_factory("loginuser")
    resp = client.post("/login", data={
        "username": "loginuser", "password": "StrongPass9!",
    })
    assert resp.status_code in (302, 303)
    assert resp.headers["Location"].endswith("/profile")
    assert client.get("/profile").status_code == 200


def test_librarian_page_access_control(client, reader_factory,
                                       librarian_factory):
    assert client.get("/librarian").status_code in (302, 303)
    authorize(client, reader_factory())
    assert client.get("/librarian").status_code in (302, 303)
    authorize(client, librarian_factory())
    assert client.get("/librarian").status_code == 200


def test_issue_return_routes(client, seeded, future_due, db_path):
    s = seeded
    authorize(client, s["librarian"])
    due_as_html = future_due.replace(" ", "T")[:16]
    issued = client.post("/librarian/issue_book", data={
        "book_id": str(s["book"]), "reader_id": str(s["reader"]),
        "due_at": due_as_html,
    })
    assert issued.status_code in (302, 303)
    with closing(sqlite3.connect(db_path)) as conn:
        loan_id = conn.execute("SELECT loan_id FROM loans").fetchone()[0]
    returned = client.post("/librarian/return_book", data={"loan_id": str(loan_id)})
    assert returned.status_code in (302, 303)
    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("SELECT returned_at FROM loans WHERE loan_id=?",
                            (loan_id,)).fetchone()[0] is not None


def test_catalog_available_without_login(client, book_factory):
    book_factory("Дюна", "Фрэнк Герберт")
    resp = client.get("/catalog")
    assert resp.status_code == 200


def test_missing_csrf_token_rejected(client, app_env):
    app_env.app.config["WTF_CSRF_ENABLED"] = True
    resp = client.post("/registration", data={
        "username": "someuser", "password": "StrongPass9!",
        "password_repeat": "StrongPass9!",
    })
    assert resp.status_code == 400
