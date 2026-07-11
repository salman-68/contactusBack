import os
from functools import wraps
from flask import abort, current_app
from flask_login import current_user


def role_required(*roles):
    """Restrict a route to one or more roles. Must be paired with @login_required."""
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                abort(401)
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return decorator


def allowed_file(filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return ext in current_app.config["ALLOWED_EXTENSIONS"]


def save_receipt(file_storage, expense_id):
    from werkzeug.utils import secure_filename
    filename = secure_filename(file_storage.filename)
    ext = filename.rsplit(".", 1)[-1].lower()
    stored_name = f"receipt_{expense_id}_{os.urandom(4).hex()}.{ext}"
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored_name)
    file_storage.save(path)
    return stored_name
