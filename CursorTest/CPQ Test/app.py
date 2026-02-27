# -*- coding: utf-8 -*-
"""
CPQ Application - Configure, Price, Quote
Run: python app.py
Open: http://localhost:5000
Default login: admin@cpq.local / admin123
"""
import os
import sys
import json

# Ensure UTF-8 output on Windows
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
from flask import Flask, render_template, redirect, url_for
from flask_login import LoginManager
from models import db, bcrypt, User, AppSettings, TaxRate, EmailTemplate, Quote
from config import Config
from datetime import date


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    # Init extensions
    db.init_app(app)
    bcrypt.init_app(app)

    login_manager = LoginManager(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # Register blueprints
    from routes.auth import auth_bp
    from routes.admin import admin_bp
    from routes.sales import sales_bp
    from routes.quotes import quotes_bp
    from routes.manager import manager_bp
    from routes.reports import reports_bp
    from routes.settings_bp import settings_bp
    from routes.api import api_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(sales_bp)
    app.register_blueprint(quotes_bp)
    app.register_blueprint(manager_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(api_bp)

    # Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(e):
        return render_template('errors/500.html'), 500

    # Custom Jinja2 filters
    @app.template_filter('from_json')
    def from_json_filter(s):
        try:
            return json.loads(s) if s else {}
        except Exception:
            return {}

    # Context processors
    @app.context_processor
    def inject_globals():
        company_name = AppSettings.get('company_name', 'CPQ App')
        pending_approvals = 0
        logo_url = ''
        theme_sidebar_bg = '#0f172a'
        theme_primary    = '#3b82f6'
        theme_accent     = '#6366f1'
        try:
            pending_approvals = Quote.query.filter_by(status='pending_approval').count()
            logo_url          = AppSettings.get('logo_url', '')
            theme_sidebar_bg  = AppSettings.get('theme_sidebar_bg', '#0f172a')
            theme_primary     = AppSettings.get('theme_primary',    '#3b82f6')
            theme_accent      = AppSettings.get('theme_accent',     '#6366f1')
        except Exception:
            pass
        return dict(
            company_name=company_name,
            pending_approvals=pending_approvals,
            logo_url=logo_url,
            theme_sidebar_bg=theme_sidebar_bg,
            theme_primary=theme_primary,
            theme_accent=theme_accent,
        )

    return app


def init_db(app):
    """Initialize the database, create tables, and seed default data."""
    with app.app_context():
        db.create_all()

        # Default admin user — credentials come from .env
        admin_email    = os.environ.get('ADMIN_EMAIL',    'admin@cpq.local').strip().lower()
        admin_password = os.environ.get('ADMIN_PASSWORD', 'admin123')
        admin_name     = os.environ.get('ADMIN_NAME',     'Admin User')
        if not User.query.filter_by(email=admin_email).first():
            admin = User(email=admin_email, name=admin_name, role='admin')
            admin.set_password(admin_password)
            db.session.add(admin)
            print(f'[OK] Default admin created: {admin_email}')

        # Default settings
        defaults = {
            'company_name': 'Acme Corp',
            'company_address': '123 Business St\nSan Francisco, CA 94105',
            'logo_url': '',
            'default_terms': 'Payment due within 30 days of invoice date.\nPrices valid for the duration stated in the quote.',
            'quote_number_format': 'Q-{YEAR}-{SEQ:04d}',
            'validity_days': 30,
            'currency': 'USD',
            'discount_thresholds': {'sales_rep': 10, 'manager': 25, 'admin': 100},
        }
        for key, value in defaults.items():
            if not AppSettings.query.filter_by(key=key).first():
                AppSettings.set(key, value)

        # Default tax rate
        if not TaxRate.query.first():
            tax = TaxRate(name='No Tax', region='Default', rate=0.0, is_default=True)
            db.session.add(tax)
            us_tax = TaxRate(name='US Standard (8%)', region='US', rate=8.0)
            db.session.add(us_tax)

        # Default email templates
        if not EmailTemplate.query.first():
            tmpl = EmailTemplate(
                name='Quote Delivery',
                subject='Your Quote from {company_name} – {quote_number}',
                body='''<p>Dear {customer_name},</p>
<p>Please find your quote attached. It is valid until {valid_until}.</p>
<p>To view and accept your quote online, click here: {quote_link}</p>
<p>If you have any questions, please don't hesitate to reach out.</p>
<p>Best regards,<br>{rep_name}</p>'''
            )
            db.session.add(tmpl)

        db.session.commit()

        # Auto-expire quotes
        expired = Quote.query.filter(
            Quote.status.in_(['sent', 'viewed']),
            Quote.valid_until < date.today(),
            Quote.valid_until != None,
        ).all()
        for q in expired:
            q.status = 'expired'
        if expired:
            db.session.commit()
            print(f'[OK] Auto-expired {len(expired)} quote(s)')


if __name__ == '__main__':
    app = create_app()
    init_db(app)
    admin_email = os.environ.get('ADMIN_EMAIL', 'admin@cpq.local')
    print('\n=== CPQ App running at http://localhost:5001 ===')
    print(f'   Login: {admin_email}  (password in .env)\n')
    app.run(debug=True, port=5001)
