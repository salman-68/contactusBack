from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from extensions import db
from models import User, log_action

bp = Blueprint("auth", __name__)


def role_home(role):
    return {
        "employee": "employee.dashboard",
        "manager": "manager.dashboard",
        "finance": "finance.dashboard",
    }.get(role, "auth.login")


@bp.route("/", methods=["GET"])
def index():
    if current_user.is_authenticated:
        return redirect(url_for(role_home(current_user.role)))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(role_home(current_user.role)))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):
            login_user(user, remember=remember)
            log_action(user, "Logged in")
            db.session.commit()
            next_url = request.args.get("next")
            if next_url:
                return redirect(next_url)
            return redirect(url_for(role_home(user.role)))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        flash("If that email exists in our system, a reset link has been sent.", "info")
        return redirect(url_for("auth.login"))
    return render_template("forgot_password.html")


@bp.route("/logout")
@login_required
def logout():
    log_action(current_user, "Logged out")
    db.session.commit()
    logout_user()
    flash("You've been signed out.", "info")
    return redirect(url_for("auth.login"))
