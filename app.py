
import os, json
from dotenv import load_dotenv
load_dotenv()
from functools import wraps
from flask import Flask, request, jsonify, session, redirect, url_for, render_template, send_from_directory, abort
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
import pymysql
from pymysql.cursors import DictCursor

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SITE_DIR = os.path.join(BASE_DIR, "site")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = Flask(__name__, template_folder="templates")
app.secret_key = os.environ.get("SECRET_KEY", "change-this-secret-before-deploying")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
app.config["UPLOAD_FOLDER"] = UPLOAD_DIR
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

def db():
    ssl_opts = None
    if os.environ.get("DB_SSL", "true").lower() == "true":
        ca_file = os.environ.get("DB_SSL_CA")
        ssl_opts = {"ca": ca_file} if ca_file else {"check_hostname": False}
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", ""),
        database=os.environ.get("DB_NAME", "maa_inti_pachadlu"),
        cursorclass=DictCursor,
        charset="utf8mb4",
        autocommit=True,
        ssl=ssl_opts
    )

def init_db():
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    name VARCHAR(180) NOT NULL,
                    category VARCHAR(30) NOT NULL,
                    price DECIMAL(10,2) NOT NULL DEFAULT 0,
                    image VARCHAR(500) DEFAULT '',
                    description TEXT,
                    sizes_json JSON,
                    in_stock TINYINT(1) NOT NULL DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_products_category (category),
                    INDEX idx_products_stock (in_stock)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS popup_posters (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    title VARCHAR(180) NOT NULL DEFAULT '',
                    image VARCHAR(500) NOT NULL,
                    is_active TINYINT(1) NOT NULL DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_popup_posters_active (is_active)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS admin_users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(80) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            cur.execute("SELECT COUNT(*) AS n FROM admin_users")
            if cur.fetchone()["n"] == 0:
                username = os.environ.get("ADMIN_USERNAME", "admin")
                password = os.environ.get("ADMIN_PASSWORD")
                if not password:
                    password = "ChangeMe@123"
                    print("WARNING: Using temporary admin password ChangeMe@123. Set ADMIN_PASSWORD before deployment.")
                cur.execute("INSERT INTO admin_users(username,password_hash) VALUES(%s,%s)",
                            (username, generate_password_hash(password)))
            cur.execute("SELECT COUNT(*) AS n FROM products")
            if cur.fetchone()["n"] == 0:
                with open(os.path.join(BASE_DIR, "seed_products.json"), encoding="utf-8") as f:
                    products = json.load(f)
                for p in products:
                    cur.execute("""INSERT INTO products
                        (name,category,price,image,description,sizes_json,in_stock)
                        VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                        (p["name"],p["category"],p["price"],p["image"],p["description"],
                         json.dumps(p["sizes"]),1 if p["stock"] else 0))
    finally:
        conn.close()

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin_id"):
            if request.path.startswith("/api/admin/"):
                return jsonify({"error":"Authentication required"}), 401
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def product_out(p):
    sizes = p.get("sizes_json")
    if isinstance(sizes, str):
        try: sizes = json.loads(sizes)
        except Exception: sizes = []
    return {
        "id":p["id"], "name":p["name"], "category":p["category"],
        "price":float(p["price"]), "image":p.get("image") or "images/logo.png",
        "description":p.get("description") or "", "sizes":sizes or [],
        "in_stock":bool(p["in_stock"])
    }

@app.route("/")
def home():
    return send_from_directory(SITE_DIR, "index.html")

@app.route("/<path:path>")
def site_files(path):
    # Admin and API routes are registered separately; this serves the static storefront.
    full = os.path.abspath(os.path.join(SITE_DIR, path))
    if not full.startswith(os.path.abspath(SITE_DIR) + os.sep) or not os.path.isfile(full):
        abort(404)
    return send_from_directory(SITE_DIR, path)

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)

@app.get("/api/products")
def public_products():
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM products ORDER BY category,name")
            return jsonify([product_out(p) for p in cur.fetchall()])
    finally: conn.close()

@app.get("/api/posters")
def public_posters():
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,title,image FROM popup_posters WHERE is_active=1 ORDER BY created_at DESC")
            return jsonify(cur.fetchall())
    finally:
        conn.close()

@app.get("/api/admin/posters")
@login_required
def admin_posters():
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id,title,image,is_active,created_at FROM popup_posters ORDER BY created_at DESC")
            rows=cur.fetchall()
            for row in rows:
                row["is_active"]=bool(row["is_active"])
                if row.get("created_at"):
                    row["created_at"]=row["created_at"].isoformat()
            return jsonify(rows)
    finally:
        conn.close()

@app.post("/api/admin/posters")
@login_required
def create_poster():
    data=request.get_json(force=True)
    title=str(data.get("title","")).strip()
    image=str(data.get("image","")).strip()
    if not image:
        return jsonify({"error":"Upload a poster image first."}),400
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO popup_posters(title,image,is_active) VALUES(%s,%s,%s)",
                        (title,image,1 if data.get("is_active",True) else 0))
            return jsonify({"ok":True,"id":cur.lastrowid}),201
    finally:
        conn.close()

@app.patch("/api/admin/posters/<int:poster_id>")
@login_required
def update_poster(poster_id):
    data=request.get_json(force=True)
    fields=[]
    values=[]
    if "title" in data:
        fields.append("title=%s"); values.append(str(data["title"]).strip())
    if "is_active" in data:
        fields.append("is_active=%s"); values.append(1 if data["is_active"] else 0)
    if "image" in data:
        fields.append("image=%s"); values.append(str(data["image"]).strip())
    if not fields:
        return jsonify({"error":"No poster changes supplied."}),400
    values.append(poster_id)
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE popup_posters SET "+",".join(fields)+" WHERE id=%s",values)
            if cur.rowcount==0:
                cur.execute("SELECT id FROM popup_posters WHERE id=%s",(poster_id,))
                if not cur.fetchone():
                    return jsonify({"error":"Poster not found."}),404
        return jsonify({"ok":True})
    finally:
        conn.close()

@app.delete("/api/admin/posters/<int:poster_id>")
@login_required
def delete_poster(poster_id):
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM popup_posters WHERE id=%s",(poster_id,))
            if cur.rowcount==0:
                return jsonify({"error":"Poster not found."}),404
        return jsonify({"ok":True})
    finally:
        conn.close()

@app.route("/admin/login", methods=["GET","POST"])
def admin_login():
    if session.get("admin_id"): return redirect(url_for("admin_dashboard"))
    error = ""
    if request.method == "POST":
        username=request.form.get("username","").strip()
        password=request.form.get("password","")
        conn=db()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM admin_users WHERE username=%s",(username,))
                user=cur.fetchone()
        finally: conn.close()
        if user and check_password_hash(user["password_hash"],password):
            session.clear()
            session["admin_id"]=user["id"]
            session["admin_username"]=user["username"]
            return redirect(url_for("admin_dashboard"))
        error="Incorrect username or password."
    return render_template("login.html",error=error)

@app.get("/admin")
@login_required
def admin_dashboard():
    return render_template("admin.html", username=session.get("admin_username","Admin"))

@app.post("/admin/logout")
@login_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))

@app.get("/api/admin/summary")
@login_required
def admin_summary():
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) total, SUM(in_stock=1) active, SUM(in_stock=0) unavailable FROM products")
            stats=cur.fetchone()
            cur.execute("SELECT category,COUNT(*) count FROM products GROUP BY category")
            categories=cur.fetchall()
        return jsonify({"total":stats["total"] or 0,"active":stats["active"] or 0,
                        "unavailable":stats["unavailable"] or 0,"categories":categories})
    finally: conn.close()

@app.get("/api/admin/products")
@login_required
def admin_products():
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM products ORDER BY updated_at DESC")
            return jsonify([product_out(p) for p in cur.fetchall()])
    finally: conn.close()

@app.post("/api/admin/products")
@login_required
def create_product():
    data=request.get_json(force=True)
    required=["name","category","price"]
    if any(not str(data.get(k,"")).strip() for k in required):
        return jsonify({"error":"Name, category and price are required."}),400
    try: price=float(data["price"])
    except: return jsonify({"error":"Price must be a number."}),400
    if price < 0: return jsonify({"error":"Price cannot be negative."}),400
    sizes=data.get("sizes") or [{"label":"250 g","price":price,"key":"250-g"}]
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO products(name,category,price,image,description,sizes_json,in_stock)
                VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                (data["name"].strip(),data["category"],price,data.get("image","images/logo.png"),
                 data.get("description",""),json.dumps(sizes),1 if data.get("in_stock",True) else 0))
            new_id=cur.lastrowid
        return jsonify({"ok":True,"id":new_id}),201
    finally: conn.close()

@app.put("/api/admin/products/<int:pid>")
@login_required
def update_product(pid):
    data=request.get_json(force=True)
    try: price=float(data.get("price",0))
    except: return jsonify({"error":"Price must be a number."}),400
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("""UPDATE products SET name=%s,category=%s,price=%s,image=%s,description=%s,
                sizes_json=%s,in_stock=%s WHERE id=%s""",
                (data.get("name","").strip(),data.get("category","veg"),price,
                 data.get("image","images/logo.png"),data.get("description",""),
                 json.dumps(data.get("sizes") or []),1 if data.get("in_stock",True) else 0,pid))
            if cur.rowcount == 0:
                cur.execute("SELECT id FROM products WHERE id=%s",(pid,))
                if not cur.fetchone(): return jsonify({"error":"Product not found."}),404
        return jsonify({"ok":True})
    finally: conn.close()

@app.delete("/api/admin/products/<int:pid>")
@login_required
def delete_product(pid):
    conn=db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM products WHERE id=%s",(pid,))
            if cur.rowcount == 0: return jsonify({"error":"Product not found."}),404
        return jsonify({"ok":True})
    finally: conn.close()

@app.post("/api/admin/upload")
@login_required
def upload_image():
    f=request.files.get("image")
    if not f or not f.filename: return jsonify({"error":"Choose an image."}),400
    ext=f.filename.rsplit(".",1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_EXTENSIONS: return jsonify({"error":"Use PNG, JPG or WEBP."}),400
    import uuid
    filename=uuid.uuid4().hex+"."+ext
    f.save(os.path.join(UPLOAD_DIR,filename))
    return jsonify({"url":"/uploads/"+filename})

@app.get("/api/health")
def health():
    try:
        conn=db()
        with conn.cursor() as cur: cur.execute("SELECT 1")
        conn.close()
        return jsonify({"status":"ok","database":"connected"})
    except Exception as e:
        return jsonify({"status":"error","database":"not connected","detail":str(e)}),503

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)
