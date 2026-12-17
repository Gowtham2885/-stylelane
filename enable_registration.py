"""Run this file from your StyleLane project folder to enable customer registration."""
from pathlib import Path
from datetime import datetime
import re
import shutil
import sys

MODULE = '"""StyleLane customer self-registration; uses the existing SQLite users table."""\nimport re\nimport secrets\nimport hmac\nimport sqlite3\n\nfrom flask import render_template, request, redirect, url_for, flash, session\nfrom werkzeug.security import generate_password_hash\n\n\ndef install_registration(app, get_db):\n    @app.route("/register", methods=["GET", "POST"])\n    def register():\n        if "user_id" in session:\n            return redirect(url_for("dashboard"))\n        if "registration_csrf" not in session:\n            session["registration_csrf"] = secrets.token_urlsafe(32)\n        name = ""\n        email = ""\n        if request.method == "POST":\n            token = request.form.get("csrf_token", "")\n            expected = session.get("registration_csrf", "")\n            if not token or not expected or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8")):\n                flash("Your form expired. Please try again.", "error")\n                return redirect(url_for("register"))\n            name = request.form.get("name", "").strip()\n            email = request.form.get("email", "").strip().lower()\n            password = request.form.get("password", "")\n            confirm = request.form.get("confirm_password", "")\n            if not 2 <= len(name) <= 100:\n                flash("Please enter a name between 2 and 100 characters.", "error")\n            elif len(email) > 254 or not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", email):\n                flash("Please enter a valid email address.", "error")\n            elif not 8 <= len(password) <= 128:\n                flash("Password must be between 8 and 128 characters.", "error")\n            elif password != confirm:\n                flash("Passwords do not match.", "error")\n            else:\n                try:\n                    # The role is always customer. No form value can grant staff privileges.\n                    hashed_password = generate_password_hash(password)\n                    with get_db() as conn:\n                        duplicate = conn.execute(\n                            "SELECT id FROM users WHERE lower(email) = ?", (email,)\n                        ).fetchone()\n                        if duplicate:\n                            flash("This email is already registered. Please sign in.", "error")\n                        else:\n                            conn.execute(\n                                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",\n                                (name, email, hashed_password, "customer"),\n                            )\n                            session.pop("registration_csrf", None)\n                            flash("Account created! Sign in using your customer account.", "success")\n                            return redirect(url_for("login"))\n                except sqlite3.IntegrityError:\n                    flash("This email is already registered. Please sign in.", "error")\n        return render_template(\n            "register.html", csrf_token=session["registration_csrf"], name=name, email=email\n        )\n'
REGISTER_TEMPLATE = '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">\n<title>Create account | StyleLane</title>\n<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/stylelane-pro.css\') }}">\n<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/stylelane-signature.css\') }}">\n<script defer src="{{ url_for(\'static\', filename=\'js/stylelane-pro.js\') }}"></script>\n<style>.sl-register .sl-login-form{margin:24px auto}.sl-register .sl-login-form h1{font-size:clamp(30px,3vw,42px)}.sl-register .sl-login-form label{margin-top:12px}.sl-register .sl-login-form form{margin-top:18px}.sl-register .sl-full{margin-top:20px}.sl-register .sl-register-note{margin-top:17px;text-align:center;font-size:14px}.sl-register .sl-register-note a{color:#8debf2;font-weight:650;text-decoration:underline}.sl-register .sl-login-image{position:sticky;top:0;max-height:100vh}.sl-register .sl-login-content{padding-top:28px;padding-bottom:28px}.sl-register .sl-register-note{color:#aebbd6}@media(max-width:760px){.sl-register .sl-login-image{position:static;max-height:none}.sl-register .sl-login-form{margin:18px auto}}</style>\n</head>\n<body class="sl-login sl-register"><main class="sl-login-shell">\n<section class="sl-login-image"><a class="sl-brand" href="{{ url_for(\'home\') }}"><span class="sl-logo">S</span>StyleLane.</a><div><h1>Find your style.<br>Stay connected.</h1><p>Explore the collection and keep track of your orders.</p></div></section>\n<section class="sl-login-content"><a class="sl-link" href="{{ url_for(\'login\') }}">← Back to sign in</a>\n<div class="sl-login-form"><p class="sl-eyebrow">YOUR CUSTOMER ACCOUNT</p><h1>Create your account.</h1><p class="sl-muted">Join StyleLane to discover products and manage your orders.</p>\n{% with messages = get_flashed_messages(with_categories=true) %}{% for category,message in messages %}<div class="sl-alert" role="alert">{{ message }}</div>{% endfor %}{% endwith %}\n<form method="POST" action="{{ url_for(\'register\') }}">\n<input type="hidden" name="csrf_token" value="{{ csrf_token }}">\n<label for="name">Full name</label><input id="name" type="text" name="name" value="{{ name }}" placeholder="Enter your full name" autocomplete="name" minlength="2" maxlength="100" required>\n<label for="email">Email address</label><input id="email" type="email" name="email" value="{{ email }}" placeholder="you@example.com" autocomplete="email" maxlength="254" required>\n<label for="password">Password</label><div class="sl-password"><input id="password" type="password" name="password" placeholder="At least 8 characters" autocomplete="new-password" minlength="8" maxlength="128" required><button type="button" data-password="password" aria-label="Show password">Show</button></div>\n<label for="confirm_password">Confirm password</label><div class="sl-password"><input id="confirm_password" name="confirm_password" type="password" placeholder="Re-enter your password" autocomplete="new-password" minlength="8" maxlength="128" required><button type="button" data-password="confirm_password" aria-label="Show password">Show</button></div>\n<button class="sl-btn sl-btn-primary sl-full" type="submit">Create account <span aria-hidden="true">→</span></button>\n</form>\n<p class="sl-register-note">Already registered? <a href="{{ url_for(\'login\') }}">Sign in</a></p>\n</div><small class="sl-muted">© 2026 StyleLane</small>\n</section></main></body></html>\n'

