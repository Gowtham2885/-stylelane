"""Enable the administrator-only account-management screen for StyleLane."""
from pathlib import Path
from datetime import datetime
import re
import shutil

MODULE = '"""Administrator-only creation of named StyleLane accounts."""\nimport hmac\nimport re\nimport secrets\nimport sqlite3\n\nfrom flask import abort, flash, redirect, render_template, request, session, url_for\nfrom werkzeug.security import generate_password_hash\n\nROLES = {"admin": "Administrator", "manager": "Store Manager", "vendor": "Vendor", "customer": "Customer"}\n\n\ndef install_accounts(app, get_db, role_required):\n    @app.route("/manage-accounts", methods=["GET", "POST"])\n    @role_required("admin")\n    def manage_accounts():\n        # Confirm account privileges from the database, not from a submitted role.\n        with get_db() as conn:\n            admin = conn.execute("SELECT role FROM users WHERE id = ?", (session["user_id"],)).fetchone()\n        if not admin or admin["role"] != "admin":\n            abort(403)\n\n        if "accounts_csrf" not in session:\n            session["accounts_csrf"] = secrets.token_urlsafe(32)\n        name, email, role = "", "", "customer"\n        if request.method == "POST":\n            token = request.form.get("csrf_token", "")\n            expected = session.get("accounts_csrf", "")\n            if not token or not expected or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8")):\n                flash("Your form expired. Please try again.", "error")\n                return redirect(url_for("manage_accounts"))\n            name = request.form.get("name", "").strip()\n            email = request.form.get("email", "").strip().lower()\n            password = request.form.get("password", "")\n            confirm = request.form.get("confirm_password", "")\n            role = request.form.get("role", "")\n            if role not in ROLES:\n                flash("Select a valid account role.", "error")\n            elif not 2 <= len(name) <= 100:\n                flash("Enter a full name between 2 and 100 characters.", "error")\n            elif len(email) > 254 or not re.fullmatch(r"[^\\s@]+@[^\\s@]+\\.[^\\s@]+", email):\n                flash("Enter a valid email address.", "error")\n            elif not 8 <= len(password) <= 128:\n                flash("Password must be between 8 and 128 characters.", "error")\n            elif password != confirm:\n                flash("Passwords do not match.", "error")\n            else:\n                try:\n                    with get_db() as conn:\n                        exists = conn.execute("SELECT id FROM users WHERE lower(email) = ?", (email,)).fetchone()\n                        if exists:\n                            flash("That email address is already registered. Choose a unique email.", "error")\n                        else:\n                            conn.execute(\n                                "INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",\n                                (name, email, generate_password_hash(password), role),\n                            )\n                            session.pop("accounts_csrf", None)\n                            flash(f"{ROLES[role]} account created for {email}.", "success")\n                            return redirect(url_for("manage_accounts"))\n                except sqlite3.IntegrityError:\n                    flash("That email address is already registered.", "error")\n        with get_db() as conn:\n            accounts = conn.execute("SELECT id, name, email, role FROM users ORDER BY id DESC").fetchall()\n        return render_template("manage_accounts.html", accounts=accounts, roles=ROLES, csrf_token=session["accounts_csrf"], name=name, email=email, selected_role=role)\n'
TEMPLATE = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Account Management | StyleLane</title>\n<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/stylelane-pro.css\') }}">\n<style>\n*{box-sizing:border-box}body{font-family:Inter,"Segoe UI",system-ui,sans-serif;margin:0;background:radial-gradient(ellipse at 90% 0%,#2c2448,transparent 55%),#0b1323;color:#ecf3ff;min-height:100vh}.ac-nav{background:#17243a;border-bottom:1px solid #84a6d22d;display:flex;justify-content:space-between;align-items:center;padding:17px max(22px,5vw);gap:20px}.ac-nav a{color:#a7f2f2;text-decoration:none;font-size:14px;font-weight:650}.ac-brand{font-size:23px!important;font-weight:750;color:white!important}.ac-main{max-width:1320px;margin:auto;padding:35px 22px}.ac-main header h1{font-size:38px;letter-spacing:-1.8px;margin:0 0 8px;color:#f1f5ff;text-align:left}.ac-main header p{color:#a8bdd4;margin:0 0 26px}.ac-grid{display:grid;grid-template-columns:minmax(260px,.85fr) minmax(0,1.3fr);gap:20px}.ac-card{background:linear-gradient(135deg,#1c2a3f,#1c2239);border:1px solid #7d9cc745;border-radius:15px;padding:24px;box-shadow:0 15px 35px #0003;animation:ac-in .45s both;min-width:0}.ac-card h2{font-size:21px;margin:0 0 17px;color:#eef5ff}.ac-form label{display:block;margin:13px 0 6px;color:#cbd9ed;font-weight:600;font-size:13px}.ac-form input:not([type=hidden]),.ac-form select{width:100%;background:#122039;color:#ebf5ff;border:1px solid #526782;border-radius:8px;padding:12px;font-size:14px;outline:none;margin:0}.ac-form input:focus,.ac-form select:focus{border-color:#75e9f1;box-shadow:0 0 0 2px #75e9f12b}.ac-form button{background:linear-gradient(100deg,#55e4ee,#96acff);border:none;border-radius:8px;color:#101e32;font-weight:750;width:100%;padding:13px;font-size:14px;margin:18px 0 0;cursor:pointer}.ac-form button:hover{box-shadow:0 0 25px #55e4ee40}.ac-note{font-size:12px;color:#a0b4d0;margin:10px 0 0;line-height:1.6}.ac-table-wrap{overflow:auto}.ac-table{width:100%;border-collapse:collapse;font-size:13px;text-align:left;color:#e4edff;min-width:360px}.ac-table th,.ac-table td{padding:12px 8px;border-bottom:1px solid #748db627;overflow-wrap:anywhere}.ac-table th{color:#acc6df;font-weight:650;text-align:left;background:#182a41}.ac-table tr:hover td{background:#62dfe510}.ac-role{font-size:11px;border:1px solid #68dce045;border-radius:20px;color:#a9f1eb;padding:4px 8px;white-space:nowrap}.ac-message{border:1px solid #84e7ce77;border-radius:8px;padding:11px;color:#c1ffe7;background:#1b4a43;margin-bottom:13px}.ac-message.error{border-color:#e992a277;color:#ffd1d9;background:#492c3d}@keyframes ac-in{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}@media(max-width:800px){.ac-grid{grid-template-columns:1fr}.ac-card{padding:18px}.ac-main{padding:25px 15px}.ac-main header h1{font-size:31px}}@media(prefers-reduced-motion:reduce){.ac-card{animation:none}}\n</style></head><body>\n<nav class="ac-nav"><a class="ac-brand" href="{{ url_for(\'admin\') }}">StyleLane.</a><a href="{{ url_for(\'admin\') }}">← Admin dashboard</a></nav>\n<main class="ac-main"><header><h1>Manage accounts</h1><p>Create your own accounts for any role in StyleLane.</p></header>\n{% with messages=get_flashed_messages(with_categories=true) %}{% for category,message in messages %}<div class="ac-message {{ category }}" role="alert">{{ message }}</div>{% endfor %}{% endwith %}\n<div class="ac-grid"><section class="ac-card"><h2>Create account</h2>\n<form class="ac-form" method="POST" action="{{ url_for(\'manage_accounts\') }}">\n<input type="hidden" name="csrf_token" value="{{ csrf_token }}">\n<label for="name">Full name</label><input id="name" name="name" value="{{ name }}" minlength="2" maxlength="100" required autocomplete="name">\n<label for="email">Email address</label><input id="email" name="email" type="email" value="{{ email }}" maxlength="254" required autocomplete="email">\n<label for="role">Account role</label><select id="role" name="role">{% for key,label in roles.items() %}<option value="{{ key }}" {% if selected_role==key %}selected{% endif %}>{{ label }}</option>{% endfor %}</select>\n<p class="ac-note">For vendors, use the same email as the vendor record in Vendor Management to view assigned shipments.</p>\n<label for="password">Password</label><input id="password" name="password" type="password" minlength="8" maxlength="128" autocomplete="new-password" required placeholder="At least 8 characters">\n<label for="confirm_password">Confirm password</label><input id="confirm_password" name="confirm_password" type="password" minlength="8" maxlength="128" autocomplete="new-password" required>\n<button type="submit">Create account →</button></form></section>\n<section class="ac-card"><h2>Existing accounts ({{ accounts|length }})</h2><div class="ac-table-wrap"><table class="ac-table"><thead><tr><th>Name</th><th>Email address</th><th>Role</th></tr></thead><tbody>{% for account in accounts %}<tr><td>{{ account.name }}</td><td>{{ account.email }}</td><td><span class="ac-role">{{ roles.get(account.role,account.role) }}</span></td></tr>{% endfor %}</tbody></table></div></section>\n</div></main></body></html>\n'
INSERT = """# STYLELANE_ACCOUNTS_BEGIN
from stylelane_accounts import install_accounts
install_accounts(app, get_db, role_required)
# STYLELANE_ACCOUNTS_END

"""
LINK = """<a href="{{ url_for('manage_accounts') }}">Manage Accounts</a>\n        """

