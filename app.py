from flask import (
    Flask,
    render_template,
    request,
    session,
    url_for,
    redirect,
    abort,
    g,
    flash,
    jsonify,
)
from functools import wraps
from datetime import datetime, timezone, timedelta
import os
from flask_wtf.csrf import CSRFProtect
from dotenv import load_dotenv
import sqlite3 as sq

from book_funcs import get_books, insert_book, insert_phys_book, get_catalog_books
from user_funcs import (
    login as authenticate_user,
    get_current_user,
    register,
    RegisterError,
    LoginError,
    DeletionError,
    get_users_search,
)
from loan_funcs import get_user_loans, validate_date, issue_book, return_book

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ["FLASK_SECRET_KEY"]
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=24)
app.config["SESSION_REFRESH_EACH_REQUEST"] = True
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


csrf = CSRFProtect(app)


@app.before_request
def load_current_user():
    g.user = get_current_user(session)


def api_librarian_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return (
                jsonify(
                    {
                        "success": False,
                        "message": "Для продолжения необходимо войти в аккаунт",
                    }
                ),
                401,
            )

        if g.user["role"] != "librarian":
            return (
                jsonify(
                    {
                        "success": False,
                        "message": "У вас недостаточно прав для доступа к этой странице",
                    }
                ),
                403,
            )
        return func(*args, **kwargs)

    return wrapper


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("Для продолжения необходимо войти в аккаунт", "error")
            return redirect(url_for("index"))
        return func(*args, **kwargs)

    return wrapper


def librarian_required(func):
    @wraps(func)
    @login_required
    def wrapper(*args, **kwargs):
        if g.user["role"] != "librarian":
            flash("У вас недостаточно прав для доступа к этой странице", "error")
            return redirect(url_for("index"))
        return func(*args, **kwargs)

    return wrapper


@app.route("/")
def index():
    return render_template("index.html", library_name="Моя библиотека", user=g.user)


@app.route("/catalog")
def catalog():
    books = get_catalog_books()
    return render_template("catalog.html", books=books)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if username and password:
            user_id, error = authenticate_user(username, password)
            if user_id is not None:
                session.clear()
                session.permanent = True
                session["user_id"] = user_id
                return redirect(url_for("profile"))
            elif error == LoginError.WRONG_LOGIN_OR_PASSWORD:
                flash("Неверное имя пользователя или пароль", "error")
            else:
                flash("Неизвестная ошибка", "error")
            return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/profile")
@login_required
def profile():
    if g.user["role"] == "reader":
        loaned_books, error = get_user_loans(g.user["user_id"])
        if error is not None:
            flash("Внутренняя ошибка", "error")
            return redirect(url_for("index"))
        now = datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None)
        for book in loaned_books.get("loaned", {}):
            due_at = validate_date(book["due_at"])
            if due_at is not None:
                book["is_overdue"] = due_at < now
    else:
        loaned_books = {}
    return render_template("profile.html", user=g.user, loaned_books=loaned_books)


@app.route("/librarian")
@librarian_required
def librarian_panel():
    return render_template("librarian.html")


@app.route("/librarian/issue_book", methods=["POST"])
@librarian_required
def issue_book_route():
    try:
        book_id = int(
            request.form.get(
                "book_id",
            )
        )
        reader_id = int(request.form.get("reader_id"))
        due_at = datetime.fromisoformat(request.form.get("due_at", ""))
        due_at = due_at.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        flash("Некорректные данные формы", "error")
        return redirect(url_for("librarian_panel"))

    if book_id <= 0 or reader_id <= 0:
        flash("Некорректные данные формы", "error")
        return redirect(url_for("librarian_panel"))

    loan_id = issue_book(book_id, reader_id, g.user["user_id"], due_at)
    if loan_id is not None:
        flash(f"Книга успешно выдана! ID выдачи: {loan_id}", "success")
        return redirect(url_for("librarian_panel"))
    flash(f"Ошибка при выдаче", "error")
    return redirect(url_for("librarian_panel"))


