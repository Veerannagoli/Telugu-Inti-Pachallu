# Maa Inti Pachadlu — Storefront + Admin + MySQL

## Included
- Existing HTML/CSS/vanilla-JavaScript storefront and category pages.
- Premium admin login and dashboard at `/admin`.
- Product create, edit, delete, category filtering, stock availability, image URL/upload and pack-size editing.
- Homepage popup poster management: admin uploads posters, activates/deactivates or deletes them; active posters appear on the storefront homepage with a close button and navigation when multiple posters are active.
- MySQL schema and initial seed catalogue (54 products from the supplied website ZIP).
- WhatsApp checkout to **+91 94593 53555**.
- No Razorpay or online payment gateway is included.

## Local setup
1. Install Python 3.10+ and MySQL.
2. Create a database, for example `maa_inti_pachadlu`.
3. Copy `.env.example` to `.env` and fill the database/admin values. (This project does not auto-load `.env`; set environment variables in your terminal or hosting dashboard.)
4. Install dependencies: `pip install -r requirements.txt`
5. Set environment variables, then run: `python init_db.py`
6. Start: `python app.py`
7. Storefront: `http://localhost:5000`
8. Admin: `http://localhost:5000/admin`

## Aiven MySQL
In Aiven Console, open your MySQL service and copy the host, port, user, password and database name into the environment variables:
- `DB_HOST`
- `DB_PORT`
- `DB_USER`
- `DB_PASSWORD`
- `DB_NAME`
- `DB_SSL=true`

If Aiven provides a CA certificate, make it available to the backend and set `DB_SSL_CA` to its path. Do not commit database passwords or certificates to GitHub.

## Render deployment
- Build command: `pip install -r requirements.txt`
- Start command: `python init_db.py && gunicorn app:app`
- Add all environment variables in Render dashboard.
- Set a long random `SECRET_KEY` and a strong `ADMIN_PASSWORD` before first deployment.
- Connect the Render backend to Aiven using the Aiven connection details.

## Important deployment notes
- `uploads/` is local disk storage. Render's normal filesystem is ephemeral, so uploaded product and poster images can disappear on redeploy/restart. For production, connect Cloudinary or another persistent object-storage service (the poster feature uses the same upload endpoint as product images).
- Product records, categories, prices, pack-size JSON and popup poster records are stored in MySQL. The `popup_posters` table is created automatically by `init_db.py`; it is also included in `schema.sql`.
- WhatsApp checkout opens a prefilled message; the customer still presses Send. Because orders are sent directly to WhatsApp, this version does not automatically store confirmed orders in the admin panel.
- There is no Razorpay integration and no payment collection in this version.
- The initial admin username defaults to `admin`. If `ADMIN_PASSWORD` is not set on first database initialization, a temporary password `ChangeMe@123` is created. Change this immediately; preferably set `ADMIN_PASSWORD` before running `init_db.py`.
- The first database initialization seeds the 54 products from `seed_products.json` only if the products table is empty. Later edits are managed in the admin panel.

## Full-width homepage hero video

The homepage hero now uses a full-width background video with the existing headline, description, and collection button layered on the left. Place the generated MP4 at `site/videos/andhra-pickles.mp4`. Recommended: H.264 MP4, 1920x1080, 16:9, around 7 seconds. It autoplays muted, plays inline on mobile, and loops continuously. Until the MP4 is added, `site/images/hero.jpg` is the fallback background.
