# Vendors

A vendor listing and reservation management system for local student vendors.
Built with Django (templates), and PostgreSQL.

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

## Branches
- `main`: stable releases
- `develop`: integration
- `feature/*`: one branch per feature