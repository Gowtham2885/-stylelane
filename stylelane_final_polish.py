"""Apply StyleLane's editorial polish without changing the database or Python app."""
from pathlib import Path
from datetime import datetime
import shutil
import re
import sys

CSS = "/* StyleLane — shared editorial retail palette and interaction details. */\n:root {\n  --sl-bg: #f5f6f3;\n  --sl-surface: #fff;\n  --sl-text: #1e302b;\n  --sl-muted: #596b63;\n  --sl-brand: #245b49;\n  --sl-deep: #172f2a;\n  --sl-line: #dfe6df;\n  --sl-radius: 12px;\n  --sl-shadow: 0 8px 24px #1d362414;\n}\n:where(body) { -webkit-font-smoothing: antialiased; }\n:where(button, a, input, select, textarea):focus-visible { outline: 3px solid #72b99a; outline-offset: 3px; }\n.sl-brand .sl-logo { background: #245b49; color: #f0edda; }\n.sl-btn, .sl-app button { font-weight: 600; }\n.sl-btn-primary:hover { filter: none; }\n.sl-app .card, .sl-app .chart-card, .sl-app .recent, .sl-app .table-box {\n  border-radius: 12px !important; box-shadow: 0 2px 8px #20362c06 !important;\n}\n.sl-app .card:hover, .sl-app .chart-card:hover {\n  transform: translateY(-2px); box-shadow: 0 8px 20px #20362c12 !important;\n}\n.sl-app :is(.card h2,.number), .sl-price, .sl-count, .ac-table {\n  font-variant-numeric: tabular-nums;\n}\n.sl-app .card h3 { line-height: 1.4; }\n.sl-app td { line-height: 1.5; }\n.sl-app th { font-size: 12px; }\n.sl-app :is(.table-box,.recent,.table-container) { scrollbar-color: #aabbb1 transparent; }\n.sl-app .product-thumb, .sl-table-thumb, .sl-product-photo { border-radius: 8px; }\n.sl-shop .sl-product-card { border-radius: 12px; }\n.sl-shop .sl-product-card:hover { transform: translateY(-3px); box-shadow: 0 10px 25px #20362c16; }\n.sl-shop .sl-product-card:hover .sl-product-img { transform: scale(1.045); }\n.sl-shop .sl-section-heading .sl-eyebrow { display:none; }\n\n/* A quiet, cinematic stage for the interactive workspace preview. */\n.sg-home { --nl-cyan: #9ad9ba; --sg-coral: #9ad9ba; --sg-ink: #182c27; --sg-paper: #f5f2e9; }\n.sg-home .nl-hero-shell { background: radial-gradient(ellipse at 74% 45%, #294d42 0, transparent 58%), #101f1c; }\n.sg-home .nl-hero-shell:after { background: radial-gradient(600px circle at var(--mx) var(--my), #e7efc80a, transparent 60%); }\n.sg-home .nl-aurora { background: radial-gradient(ellipse at 70% 50%, #78b99a22, transparent 50%); filter:blur(65px); animation-duration: 22s; }\n.sg-home .nl-stars, .sg-home .nl-floor, .sg-home .nl-orbit-back { display:none; }\n.sg-home .sg-progress i { background:#99d3b1; box-shadow:none; }\n.sg-home .nl-nav .cm-logo { background:#3a785f; box-shadow:none; }\n.sg-home .nl-nav .cm-brand > span:last-child { color:#a9d9bc; }\n.sg-home .nl-nav-cta { background:#e2f1de; color:#18382b; border-color:transparent; box-shadow:none; }\n.sg-home .nl-hero-copy h1 { font-size:clamp(42px,5.2vw,78px); letter-spacing:-.056em; line-height:1.04; }\n.sg-home .nl-hero-copy h1 .sg-accent-line { color:#b2d9ae; background:none; -webkit-text-fill-color:currentColor; animation:sg-title-in .7s .27s both; }\n.sg-home .nl-hero-copy > p:not(.nl-overline) { color:#c1d1c8; }\n.sg-home .nl-overline { color:#b2d9ae; letter-spacing:.14em; }\n.sg-home .nl-hero-copy .nl-cta, .sg-home .nl-final .nl-cta { background:#c7e1b7; color:#172e26; box-shadow:none; border-radius:8px; }\n.sg-home .nl-cta:after { display:none; }\n.sg-home .nl-cta:hover { background:#d9edce; box-shadow:0 8px 24px #0003; }\n.sg-home .sg-secondary { color:#c8d9cf; }\n.sg-home .nl-window { background:#3d534c; border-color:#61796d; box-shadow:0 24px 55px #0007,0 0 24px #91d3b319; }\n.sg-home .nl-window-bar { background:#192d27; }\n.sg-home .nl-window-body { background:#1a2e29; }\n.sg-home .nl-preview-side { background:#14251f; }\n.sg-home .nl-window-float { animation-duration:8s; }\n.sg-home .nl-orbit { background:linear-gradient(90deg,transparent,#8bc29b,#d6e2ac,transparent) border-box; opacity:.58; animation-duration:9s; }\n.sg-home .nl-float-card { background:#263c33; border-color:#728c7a80; box-shadow:0 10px 30px #0005; animation-duration:8s; }\n.sg-home .nl-float-card:hover { scale:1.04; box-shadow:0 12px 32px #0006; }\n.sg-home .nl-float-stat { display:none; }\n.sg-home .nl-main { background:#13251f; }\n.sg-home .sg-platform { background:#f5f2e9; color:#243a31; }\n.sg-home .sg-platform .nl-overline { color:#577763; }\n.sg-home .sg-platform .nl-glass-card { background:#fffdfa; border-color:#dedfd4; box-shadow:0 3px 12px #20362c09; }\n.sg-home .sg-platform .nl-glass-card:hover { border-color:#8baa91; box-shadow:0 8px 18px #20362c12; }\n.sg-home .sg-platform .nl-glass-card h3 { color:#243a31; }\n.sg-home .sg-platform .nl-glass-card p { color:#5e6c63; }\n.sg-home .sg-platform .nl-feature-icon { background:#e7eee1; color:#37644c; border-color:#d7e4d7; }\n.sg-home .sg-ink-cta { background:#245b49; color:white; }\n.sg-home .nl-final-card { transform:none; border-color:#88ac9877; box-shadow:0 20px 60px #0005; background:#20382e; }\n.sg-home .sg-spotlight-beam { opacity:.35; }\n.sg-home .nl-catalog-card { border-color:#a4b9a333; }\n.sg-home .nl-catalog-card:hover { box-shadow:0 8px 24px #0003; }\n.sg-home .sg-motion-toggle,.sg-home .sg-play { background:#ffffff09; border-color:#b7d1bf40; color:#d0e3d5; }\n.sg-home .sg-motion-toggle:hover,.sg-home .sg-play:hover { background:#ffffff14; border-color:#b7d1bf; }\n\n/* Account screens match the brand without moving light effects over forms. */\n.sl-login .sl-login-content { background:#172c25; color:#f4f6f0; }\n.sl-login .sl-login-content .sl-muted, .sl-login .sl-login-content .sl-eyebrow { color:#b1c4b8; }\n.sl-login .sl-login-content .sl-link, .sl-login .sl-login-form .sl-password button { color:#bfe1c3; }\n.sl-login .sl-login-content .sl-login-form label { color:#e0e9df; }\n.sl-login .sl-login-form input,.sl-login .sl-login-form select { background:#21392f; color:#f4f6f0; border-color:#5d7568; }\n.sl-login .sl-login-form input::placeholder { color:#a7b9ad; }\n.sl-login .sl-login-form input:focus,.sl-login .sl-login-form select:focus { outline-color:#a5d6ad; }\n.sl-login .sl-login-form .sl-btn-primary { background:#c7e1b7!important;color:#172e26!important;box-shadow:none; }\n.sl-login .sl-login-image:after { display:none; }\n.sl-login .sl-login-image { background-image:linear-gradient(0deg,#14261de8,transparent 75%),url('../images/brand/boutique.webp'); }\n.sl-login .sl-register-note { color:#b1c4b8!important; }\n.sl-login .sl-register-note a { color:#bfe1c3!important; }\n\n/* Dashboard: fewer effects, clearer data hierarchy. */\n.sl-admin.nl-admin,.sl-admin.nl-admin .main { background:#142720!important;color:#ecf2e9!important; }\n.sl-admin.nl-admin .sidebar { background:#10221c!important;border-right:1px solid #314d3e; }\n.sl-admin.nl-admin .sidebar .sl-logo { background:#c7e1b7;color:#243b2e;box-shadow:none; }\n.sl-admin.nl-admin .sidebar a:hover,.sl-admin.nl-admin .sidebar a.active { background:#2e503e!important;color:#eff8e9!important;box-shadow:none; }\n.sl-admin.nl-admin .card,.sl-admin.nl-admin .chart-card,.sl-admin.nl-admin .recent { background:#20372d!important;border:1px solid #3d5748!important;box-shadow:none!important;color:#ecf2e9!important; }\n.sl-admin.nl-admin .card:hover,.sl-admin.nl-admin .chart-card:hover { border-color:#83ab8d!important;transform:translateY(-2px);box-shadow:0 8px 18px #0002!important; }\n.sl-admin.nl-admin .card:after { display:none; }\n.sl-admin.nl-admin .card h2,.sl-admin.nl-admin .header h1 { color:#edf3e9!important; }\n.sl-admin.nl-admin .header p,.sl-admin.nl-admin .card p,.sl-admin.nl-admin .card h3,.sl-admin.nl-admin .chart-card h3 { color:#b7cbbd!important; }\n.sl-admin.nl-admin .admin-label { background:#213b2e;color:#d0e7cb;border-color:#4f6b59; }\n.sl-admin.nl-admin .sl-btn-primary { background:#c7e1b7!important;color:#172e26!important;box-shadow:none; }\n.sl-admin.nl-admin th { background:#294638!important;color:#dbe9dc!important; }\n.sl-admin.nl-admin td { border-color:#40584c!important;color:#e3ede2!important; }\n.sl-admin.nl-admin tbody tr:hover,.sl-admin.nl-admin tr:hover td { background:#2d493b!important; }\n.sl-admin.nl-admin .sl-meter i { background:#8fbfa0; }\n@media (max-width:760px) {\n  .sg-home .nl-hero-copy h1 { font-size:clamp(42px,9vw,68px); }\n  .sg-home .nl-scene { min-height:365px; }\n}\n@media (max-width:500px) {\n  .sg-home .nl-scene { min-height:300px; }\n  .sg-home .nl-float-card { min-height:unset; }\n  .sl-app .card h3 { font-size:12px!important; }\n}\n@media (prefers-reduced-motion:reduce) {\n  html { scroll-behavior:auto; }\n  *,*::before,*::after { animation-duration:.01ms!important; animation-iteration-count:1!important; transition-duration:.01ms!important; }\n}\nbody:has(.ac-main) {background:#142720;color:#ecf2e9;}\n.ac-nav {background:#10221c;border-color:#314d3e;}\n.ac-nav a {color:#bfe1c3;}\n.ac-main header p,.ac-note {color:#b7cbbd;}\n.ac-card {background:#20372d;border-color:#3d5748;border-radius:12px;box-shadow:none;}\n.ac-form label {color:#dce8de;}\n.ac-form input:not([type=hidden]),.ac-form select {background:#142720;color:#f4f6f0;border-color:#5d7568;}\n.ac-form input:focus,.ac-form select:focus {border-color:#a5d6ad;box-shadow:0 0 0 2px #a5d6ad33;}\n.ac-form button {background:#c7e1b7;color:#172e26;}\n.ac-form button:hover {box-shadow:none;background:#d9edce;}\n.ac-table th {background:#294638;color:#dbe9dc;}\n.ac-table tr:hover td {background:#2d493b;}\n.ac-role {border-color:#88ac9866;color:#c7e1b7;}\n"
LINK = """<link rel="stylesheet" href="{{ url_for('static', filename='css/stylelane-refined.css') }}">"""
COPY = {
    'index.html': [
        ('FASHION RETAIL INVENTORY','Retail inventory management'),
        ('From the stockroom to the storefront, manage your products, track shipments and keep every detail in view.','Manage products, monitor stock levels and track shipments in one workspace.'),
        ('Start managing inventory','Open workspace'),
        ('Explore the platform','See how it works'),
        ('<p class="nl-overline">RETAIL WORKSPACE</p>',''),
        ('Every product.<br>Every detail.','Stock, suppliers<br>and orders.'),
        ('Designed to simplify your day, with a clear view of stock, suppliers and customer orders.','Review inventory, identify low-stock products and follow customer orders.'),
        ('<p class="nl-overline">PRODUCT COLLECTIONS</p>',''),
        ('Explore the catalog.','Browse categories'),
        ('Your inventory.<br>In your control.','Ready to manage inventory?'),
        ('<p>Open StyleLane and manage your retail workspace.</p>',''),
        ('<span>Inventory · Orders · Vendors</span>',''),
        ('<span>Retail inventory management</span>',''),
    ],
    'login.html': [('<p class="sl-eyebrow">YOUR WORKSPACE</p>',''), ('Welcome back.','Sign in'), ('Sign in to your StyleLane account.','Access your StyleLane account.')],
    'register.html': [('<p class="sl-eyebrow">YOUR CUSTOMER ACCOUNT</p>',''), ('Create your account.','Create your account'), ('Join StyleLane to discover products and manage your orders.','Create a customer account to browse products and manage orders.')],
}
def main():
    root=Path.cwd()
    if not (root/'app.py').is_file() or not (root/'templates').is_dir() or not (root/'static').is_dir():
        print('Open the StyleLane folder in VS Code, then run this script from its terminal.')
        return 1
    css_path=root/'static/css/stylelane-refined.css'
    planned={}
    for path in sorted((root/'templates').rglob('*.html')):
        old=path.read_text(encoding='utf-8-sig')
        if not re.search(r'</head>',old,re.I): continue
        new=old
        if 'stylelane-refined.css' not in new:
            new=re.sub(r'</head>',lambda m:LINK+'\n'+m.group(),new,count=1,flags=re.I)
        for before,after in COPY.get(path.name,[]): new=new.replace(before,after)
        if new!=old: planned[path]=new
    if not planned and css_path.exists() and css_path.read_text(encoding='utf-8')==CSS:
        print('StyleLane is already up to date.');return 0
    backup=root.parent/(root.name+'_design_backup_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
    backup.mkdir()
    for path in list(planned)+([css_path] if css_path.exists() else []):
        dest=backup/path.relative_to(root)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,dest)
    css_path.parent.mkdir(parents=True,exist_ok=True)
    try:
        css_path.write_text(CSS,encoding='utf-8')
        for path,new in planned.items():path.write_text(new,encoding='utf-8')
    except Exception:
        for path in planned:shutil.copy2(backup/path.relative_to(root),path)
        if (backup/css_path.relative_to(root)).exists():shutil.copy2(backup/css_path.relative_to(root),css_path)
        else:css_path.unlink(missing_ok=True)
        raise
    print(f'StyleLane visual polish applied to {len(planned)} templates.')
    print('Your app.py and database were not changed.')
    print(f'Backup: {backup}')
    print('Restart Flask and refresh the page with Ctrl+F5.')
    return 0
if __name__=='__main__':sys.exit(main())
