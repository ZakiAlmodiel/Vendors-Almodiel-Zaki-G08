# Vendors

A vendor listing and reservation management system for local student vendors.
Built with Django (templates), and PostgreSQL.

## Deployment
**Live site:** https://vendors-almodiel.onrender.com

Hosted on Render (free web service) with a Supabase PostgreSQL database.
The first load may take up to a minute because the free service sleeps when idle.

## Test accounts (test passwords only)
| Role | Email | Password |
|---|---|---|
| Vendor | vendor1@test.com | Test@12345 |
| Customer | customer1@test.com | Test@12345 |
| Customer | customer2@test.com | Test@12345 |

## Deployment steps followed
1. Added production settings: `DEBUG` from environment, `ALLOWED_HOSTS` and
   `CSRF_TRUSTED_ORIGINS` from environment, WhiteNoise for static files,
   HTTPS and secure cookie settings when `DEBUG=False`.
2. Added `gunicorn` and `whitenoise` to `requirements.txt`.
3. Created a PostgreSQL database on Supabase and copied the session pooler connection string.
4. Created a Render Web Service connected to the `main` branch of this repository.
5. Build command:
   `pip install -r requirements.txt && python manage.py collectstatic --no-input && python manage.py migrate`
6. Start command: `gunicorn config.wsgi:application`
7. Set environment variables on Render: `SECRET_KEY`, `DEBUG=False`, `DATABASE_URL`,
   `PYTHON_VERSION`, `WEB_CONCURRENCY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`.
8. Deployed, then registered the test accounts and added sample data through the live site.

## Environment variables
See `.env.example`. Secrets are never committed.

## Roles
- **Customer**: browses vendors, reserves products for pickup, manages own reservations.
- **Vendor**: manages products, locations, schedules, and customer reservations.

## Features
### Phase 1: Account Feature
- Registration (Customer or Vendor), login/logout, hashed passwords
- Role-based dashboards, profile view and edit

### Phase 2: Core Feature, Reservation Management
- Vendors manage products (with stock and prices), locations, and selling schedules
- Customers browse and search vendors, then reserve products for a schedule
- Customers edit (while Pending) or cancel reservations
- Vendors confirm, complete, or cancel reservations
- Stock is deducted on confirmation and restored on cancellation
- Every status change is saved in a history record
- Business rules: max 3 active reservations per customer, pickup time within
  schedule hours, no past dates, no overlapping schedules, stock limits

## Setup
1. Clone the repository.
2. Create and activate a virtual environment:
   `python -m venv venv` then `venv\Scripts\activate` (Mac/Linux: `source venv/bin/activate`)
3. Install packages: `pip install -r requirements.txt`
4. Create a PostgreSQL database named `vendors_db`.
5. Copy `.env.example` to `.env` and fill in `SECRET_KEY` and `DATABASE_URL`.
6. Run `python manage.py migrate`
7. Run `python manage.py runserver` and open http://127.0.0.1:8000/

## Running the tests
1. Make sure PostgreSQL is running and your `.env` is set up.
2. Activate the virtual environment: `venv\Scripts\activate`
3. Run all tests: `python manage.py test`
4. Run one app only: `python manage.py test reservations`

Django creates a temporary `test_vendors_db` database for the run and removes it afterwards.

## Hardening (Project Development 3)
- Custom 403, 404, and 500 pages; `DEBUG` and `ALLOWED_HOSTS` are controlled from `.env`
- Role and ownership checks inside every view; other users' records return 404
- POST-only data changes with CSRF tokens, confirmation dialogs on delete and status changes
- Database constraints, `PROTECT` foreign keys, and locked transactions for reservations
- 50+ automated tests for accounts, catalog, and reservations

## Branches
- `main`: stable releases
- `develop`: integration
- `feature/*`: one branch per feature