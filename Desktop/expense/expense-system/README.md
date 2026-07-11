# Ledger — Expense Management System

A standalone, full-stack expense management system built with **Flask** (Python)
for a hackathon demo. Three roles — **Employee**, **Manager**, **Finance** —
each get a purpose-built dashboard, with server-side Role-Based Access Control
enforced on every route.

## Stack

- **Backend:** Flask, Flask-Login (session auth), Flask-SQLAlchemy (SQLite)
- **Frontend:** Jinja2 templates, Tailwind CSS (CDN), Chart.js, vanilla JS
- **Exports:** openpyxl (Excel), fpdf2 (PDF)
- **Auth:** Werkzeug password hashing, server-side sessions, role decorators

## Quick start

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

python3 seed.py                   # creates expense.db with demo data
python3 app.py                    # runs on http://localhost:5000
```

## Demo accounts (created by seed.py)

| Role     | Email               | Password    |
|----------|---------------------|-------------|
| Employee | employee@demo.com   | password123 |
| Manager  | manager@demo.com    | password123 |
| Finance  | finance@demo.com    | password123 |

Each account already has a realistic mix of draft, submitted, approved,
rejected, and paid expenses so every screen has data to show.

## How the roles work

- **Login is role-blind.** Everyone signs in the same way; the app reads
  `user.role` from the database and routes them to the right dashboard.
  There's no role picker on the login screen.
- **Employee** — create/edit draft expenses, upload a receipt, submit for
  approval, track status. Can only ever see their own records (enforced in
  every query and re-checked on every route).
- **Manager** — sees only their direct reports (`User.manager_id`), can
  approve or reject submitted expenses with a comment, and can't touch
  payments.
- **Finance** — sees only `approved` expenses, marks them `paid`, and can
  export Excel/PDF reports. Can't approve or reject anything.

## Expense workflow

```
Draft → Submitted → Manager Approval → Approved → Finance Processing → Paid
                                    └→ Rejected
```

Only `draft` expenses are editable. Every transition is written to
`AuditLog` (who did what, when) for the audit trail requirement.

## Project structure

```
app.py            application factory, error handlers, template filters
config.py         config (SQLite path, upload folder, pagination size)
extensions.py     db / login_manager singletons
models.py         User, Expense, AuditLog + workflow constants
utils.py          role_required decorator, receipt upload helpers
auth.py           login / logout / forgot-password
employee.py       employee dashboard + expense CRUD
manager.py        manager dashboard + review/approve/reject
finance.py        finance dashboard + payments + Excel/PDF export
seed.py           demo data generator
templates/        Jinja2 templates (base + per-role folders)
static/css        design system (CSS variables, components)
static/uploads/   uploaded receipts (created automatically)
```

## Notes for judges / extending it

- Passwords are hashed with Werkzeug (`generate_password_hash` /
  `check_password_hash`) — nothing is stored in plaintext.
- RBAC is enforced with a `@role_required(...)` decorator on every route,
  **and** every query is scoped to the current user's own records or team,
  so even a guessed URL can't leak another person's data (try hitting
  `/manager/dashboard` while logged in as an employee — you'll get a 403).
  Object-level checks (e.g. `expense.employee_id != current_user.id`) back
  up the role checks for every detail/edit/approve/pay endpoint.
- Search, filtering, sorting-by-recency, and pagination are all done at the
  database layer, not in Python, so it stays fast as data grows.
- Dark mode is a CSS-variable swap toggled via `localStorage`, no page reload.
- The SQLite file (`expense.db`) is fine for a demo; swap
  `SQLALCHEMY_DATABASE_URI` in `config.py` for Postgres/MySQL to go to
  production, everything else (models, queries) is unchanged.
- If you want a pure JSON API layer for a mobile client, the same
  blueprints can grow `/api/...` routes that reuse the same query logic —
  the model layer doesn't know or care that it's rendering HTML today.
