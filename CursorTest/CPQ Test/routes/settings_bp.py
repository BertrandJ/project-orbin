from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required
from models import db, AppSettings
from utils.decorators import admin_required

settings_bp = Blueprint('settings', __name__, url_prefix='/settings')


@settings_bp.route('/', methods=['GET', 'POST'])
@login_required
@admin_required
def index():
    if request.method == 'POST':
        AppSettings.set('company_name', request.form.get('company_name', ''))
        AppSettings.set('company_address', request.form.get('company_address', ''))
        AppSettings.set('logo_url', request.form.get('logo_url', ''))
        AppSettings.set('default_terms', request.form.get('default_terms', ''))
        AppSettings.set('quote_number_format', request.form.get('quote_number_format', 'Q-{YEAR}-{SEQ:04d}'))
        AppSettings.set('validity_days', int(request.form.get('validity_days', 30)))
        AppSettings.set('currency', request.form.get('currency', 'USD'))
        flash('Settings saved.', 'success')
        return redirect(url_for('settings.index'))

    settings = {
        'company_name': AppSettings.get('company_name', ''),
        'company_address': AppSettings.get('company_address', ''),
        'logo_url': AppSettings.get('logo_url', ''),
        'default_terms': AppSettings.get('default_terms', ''),
        'quote_number_format': AppSettings.get('quote_number_format', 'Q-{YEAR}-{SEQ:04d}'),
        'validity_days': AppSettings.get('validity_days', 30),
        'currency': AppSettings.get('currency', 'USD'),
    }
    return render_template('settings/index.html', settings=settings)
