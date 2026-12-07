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

Open <http://127.0.0.1:8000/> for the store and <http://127.0.0.1:8000/admin/> for Django Admin. The sample-product command is safe to repeat: it creates missing demonstration products and leaves existing catalog data, including stock and admin edits, unchanged.

## Project structure

```text
CodeAlpha_EcommerceStore/
│
├── config/                 # Django project configuration
│
├── store/                  # Main e-commerce application
│   ├── migrations/         # Database migrations
│   ├── management/         # Custom management commands
│   ├── static/             # CSS, JavaScript and images
│   ├── templates/          # Store HTML templates
│   ├── models.py           # Database models
│   ├── views.py            # Application views
│   ├── forms.py            # User and checkout forms
│   ├── cart.py             # Shopping cart functionality
│   ├── services.py         # Business logic
│   ├── admin.py            # Django admin configuration
│   └── tests.py            # Automated tests
│
├── templates/              # Shared HTML templates
├── .env.example            # Environment variable example
├── .gitignore              # Ignored files
├── manage.py               # Django management utility
├── requirements.txt        # Python dependencies
└── README.md               # Project documentation
```

Local-only `.env`, `.venv`, `db.sqlite3`, uploaded `media/`, collected `staticfiles/`, browser logs, and Python caches are excluded from Git.

## Data model and application flow

- **Product** stores the name, description, Decimal price, optional image, stock, and timestamps. Nonnegative price and stock are validated in Python and by database constraints.
- **Order** belongs to Django's built-in `User`, stores delivery/contact details, status, total, and a unique nullable checkout token. Users with order history are protected from deletion.
- **OrderItem** links an order and product, stores a positive quantity and a copied unit price so later product price changes do not rewrite history. A product can appear once per order; orders cascade to their line items, while products with historical lines are protected from deletion.

The cart session stores product IDs and quantities only. Every displayed price and subtotal is read from the database. At checkout, the application recalculates the total, conditionally decrements stock, and creates the order and line items in one transaction. Order history and confirmation queries are scoped to the logged-in owner.

**SQLite storage on Render Free is temporary.** The database file lives on the web service's ephemeral filesystem and can be lost when the service restarts, redeploys, or is replaced. Users, orders, products, and other database changes are not durable; if the database is reset, the build safely re-adds missing sample products. Uploaded product images are also ephemeral. This setup is for a public demo, not durable production commerce. The free service may also spin down when idle.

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