@app.route("/librarian/return_book", methods=["POST"])
@librarian_required
def return_book_route():
    try:
        loan_id = int(request.form.get("loan_id"))
        if loan_id <= 0:
            raise ValueError
    except (ValueError, TypeError):
        flash("Некорректные данные формы", "error")
        return redirect(url_for("librarian_panel"))

    if return_book(loan_id, g.user["user_id"]):
        flash(f"Выдача с ID {loan_id} успешно возвращена", "success")
        return redirect(url_for("librarian_panel"))
    flash("Ошибка возврата", "error")
    return redirect(url_for("librarian_panel"))


@app.route("/librarian/add_book", methods=["POST"])
@librarian_required
def add_book_route():
    try:
        isbn = request.form.get("isbn").strip()
        name = request.form.get("name").strip()
        description = request.form.get("description").strip()
        author = request.form.get("author").strip()

        year_raw = request.form.get("year", "").strip()
        year = int(year_raw) if year_raw else None

        publication_year_raw = request.form.get("publication_year", "").strip()
        publication_year = int(publication_year_raw) if publication_year_raw else None

    except (ValueError, TypeError, AttributeError):
        flash("Некорректные данные формы", "error")
        return redirect(url_for("librarian_panel"))

    if (
        book_id := insert_book(isbn, name, description, author, year, publication_year)
    ) is not None:
        flash(f"Книга успешно добавлена в каталог (ID = {book_id})", "success")
        return redirect(url_for("librarian_panel"))

    flash("Ошибка добавления книги", category="error")
    return redirect(url_for("librarian_panel"))


@app.route("/librarian/add_copy", methods=["POST"])
@librarian_required
def add_physical_copy_route():
    try:
        book_id = int(request.form.get("book_id_for_copy"))
        if book_id < 1:
            raise ValueError
    except (ValueError, TypeError):
        flash("Некорректные данные формы", "error")
        return redirect(url_for("librarian_panel"))

    if (phys_id := insert_phys_book(book_id)) is not None:
        flash(f"Успешно добавлен экзмепляр книги (ID = {phys_id})", category="success")
        return redirect(url_for("librarian_panel"))

    flash("Ошибка добавления экземпляра", category="error")
    return redirect(url_for("librarian_panel"))


@app.get("/api/readers")
@api_librarian_required
def search_users():
    mode = request.args.get("mode", "username")
    input_text = request.args.get("reader_search", "")
    page = request.args.get("page", 1, type=int)

    users, pages_total, error = get_users_search(page, input_text, mode)

    code = 200
    if error is not None:
        if isinstance(error, (ValueError, TypeError)):
            error = "Ошибка аргументов"
            code = 400
        elif isinstance(error, sq.Error):
            error = "Внутренняя ошибка"
            code = 500
        else:
            error = "Неизвестная ошибка"
            code = 500
        dct = {"success": False, "message": error}
    else:
        dct = {"success": True, "users": users, "pages_total": pages_total}

    return jsonify(dct), code


@app.get("/api/readers/<int:reader_id>/loans")
@api_librarian_required
def get_reader_loans(reader_id):
    loans, error = get_user_loans(reader_id)
    if error is not None:
        return jsonify({"success": False, "message": "Ошибка доступа к базе данных"}), 500
    return jsonify({
        "success": True,
        "loaned": loans["loaned"]
    }), 200


@app.route("/registration", methods=["GET", "POST"])
def registration():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        password_repeat = request.form.get("password_repeat", "")
        user_id, error = register(username, password, password_repeat)
        if user_id is not None:
            flash("Вы успешно зарегистрировались", "success")
            return jsonify({"success": True, "redirect": url_for("login")}), 201
        elif error is RegisterError.PASSWORDS_NOT_MATCH:
            error_message = "Введённые пароли не совпадают"
            code = 422
        elif error is RegisterError.INVALID_USERNAME:
            error_message = "Некорректное имя пользователя"
            code = 422
        elif error is RegisterError.INVALID_PASSWORD:
            error_message = "Некорректный пароль"
            code = 422
        elif error is RegisterError.USERNAME_TAKEN:
            error_message = "Имя пользователя уже занято"
            code = 409
        else:
            error_message = "Внутренняя ошибка. Пожалуйста, попробуйте позже"
            code = 500
        return jsonify({"success": False, "message": error_message}), code

    return render_template("register.html")
