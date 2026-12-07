# E-commerce Store

A Django-based e-commerce web application developed as part of the CodeAlpha Full Stack Development Internship.

The application allows users to browse products, manage a shopping cart, place orders, and track their order history.

## Features

- Product listing with images and descriptions.
- Product search and pagination.
- User registration, login, and logout.
- Add, update, and remove cart items.
- Shopping cart with price calculation.
- Checkout and order placement.
- View order history and order details.
- Cancel eligible orders with stock restoration.
- Product management through Django Admin.
- Responsive user interface.

## Technology Stack

- Python
- Django
- HTML, CSS, JavaScript
- SQLite
- Pillow

## Installation and Setup

**1. Clone the repository**

```bash
git clone https://github.com/VarshiniKonda/CodeAlpha_EcommerceStore.git
cd CodeAlpha_EcommerceStore
```

**2. Create and activate a virtual environment**

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**3. Install dependencies**

```bash
pip install -r requirements.txt
```

**4. Apply database migrations**

```bash
python manage.py migrate
```

**5. Start the development server**

```bash
python manage.py runserver
```

Open the application:

http://127.0.0.1:8000/

## Tests and Checks

Run automated tests:

```bash
python manage.py test store
```

Run Django system checks:

```bash
python manage.py check
```

Check migration consistency:

```bash
python manage.py makemigrations --check --dry-run
```

## Project Information

- **Internship:** CodeAlpha Full Stack Development
- **Task:** Task 1 – E-commerce Store
- **Project Name:** E-commerce Store
- **GitHub:** https://github.com/VarshiniKonda/CodeAlpha_EcommerceStore
