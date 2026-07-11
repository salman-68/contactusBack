from datetime import datetime
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db

ROLES = ("employee", "manager", "finance")

STATUS_FLOW = ["draft", "submitted", "approved", "paid"]
STATUS_LABELS = {
    "draft": "Draft",
    "submitted": "Awaiting Manager",
    "approved": "Approved \u2014 Awaiting Payment",
    "rejected": "Rejected",
    "paid": "Paid",
}

CATEGORIES = [
    "Travel", "Meals & Entertainment", "Accommodation", "Office Supplies",
    "Software & Subscriptions", "Client Hospitality", "Training", "Other",
]


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="employee")
    department = db.Column(db.String(80), default="General")
    manager_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    reports = db.relationship(
        "User", backref=db.backref("manager", remote_side=[id]), lazy="dynamic"
    )
    expenses = db.relationship(
        "Expense", backref="employee", lazy="dynamic", foreign_keys="Expense.employee_id"
    )

    def set_password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        return check_password_hash(self.password_hash, raw_password)

    @property
    def initials(self):
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper()

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


class Expense(db.Model):
    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    category = db.Column(db.String(60), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    currency = db.Column(db.String(6), default="USD")
    description = db.Column(db.Text, default="")
    expense_date = db.Column(db.Date, nullable=False)
    receipt_filename = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="draft", index=True)

    manager_comment = db.Column(db.Text, nullable=True)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    submitted_at = db.Column(db.DateTime, nullable=True)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)

    reviewer = db.relationship("User", foreign_keys=[reviewed_by])

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status.title())


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(255), nullable=False)
    entity_type = db.Column(db.String(50))
    entity_id = db.Column(db.Integer)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship("User")


def log_action(user, action, entity_type=None, entity_id=None):
    entry = AuditLog(
        user_id=user.id if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
    )
    db.session.add(entry)