INSERT = """# STYLELANE_REGISTRATION_BEGIN
from stylelane_registration import install_registration
install_registration(app, get_db)
# STYLELANE_REGISTRATION_END

"""
LINK = """<p class="sl-register-note" style="margin:19px 0 0;text-align:center;font-size:14px;color:#aebbd6">New to StyleLane? <a href="{{ url_for('register') }}" style="color:#8debf2;font-weight:700;text-decoration:underline">Create an account</a></p>"""

def main():
    root = Path(__file__).resolve().parent
    app = root / "app.py"
    login = root / "templates" / "login.html"
    module = root / "stylelane_registration.py"
    register = root / "templates" / "register.html"
    if not app.is_file() or not login.is_file():
        raise SystemExit("Please copy enable_registration.py into your StyleLane project folder, beside app.py, then run it again.")
    app_text = app.read_text(encoding="utf-8-sig")
    login_text = login.read_text(encoding="utf-8-sig")
    installed = "# STYLELANE_REGISTRATION_BEGIN" in app_text
    if not installed and (re.search(r"""["']/register["']""", app_text) or module.exists() or register.exists()):
        raise SystemExit("A registration implementation already exists. Nothing changed; please inspect your existing registration code.")
    if installed and (not module.exists() or not register.exists()):
        # Allow restoration of missing files from an interrupted installation.
        pass
    if not installed:
        pattern = r"""(?m)^@app\.route\(\s*['"]/login['"]"""
        match = re.search(pattern, app_text)
        if not match:
            raise SystemExit("Could not locate the existing login route in app.py. Nothing changed.")
        if not re.search(r"(?m)^def get_db\(", app_text):
            raise SystemExit("Expected get_db() function not found. Nothing changed.")
        app_text = app_text[:match.start()] + INSERT + app_text[match.start():]
    if "url_for('register')" not in login_text and 'url_for("register")' not in login_text:
        matches = list(re.finditer(r"</form\s*>", login_text, re.IGNORECASE))
        if len(matches) != 1:
            raise SystemExit("Could not safely identify a single login form. Nothing changed.")
        pos = matches[0].end()
        login_text = login_text[:pos] + LINK + login_text[pos:]
    compile(app_text, str(app), "exec")
    compile(MODULE, str(module), "exec")
    updates = {app: app_text, login: login_text, module: MODULE, register: REGISTER_TEMPLATE}
    backup = root / ("registration_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    backup.mkdir()
    originals = {}
    for path in updates:
        if path.exists():
            target = backup / path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
            originals[path] = target
    try:
        for path, contents in updates.items():
            temporary = path.with_name(path.name + ".registration-tmp")
            temporary.write_text(contents, encoding="utf-8")
            temporary.replace(path)
    except Exception:
        for path in updates:
            if path in originals:
                shutil.copy2(originals[path], path)
            elif path.exists():
                path.unlink()
            temporary = path.with_name(path.name + ".registration-tmp")
            if temporary.exists():
                temporary.unlink()
        raise
    print("Registration enabled successfully! Your database has not been modified.")
    print("Backup saved:", backup.name)
    print("Now run: python app.py")
    print("Open Login > Create an account.")

if __name__ == "__main__":
    main()
