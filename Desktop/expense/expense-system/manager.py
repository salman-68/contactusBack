from datetime import datetime, date, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, abort
from flask_login import login_required, current_user
from extensions import db
from models import Expense, User, CATEGORIES, log_action
from utils import role_required

bp = Blueprint("manager", __name__, url_prefix="/manager")


def _team_ids():
    return [u.id for u in current_user.reports]


@bp.route("/dashboard")
@login_required
@role_required("manager")
def dashboard():
    team_ids = _team_ids()
    base = Expense.query.filter(Expense.employee_id.in_(team_ids)) if team_ids else Expense.query.filter(False)

    today = date.today()
    month_start = today.replace(day=1)

    stats = {
        "pending": base.filter(Expense.status == "submitted").count(),
        "approved_today": base.filter(
            Expense.status == "approved",
            Expense.reviewed_at >= datetime.combine(today, datetime.min.time()),
        ).count(),
        "rejected": base.filter(Expense.status == "rejected").count(),
        "team_total": db.session.query(db.func.coalesce(db.func.sum(Expense.amount), 0)).filter(
            Expense.employee_id.in_(team_ids)
        ).scalar() if team_ids else 0,
        "month_total": db.session.query(db.func.coalesce(db.func.sum(Expense.amount), 0)).filter(
            Expense.employee_id.in_(team_ids), Expense.expense_date >= month_start
        ).scalar() if team_ids else 0,
    }

    pending_queue = base.filter(Expense.status == "submitted").order_by(Expense.submitted_at.asc()).limit(6).all()

    by_category = (
        db.session.query(Expense.category, db.func.sum(Expense.amount))
        .filter(Expense.employee_id.in_(team_ids))
        .group_by(Expense.category)
        .all() if team_ids else []
    )

    return render_template(
        "manager/dashboard.html",
        stats=stats, pending_queue=pending_queue,
        chart_labels=[c for c, _ in by_category],
        chart_values=[round(v, 2) for _, v in by_category],
    )


@bp.route("/expenses")
@login_required
@role_required("manager")
def review_queue():
    team_ids = _team_ids()
    q = Expense.query.filter(Expense.employee_id.in_(team_ids)) if team_ids else Expense.query.filter(False)

    status = request.args.get("status", "submitted")
    employee_id = request.args.get("employee_id", type=int)
    category = request.args.get("category", "")
    date_from = request.args.get("date_from", "")
    date_to = request.args.get("date_to", "")
    page = request.args.get("page", 1, type=int)

    if status:
        q = q.filter(Expense.status == status)
    if employee_id:
        q = q.filter(Expense.employee_id == employee_id)
    if category:
        q = q.filter(Expense.category == category)
    if date_from:
        q = q.filter(Expense.expense_date >= datetime.strptime(date_from, "%Y-%m-%d").date())
    if date_to:
        q = q.filter(Expense.expense_date <= datetime.strptime(date_to, "%Y-%m-%d").date())

    pagination = q.order_by(Expense.submitted_at.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )

    team = User.query.filter(User.id.in_(team_ids)).all() if team_ids else []

    return render_template(
        "manager/review.html",
        pagination=pagination, expenses=pagination.items,
        team=team, categories=CATEGORIES,
        status=status, employee_id=employee_id, category=category,
        date_from=date_from, date_to=date_to,
    )


@bp.route("/expenses/<int:expense_id>")
@login_required
@role_required("manager")
def view_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.employee_id not in _team_ids():
        abort(403)
    return render_template("manager/expense_detail.html", expense=expense)


@bp.route("/expenses/<int:expense_id>/approve", methods=["POST"])
@login_required
@role_required("manager")
def approve_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.employee_id not in _team_ids() or expense.status != "submitted":
        abort(403)
    expense.status = "approved"
    expense.reviewed_by = current_user.id
    expense.reviewed_at = datetime.utcnow()
    expense.manager_comment = request.form.get("comment", "").strip()
    log_action(current_user, f"Approved expense #{expense.id}", "expense", expense.id)
    db.session.commit()
    flash("Expense approved and sent to Finance.", "success")
    return redirect(request.referrer or url_for("manager.review_queue"))


@bp.route("/expenses/<int:expense_id>/reject", methods=["POST"])
@login_required
@role_required("manager")
def reject_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.employee_id not in _team_ids() or expense.status != "submitted":
        abort(403)
    comment = request.form.get("comment", "").strip()
    if not comment:
        flash("A rejection reason is required.", "error")
        return redirect(request.referrer or url_for("manager.review_queue"))
    expense.status = "rejected"
    expense.reviewed_by = current_user.id
    expense.reviewed_at = datetime.utcnow()
    expense.manager_comment = comment
    log_action(current_user, f"Rejected expense #{expense.id}", "expense", expense.id)
    db.session.commit()
    flash("Expense rejected.", "success")
    return redirect(request.referrer or url_for("manager.review_queue"))


@bp.route("/team")
@login_required
@role_required("manager")
def team():
    team_ids = _team_ids()
    members = User.query.filter(User.id.in_(team_ids)).all() if team_ids else []
    summary = []
    for m in members:
        exp = Expense.query.filter_by(employee_id=m.id)
        summary.append({
            "user": m,
            "total": db.session.query(db.func.coalesce(db.func.sum(Expense.amount), 0)).filter_by(employee_id=m.id).scalar(),
            "pending": exp.filter(Expense.status == "submitted").count(),
            "count": exp.count(),
        })
    return render_template("manager/team.html", summary=summary)
