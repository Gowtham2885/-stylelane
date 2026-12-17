
import csv
import os
import sqlite3
from functools import wraps
from io import StringIO, BytesIO

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, session, abort, Response, send_file
)

from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

from werkzeug.security import (
    generate_password_hash, check_password_hash
)
from werkzeug.utils import secure_filename


# --------------------------------------------------
# FLASK APPLICATION CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "stylelane-development-key-change-before-deployment"
)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "images", "products")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}

def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


# --------------------------------------------------
# DATABASE CONFIGURATION
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database", "stylelane.db")

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn
def create_notification(user_id, message):

    with get_db() as conn:
        conn.execute("""
            INSERT INTO notifications (user_id, message)
            VALUES (?, ?)
        """, (user_id, message))


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------


def init_db():

    with get_db() as conn:

        # Products
        conn.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL
            )
        """)

        # Add product image support to existing databases without losing data.
        product_columns = [row[1] for row in conn.execute("PRAGMA table_info(products)").fetchall()]
        if "image" not in product_columns:
            conn.execute("ALTER TABLE products ADD COLUMN image TEXT")

        # Users
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT NOT NULL
            )
        """)

        # Vendors
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vendors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vendor_name TEXT NOT NULL,
                contact_person TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Restock requests
        conn.execute("""
            CREATE TABLE IF NOT EXISTS restock_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                requested_quantity INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        """)

        # Shipments
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shipments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tracking_number TEXT UNIQUE NOT NULL,
                product_name TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                destination TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending'
            )
        """)

        # Migrate existing shipments table
        shipment_columns = [
            column["name"]
            for column in conn.execute(
                "PRAGMA table_info(shipments)"
            ).fetchall()
        ]

        if "vendor_id" not in shipment_columns:
            conn.execute("""
                ALTER TABLE shipments
                ADD COLUMN vendor_id INTEGER
            """)

        if "order_id" not in shipment_columns:
            conn.execute("""
                ALTER TABLE shipments
                ADD COLUMN order_id INTEGER
            """)

        # Shipment history
        conn.execute("""
            CREATE TABLE IF NOT EXISTS shipment_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shipment_id INTEGER NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (shipment_id) REFERENCES shipments(id)
            )
        """)

        # Orders
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                status TEXT DEFAULT 'Pending',
                order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES users(id)
            )
        """)

        # Order items
        conn.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                price REAL NOT NULL,
                FOREIGN KEY (order_id) REFERENCES orders(id),
                FOREIGN KEY (product_id) REFERENCES products(id)
            )
        """)

        # Customer notifications
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)


        # Demo accounts
        demo_users = [
            ("Admin", "admin@stylelane.com", "Admin123!", "admin"),
            ("Store Manager", "manager@stylelane.com",
             "Manager123!", "manager"),
            ("Vendor", "vendor@stylelane.com", "Vendor123!", "vendor"),
            ("Customer", "customer@stylelane.com",
             "Customer123!", "customer")
        ]

        for name, email, password, role in demo_users:

            existing_user = conn.execute("""
                SELECT id FROM users WHERE email = ?
            """, (email,)).fetchone()

            if existing_user is None:
                conn.execute("""
                    INSERT INTO users
                    (name, email, password, role)
                    VALUES (?, ?, ?, ?)
                """, (
                    name,
                    email,
                    generate_password_hash(password),
                    role
                ))



# Initialize database
init_db()

# STYLELANE_SMS_INTEGRATION
from stylelane_sms import install_sms
install_sms(app, get_db)


# STYLELANE_REAL_PHOTOS_INTEGRATION
from stylelane_real_photos import install_real_photos
install_real_photos(app, get_db)



# --------------------------------------------------
# LOGIN PROTECTION
# --------------------------------------------------

def login_required(function):

    @wraps(function)
    def decorated_function(*args, **kwargs):

        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return decorated_function


def role_required(*allowed_roles):

    def decorator(function):

        @wraps(function)
        @login_required
        def decorated_function(*args, **kwargs):

            if session.get("role") not in allowed_roles:
                abort(403)

            return function(*args, **kwargs)

        return decorated_function

    return decorator


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html")


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

# STYLELANE_REGISTRATION_BEGIN
from stylelane_registration import install_registration
install_registration(app, get_db)
# STYLELANE_REGISTRATION_END

@app.route("/login", methods=["GET", "POST"])
def login():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        with get_db() as conn:
            user = conn.execute("""
                SELECT * FROM users
                WHERE email = ?
            """, (email,)).fetchone()

        if user and check_password_hash(user["password"], password):

            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["email"] = user["email"]
            session["role"] = user["role"]

            flash(
                "Welcome to StyleLane, " + user["name"] + "!",
                "success"
            )

            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


# --------------------------------------------------
# DASHBOARD REDIRECTION
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    role = session.get("role")

    if role == "admin":
        return redirect(url_for("admin"))

    if role == "manager":
      return redirect(url_for("manager"))

    if role == "vendor":
        return redirect(url_for("vendor_dashboard"))

    if role == "customer":
        return redirect(url_for("products"))

    return redirect(url_for("home"))


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
@login_required
def logout():

    session.clear()
    flash("You have been logged out successfully.", "success")

    return redirect(url_for("login"))


# --------------------------------------------------
# ADMIN DASHBOARD
# --------------------------------------------------


# STYLELANE_ACCOUNTS_BEGIN
from stylelane_accounts import install_accounts
install_accounts(app, get_db, role_required)
# STYLELANE_ACCOUNTS_END

@app.route("/admin")
@role_required("admin")
def admin():

    with get_db() as conn:

        # Basic Dashboard Statistics
        total_products = conn.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        available_stock = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM products"
        ).fetchone()[0]

        low_stock = conn.execute(
            "SELECT COUNT(*) FROM products WHERE quantity <= 10"
        ).fetchone()[0]

        total_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments"
        ).fetchone()[0]

        pending_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Pending'"
        ).fetchone()[0]

        delivered_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Delivered'"
        ).fetchone()[0]

        # Recent Products
        recent_products = conn.execute("""
            SELECT * FROM products
            ORDER BY id DESC LIMIT 5
        """).fetchall()

        # Recent Shipments
        recent_shipments = conn.execute("""
            SELECT * FROM shipments
            ORDER BY id DESC LIMIT 5
        """).fetchall()

        # 1. Monthly Revenue - Last 6 Months
        monthly_revenue = conn.execute("""
            SELECT
                strftime('%Y-%m', order_date) AS month,
                SUM(total_amount) AS revenue
            FROM orders
            WHERE status != 'Cancelled'
              AND date(order_date) >= date('now', 'start of month', '-5 months')
            GROUP BY strftime('%Y-%m', order_date)
            ORDER BY month
        """).fetchall()

        # 2. Top 5 Best-Selling Products
        top_products = conn.execute("""
            SELECT
                p.name,
                SUM(oi.quantity) AS total_sold
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            JOIN orders o ON oi.order_id = o.id
            WHERE o.status != 'Cancelled'
            GROUP BY p.id, p.name
            ORDER BY total_sold DESC
            LIMIT 5
        """).fetchall()

        # 3. Stock Distribution
        stock_distribution = conn.execute("""
            SELECT
                CASE
                    WHEN quantity <= 10 THEN 'Low Stock'
                    ELSE 'In Stock'
                END AS stock_status,
                COUNT(*) AS product_count
            FROM products
            GROUP BY stock_status
        """).fetchall()

        # 4. Order Status Breakdown
        order_status = conn.execute("""
            SELECT status, COUNT(*) AS total
            FROM orders
            GROUP BY status
        """).fetchall()

    # Prepare Chart Data
    monthly_labels = [row["month"] for row in monthly_revenue]
    monthly_values = [row["revenue"] for row in monthly_revenue]

    top_product_labels = [row["name"] for row in top_products]
    top_product_values = [row["total_sold"] for row in top_products]

    stock_labels = [row["stock_status"] for row in stock_distribution]
    stock_values = [row["product_count"] for row in stock_distribution]

    order_labels = [row["status"] for row in order_status]
    order_values = [row["total"] for row in order_status]

    return render_template(
        "admin.html",
        total_products=total_products,
        available_stock=available_stock,
        low_stock=low_stock,
        total_shipments=total_shipments,
        pending_shipments=pending_shipments,
        delivered_shipments=delivered_shipments,
        total_stores=0,
        recent_products=recent_products,
        recent_shipments=recent_shipments,

        # Analytics Data
        monthly_labels=monthly_labels,
        monthly_values=monthly_values,
        top_product_labels=top_product_labels,
        top_product_values=top_product_values,
        stock_labels=stock_labels,
        stock_values=stock_values,
        order_labels=order_labels,
        order_values=order_values
    )
@app.route("/manager")
@login_required
@role_required("manager")
def manager():

    with get_db() as conn:

        total_products = conn.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        available_stock = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM products"
        ).fetchone()[0]

        low_stock = conn.execute(
            "SELECT COUNT(*) FROM products WHERE quantity <= 10"
        ).fetchone()[0]

        total_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments"
        ).fetchone()[0]

        pending_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Pending'"
        ).fetchone()[0]

        recent_products = conn.execute("""
            SELECT * FROM products
            ORDER BY id DESC
            LIMIT 5
        """).fetchall()

    return render_template(
        "manager.html",
        total_products=total_products,
        available_stock=available_stock,
        low_stock=low_stock,
        total_shipments=total_shipments,
        pending_shipments=pending_shipments,
        recent_products=recent_products
    )





@app.route("/admin/reports")
@role_required("admin")
def admin_reports():

    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    # Build date filters
    date_filter = ""
    date_params = []

    if start_date:
        date_filter += " AND date(order_date) >= date(?)"
        date_params.append(start_date)

    if end_date:
        date_filter += " AND date(order_date) <= date(?)"
        date_params.append(end_date)

    best_seller_date_filter = ""
    best_seller_params = []

    if start_date:
        best_seller_date_filter += " AND date(o.order_date) >= date(?)"
        best_seller_params.append(start_date)

    if end_date:
        best_seller_date_filter += " AND date(o.order_date) <= date(?)"
        best_seller_params.append(end_date)

    with get_db() as conn:

        # Total Sales Revenue
        total_revenue = conn.execute("""
            SELECT COALESCE(SUM(total_amount), 0)
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter, date_params).fetchone()[0]

        # Total Orders
        total_orders = conn.execute("""
            SELECT COUNT(*)
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter, date_params).fetchone()[0]

        # Inventory Value
        inventory_value = conn.execute("""
            SELECT COALESCE(SUM(price * quantity), 0)
            FROM products
        """).fetchone()[0]

        # Best-Selling Products
        best_sellers = conn.execute("""
            SELECT
                p.name,
                SUM(oi.quantity) AS total_sold
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            JOIN orders o ON oi.order_id = o.id
            WHERE o.status != 'Cancelled'
        """ + best_seller_date_filter + """
            GROUP BY p.id, p.name
            ORDER BY total_sold DESC
            LIMIT 5
        """, best_seller_params).fetchall()

        # Monthly Sales
        monthly_sales = conn.execute("""
            SELECT
                strftime('%Y-%m', order_date) AS month,
                SUM(total_amount) AS revenue
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter + """
            GROUP BY strftime('%Y-%m', order_date)
            ORDER BY month DESC
            LIMIT 12
        """, date_params).fetchall()

        monthly_labels = [
            sale["month"] for sale in reversed(monthly_sales)
        ]

        monthly_revenues = [
            sale["revenue"] for sale in reversed(monthly_sales)
        ]

        # Best Seller Chart Data
        best_seller_labels = [
            product["name"] for product in best_sellers
        ]

        best_seller_quantities = [
            product["total_sold"] for product in best_sellers
        ]

        # Low Stock Products
        low_stock_products = conn.execute("""
            SELECT name, sku, quantity
            FROM products
            WHERE quantity <= 10
            ORDER BY quantity ASC
        """).fetchall()

        # Debug: Check order dates
        test_dates = conn.execute("""
            SELECT id, order_date, status
            FROM orders
        """).fetchall()

        print("ORDER DATES IN DATABASE:")

        for order in test_dates:
            print(dict(order))

    return render_template(
        "admin_reports.html",
        total_revenue=total_revenue,
        total_orders=total_orders,
        inventory_value=inventory_value,
        best_sellers=best_sellers,
        monthly_sales=monthly_sales,
        monthly_labels=monthly_labels,
        monthly_revenues=monthly_revenues,
        best_seller_labels=best_seller_labels,
        best_seller_quantities=best_seller_quantities,
        low_stock_products=low_stock_products,
        start_date=start_date,
        end_date=end_date
    )

