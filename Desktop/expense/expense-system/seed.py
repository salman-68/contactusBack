"""Seed the database with demo users and sample expenses for a live demo."""
import random
from datetime import date, timedelta
from app import create_app
from extensions import db
from models import User, Expense, CATEGORIES

app = create_app()

with app.app_context():
    db.drop_all()
    db.create_all()

    finance_user = User(name="Farah Khan", email="finance@demo.com", role="finance", department="Finance")
    finance_user.set_password("password123")

    manager1 = User(name="Amit Shah", email="manager@demo.com", role="manager", department="Engineering")
    manager1.set_password("password123")

    manager2 = User(name="Priya Nair", email="manager2@demo.com", role="manager", department="Sales")
    manager2.set_password("password123")

    db.session.add_all([finance_user, manager1, manager2])
    db.session.flush()

    employees_data = [
        ("Salman Sheikh", "employee@demo.com", "Engineering", manager1.id),
        ("Riya Mehta", "riya@demo.com", "Engineering", manager1.id),
        ("Karan Verma", "karan@demo.com", "Sales", manager2.id),
        ("Neha Joshi", "neha@demo.com", "Sales", manager2.id),
    ]

    employees = []
    for name, email, dept, mgr_id in employees_data:
        u = User(name=name, email=email, role="employee", department=dept, manager_id=mgr_id)
        u.set_password("password123")
        db.session.add(u)
        employees.append(u)

    db.session.flush()

    statuses_pool = ["draft", "submitted", "submitted", "approved", "approved", "rejected", "paid", "paid"]
    today = date.today()

    for emp in employees:
        for i in range(10):
            status = random.choice(statuses_pool)
            exp_date = today - timedelta(days=random.randint(1, 60))
            e = Expense(
                employee_id=emp.id,
                category=random.choice(CATEGORIES),
                amount=round(random.uniform(15, 850), 2),
                currency="USD",
                description=f"{random.choice(CATEGORIES)} expense during project work",
                expense_date=exp_date,
                status=status,
                created_at=exp_date,
            )
            if status != "draft":
                e.submitted_at = exp_date
            if status in ("approved", "rejected", "paid"):
                e.reviewed_by = emp.manager_id
                e.reviewed_at = exp_date + timedelta(days=1)
                if status == "rejected":
                    e.manager_comment = "Missing itemized receipt. Please resubmit with details."
                else:
                    e.manager_comment = "Looks good, approved."
            if status == "paid":
                e.paid_at = exp_date + timedelta(days=3)
            db.session.add(e)

    db.session.commit()
    print("Seeded database with demo users:")
    print("  employee@demo.com / password123  (Employee - Salman Sheikh)")
    print("  manager@demo.com  / password123  (Manager  - Amit Shah)")
    print("  finance@demo.com  / password123  (Finance  - Farah Khan)")
