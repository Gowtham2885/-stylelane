"""Administrator-only creation of named StyleLane accounts."""
import hmac
import re
import secrets
import sqlite3

from flask import abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

ROLES = {"admin": "Administrator", "manager": "Store Manager", "vendor": "Vendor", "customer": "Customer"}


def install_accounts(app, get_db, role_required):
    @app.route("/manage-accounts", methods=["GET", "POST"])
    @role_required("admin")
    def manage_accounts():
        # Confirm account privileges from the database, not from a submitted role.
        with get_db() as conn:
            admin = conn.execute("SELECT role FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        if not admin or admin["role"] != "admin":
            abort(403)

        if "accounts_csrf" not in session:
            session["accounts_csrf"] = secrets.token_urlsafe(32)
        name, email, role = "", "", "customer"
        if request.method == "POST":
            token = request.form.get("csrf_token", "")
            expected = session.get("accounts_csrf", "")
            if not token or not expected or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8")):
                flash("Your form expired. Please try again.", "error")
                return redirect(url_for("manage_accounts"))
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")
            role = request.form.get("role", "")
            if role not in ROLES:
                flash("Select a valid account role.", "error")
            elif not 2 <= len(name) <= 100:
                flash("Enter a full name between 2 and 100 characters.", "error")
            elif len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                flash("Enter a valid email address.", "error")
            elif not 8 <= len(password) <= 128:
                flash("Password must be between 8 and 128 characters.", "error")
            elif password != confirm:
                flash("Passwords do not match.", "error")
            else:
                try:
                    with get_db() as conn:
                        exists = conn.execute("SELECT id FROM users WHERE lower(email) = ?", (email,)).fetchone()
                        if exists:
                            flash("That email address is already registered. Choose a unique email.", "error")
                        else:
                            conn.execute(
                                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                                (name, email, generate_password_hash(password), role),
                            )
                            session.pop("accounts_csrf", None)
                            flash(f"{ROLES[role]} account created for {email}.", "success")
                            return redirect(url_for("manage_accounts"))
                except sqlite3.IntegrityError:
                    flash("That email address is already registered.", "error")
        with get_db() as conn:
            accounts = conn.execute("SELECT id, name, email, role FROM users ORDER BY id DESC").fetchall()
        return render_template("manage_accounts.html", accounts=accounts, roles=ROLES, csrf_token=session["accounts_csrf"], name=name, email=email, selected_role=role)
