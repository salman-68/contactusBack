import io
from datetime import datetime, date
from flask import (
    Blueprint, render_template, request, redirect, url_for, flash,
    current_app, abort, send_file
)
from flask_login import login_required, current_user
from extensions import db
from models import Expense, User, CATEGORIES, log_action
from utils import role_required

bp = Blueprint("finance", __name__, url_prefix="/finance")


@bp.route("/dashboard")
@login_required
@role_required("finance")
def dashboard():
    today = date.today()
    month_start = today.replace(day=1)

    stats = {
        "awaiting_payment": Expense.query.filter_by(status="approved").count(),
        "paid": Expense.query.filter_by(status="paid").count(),
        "month_reimbursed": db.session.query(db.func.coalesce(db.func.sum(Expense.amount), 0)).filter(
            Expense.status == "paid", Expense.paid_at >= month_start
        ).scalar(),
        "company_total": db.session.query(db.func.coalesce(db.func.sum(Expense.amount), 0)).filter(
            Expense.status.in_(["approved", "paid"])
        ).scalar(),
        "pending_amount": db.session.query(db.func.coalesce(db.func.sum(Expense.amount), 0)).filter_by(
            status="approved"
        ).scalar(),
    }

    queue = Expense.query.filter_by(status="approved").order_by(Expense.reviewed_at.asc()).limit(6).all()

    by_month = (
        db.session.query(
            db.func.strftime("%Y-%m", Expense.paid_at), db.func.sum(Expense.amount)
        )
        .filter(Expense.status == "paid")
        .group_by(db.func.strftime("%Y-%m", Expense.paid_at))
        .order_by(db.func.strftime("%Y-%m", Expense.paid_at))
        .all()
    )

    return render_template(
        "finance/dashboard.html", stats=stats, queue=queue,
        chart_labels=[m or "" for m, _ in by_month],
        chart_values=[round(v, 2) for _, v in by_month],
    )


@bp.route("/expenses")
@login_required
@role_required("finance")
def payment_queue():
    q = Expense.query.filter_by(status="approved")

    employee_id = request.args.get("employee_id", type=int)
    category = request.args.get("category", "")
    search = request.args.get("q", "")
    page = request.args.get("page", 1, type=int)

    if employee_id:
        q = q.filter(Expense.employee_id == employee_id)
    if category:
        q = q.filter(Expense.category == category)
    if search:
        q = q.filter(Expense.description.ilike(f"%{search}%"))

    pagination = q.order_by(Expense.reviewed_at.asc()).paginate(
        page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False
    )

    employees = User.query.filter_by(role="employee").all()

    return render_template(
        "finance/payments.html",
        pagination=pagination, expenses=pagination.items,
        employees=employees, categories=CATEGORIES,
        employee_id=employee_id, category=category, search=search,
    )


@bp.route("/expenses/<int:expense_id>/pay", methods=["POST"])
@login_required
@role_required("finance")
def mark_paid(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    if expense.status != "approved":
        abort(403)
    expense.status = "paid"
    expense.paid_at = datetime.utcnow()
    log_action(current_user, f"Marked expense #{expense.id} as paid", "expense", expense.id)
    db.session.commit()
    flash(f"Expense #{expense.id} marked as paid.", "success")
    return redirect(request.referrer or url_for("finance.payment_queue"))


@bp.route("/history")
@login_required
@role_required("finance")
def payment_history():
    page = request.args.get("page", 1, type=int)
    q = Expense.query.filter_by(status="paid").order_by(Expense.paid_at.desc())
    pagination = q.paginate(page=page, per_page=current_app.config["ITEMS_PER_PAGE"], error_out=False)
    return render_template("finance/history.html", pagination=pagination, expenses=pagination.items)


@bp.route("/reports")
@login_required
@role_required("finance")
def reports():
    by_status = dict(
        db.session.query(Expense.status, db.func.count(Expense.id)).group_by(Expense.status).all()
    )
    by_category = (
        db.session.query(Expense.category, db.func.sum(Expense.amount))
        .filter(Expense.status.in_(["approved", "paid"]))
        .group_by(Expense.category).all()
    )
    by_department = (
        db.session.query(User.department, db.func.sum(Expense.amount))
        .join(Expense, Expense.employee_id == User.id)
        .filter(Expense.status.in_(["approved", "paid"]))
        .group_by(User.department).all()
    )
    return render_template(
        "finance/reports.html",
        by_status=by_status,
        cat_labels=[c for c, _ in by_category], cat_values=[round(v, 2) for _, v in by_category],
        dept_labels=[d or "General" for d, _ in by_department], dept_values=[round(v, 2) for _, v in by_department],
    )


def _report_rows():
    rows = (
        Expense.query.filter(Expense.status.in_(["approved", "paid"]))
        .order_by(Expense.expense_date.desc()).all()
    )
    return rows


@bp.route("/reports/export/excel")
@login_required
@role_required("finance")
def export_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = "Expense Report"
    headers = ["ID", "Employee", "Department", "Category", "Amount", "Currency", "Date", "Status", "Paid On"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill(start_color="12213A", end_color="12213A", fill_type="solid")

    for e in _report_rows():
        ws.append([
            e.id, e.employee.name, e.employee.department, e.category, e.amount,
            e.currency, e.expense_date.isoformat(), e.status_label,
            e.paid_at.strftime("%Y-%m-%d") if e.paid_at else "",
        ])

    for col in ws.columns:
        length = max(len(str(c.value)) if c.value else 0 for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(length + 2, 10), 40)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    log_action(current_user, "Exported Excel report")
    db.session.commit()
    return send_file(
        buf, as_attachment=True, download_name="expense_report.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@bp.route("/reports/export/pdf")
@login_required
@role_required("finance")
def export_pdf():
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Expense Report", ln=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 8, f"Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}", ln=True)
    pdf.ln(4)

    col_widths = [10, 32, 28, 20, 22, 48]
    headers = ["ID", "Employee", "Category", "Amount", "Date", "Status"]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(18, 33, 58)
    pdf.set_text_color(255, 255, 255)
    for w, h in zip(col_widths, headers):
        pdf.cell(w, 8, h, border=1, fill=True)
    pdf.ln()

    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(0, 0, 0)
    for e in _report_rows():
        status_plain = e.status_label.replace("\u2014", "-")
        row = [str(e.id), e.employee.name[:18], e.category[:16],
               f"{e.amount:.2f}", e.expense_date.isoformat(), status_plain[:22]]
        for w, val in zip(col_widths, row):
            pdf.cell(w, 7, val, border=1)
        pdf.ln()

    buf = io.BytesIO(pdf.output())
    log_action(current_user, "Exported PDF report")
    db.session.commit()
    return send_file(buf, as_attachment=True, download_name="expense_report.pdf", mimetype="application/pdf")
