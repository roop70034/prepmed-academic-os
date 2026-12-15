from functools import wraps
from flask import abort
from flask_login import current_user, login_required

def roles_required(*roles):
    def deco(view):
        @wraps(view)
        @login_required
        def wrapped(*args,**kwargs):
            if not current_user.has_role(*roles): abort(403)
            return view(*args,**kwargs)
        return wrapped
    return deco

def any_role(*roles):
    return current_user.is_authenticated and current_user.has_role(*roles)