def main():
    root = Path(__file__).resolve().parent
    app = root / "app.py"
    admin = root / "templates" / "admin.html"
    module = root / "stylelane_accounts.py"
    template = root / "templates" / "manage_accounts.html"
    if not app.is_file() or not admin.is_file():
        raise SystemExit("Copy enable_account_management.py beside app.py in StyleLane and run it again.")
    app_text=app.read_text(encoding="utf-8-sig")
    admin_text=admin.read_text(encoding="utf-8-sig")
    if "# STYLELANE_ACCOUNTS_BEGIN" not in app_text:
        if module.exists() or template.exists() or re.search(r"""["']/manage-accounts["']""",app_text):
            raise SystemExit("Account management already exists. No changes were made.")
        match=re.search(r"""(?m)^@app\.route\(\s*['"]/admin['"]""",app_text)
        if not match or not re.search(r"(?m)^def role_required\(",app_text) or not re.search(r"(?m)^def get_db\(",app_text):
            raise SystemExit("Could not locate the existing administrator route. No changes were made.")
        app_text=app_text[:match.start()]+INSERT+app_text[match.start():]
    if "url_for('manage_accounts')" not in admin_text and 'url_for("manage_accounts")' not in admin_text:
        match=re.search(r'''<a\b[^>]*href\s*=\s*["']\s*\{\{\s*url_for\(\s*['"]logout['"]\s*\)\s*\}\}\s*["'][^>]*>''',admin_text,re.I)
        if not match:
            raise SystemExit("Could not locate the existing Logout link. No changes were made.")
        admin_text=admin_text[:match.start()]+LINK+admin_text[match.start():]
    compile(app_text,str(app),"exec")
    compile(MODULE,str(module),"exec")
    updates={app: app_text,admin: admin_text,module: MODULE,template: TEMPLATE}
    backup=root/("account_management_backup_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    backup.mkdir()
    originals={}
    for path in updates:
        if path.exists():
            target=backup/path.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(path,target)
            originals[path]=target
    try:
        for path,content in updates.items():
            temporary=path.with_name(path.name+".accounts-tmp")
            temporary.write_text(content,encoding="utf-8")
            temporary.replace(path)
    except Exception:
        for path in updates:
            if path in originals: shutil.copy2(originals[path],path)
            elif path.exists(): path.unlink()
            temporary=path.with_name(path.name+".accounts-tmp")
            if temporary.exists(): temporary.unlink()
        raise
    print("Account management enabled successfully!")
    print("Backup saved:",backup.name)
    print("Run python app.py, sign in as administrator, then click Manage Accounts.")
    print("Your database and existing registration remain unchanged until you create an account.")

if __name__=="__main__":
    main()
