import os
from urllib.parse import quote_plus
from flask import Flask, redirect, url_for, jsonify
from flask_login import current_user
from sqlalchemy import text
from .extensions import db, login_manager, migrate, csrf, limiter

def create_app(test_config=None):
    app=Flask(__name__,instance_relative_config=True)
    database_url=os.getenv('DATABASE_URL')
    # Supabase/Render free-tier PostgreSQL support. Normalize provider URLs for psycopg 3.
    if database_url:
        if database_url.startswith('postgres://'):
            database_url='postgresql://' + database_url[len('postgres://'):]
        if database_url.startswith('postgresql://'):
            database_url='postgresql+psycopg://' + database_url[len('postgresql://'):]
    app.config.update(SECRET_KEY=os.getenv('SECRET_KEY','unsafe-development-key-change-me'), SQLALCHEMY_DATABASE_URI=database_url or 'sqlite:///prepmed_dev.db', SQLALCHEMY_TRACK_MODIFICATIONS=False, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('SESSION_COOKIE_SECURE','false').lower()=='true', REMEMBER_COOKIE_HTTPONLY=True, WTF_CSRF_TIME_LIMIT=3600, MAX_CONTENT_LENGTH=10*1024*1024, RATELIMIT_DEFAULT='200 per day;50 per hour')
    if test_config: app.config.update(test_config)
    os.makedirs(app.instance_path,exist_ok=True)
    db.init_app(app); login_manager.init_app(app); login_manager.login_view='auth.login'; migrate.init_app(app,db); csrf.init_app(app); limiter.init_app(app)
    from . import models
    @login_manager.user_loader
    def load_user(uid): return db.session.get(models.User,int(uid))
    from .auth import bp as auth_bp
    from .routes import bp as main_bp
    app.register_blueprint(auth_bp); app.register_blueprint(main_bp)
    @app.get('/health')
    def health():
        try: db.session.execute(text('SELECT 1')); return jsonify(status='ok')
        except Exception: return jsonify(status='error'),503
    @app.get('/')
    def index(): return redirect(url_for('main.dashboard') if current_user.is_authenticated else url_for('auth.login'))
    from .cli import register_cli
    register_cli(app)
    return app
