"""StyleLane customer self-registration; uses the existing SQLite users table."""
import re
import secrets
import hmac
import sqlite3

from flask import render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash


def install_registration(app, get_db):
    @app.route("/register", methods=["GET", "POST"])
    def register():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        if "registration_csrf" not in session:
            session["registration_csrf"] = secrets.token_urlsafe(32)
        name = ""
        email = ""
        if request.method == "POST":
            token = request.form.get("csrf_token", "")
            expected = session.get("registration_csrf", "")
            if not token or not expected or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8")):
                flash("Your form expired. Please try again.", "error")
                return redirect(url_for("register"))
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm_password", "")
            if not 2 <= len(name) <= 100:
                flash("Please enter a name between 2 and 100 characters.", "error")
            elif len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                flash("Please enter a valid email address.", "error")
            elif not 8 <= len(password) <= 128:
                flash("Password must be between 8 and 128 characters.", "error")
            elif password != confirm:
                flash("Passwords do not match.", "error")
            else:
                try:
                    # The role is always customer. No form value can grant staff privileges.
                    hashed_password = generate_password_hash(password)
                    with get_db() as conn:
                        duplicate = conn.execute(
                            "SELECT id FROM users WHERE lower(email) = ?", (email,)
                        ).fetchone()
                        if duplicate:
                            flash("This email is already registered. Please sign in.", "error")
                        else:
                            conn.execute(
                                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                                (name, email, hashed_password, "customer"),
                            )
                            session.pop("registration_csrf", None)
                            flash("Account created! Sign in using your customer account.", "success")
                            return redirect(url_for("login"))
                except sqlite3.IntegrityError:
                    flash("This email is already registered. Please sign in.", "error")
        return render_template(
            "register.html", csrf_token=session["registration_csrf"], name=name, email=email
        )