@app.route("/admin/reports/export")
@role_required("admin")
def export_admin_reports():

    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    # Build date filters
    date_filter = ""
    date_params = []

    if start_date:
        date_filter += " AND date(order_date) >= date(?)"
        date_params.append(start_date)

    if end_date:
        date_filter += " AND date(order_date) <= date(?)"
        date_params.append(end_date)

    best_seller_filter = ""
    best_seller_params = []

    if start_date:
        best_seller_filter += " AND date(o.order_date) >= date(?)"
        best_seller_params.append(start_date)

    if end_date:
        best_seller_filter += " AND date(o.order_date) <= date(?)"
        best_seller_params.append(end_date)

    with get_db() as conn:

        # Sales Summary
        total_revenue = conn.execute("""
            SELECT COALESCE(SUM(total_amount), 0)
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter, date_params).fetchone()[0]

        total_orders = conn.execute("""
            SELECT COUNT(*)
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter, date_params).fetchone()[0]

        inventory_value = conn.execute("""
            SELECT COALESCE(SUM(price * quantity), 0)
            FROM products
        """).fetchone()[0]

        # Order Details
        orders = conn.execute("""
            SELECT id, order_date, total_amount, status
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter + """
            ORDER BY order_date DESC
        """, date_params).fetchall()

        # Best-Selling Products
        best_sellers = conn.execute("""
            SELECT
                p.name,
                SUM(oi.quantity) AS total_sold
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            JOIN orders o ON oi.order_id = o.id
            WHERE o.status != 'Cancelled'
        """ + best_seller_filter + """
            GROUP BY p.id, p.name
            ORDER BY total_sold DESC
        """, best_seller_params).fetchall()

        # Monthly Sales
        monthly_sales = conn.execute("""
            SELECT
                strftime('%Y-%m', order_date) AS month,
                SUM(total_amount) AS revenue
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter + """
            GROUP BY strftime('%Y-%m', order_date)
            ORDER BY month
        """, date_params).fetchall()

        # Low Stock Products
        low_stock_products = conn.execute("""
            SELECT name, sku, quantity
            FROM products
            WHERE quantity <= 10
            ORDER BY quantity ASC
        """).fetchall()

    # Create Excel Workbook
    workbook = Workbook()

    # Sheet 1: Sales Summary
    summary_sheet = workbook.active
    summary_sheet.title = "Sales Summary"

    summary_sheet.append(["StyleLane - Sales and Inventory Report"])
    summary_sheet.append(["Start Date", start_date or "All Dates"])
    summary_sheet.append(["End Date", end_date or "All Dates"])
    summary_sheet.append([])
    summary_sheet.append(["Metric", "Value"])
    summary_sheet.append(["Total Sales Revenue", total_revenue])
    summary_sheet.append(["Total Orders", total_orders])
    summary_sheet.append(["Inventory Value", inventory_value])

    # Sheet 2: Order Details
    order_sheet = workbook.create_sheet("Order Details")

    order_sheet.append([
        "Order ID",
        "Order Date",
        "Total Amount",
        "Status"
    ])

    for order in orders:
        order_sheet.append([
            order["id"],
            order["order_date"],
            order["total_amount"],
            order["status"]
        ])

    # Sheet 3: Best Sellers
    seller_sheet = workbook.create_sheet("Best Sellers")

    seller_sheet.append(["Product", "Units Sold"])

    for product in best_sellers:
        seller_sheet.append([
            product["name"],
            product["total_sold"]
        ])

    # Sheet 4: Monthly Sales
    monthly_sheet = workbook.create_sheet("Monthly Sales")

    monthly_sheet.append(["Month", "Revenue"])

    for sale in monthly_sales:
        monthly_sheet.append([
            sale["month"],
            sale["revenue"]
        ])

    # Sheet 5: Low Stock
    stock_sheet = workbook.create_sheet("Low Stock")

    stock_sheet.append(["Product", "SKU", "Quantity"])

    for product in low_stock_products:
        stock_sheet.append([
            product["name"],
            product["sku"],
            product["quantity"]
        ])

    # Adjust column widths
    for sheet in workbook.worksheets:
        for column in sheet.columns:
            max_length = 0
            column_letter = column[0].column_letter

            for cell in column:
                if cell.value is not None:
                    max_length = max(
                        max_length,
                        len(str(cell.value))
                    )

            sheet.column_dimensions[column_letter].width = max_length + 3

    # Save workbook in memory
    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name="StyleLane_Reports.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

