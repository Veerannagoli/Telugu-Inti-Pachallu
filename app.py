import os, re, json, time, uuid, secrets, tempfile
from datetime import timedelta
from functools import wraps

from dotenv import load_dotenv
load_dotenv()

from flask import (Flask, request, jsonify, session, redirect, url_for,
                   render_template, send_from_directory, abort, Response)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
import pymysql
from pymysql.cursors import DictCursor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SITE_DIR = os.path.join(BASE_DIR, "site")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")   # legacy folder, kept so old uploads still resolve
os.makedirs(UPLOAD_DIR, exist_ok=True)

ON_RENDER = bool(os.environ.get("RENDER"))
SECRET = os.environ.get("SECRET_KEY")
if not SECRET:
    SECRET = secrets.token_hex(32)
    print("WARNING: SECRET_KEY is not set. A temporary key was generated; admin sessions reset on every restart.")

app = Flask(__name__, template_folder="templates")
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.secret_key = SECRET
app.config.update(
    MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=ON_RENDER or os.environ.get("COOKIE_SECURE", "").lower() == "true",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    SEND_FILE_MAX_AGE_DEFAULT=timedelta(hours=1),
    JSON_AS_ASCII=False,
)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
VALID_CATEGORIES = {"veg", "nonveg", "podi", "sweet", "snack", "vadi"}
BEST_SELLERS = ["Avakaya", "Gongura Pickle", "Chicken Pickle", "Prawns Pickle",
                "Kandi Podi", "Pootharekulu", "Janthikalu", "Gummadi Vadiyalu"]

# ---------------------------------------------------------------- database
_ca_tmp = None

def _ssl_options():
    global _ca_tmp
    host = os.environ.get("DB_HOST", "localhost")
    default = "false" if host in ("localhost", "127.0.0.1") else "true"
    ssl_setting = os.environ.get("DB_SSL")
    if ssl_setting is None:
        ssl_mode = os.environ.get("DB_SSL_MODE", "")
        ssl_setting = "true" if ssl_mode.strip().lower() in ("required", "verify-ca", "verify-full") else default
    if str(ssl_setting).strip().lower() not in ("1", "true", "yes", "required"):
        return None
    ca = os.environ.get("DB_SSL_CA")
    pem = os.environ.get("DB_SSL_CA_CONTENT")   # paste the certificate text into an env var
    if not ca and pem:
        if not _ca_tmp:
            f = tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False)
            f.write(pem.replace("\\n", "\n")); f.close(); _ca_tmp = f.name
        ca = _ca_tmp
    return {"ca": ca} if ca else {"check_hostname": False}

def db():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "defaultdb"),
        cursorclass=DictCursor, charset="utf8mb4", autocommit=True,
        connect_timeout=10, ssl=_ssl_options(),
    )

def _has_column(cur, table, column):
    cur.execute(f"SHOW COLUMNS FROM {table} LIKE %s", (column,))
    return cur.fetchone() is not None

