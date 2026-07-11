import os
from flask import Flask, render_template
from extensions import db, login_manager
from config import Config


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from models import User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from auth import bp as auth_bp
    from employee import bp as employee_bp
    from manager import bp as manager_bp
    from finance import bp as finance_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(employee_bp)
    app.register_blueprint(manager_bp)
    app.register_blueprint(finance_bp)

    @app.errorhandler(403)
    def forbidden(e):
        return render_template("error.html", code=403, message="You don't have permission to view this page."), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("error.html", code=404, message="That page doesn't exist."), 404

    @app.template_filter("money")
    def money_filter(value):
        try:
            return f"{value:,.2f}"
        except (TypeError, ValueError):
            return value

    @app.template_filter("dateformat")
    def dateformat_filter(value, fmt="%b %d, %Y"):
        if not value:
            return "\u2014"
        return value.strftime(fmt)

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
