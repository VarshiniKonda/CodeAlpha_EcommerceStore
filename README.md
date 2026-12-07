# CodeAlpha E-commerce Store

A portfolio-focused, beginner-friendly e-commerce demo built with Python, Django, SQLite, HTML, CSS, and JavaScript. It demonstrates catalog browsing, authentication, a session cart, stock-aware demo orders, and Django Admin.

> Checkout is for demonstration only. It does not collect payment details or process real payments.

## Features

- Responsive homepage and product catalog with name search and pagination.
- Product detail pages with stock availability and a local, accessible image placeholder when no product image is uploaded.
- Registration with Django's password validators, login, and POST/CSRF-protected logout.
- Session-based cart with add, update, remove, and server-side stock validation.
- Authenticated demo checkout, order confirmation, and owner-only order history.
- Transactional order creation, database-backed stock decrements, historical item prices, and a unique checkout token to reject duplicate submissions.
- Django Admin for products, orders, and order items; order snapshots and totals are read-only to preserve order history.
- Custom branded 404 page and local favicon.

## Technology and requirements

- Python 3.12 or newer (verified with Python 3.13.5).
- Django 6.0.2, Gunicorn, and WhiteNoise.
- SQLite for local development and the free Render demo deployment.
- Pillow for product image uploads.
- python-dotenv for loading the local `.env` file.
- dj-database-url for database URL configuration.

Install the exact application dependencies from `requirements.txt`.

## Windows setup (PowerShell)

From the project directory:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

For local development, the example values enable `DEBUG` and HTTP. Django generates a temporary development secret if the example placeholder is left unchanged. To use a persistent local secret, generate one and replace `DJANGO_SECRET_KEY` in `.env`:

```powershell
.\.venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Initialize the database, load the demonstration catalog, create an administrator, then start the server:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py load_sample_products
.\.venv\Scripts\python.exe manage.py createsuperuser
.\.venv\Scripts\python.exe manage.py runserver
```

Open <http://127.0.0.1:8000/> for the store and <http://127.0.0.1:8000/admin/> for Django Admin. The sample-product command is safe to repeat: it creates missing demonstration products and leaves existing catalog data, including stock and admin edits, unchanged.

## Project structure

```text
config/                       Django settings, root URLs, ASGI and WSGI entry points
store/
  migrations/                 Database schema history
  management/commands/        load_sample_products command
  static/store/               App CSS, JavaScript and favicon
  templates/store/            Store pages and shared template partials
  admin.py                    Product, order and order-item administration
  cart.py                     Session cart parsing and database-priced totals
  forms.py                    Registration, cart quantity and checkout validation
  models.py                   Product, Order and OrderItem
  services.py                 Atomic checkout and stock updates
  tests.py                    Model, view, security and checkout tests
  views.py                    Catalog, account, cart and order views
templates/                    Project-level Django template override directory
manage.py                     Django management entry point
requirements.txt              Runtime dependencies
.env.example                  Safe configuration template (no real secret)
```

Local-only `.env`, `.venv`, `db.sqlite3`, uploaded `media/`, collected `staticfiles/`, browser logs, and Python caches are excluded from Git.

## Data model and application flow

- **Product** stores the name, description, Decimal price, optional image, stock, and timestamps. Nonnegative price and stock are validated in Python and by database constraints.
- **Order** belongs to Django's built-in `User`, stores delivery/contact details, status, total, and a unique nullable checkout token. Users with order history are protected from deletion.
- **OrderItem** links an order and product, stores a positive quantity and a copied unit price so later product price changes do not rewrite history. A product can appear once per order; orders cascade to their line items, while products with historical lines are protected from deletion.

The cart session stores product IDs and quantities only. Every displayed price and subtotal is read from the database. At checkout, the application recalculates the total, conditionally decrements stock, and creates the order and line items in one transaction. Order history and confirmation queries are scoped to the logged-in owner.

## Deploy to Render

The included `render.yaml` defines only a Render **Free Web Service**. Create a Blueprint from this repository and apply it; it does not provision a database or disk, and does not require `DATABASE_URL`.

The blueprint generates `DJANGO_SECRET_KEY`, sets `DJANGO_DEBUG=False`, configures the app's `onrender.com` hostname, and enables HTTPS redirects, one-year HSTS, and trusted proxy headers. If you rename the web service or add a custom domain, update `DJANGO_ALLOWED_HOSTS` in Render; for a custom domain, also add its HTTPS origin to `DJANGO_CSRF_TRUSTED_ORIGINS`.

Build and start commands:

```text
bash build.sh
gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
```

The build script installs `requirements.txt`, collects static assets, applies migrations, and runs the idempotent `load_sample_products` command. It adds missing demo products without changing existing products. After the first deployment, open the Render shell and run `python manage.py createsuperuser` to create an admin login.

**SQLite storage on Render Free is temporary.** The database file lives on the web service's ephemeral filesystem and can be lost when the service restarts, redeploys, or is replaced. Users, orders, products, and other database changes are not durable; if the database is reset, the build safely re-adds missing sample products. Uploaded product images are also ephemeral. This setup is for a public demo, not durable production commerce. The free service may also spin down when idle.

## Configuration and deployment notes

`config/settings.py` loads `.env` from the project root. For production, configure:

- `DJANGO_DEBUG=False`
- A unique, high-entropy `DJANGO_SECRET_KEY` of at least 50 characters.
- `DJANGO_ALLOWED_HOSTS` as a comma-separated list of real hostnames.
- `DATABASE_URL` is optional. When unset, both local development and Render use SQLite at `db.sqlite3`. On Render Free, that file is ephemeral.
- HTTPS termination and `DJANGO_SECURE_SSL_REDIRECT=True`.
- `DJANGO_CSRF_TRUSTED_ORIGINS` as a comma-separated list of HTTPS origins when using custom domains or cross-origin form submissions.
- `DJANGO_SECURE_HSTS_SECONDS` only after HTTPS is confirmed. Enable `DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS` or `DJANGO_SECURE_HSTS_PRELOAD` only when every applicable domain meets their HTTPS requirements.
- `DJANGO_TRUST_X_FORWARDED_PROTO=True` only behind a trusted proxy that overwrites that header.

Production mode rejects missing/placeholder/short secrets and missing or wildcard allowed hosts; secure session and CSRF cookies are enabled when `DEBUG` is false. Do not copy the development `.env.example` values into a public production deployment.

Static app assets are discovered from `store/static/`. WhiteNoise serves compressed static files in production; `collectstatic` copies them to `staticfiles/` during the Render build. To run it locally:

```powershell
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
```

`MEDIA_ROOT` and `MEDIA_URL` are configured for local product uploads. The development server serves local media only while `DEBUG=True`; Render's web filesystem is ephemeral, so uploaded product images will not persist across deploys or restarts. Configure object storage and a suitable Django storage backend before relying on production uploads. `collectstatic` handles static assets, not uploaded media.

## Tests and checks

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py migrate --check
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe -m pip check
```

## Known limitations

- Checkout is a demo workflow with no real payment integration, shipping provider, or email notifications.
- Product categories are not modeled.
- SQLite does not provide row-level locking for Django's `select_for_update()`. The conditional stock update and transaction prevent overselling in ordinary sequential requests, but concurrent checkout writes can serialize or raise a database-locked error. This application does not retry such errors and does not claim production-grade concurrent stock protection. The free SQLite deployment is intended as a demo, not a high-concurrency production store.