def init_db():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("""CREATE TABLE IF NOT EXISTS products (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(180) NOT NULL,
                category VARCHAR(30) NOT NULL,
                price DECIMAL(10,2) NOT NULL DEFAULT 0,
                image VARCHAR(500) DEFAULT '',
                description TEXT,
                sizes_json JSON,
                in_stock TINYINT(1) NOT NULL DEFAULT 1,
                featured TINYINT(1) NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_products_category (category),
                INDEX idx_products_stock (in_stock)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            if not _has_column(cur, "products", "featured"):      # upgrade older databases
                cur.execute("ALTER TABLE products ADD COLUMN featured TINYINT(1) NOT NULL DEFAULT 0")
                fmt = ",".join(["%s"] * len(BEST_SELLERS))
                cur.execute(f"UPDATE products SET featured=1 WHERE name IN ({fmt})", BEST_SELLERS)
            cur.execute("""CREATE TABLE IF NOT EXISTS popup_posters (
                id INT AUTO_INCREMENT PRIMARY KEY,
                title VARCHAR(180) NOT NULL DEFAULT '',
                image VARCHAR(500) NOT NULL,
                is_active TINYINT(1) NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                INDEX idx_popup_posters_active (is_active)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            cur.execute("""CREATE TABLE IF NOT EXISTS admin_users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(80) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            # Images are stored in MySQL so they survive Render redeploys (Render's disk is ephemeral).
            cur.execute("""CREATE TABLE IF NOT EXISTS uploads (
                filename VARCHAR(80) PRIMARY KEY,
                mime VARCHAR(40) NOT NULL,
                data LONGBLOB NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")

            cur.execute("SELECT COUNT(*) AS n FROM admin_users")
            if cur.fetchone()["n"] == 0:
                username = os.environ.get("ADMIN_USERNAME", "admin")
                password = os.environ.get("ADMIN_PASSWORD")
                if not password:
                    password = secrets.token_urlsafe(10)
                    print("=" * 60)
                    print(f"ADMIN_PASSWORD not set. One-time admin login -> {username} / {password}")
                    print("Sign in at /admin and change it under Settings.")
                    print("=" * 60)
                cur.execute("INSERT INTO admin_users(username,password_hash) VALUES(%s,%s)",
                            (username, generate_password_hash(password)))

            cur.execute("SELECT COUNT(*) AS n FROM products")
            if cur.fetchone()["n"] == 0:
                with open(os.path.join(BASE_DIR, "seed_products.json"), encoding="utf-8") as f:
                    products = json.load(f)
                for p in products:
                    cur.execute("""INSERT INTO products
                        (name,category,price,image,description,sizes_json,in_stock,featured)
                        VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (p["name"], p["category"], p["price"], p["image"], p["description"],
                         json.dumps(p["sizes"]), 1 if p["stock"] else 0,
                         1 if p["name"] in BEST_SELLERS else 0))
    finally:
        conn.close()

# ---------------------------------------------------------------- security helpers
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]

app.jinja_env.globals["csrf_token"] = csrf_token

@app.before_request
def csrf_protect():
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and (
            request.path.startswith("/api/admin/") or request.path in ("/admin/login", "/admin/logout")):
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token", "")
        good = session.get("csrf", "")
        try:
            ok = bool(sent) and bool(good) and secrets.compare_digest(sent, good)
        except TypeError:
            ok = False
        if not ok:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Security check failed. Refresh the page and try again."}), 400
            return redirect(url_for("admin_login"))

@app.after_request
def secure_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith(("/admin", "/api/admin")):
        resp.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp

_failed = {}
def _recent_failures(ip):
    now = time.time()
    _failed[ip] = [t for t in _failed.get(ip, []) if now - t < 600]
    return len(_failed[ip])

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            if request.path.startswith("/api/admin/"):
                return jsonify({"error": "Authentication required"}), 401
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

# ---------------------------------------------------------------- validation helpers
def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "pack"

def num(v):
    f = float(v)
    return int(f) if f.is_integer() else round(f, 2)

def clean_sizes(raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError("Add at least one pack size with a price.")
    out, seen = [], set()
    for s in raw:
        label = str((s or {}).get("label", "")).strip()[:40]
        if not label:
            raise ValueError("Every pack size needs a label (for example 250 g).")
        try:
            price = num(s.get("price"))
        except (TypeError, ValueError):
            raise ValueError(f"Price for '{label}' must be a number.")
        if price < 0:
            raise ValueError("Prices cannot be negative.")
        key = slug(label)
        if key in seen:
            raise ValueError(f"Pack size '{label}' is listed twice.")
        seen.add(key)
        out.append({"label": label, "price": price, "key": key})
    return out

def clean_image(v):
    v = str(v or "").strip()
    if not v:
        return "images/logo.png"
    if re.match(r"^(https?://|/uploads/|images/)", v):
        return v[:500]
    raise ValueError("Image must be an uploaded file, an images/... path or an https:// link.")

def clean_product(data, partial=False):
    if not isinstance(data, dict):
        raise ValueError("Invalid request.")
    name = str(data.get("name", "")).strip()
    if not name:
        raise ValueError("Product name is required.")
    category = str(data.get("category", "")).strip()
    if category not in VALID_CATEGORIES:
        raise ValueError("Choose a valid category.")
    sizes = clean_sizes(data.get("sizes"))
    return {
        "name": name[:180], "category": category,
        "price": min(s["price"] for s in sizes),       # starting price is always the cheapest pack
        "image": clean_image(data.get("image")),
        "description": str(data.get("description", "")).strip()[:2000],
        "sizes": sizes,
        "in_stock": 1 if data.get("in_stock", True) else 0,
        "featured": 1 if data.get("featured", False) else 0,
    }

def product_out(p):
    sizes = p.get("sizes_json")
    if isinstance(sizes, (str, bytes)):
        try: sizes = json.loads(sizes)
        except Exception: sizes = []
    return {
        "id": p["id"], "name": p["name"], "category": p["category"],
        "price": float(p["price"]), "image": p.get("image") or "images/logo.png",
        "description": p.get("description") or "", "sizes": sizes or [],
        "in_stock": bool(p["in_stock"]), "featured": bool(p.get("featured")),
    }

def body():
    return request.get_json(silent=True) or {}

# ---------------------------------------------------------------- storefront
@app.get("/robots.txt")
def robots_txt():
    return Response(
        "User-agent: *\\nAllow: /\\n\\nSitemap: https://telugu-inti-pachallu.onrender.com/sitemap.xml\\n",
        mimetype="text/plain"
    )


@app.route("/")
def home():
    return send_from_directory(SITE_DIR, "index.html", max_age=0)

@app.route("/<path:path>")
def site_files(path):
    full = os.path.abspath(os.path.join(SITE_DIR, path))
    if (not full.startswith(os.path.abspath(SITE_DIR) + os.sep) or not os.path.isfile(full)
            or path.lower().endswith((".txt", ".py", ".md"))):
        abort(404)
    return send_from_directory(SITE_DIR, path, max_age=0 if path.endswith(".html") else 3600)

SAFE_UPLOAD = re.compile(r"^[a-f0-9]{32}\.(png|jpg|webp)$")

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    if SAFE_UPLOAD.match(filename):
        conn = db()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT mime,data FROM uploads WHERE filename=%s", (filename,))
                row = cur.fetchone()
        finally:
            conn.close()
        if row:
            resp = Response(row["data"], mimetype=row["mime"])
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return resp
    return send_from_directory(UPLOAD_DIR, filename)   # old files saved before this upgrade

@app.get("/api/products")
def public_products():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM products ORDER BY category,name")
            return jsonify([product_out(p) for p in cur.fetchall()])
    finally:
        conn.close()

@app.get("/api/posters")
def public_posters():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,title,image FROM popup_posters WHERE is_active=1 ORDER BY created_at DESC")
            return jsonify(cur.fetchall())
    finally:
        conn.close()

@app.get("/api/health")
def health():
    try:
        conn = db()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        return jsonify({"status": "ok", "database": "connected"})
    except Exception as e:
        print("Health check failed:", e)
        return jsonify({"status": "error", "database": "not connected"}), 503

# ---------------------------------------------------------------- admin auth
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_id"):
        return redirect(url_for("admin_dashboard"))
    error = ""
    if request.method == "POST":
        ip = request.remote_addr or "?"
        if _recent_failures(ip) >= 6:
            error = "Too many attempts. Please wait 10 minutes and try again."
        else:
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            conn = db()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT * FROM admin_users WHERE username=%s", (username,))
                    user = cur.fetchone()
            finally:
                conn.close()
            if user and check_password_hash(user["password_hash"], password):
                session.clear()
                session.permanent = True
                session["admin_id"] = user["id"]
                session["admin_username"] = user["username"]
                _failed.pop(ip, None)
                return redirect(url_for("admin_dashboard"))
            _failed.setdefault(ip, []).append(time.time())
            error = "Incorrect username or password."
    return render_template("login.html", error=error)

@app.get("/admin")
@login_required
def admin_dashboard():
    return render_template("admin.html", username=session.get("admin_username", "Admin"))

@app.post("/admin/logout")
@login_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))

@app.post("/api/admin/password")
@login_required
def change_password():
    data = body()
    current, new = str(data.get("current", "")), str(data.get("new", ""))
    if len(new) < 8:
        return jsonify({"error": "New password must be at least 8 characters."}), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT password_hash FROM admin_users WHERE id=%s", (session["admin_id"],))
            row = cur.fetchone()
            if not row or not check_password_hash(row["password_hash"], current):
                return jsonify({"error": "Current password is incorrect."}), 400
            cur.execute("UPDATE admin_users SET password_hash=%s WHERE id=%s",
                        (generate_password_hash(new), session["admin_id"]))
        return jsonify({"ok": True})
    finally:
        conn.close()

# ---------------------------------------------------------------- admin: summary & products
@app.get("/api/admin/summary")
@login_required
def admin_summary():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) total, SUM(in_stock=1) active, SUM(in_stock=0) unavailable, "
                        "SUM(featured=1) featured FROM products")
            s = cur.fetchone()
            cur.execute("SELECT category,COUNT(*) count FROM products GROUP BY category")
            categories = cur.fetchall()
            cur.execute("SELECT COUNT(*) n FROM popup_posters WHERE is_active=1")
            posters = cur.fetchone()["n"]
        return jsonify({"total": int(s["total"] or 0), "active": int(s["active"] or 0),
                        "unavailable": int(s["unavailable"] or 0), "featured": int(s["featured"] or 0),
                        "posters": posters, "categories": categories})
    finally:
        conn.close()

@app.get("/api/admin/products")
@login_required
def admin_products():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM products ORDER BY updated_at DESC, id DESC")
            return jsonify([product_out(p) for p in cur.fetchall()])
    finally:
        conn.close()

@app.post("/api/admin/products")
@login_required
def create_product():
    try:
        p = clean_product(body())
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO products(name,category,price,image,description,sizes_json,in_stock,featured)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
                (p["name"], p["category"], p["price"], p["image"], p["description"],
                 json.dumps(p["sizes"]), p["in_stock"], p["featured"]))
            return jsonify({"ok": True, "id": cur.lastrowid}), 201
    finally:
        conn.close()

@app.put("/api/admin/products/<int:pid>")
@login_required
def update_product(pid):
    try:
        p = clean_product(body())
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM products WHERE id=%s", (pid,))
            if not cur.fetchone():
                return jsonify({"error": "Product not found."}), 404
            cur.execute("""UPDATE products SET name=%s,category=%s,price=%s,image=%s,description=%s,
                sizes_json=%s,in_stock=%s,featured=%s WHERE id=%s""",
                (p["name"], p["category"], p["price"], p["image"], p["description"],
                 json.dumps(p["sizes"]), p["in_stock"], p["featured"], pid))
        return jsonify({"ok": True})
    finally:
        conn.close()

@app.patch("/api/admin/products/<int:pid>")
@login_required
def quick_update_product(pid):
    data = body()
    fields, values = [], []
    for key in ("in_stock", "featured"):
        if key in data:
            fields.append(f"{key}=%s"); values.append(1 if data[key] else 0)
    if not fields:
        return jsonify({"error": "Nothing to update."}), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM products WHERE id=%s", (pid,))
            if not cur.fetchone():
                return jsonify({"error": "Product not found."}), 404
            cur.execute("UPDATE products SET " + ",".join(fields) + " WHERE id=%s", values + [pid])
        return jsonify({"ok": True})
    finally:
        conn.close()

@app.delete("/api/admin/products/<int:pid>")
@login_required
def delete_product(pid):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM products WHERE id=%s", (pid,))
            if cur.rowcount == 0:
                return jsonify({"error": "Product not found."}), 404
        return jsonify({"ok": True})
    finally:
        conn.close()

# ---------------------------------------------------------------- admin: posters
@app.get("/api/admin/posters")
@login_required
def admin_posters():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,title,image,is_active,created_at FROM popup_posters ORDER BY created_at DESC, id DESC")
            rows = cur.fetchall()
        for r in rows:
            r["is_active"] = bool(r["is_active"])
            if r.get("created_at"):
                r["created_at"] = r["created_at"].isoformat()
        return jsonify(rows)
    finally:
        conn.close()

@app.post("/api/admin/posters")
@login_required
def create_poster():
    data = body()
    title = str(data.get("title", "")).strip()[:180]
    try:
        image = clean_image(data.get("image")) if str(data.get("image", "")).strip() else ""
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    if not image:
        return jsonify({"error": "Upload a poster image first."}), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO popup_posters(title,image,is_active) VALUES(%s,%s,%s)",
                        (title, image, 1 if data.get("is_active", True) else 0))
            return jsonify({"ok": True, "id": cur.lastrowid}), 201
    finally:
        conn.close()

@app.patch("/api/admin/posters/<int:poster_id>")
@login_required
def update_poster(poster_id):
    data = body()
    fields, values = [], []
    if "title" in data:
        fields.append("title=%s"); values.append(str(data["title"]).strip()[:180])
    if "is_active" in data:
        fields.append("is_active=%s"); values.append(1 if data["is_active"] else 0)
    if "image" in data:
        try:
            values.append(clean_image(data["image"])); fields.append("image=%s")
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    if not fields:
        return jsonify({"error": "No poster changes supplied."}), 400
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM popup_posters WHERE id=%s", (poster_id,))
            if not cur.fetchone():
                return jsonify({"error": "Poster not found."}), 404
            cur.execute("UPDATE popup_posters SET " + ",".join(fields) + " WHERE id=%s", values + [poster_id])
        return jsonify({"ok": True})
    finally:
        conn.close()

@app.delete("/api/admin/posters/<int:poster_id>")
@login_required
def delete_poster(poster_id):
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM popup_posters WHERE id=%s", (poster_id,))
            if cur.rowcount == 0:
                return jsonify({"error": "Poster not found."}), 404
        return jsonify({"ok": True})
    finally:
        conn.close()

# ---------------------------------------------------------------- admin: image upload
def sniff_image(head):
    if head.startswith(b"\x89PNG\r\n\x1a\n"): return "png", "image/png"
    if head.startswith(b"\xff\xd8\xff"): return "jpg", "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP": return "webp", "image/webp"
    return None, None

@app.post("/api/admin/upload")
@login_required
def upload_image():
    f = request.files.get("image")
    if not f or not f.filename:
        return jsonify({"error": "Choose an image."}), 400
    data = f.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        return jsonify({"error": "Image must be 5 MB or smaller."}), 413
    ext, mime = sniff_image(data[:16])           # trust the file's bytes, not its name
    if not ext:
        return jsonify({"error": "Use a real PNG, JPG or WEBP image."}), 400
    filename = uuid.uuid4().hex + "." + ext
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO uploads(filename,mime,data) VALUES(%s,%s,%s)", (filename, mime, data))
    finally:
        conn.close()
    return jsonify({"url": "/uploads/" + filename})

# ---------------------------------------------------------------- errors
@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": "That file is too large (5 MB maximum)."}), 413

@app.errorhandler(404)
def not_found(_):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found"}), 404
    return render_template("404.html"), 404

@app.errorhandler(pymysql.MySQLError)
def db_error(e):
    print("Database error:", e)
    if request.path.startswith("/api/"):
        return jsonify({"error": "Database temporarily unavailable. Please try again."}), 503
    return "Service temporarily unavailable. Please try again in a moment.", 503

# ---------------------------------------------------------------- startup
# Run during module import as well as direct execution. Render's Gunicorn
# command imports this module (gunicorn app:app), so putting init_db() only
# inside the __main__ block would skip database/admin initialization.
try:
    init_db()
    app.logger.info("Database initialization completed successfully.")
except Exception:
    app.logger.exception("Database initialization failed; application startup aborted.")
    raise

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
