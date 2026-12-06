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
- Django 6.0.2.
- SQLite for local development and this demo.
- Pillow for product image uploads.
- python-dotenv for loading the local `.env` file.

Install the exact application dependencies from `requirements.txt`.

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

## Known limitations

- Checkout is a demo workflow with no real payment integration, shipping provider, or email notifications.
- Product categories are not modeled.
- SQLite does not provide row-level locking for Django's `select_for_update()`. The conditional stock update and transaction prevent overselling in ordinary sequential requests, but concurrent checkout writes can serialize or raise a database-locked error. This application does not retry such errors and does not claim production-grade concurrent stock protection. Use a database with row-level locking, such as PostgreSQL, for a concurrent production store.
