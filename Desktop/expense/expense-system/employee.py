from datetime import datetime, date
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app, abort
from flask_login import login_required, current_user
from extensions import db
from models import Expense, CATEGORIES, log_action
from utils import role_required, allowed_file, save_receipt

bp = Blueprint("employee", __name__, url_prefix="/employee")


@bp.route("/dashboard")
@login_required
@role_required("employee")
def dashboard():
    base = Expense.query.filter_by(employee_id=current_user.id)
    stats = {
        "total": base.count(),
        "pending": base.filter(Expense.status == "submitted").count(),
        "approved": base.filter(Expense.status == "approved").count(),
        "rejected": base.filter(Expense.status == "rejected").count(),
        "paid": base.filter(Expense.status == "paid").count(),
    }
    recent = base.order_by(Expense.updated_at.desc()).limit(5).all()
    return render_template("employee/dashboard.html", stats=stats, recent=recent)


@bp.route("/expenses")
@login_required
@role_required("employee")
def list_expenses():
    q = Expense.query.filter_by(employee_id=current_user.id)

    status = request.args.get("status", "")
    category = request.args.get("category", "")
    search = request.args.get("q", "")
    page = request.args.get("page", 1, type=int)

    if status:
        q = q.filter(Expense.status == status)
    if category:
        q = q.filter(Expense.category == category)
    if search:
        q = q.filter(Expense.description.ilike(f"%{search}%"))

    pagination = q.order_by(Expense.updated_at.desc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )
    return render_template(
        "employee/expenses.html",
        pagination=pagination,
        expenses=pagination.items,
        categories=CATEGORIES,
        status=status, category=category, search=search,
    )


@bp.route("/expenses/new", methods=["GET", "POST"])
@login_required
@role_required("employee")
def new_expense():
    if request.method == "POST":
        expense = _build_expense_from_form(Expense(employee_id=current_user.id))
        db.session.add(expense)
        db.session.flush()  # get expense.id before file save

        file = request.files.get("receipt")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Receipt must be PNG, JPG, WEBP, or PDF.", "error")
                db.session.rollback()
                return redirect(url_for("employee.new_expense"))
            expense.receipt_filename = save_receipt(file, expense.id)

        action = request.form.get("action")
        if action == "submit":
            expense.status = "submitted"
            expense.submitted_at = datetime.utcnow()
            log_action(current_user, f"Submitted expense #{expense.id}", "expense", expense.id)
            flash("Expense submitted for manager approval.", "success")
        else:
            log_action(current_user, f"Saved draft expense #{expense.id}", "expense", expense.id)
            flash("Expense saved as draft.", "success")

        db.session.commit()
        return redirect(url_for("employee.list_expenses"))

    return render_template("employee/expense_form.html", categories=CATEGORIES, expense=None, today=date.today().isoformat())


@bp.route("/expenses/<int:expense_id>")
@login_required
@role_required("employee")
def view_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.employee_id != current_user.id:
        abort(403)
    return render_template("employee/expense_detail.html", expense=expense)


@bp.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("employee")
def edit_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.employee_id != current_user.id:
        abort(403)
    if expense.status != "draft":
        flash("Only draft expenses can be edited.", "error")
        return redirect(url_for("employee.view_expense", expense_id=expense.id))

    if request.method == "POST":
        _build_expense_from_form(expense)

        file = request.files.get("receipt")
        if file and file.filename:
            if not allowed_file(file.filename):
                flash("Receipt must be PNG, JPG, WEBP, or PDF.", "error")
                return redirect(url_for("employee.edit_expense", expense_id=expense.id))
            expense.receipt_filename = save_receipt(file, expense.id)

        action = request.form.get("action")
        if action == "submit":
            expense.status = "submitted"
            expense.submitted_at = datetime.utcnow()
            flash("Expense submitted for manager approval.", "success")
        else:
            flash("Draft updated.", "success")

        log_action(current_user, f"Updated draft expense #{expense.id}", "expense", expense.id)
        db.session.commit()
        return redirect(url_for("employee.list_expenses"))

    return render_template("employee/expense_form.html", categories=CATEGORIES, expense=expense, today=date.today().isoformat())


@bp.route("/expenses/<int:expense_id>/submit", methods=["POST"])
@login_required
@role_required("employee")
def submit_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.employee_id != current_user.id or expense.status != "draft":
        abort(403)
    expense.status = "submitted"
    expense.submitted_at = datetime.utcnow()
    log_action(current_user, f"Submitted expense #{expense.id}", "expense", expense.id)
    db.session.commit()
    flash("Expense submitted for manager approval.", "success")
    return redirect(url_for("employee.list_expenses"))


def _build_expense_from_form(expense):
    expense.category = request.form.get("category")
    expense.amount = float(request.form.get("amount") or 0)
    expense.currency = request.form.get("currency", "USD")
    expense.description = request.form.get("description", "").strip()
    expense.expense_date = datetime.strptime(request.form.get("expense_date"), "%Y-%m-%d").date()
    return expense