@app.route("/admin/reports/export-pdf")
@role_required("admin")
def export_admin_reports_pdf():

    start_date = request.args.get("start_date", "")
    end_date = request.args.get("end_date", "")

    date_filter = ""
    date_params = []

    if start_date:
        date_filter += " AND date(order_date) >= date(?)"
        date_params.append(start_date)

    if end_date:
        date_filter += " AND date(order_date) <= date(?)"
        date_params.append(end_date)

    seller_filter = ""
    seller_params = []

    if start_date:
        seller_filter += " AND date(o.order_date) >= date(?)"
        seller_params.append(start_date)

    if end_date:
        seller_filter += " AND date(o.order_date) <= date(?)"
        seller_params.append(end_date)

    with get_db() as conn:

        total_revenue = conn.execute("""
            SELECT COALESCE(SUM(total_amount), 0)
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter, date_params).fetchone()[0]

        total_orders = conn.execute("""
            SELECT COUNT(*)
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter, date_params).fetchone()[0]

        inventory_value = conn.execute("""
            SELECT COALESCE(SUM(price * quantity), 0)
            FROM products
        """).fetchone()[0]

        orders = conn.execute("""
            SELECT id, order_date, total_amount, status
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter + """
            ORDER BY order_date DESC
        """, date_params).fetchall()

        best_sellers = conn.execute("""
            SELECT p.name, SUM(oi.quantity) AS total_sold
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            JOIN orders o ON oi.order_id = o.id
            WHERE o.status != 'Cancelled'
        """ + seller_filter + """
            GROUP BY p.id, p.name
            ORDER BY total_sold DESC
        """, seller_params).fetchall()

        monthly_sales = conn.execute("""
            SELECT strftime('%Y-%m', order_date) AS month,
                   SUM(total_amount) AS revenue
            FROM orders
            WHERE status != 'Cancelled'
        """ + date_filter + """
            GROUP BY strftime('%Y-%m', order_date)
            ORDER BY month
        """, date_params).fetchall()

        low_stock = conn.execute("""
            SELECT name, sku, quantity
            FROM products
            WHERE quantity <= 10
            ORDER BY quantity ASC
        """).fetchall()

    output = BytesIO()

    pdf = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=35,
        leftMargin=35,
        topMargin=35,
        bottomMargin=35
    )

    styles = getSampleStyleSheet()
    content = []

    content.append(
        Paragraph("StyleLane - Sales and Inventory Report",
                  styles["Title"])
    )

    content.append(Spacer(1, 15))

    content.append(Paragraph(
        f"Start Date: {start_date or 'All Dates'}",
        styles["Normal"]
    ))

    content.append(Paragraph(
        f"End Date: {end_date or 'All Dates'}",
        styles["Normal"]
    ))

    content.append(Spacer(1, 15))

    def add_table(data):
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#243b55")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 7),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        content.append(table)
        content.append(Spacer(1, 15))

    content.append(Paragraph("Sales Summary", styles["Heading2"]))

    add_table([
        ["Metric", "Value"],
        ["Total Sales Revenue", f"Rs. {total_revenue:,.2f}"],
        ["Total Orders", str(total_orders)],
        ["Inventory Value", f"Rs. {inventory_value:,.2f}"]
    ])

    content.append(Paragraph("Order Details", styles["Heading2"]))

    order_data = [["Order ID", "Order Date", "Total Amount", "Status"]]

    for order in orders:
        order_data.append([
            str(order["id"]),
            str(order["order_date"]),
            f"Rs. {order['total_amount']:,.2f}",
            str(order["status"])
        ])

    add_table(order_data)

    content.append(Paragraph("Best Sellers", styles["Heading2"]))

    seller_data = [["Product", "Units Sold"]]

    for product in best_sellers:
        seller_data.append([
            str(product["name"]),
            str(product["total_sold"])
        ])

    add_table(seller_data)

    content.append(Paragraph("Monthly Sales", styles["Heading2"]))

    monthly_data = [["Month", "Revenue"]]

    for sale in monthly_sales:
        monthly_data.append([
            str(sale["month"]),
            f"Rs. {sale['revenue']:,.2f}"
        ])

    add_table(monthly_data)

    content.append(Paragraph("Low Stock Products", styles["Heading2"]))

    stock_data = [["Product", "SKU", "Quantity"]]

    for product in low_stock:
        stock_data.append([
            str(product["name"]),
            str(product["sku"]),
            str(product["quantity"])
        ])

    add_table(stock_data)

    pdf.build(content)

    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name="StyleLane_Reports.pdf",
        mimetype="application/pdf"
    )




@app.route("/admin/vendor-reports")
@role_required("admin")
def vendor_reports():

    with get_db() as conn:

        vendor_performance = conn.execute("""
    SELECT
        v.id,
        v.vendor_name,
        COUNT(s.id) AS total_shipments,
        SUM(CASE
            WHEN s.status = 'Delivered' THEN 1
            ELSE 0
        END) AS delivered_shipments,
        SUM(CASE
            WHEN s.status IN ('Pending', 'Shipped') THEN 1
            ELSE 0
        END) AS pending_shipments
    FROM vendors v
    LEFT JOIN shipments s ON v.id = s.vendor_id
    GROUP BY v.id, v.vendor_name
    ORDER BY total_shipments DESC
""").fetchall()

    return render_template(
        "vendor_reports.html",
        vendor_performance=vendor_performance
    )




# --------------------------------------------------
# PRODUCTS
# --------------------------------------------------


@app.route("/products")
@login_required
def products():

    with get_db() as conn:
        items = conn.execute("""
            SELECT * FROM products
            ORDER BY id DESC
        """).fetchall()

        unread_count = 0

        if session.get("role") == "customer":
            unread_count = conn.execute("""
                SELECT COUNT(*)
                FROM notifications
                WHERE user_id = ? AND is_read = 0
            """, (session["user_id"],)).fetchone()[0]

    if session.get("role") == "customer":
        return render_template(
            "customer.html",
            products=items,
            unread_count=unread_count
        )

    return render_template(
        "products.html",
        products=items
    )



# --------------------------------------------------
# INVENTORY
# --------------------------------------------------

@app.route("/inventory")
@role_required("admin", "manager")
def inventory():

    with get_db() as conn:
        items = conn.execute("""
            SELECT * FROM products
            ORDER BY name
        """).fetchall()

    return render_template("inventory.html", products=items)


# --------------------------------------------------
# LOW STOCK ALERTS
# --------------------------------------------------

@app.route("/low-stock")
@role_required("admin", "manager")
def low_stock():

    with get_db() as conn:
        items = conn.execute("""
            SELECT * FROM products
            WHERE quantity <= 10
            ORDER BY quantity ASC
        """).fetchall()

    return render_template("low_stock.html", products=items)


# --------------------------------------------------
# RESTOCK MANAGEMENT
# --------------------------------------------------

@app.route("/restock")
@role_required("admin", "manager")
def restock():

    with get_db() as conn:
        requests = conn.execute("""
            SELECT
                restock_requests.id,
                products.name,
                products.sku,
                restock_requests.requested_quantity,
                restock_requests.status,
                restock_requests.created_at
            FROM restock_requests
            JOIN products
                ON restock_requests.product_id = products.id
            ORDER BY restock_requests.id DESC
        """).fetchall()

    return render_template("restock.html", requests=requests)


@app.route("/restock/add", methods=["GET", "POST"])
@role_required("admin", "manager")
def add_restock():

    if request.method == "POST":

        product_id = request.form.get("product_id", type=int)
        requested_quantity = request.form.get(
            "requested_quantity", type=int
        )

        if not product_id or not requested_quantity or requested_quantity <= 0:
            flash("Please select a valid product and quantity.", "error")
            return redirect(url_for("add_restock"))

        with get_db() as conn:

            product = conn.execute("""
                SELECT id FROM products WHERE id = ?
            """, (product_id,)).fetchone()

            if not product:
                flash("Product not found.", "error")
                return redirect(url_for("add_restock"))

            conn.execute("""
                INSERT INTO restock_requests
                (product_id, requested_quantity)
                VALUES (?, ?)
            """, (product_id, requested_quantity))

        flash("Restock request created successfully!", "success")
        return redirect(url_for("restock"))

    with get_db() as conn:
        products_list = conn.execute("""
            SELECT id, name, sku
            FROM products
            ORDER BY name
        """).fetchall()

    return render_template(
        "add_restock.html",
        products=products_list
    )


@app.route("/restock/update/<int:request_id>", methods=["POST"])
@role_required("admin", "manager")
def update_restock(request_id):

    new_status = request.form.get("status", "").strip()

    if new_status not in ["Pending", "Ordered", "Restocked"]:
        flash("Invalid restock status.", "error")
        return redirect(url_for("restock"))

    with get_db() as conn:

        item = conn.execute("""
            SELECT product_id, requested_quantity, status
            FROM restock_requests
            WHERE id = ?
        """, (request_id,)).fetchone()

        if not item:
            flash("Restock request not found.", "error")
            return redirect(url_for("restock"))

        if item["status"] == "Restocked":
            flash("This request has already been restocked.", "error")
            return redirect(url_for("restock"))

        if new_status == "Restocked":
            conn.execute("""
                UPDATE products
                SET quantity = quantity + ?
                WHERE id = ?
            """, (item["requested_quantity"], item["product_id"]))

        conn.execute("""
            UPDATE restock_requests
            SET status = ?
            WHERE id = ?
        """, (new_status, request_id))

    flash("Restock status updated successfully!", "success")
    return redirect(url_for("restock"))


# --------------------------------------------------
# REPORTS
# --------------------------------------------------

@app.route("/reports")
@role_required("admin", "manager")
def reports():

    with get_db() as conn:

        products_list = conn.execute("""
            SELECT * FROM products ORDER BY name
        """).fetchall()

        total_products = conn.execute(
            "SELECT COUNT(*) FROM products"
        ).fetchone()[0]

        total_stock = conn.execute(
            "SELECT SUM(quantity) FROM products"
        ).fetchone()[0] or 0

        low_stock = conn.execute(
            "SELECT COUNT(*) FROM products WHERE quantity <= 10"
        ).fetchone()[0]

        normal_stock = total_products - low_stock

        total_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments"
        ).fetchone()[0]

        pending_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Pending'"
        ).fetchone()[0]

        processing_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Processing'"
        ).fetchone()[0]

        shipped_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Shipped'"
        ).fetchone()[0]

        delivered_shipments = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE status = 'Delivered'"
        ).fetchone()[0]

        shipments_list = conn.execute("""
            SELECT * FROM shipments ORDER BY id DESC
        """).fetchall()

    return render_template(
        "reports.html",
        products=products_list,
        total_products=total_products,
        total_stock=total_stock,
        low_stock=low_stock,
        normal_stock=normal_stock,
        total_shipments=total_shipments,
        pending_shipments=pending_shipments,
        processing_shipments=processing_shipments,
        shipped_shipments=shipped_shipments,
        delivered_shipments=delivered_shipments,
        shipments=shipments_list
    )


@app.route("/reports/export")
@role_required("admin", "manager")
def export_reports():

    output = StringIO()
    writer = csv.writer(output)

    with get_db() as conn:

        writer.writerow(["STYLELANE INVENTORY REPORT"])
        writer.writerow([
            "SKU", "Product Name", "Category", "Price", "Quantity"
        ])

        products_list = conn.execute("""
            SELECT sku, name, category, price, quantity
            FROM products
        """).fetchall()

        for product in products_list:
            writer.writerow([
                product["sku"],
                product["name"],
                product["category"],
                product["price"],
                product["quantity"]
            ])

        writer.writerow([])
        writer.writerow(["STYLELANE SHIPMENT REPORT"])
        writer.writerow([
            "Tracking Number", "Product", "Quantity",
            "Destination", "Status"
        ])

        shipments_list = conn.execute("""
            SELECT tracking_number, product_name, quantity,
                   destination, status
            FROM shipments
        """).fetchall()

        for shipment in shipments_list:
            writer.writerow([
                shipment["tracking_number"],
                shipment["product_name"],
                shipment["quantity"],
                shipment["destination"],
                shipment["status"]
            ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=stylelane_reports.csv"
        }
    )


# --------------------------------------------------
# VENDOR MANAGEMENT
# --------------------------------------------------

@app.route("/vendors")
@role_required("admin")
def vendors():

    with get_db() as conn:
        vendor_list = conn.execute("""
            SELECT * FROM vendors
            ORDER BY id DESC
        """).fetchall()

    return render_template("vendors.html", vendors=vendor_list)


@app.route("/vendors/add", methods=["GET", "POST"])
@role_required("admin")
def add_vendor():

    if request.method == "POST":

        vendor_name = request.form.get("vendor_name", "").strip()
        contact_person = request.form.get("contact_person", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()

        if not all([
            vendor_name, contact_person, email, phone, address
        ]):
            flash("Please fill in all vendor details.", "error")
            return render_template("add_vendor.html")

        try:
            with get_db() as conn:
                conn.execute("""
                    INSERT INTO vendors
                    (vendor_name, contact_person, email, phone, address)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    vendor_name, contact_person, email, phone, address
                ))

            flash("Vendor added successfully!", "success")
            return redirect(url_for("vendors"))

        except sqlite3.IntegrityError:
            flash("A vendor with this email already exists.", "error")

    return render_template("add_vendor.html")


@app.route("/vendors/edit/<int:vendor_id>", methods=["GET", "POST"])
@role_required("admin")
def edit_vendor(vendor_id):

    with get_db() as conn:

        vendor = conn.execute("""
            SELECT * FROM vendors WHERE id = ?
        """, (vendor_id,)).fetchone()

        if not vendor:
            flash("Vendor not found.", "error")
            return redirect(url_for("vendors"))

        if request.method == "POST":

            vendor_name = request.form.get("vendor_name", "").strip()
            contact_person = request.form.get("contact_person", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            address = request.form.get("address", "").strip()

            if not all([
                vendor_name, contact_person, email, phone, address
            ]):
                flash("Please fill in all vendor details.", "error")
                return render_template(
                    "add_vendor.html",
                    vendor=vendor
                )

            try:
                conn.execute("""
                    UPDATE vendors
                    SET vendor_name = ?,
                        contact_person = ?,
                        email = ?,
                        phone = ?,
                        address = ?
                    WHERE id = ?
                """, (
                    vendor_name, contact_person, email,
                    phone, address, vendor_id
                ))

                flash("Vendor updated successfully!", "success")
                return redirect(url_for("vendors"))

            except sqlite3.IntegrityError:
                flash("This email is already used by another vendor.", "error")

    return render_template("add_vendor.html", vendor=vendor)


@app.route("/vendors/delete/<int:vendor_id>", methods=["POST"])
@role_required("admin")
def delete_vendor(vendor_id):

    with get_db() as conn:

        vendor = conn.execute("""
            SELECT id FROM vendors WHERE id = ?
        """, (vendor_id,)).fetchone()

        if not vendor:
            flash("Vendor not found.", "error")
            return redirect(url_for("vendors"))

        conn.execute("""
            DELETE FROM vendors WHERE id = ?
        """, (vendor_id,))

    flash("Vendor deleted successfully!", "success")
    return redirect(url_for("vendors"))


# --------------------------------------------------
# ADD PRODUCT
# --------------------------------------------------

@app.route("/products/add", methods=["GET", "POST"])
@role_required("admin", "manager")
def add_product():

    if request.method == "POST":

        sku = request.form.get("sku", "").strip()
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()

        try:
            price = float(request.form.get("price", ""))
            quantity = int(request.form.get("quantity", ""))

            if not sku or not name or not category:
                raise ValueError

            if price < 0 or quantity < 0:
                raise ValueError

            image_file = request.files.get("image")
            image_name = None
            if image_file and image_file.filename:
                if not allowed_image(image_file.filename):
                    flash("Please upload a PNG, JPG, JPEG, WEBP or GIF image.", "error")
                    return render_template("product_form.html", product=None, heading="Add New Product")
                safe_name = secure_filename(image_file.filename)
                image_name = f"{__import__('uuid').uuid4().hex}_{safe_name}"
                image_file.save(os.path.join(app.config["UPLOAD_FOLDER"], image_name))

            with get_db() as conn:
                conn.execute("""
                    INSERT INTO products
                    (sku, name, category, price, quantity, image)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (sku, name, category, price, quantity, image_name))

            flash("Product added successfully!", "success")
            return redirect(url_for("products"))

        except ValueError:
            flash("Please enter valid product details.", "error")

        except sqlite3.IntegrityError:
            flash("This product SKU already exists.", "error")

    return render_template(
        "product_form.html",
        product=None,
        heading="Add New Product"
    )


# --------------------------------------------------
# EDIT PRODUCT
# --------------------------------------------------

@app.route("/products/edit/<int:id>", methods=["GET", "POST"])
@role_required("admin", "manager")
def edit_product(id):

    with get_db() as conn:
        product = conn.execute("""
            SELECT * FROM products WHERE id = ?
        """, (id,)).fetchone()

    if product is None:
        return "Product not found", 404

    if request.method == "POST":

        sku = request.form.get("sku", "").strip()
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()

        try:
            price = float(request.form.get("price", ""))
            quantity = int(request.form.get("quantity", ""))

            if not sku or not name or not category:
                raise ValueError

            if price < 0 or quantity < 0:
                raise ValueError

            image_name = product["image"] if "image" in product.keys() else None
            image_file = request.files.get("image")
            if image_file and image_file.filename:
                if not allowed_image(image_file.filename):
                    flash("Please upload a PNG, JPG, JPEG, WEBP or GIF image.", "error")
                    return render_template("product_form.html", product=product, heading="Edit Product")
                safe_name = secure_filename(image_file.filename)
                image_name = f"{__import__('uuid').uuid4().hex}_{safe_name}"
                image_file.save(os.path.join(app.config["UPLOAD_FOLDER"], image_name))

            with get_db() as conn:
                conn.execute("""
                    UPDATE products
                    SET sku = ?, name = ?, category = ?,
                        price = ?, quantity = ?, image = ?
                    WHERE id = ?
                """, (sku, name, category, price, quantity, image_name, id))

            flash("Product updated successfully!", "success")
            return redirect(url_for("products"))

        except ValueError:
            flash("Please enter valid product details.", "error")

        except sqlite3.IntegrityError:
            flash("This product SKU already exists.", "error")

    return render_template(
        "product_form.html",
        product=product,
        heading="Edit Product"
    )


# --------------------------------------------------
# DELETE PRODUCT
# --------------------------------------------------

@app.route("/products/delete/<int:id>", methods=["POST"])
@role_required("admin")
def delete_product(id):

    with get_db() as conn:
        conn.execute("""
            DELETE FROM products WHERE id = ?
        """, (id,))

    flash("Product deleted successfully!", "success")
    return redirect(url_for("products"))


# --------------------------------------------------
# VENDOR DASHBOARD
# --------------------------------------------------


@app.route("/vendor-dashboard")
@role_required("vendor")
def vendor_dashboard():

    vendor_email = session.get("email", "").strip().lower()

    with get_db() as conn:

        vendor = conn.execute("""
            SELECT id, vendor_name, email
            FROM vendors
            WHERE LOWER(TRIM(email)) = ?
        """, (vendor_email,)).fetchone()

        if vendor:

            shipment_list = conn.execute("""
                SELECT * FROM shipments
                WHERE vendor_id = ?
                ORDER BY id DESC
            """, (vendor["id"],)).fetchall()

            total_shipments = len(shipment_list)

            pending_shipments = sum(
                1 for shipment in shipment_list
                if shipment["status"] == "Pending"
            )

            delivered_shipments = sum(
                1 for shipment in shipment_list
                if shipment["status"] == "Delivered"
            )

            shipped_shipments = sum(
                1 for shipment in shipment_list
                if shipment["status"] == "Shipped"
            )

            total_quantity = sum(
                shipment["quantity"] for shipment in shipment_list
            )

        else:
            shipment_list = []
            total_shipments = 0
            pending_shipments = 0
            delivered_shipments = 0
            shipped_shipments = 0
            total_quantity = 0

    return render_template(
        "vendor_dashboard.html",
        shipments=shipment_list,
        total_shipments=total_shipments,
        pending_shipments=pending_shipments,
        delivered_shipments=delivered_shipments,
        shipped_shipments=shipped_shipments,
        total_quantity=total_quantity
    )



# --------------------------------------------------
# SHIPMENTS
# --------------------------------------------------

@app.route("/shipments")
@role_required("admin", "manager")
def shipments():

    with get_db() as conn:
        shipment_list = conn.execute("""
            SELECT * FROM shipments
            ORDER BY id DESC
        """).fetchall()

    return render_template(
        "shipments.html",
        shipments=shipment_list
    )


# --------------------------------------------------
# SHIPMENT HISTORY
# --------------------------------------------------

@app.route("/shipment-history")
@role_required("admin", "manager")
def shipment_history():

    with get_db() as conn:
        history = conn.execute("""
            SELECT
                shipment_history.id,
                shipments.tracking_number,
                shipments.product_name,
                shipment_history.old_status,
                shipment_history.new_status,
                shipment_history.updated_by,
                shipment_history.updated_at
            FROM shipment_history
            JOIN shipments
                ON shipment_history.shipment_id = shipments.id
            ORDER BY shipment_history.id DESC
        """).fetchall()

    return render_template(
        "shipment_history.html",
        history=history
    )


# --------------------------------------------------
# SHIPMENT DETAILS
# --------------------------------------------------

@app.route("/shipments/details/<int:id>")
@role_required("admin", "manager")
def shipment_details(id):

    with get_db() as conn:

        shipment = conn.execute("""
            SELECT
                shipments.*,
                vendors.vendor_name
            FROM shipments
            LEFT JOIN vendors
                ON shipments.vendor_id = vendors.id
            WHERE shipments.id = ?
        """, (id,)).fetchone()

        if not shipment:
            flash("Shipment not found.", "error")
            return redirect(url_for("shipments"))

        history = conn.execute("""
            SELECT *
            FROM shipment_history
            WHERE shipment_id = ?
            ORDER BY id DESC
        """, (id,)).fetchall()

    return render_template(
        "shipment_details.html",
        shipment=shipment,
        history=history
    )


# --------------------------------------------------
# CUSTOMER SHIPMENT TRACKING
# --------------------------------------------------

@app.route("/track-shipment", methods=["GET", "POST"])
def track_shipment():

    shipment = None

    if request.method == "POST":

        tracking_number = request.form.get(
            "tracking_number", ""
        ).strip()

        with get_db() as conn:
            shipment = conn.execute("""
                SELECT tracking_number, product_name,
                       quantity, destination, status
                FROM shipments
                WHERE tracking_number = ?
            """, (tracking_number,)).fetchone()

        if not shipment:
            flash(
                "Shipment not found. Please check your tracking number.",
                "error"
            )

    return render_template(
        "track_shipment.html",
        shipment=shipment
    )


# --------------------------------------------------
# CUSTOMER PLACE ORDER
# --------------------------------------------------

@app.route("/place-order", methods=["GET", "POST"])
@role_required("customer")
def place_order():

    if request.method == "POST":

        product_id = request.form.get("product_id", type=int)

        try:
            quantity = int(request.form.get("quantity", ""))

            if not product_id or quantity <= 0:
                raise ValueError

        except (ValueError, TypeError):
            flash("Please enter valid order details.", "error")
            return redirect(url_for("place_order"))

        with get_db() as conn:

            product = conn.execute("""
                SELECT * FROM products
                WHERE id = ?
            """, (product_id,)).fetchone()

            if not product:
                flash("Product not found.", "error")
                return redirect(url_for("place_order"))

            # Reduce stock only if enough stock is available.
            stock_update = conn.execute("""
                UPDATE products
                SET quantity = quantity - ?
                WHERE id = ? AND quantity >= ?
            """, (quantity, product_id, quantity))

            if stock_update.rowcount == 0:
                flash("Insufficient stock available.", "error")
                return redirect(url_for("place_order"))

            total_amount = product["price"] * quantity

            cursor = conn.execute("""
                INSERT INTO orders (customer_id, total_amount)
                VALUES (?, ?)
            """, (session["user_id"], total_amount))

            order_id = cursor.lastrowid

            conn.execute("""
                INSERT INTO order_items
                (order_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
            """, (
                order_id,
                product_id,
                quantity,
                product["price"]
            ))

        flash("Your order has been placed successfully!", "success")
        return redirect(url_for("customer_orders"))

    with get_db() as conn:
        products_list = conn.execute("""
            SELECT * FROM products
            WHERE quantity > 0
            ORDER BY name
        """).fetchall()

    return render_template(
        "place_order.html",
        products=products_list
    )


# --------------------------------------------------
# CUSTOMER ORDER HISTORY
# --------------------------------------------------

@app.route("/my-orders")
@role_required("customer")
def customer_orders():

    with get_db() as conn:
        orders_list = conn.execute("""
            SELECT
                orders.id AS order_id,
                orders.total_amount,
                orders.status,
                orders.order_date,
                products.name AS product_name,
                order_items.quantity,
                order_items.price
            FROM orders
            JOIN order_items
                ON orders.id = order_items.order_id
            LEFT JOIN products
                ON order_items.product_id = products.id
            WHERE orders.customer_id = ?
            ORDER BY orders.id DESC
        """, (session["user_id"],)).fetchall()

    return render_template(
        "customer_orders.html",
        orders=orders_list
    )

@app.route("/my-orders/track/<int:order_id>")
@role_required("customer")
def track_customer_order(order_id):

    with get_db() as conn:
        order = conn.execute("""
            SELECT
                orders.id AS order_id,
                orders.total_amount,
                orders.status,
                orders.order_date,
                users.name AS customer_name
            FROM orders
            JOIN users ON orders.customer_id = users.id
            WHERE orders.id = ?
            AND orders.customer_id = ?
        """, (order_id, session["user_id"])).fetchone()

        if not order:
            flash("Order not found.", "error")
            return redirect(url_for("customer_orders"))

        items = conn.execute("""
            SELECT
                products.name AS product_name,
                order_items.quantity,
                order_items.price
            FROM order_items
            LEFT JOIN products
                ON order_items.product_id = products.id
            WHERE order_items.order_id = ?
        """, (order_id,)).fetchall()
        shipment = conn.execute("""
    SELECT
        tracking_number,
        product_name,
        quantity,
        destination,
        status
    FROM shipments
    WHERE order_id = ?
    ORDER BY id DESC
    LIMIT 1
""", (order_id,)).fetchone()

    return render_template(
    "track_customer_order.html",
    order=order,
    items=items,
    shipment=shipment
)
    



# --------------------------------------------------
# CUSTOMER CANCEL ORDER
# --------------------------------------------------

@app.route("/cancel-order/<int:order_id>", methods=["POST"])
@role_required("customer")
def cancel_order(order_id):

    with get_db() as conn:

        order = conn.execute("""
            SELECT id, status
            FROM orders
            WHERE id = ? AND customer_id = ?
        """, (order_id, session["user_id"])).fetchone()

        if not order:
            flash("Order not found.", "error")
            return redirect(url_for("customer_orders"))

        if order["status"] != "Pending":
            flash("Only Pending orders can be cancelled.", "error")
            return redirect(url_for("customer_orders"))

        items = conn.execute("""
            SELECT product_id, quantity
            FROM order_items
            WHERE order_id = ?
        """, (order_id,)).fetchall()

        for item in items:
            conn.execute("""
                UPDATE products
                SET quantity = quantity + ?
                WHERE id = ?
            """, (item["quantity"], item["product_id"]))

        conn.execute("""
            UPDATE orders
            SET status = 'Cancelled'
            WHERE id = ?
        """, (order_id,))

    flash("Order cancelled and stock restored successfully!", "success")
    return redirect(url_for("customer_orders"))


# --------------------------------------------------
# ADMIN AND MANAGER ORDER MANAGEMENT
# --------------------------------------------------

@app.route("/admin/orders")
@role_required("admin", "manager")
def admin_orders():

    with get_db() as conn:
        orders_list = conn.execute("""
            SELECT
                orders.id AS order_id,
                users.name AS customer_name,
                users.email AS customer_email,
                orders.total_amount,
                orders.status,
                orders.order_date,
                products.name AS product_name,
                order_items.quantity,
                order_items.price
            FROM orders
            JOIN users
                ON orders.customer_id = users.id
            JOIN order_items
                ON orders.id = order_items.order_id
            LEFT JOIN products
                ON order_items.product_id = products.id
            ORDER BY orders.id DESC
        """).fetchall()

    return render_template(
        "admin_orders.html",
        orders=orders_list
    )

@app.route("/admin/orders/details/<int:order_id>")
@role_required("admin", "manager")
def admin_order_details(order_id):

    with get_db() as conn:
        order = conn.execute("""
            SELECT
                orders.id AS order_id,
                users.name AS customer_name,
                users.email AS customer_email,
                orders.total_amount,
                orders.status,
                orders.order_date
            FROM orders
            JOIN users ON orders.customer_id = users.id
            WHERE orders.id = ?
        """, (order_id,)).fetchone()

        if not order:
            flash("Order not found.", "error")
            return redirect(url_for("admin_orders"))

        items = conn.execute("""
            SELECT
                products.name AS product_name,
                order_items.quantity,
                order_items.price,
                (order_items.quantity * order_items.price) AS subtotal
            FROM order_items
            LEFT JOIN products
                ON order_items.product_id = products.id
            WHERE order_items.order_id = ?
        """, (order_id,)).fetchall()

    return render_template(
        "admin_order_details.html",
        order=order,
        items=items
    )



# --------------------------------------------------
# UPDATE CUSTOMER ORDER STATUS
# --------------------------------------------------

@app.route("/admin/orders/update/<int:order_id>", methods=["POST"])
@role_required("admin", "manager")
def update_order_status(order_id):

    status = request.form.get("status", "").strip()

    allowed_statuses = [
        "Pending",
        "Processing",
        "Shipped",
        "Delivered"
    ]

    if status not in allowed_statuses:
        flash("Invalid order status.", "error")
        return redirect(url_for("admin_orders"))

    with get_db() as conn:

        order = conn.execute("""
            SELECT id, status
            FROM orders
            WHERE id = ?
        """, (order_id,)).fetchone()

        if not order:
            flash("Order not found.", "error")
            return redirect(url_for("admin_orders"))

        if order["status"] == "Cancelled":
            flash("A cancelled order cannot be updated.", "error")
            return redirect(url_for("admin_orders"))

        conn.execute("""
            UPDATE orders
            SET status = ?
            WHERE id = ?
        """, (status, order_id))

    flash("Order status updated successfully!", "success")
    return redirect(url_for("admin_orders"))


# --------------------------------------------------
# ADD SHIPMENT
# --------------------------------------------------


@app.route("/shipments/add", methods=["GET", "POST"])
@role_required("admin", "manager")
def add_shipment():

    if request.method == "POST":

        tracking_number = request.form.get(
            "tracking_number", ""
        ).strip()

        product_name = request.form.get(
            "product_name", ""
        ).strip()

        destination = request.form.get(
            "destination", ""
        ).strip()

        vendor_id = request.form.get("vendor_id", type=int)
        order_id = request.form.get("order_id", type=int)

        status = request.form.get(
            "status", "Pending"
        ).strip()

        try:
            quantity = int(request.form.get("quantity", ""))

            allowed_statuses = [
                "Pending", "Processing", "Shipped", "Delivered"
            ]

            if (
                not tracking_number
                or not product_name
                or not destination
                or quantity <= 0
                or status not in allowed_statuses
                or not vendor_id
            ):
                raise ValueError

            with get_db() as conn:

                vendor = conn.execute("""
                    SELECT id FROM vendors
                    WHERE id = ?
                """, (vendor_id,)).fetchone()

                if not vendor:
                    flash("Please select a valid vendor.", "error")
                    return redirect(url_for("add_shipment"))

                if order_id:
                    order = conn.execute("""
                        SELECT id FROM orders
                        WHERE id = ?
                    """, (order_id,)).fetchone()

                    if not order:
                        flash("Invalid customer Order ID.", "error")
                        return redirect(url_for("add_shipment"))

                conn.execute("""
                    INSERT INTO shipments
                    (tracking_number, product_name, quantity,
                     destination, status, vendor_id, order_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    tracking_number,
                    product_name,
                    quantity,
                    destination,
                    status,
                    vendor_id,
                    order_id
                ))

            flash("Shipment assigned to vendor successfully!", "success")
            return redirect(url_for("shipments"))

        except ValueError:
            flash(
                "Please enter valid shipment details and select a vendor.",
                "error"
            )

        except sqlite3.IntegrityError:
            flash("Tracking number already exists!", "error")

    with get_db() as conn:
        vendor_list = conn.execute("""
            SELECT id, vendor_name, email
            FROM vendors
            ORDER BY vendor_name
        """).fetchall()

    return render_template(
        "shipment_form.html",
        vendors=vendor_list
    )



# --------------------------------------------------
# UPDATE SHIPMENT STATUS
# --------------------------------------------------


@app.route("/shipments/update/<int:id>", methods=["POST"])
@role_required("admin", "manager", "vendor")
def update_shipment(id):

    status = request.form.get("status", "").strip()

    allowed_statuses = [
        "Pending", "Processing", "Shipped", "Delivered"
    ]

    if status not in allowed_statuses:
        flash("Invalid shipment status.", "error")
        return redirect(url_for("dashboard"))

    with get_db() as conn:

        shipment = conn.execute("""
            SELECT * FROM shipments
            WHERE id = ?
        """, (id,)).fetchone()

        if not shipment:
            flash("Shipment not found.", "error")
            return redirect(url_for("dashboard"))

        if session.get("role") == "vendor":

            vendor = conn.execute("""
                SELECT id FROM vendors
                WHERE LOWER(TRIM(email)) = ?
            """, (
                session.get("email", "").strip().lower(),
            )).fetchone()

            if not vendor or shipment["vendor_id"] != vendor["id"]:
                flash(
                    "You are not authorized to update this shipment.",
                    "error"
                )
                return redirect(url_for("vendor_dashboard"))

        old_status = shipment["status"]

        if old_status != status:

            # Update shipment status
            conn.execute("""
                UPDATE shipments
                SET status = ?
                WHERE id = ?
            """, (status, id))

            # Record shipment status history
            conn.execute("""
                INSERT INTO shipment_history
                (shipment_id, old_status, new_status, updated_by)
                VALUES (?, ?, ?, ?)
            """, (
                id,
                old_status,
                status,
                session.get("email")
            ))

            # Synchronize linked customer order
            if shipment["order_id"]:

                order = conn.execute("""
                    SELECT customer_id, status
                    FROM orders
                    WHERE id = ?
                """, (shipment["order_id"],)).fetchone()

                if order and order["status"] != "Cancelled":

                    conn.execute("""
                        UPDATE orders
                        SET status = ?
                        WHERE id = ?
                    """, (status, shipment["order_id"]))

                    # Create a customer notification for shipped/delivered
                    if status in ["Shipped", "Delivered"]:

                        message = (
                            f"Your order #{shipment['order_id']} "
                            f"has been {status.lower()}."
                        )

                        conn.execute("""
                            INSERT INTO notifications
                            (user_id, message)
                            VALUES (?, ?)
                        """, (
                            order["customer_id"],
                            message
                        ))

    flash("Shipment status and customer order updated successfully!", "success")

    if session.get("role") == "vendor":
        return redirect(url_for("vendor_dashboard"))

    return redirect(url_for("shipments"))



@app.route("/my-notifications")
@role_required("customer")
def my_notifications():

    with get_db() as conn:
        notifications = conn.execute("""
            SELECT id, message, is_read, created_at
            FROM notifications
            WHERE user_id = ?
            ORDER BY created_at DESC
        """, (session["user_id"],)).fetchall()

    return render_template(
        "customer_notifications.html",
        notifications=notifications
    )


@app.route("/notifications/read/<int:notification_id>", methods=["POST"])

@app.route("/notifications/read-all", methods=["POST"])
@role_required("customer")
def mark_all_notifications_read():

    with get_db() as conn:
        conn.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE user_id = ? AND is_read = 0
        """, (session["user_id"],))

    flash("All notifications marked as read.", "success")
    return redirect(url_for("my_notifications"))

@role_required("customer")
def mark_notification_read(notification_id):

    with get_db() as conn:
        conn.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE id = ? AND user_id = ?
        """, (notification_id, session["user_id"]))

    flash("Notification marked as read.", "success")
    return redirect(url_for("my_notifications"))






# --------------------------------------------------
# DELETE SHIPMENT
# --------------------------------------------------

@app.route("/shipments/delete/<int:id>", methods=["POST"])
@role_required("admin")
def delete_shipment(id):

    with get_db() as conn:

        conn.execute("""
            DELETE FROM shipments
            WHERE id = ?
        """, (id,))

    flash("Shipment deleted!", "success")
    return redirect(url_for("shipments"))


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.route("/health")
def health():

    return {
        "status": "success",
        "application": "StyleLane"
    }


# --------------------------------------------------
# ERROR HANDLERS
# --------------------------------------------------

@app.errorhandler(403)
def forbidden(error):
    return "Access denied. You do not have permission.", 403


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(debug=False)