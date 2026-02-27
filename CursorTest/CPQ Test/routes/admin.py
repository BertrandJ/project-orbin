from flask import (Blueprint, render_template, redirect, url_for, request,
                   flash, jsonify, abort)
from flask_login import login_required, current_user
from models import (db, User, Product, ProductCategory, ProductOption,
                     ProductOptionValue, PricingRule, CustomerSegment,
                     TaxRate, AppSettings, EmailTemplate, Quote, AuditLog)
from utils.decorators import admin_required, manager_required
from datetime import date
import json

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def log_audit(action, model_type, model_id, old_val=None, new_val=None):
    entry = AuditLog(
        user_id=current_user.id,
        action=action,
        model_type=model_type,
        model_id=model_id,
        old_value=json.dumps(old_val) if old_val else None,
        new_value=json.dumps(new_val) if new_val else None,
    )
    db.session.add(entry)


@admin_bp.route('/')
@login_required
@manager_required
def dashboard():
    from models import Quote, Customer, QuoteLineItem
    from sqlalchemy import func
    total_quotes = Quote.query.count()
    won_quotes = Quote.query.filter_by(status='won').count()
    total_revenue = db.session.query(func.sum(Quote.total)).filter_by(status='won').scalar() or 0
    pipeline = db.session.query(func.sum(Quote.total)).filter(
        Quote.status.in_(['draft', 'sent', 'viewed', 'negotiating'])).scalar() or 0
    pending_approvals = Quote.query.filter_by(status='pending_approval').count()
    total_customers = Customer.query.count()

    by_status = db.session.query(Quote.status, func.count(Quote.id)).group_by(Quote.status).all()
    status_labels = [s[0].replace('_', ' ').title() for s in by_status]
    status_counts = [s[1] for s in by_status]

    from sqlalchemy import desc
    top_products = db.session.query(
        Product.name,
        func.sum(QuoteLineItem.line_total).label('revenue')
    ).join(QuoteLineItem, Product.id == QuoteLineItem.product_id)\
     .join(Quote, Quote.id == QuoteLineItem.quote_id)\
     .filter(Quote.status == 'won')\
     .group_by(Product.name)\
     .order_by(desc('revenue'))\
     .limit(5).all()

    recent_quotes = Quote.query.order_by(Quote.created_at.desc()).limit(10).all()
    conv_rate = round(won_quotes / total_quotes * 100, 1) if total_quotes else 0
    # Convert SQLAlchemy Row objects to plain tuples for JSON serialization
    top_products_list = [(row[0], float(row[1] or 0)) for row in top_products]

    return render_template('admin/dashboard.html',
        total_quotes=total_quotes, won_quotes=won_quotes,
        total_revenue=total_revenue, pipeline=pipeline,
        pending_approvals=pending_approvals, total_customers=total_customers,
        status_labels=status_labels, status_counts=status_counts,
        top_products=top_products_list, recent_quotes=recent_quotes,
        conv_rate=conv_rate)


# ── Products ───────────────────────────────────────────────────────────────────

@admin_bp.route('/products')
@login_required
@manager_required
def products():
    search = request.args.get('q', '')
    cat_id = request.args.get('category', '')
    query = Product.query
    if search:
        query = query.filter(Product.name.ilike(f'%{search}%') | Product.sku.ilike(f'%{search}%'))
    if cat_id:
        query = query.filter_by(category_id=int(cat_id))
    products = query.order_by(Product.name).all()
    categories = ProductCategory.query.order_by(ProductCategory.name).all()
    return render_template('admin/products.html', products=products,
                            categories=categories, search=search, cat_id=cat_id)


@admin_bp.route('/products/new', methods=['GET', 'POST'])
@login_required
@admin_required
def product_new():
    categories = ProductCategory.query.order_by(ProductCategory.name).all()
    if request.method == 'POST':
        product = Product(
            sku=request.form['sku'].strip(),
            name=request.form['name'].strip(),
            description=request.form.get('description', '').strip(),
            category_id=request.form.get('category_id') or None,
            base_price=float(request.form.get('base_price', 0)),
            cost=float(request.form.get('cost', 0)),
            image_url=request.form.get('image_url', '').strip(),
            is_active='is_active' in request.form,
            is_recurring='is_recurring' in request.form,
            recurring_period=request.form.get('recurring_period', 'monthly'),
        )
        db.session.add(product)
        db.session.commit()
        log_audit('create', 'Product', product.id, new_val={'sku': product.sku, 'name': product.name})
        db.session.commit()
        flash(f'Product "{product.name}" created.', 'success')
        return redirect(url_for('admin.products'))
    return render_template('admin/product_form.html', product=None, categories=categories)


@admin_bp.route('/products/<int:pid>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def product_edit(pid):
    product = Product.query.get_or_404(pid)
    categories = ProductCategory.query.order_by(ProductCategory.name).all()
    if request.method == 'POST':
        old = {'name': product.name, 'base_price': product.base_price}
        product.sku = request.form['sku'].strip()
        product.name = request.form['name'].strip()
        product.description = request.form.get('description', '').strip()
        product.category_id = request.form.get('category_id') or None
        product.base_price = float(request.form.get('base_price', 0))
        product.cost = float(request.form.get('cost', 0))
        product.image_url = request.form.get('image_url', '').strip()
        product.is_active = 'is_active' in request.form
        product.is_recurring = 'is_recurring' in request.form
        product.recurring_period = request.form.get('recurring_period', 'monthly')
        db.session.commit()
        log_audit('update', 'Product', product.id, old_val=old,
                   new_val={'name': product.name, 'base_price': product.base_price})
        db.session.commit()
        flash(f'Product "{product.name}" updated.', 'success')
        return redirect(url_for('admin.products'))
    return render_template('admin/product_form.html', product=product, categories=categories)


@admin_bp.route('/products/<int:pid>/delete', methods=['POST'])
@login_required
@admin_required
def product_delete(pid):
    product = Product.query.get_or_404(pid)
    name = product.name
    product.is_active = False
    db.session.commit()
    flash(f'Product "{name}" deactivated.', 'info')
    return redirect(url_for('admin.products'))


# ── Categories ─────────────────────────────────────────────────────────────────

@admin_bp.route('/categories', methods=['GET', 'POST'])
@login_required
@admin_required
def categories():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'create':
            cat = ProductCategory(
                name=request.form['name'].strip(),
                description=request.form.get('description', '').strip()
            )
            db.session.add(cat)
            db.session.commit()
            flash('Category created.', 'success')
        elif action == 'delete':
            cat = ProductCategory.query.get_or_404(int(request.form['id']))
            db.session.delete(cat)
            db.session.commit()
            flash('Category deleted.', 'info')
        return redirect(url_for('admin.categories'))
    cats = ProductCategory.query.order_by(ProductCategory.name).all()
    return render_template('admin/categories.html', categories=cats)


# ── Product Configurator (Options) ────────────────────────────────────────────

@admin_bp.route('/configurator')
@login_required
@admin_required
def configurator():
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    selected_pid = request.args.get('product_id', type=int)
    selected_product = Product.query.get(selected_pid) if selected_pid else None
    return render_template('admin/configurator.html', products=products,
                            selected_product=selected_product)


@admin_bp.route('/configurator/option/add', methods=['POST'])
@login_required
@admin_required
def add_option():
    data = request.get_json()
    opt = ProductOption(
        product_id=data['product_id'],
        name=data['name'],
        option_type=data['option_type'],
        is_required=data.get('is_required', False),
        sort_order=data.get('sort_order', 0)
    )
    db.session.add(opt)
    db.session.commit()
    return jsonify({'id': opt.id, 'name': opt.name})


@admin_bp.route('/configurator/option/<int:oid>/delete', methods=['POST'])
@login_required
@admin_required
def delete_option(oid):
    opt = ProductOption.query.get_or_404(oid)
    db.session.delete(opt)
    db.session.commit()
    return jsonify({'ok': True})


@admin_bp.route('/configurator/option-value/add', methods=['POST'])
@login_required
@admin_required
def add_option_value():
    data = request.get_json()
    val = ProductOptionValue(
        option_id=data['option_id'],
        label=data['label'],
        price_modifier=float(data.get('price_modifier', 0)),
        modifier_type=data.get('modifier_type', 'fixed'),
        sort_order=data.get('sort_order', 0)
    )
    db.session.add(val)
    db.session.commit()
    return jsonify({'id': val.id, 'label': val.label})


@admin_bp.route('/configurator/option-value/<int:vid>/delete', methods=['POST'])
@login_required
@admin_required
def delete_option_value(vid):
    val = ProductOptionValue.query.get_or_404(vid)
    db.session.delete(val)
    db.session.commit()
    return jsonify({'ok': True})


# ── Pricing Rules ──────────────────────────────────────────────────────────────

@admin_bp.route('/pricing-rules')
@login_required
@admin_required
def pricing_rules():
    rules = PricingRule.query.order_by(PricingRule.priority.desc(), PricingRule.name).all()
    return render_template('admin/pricing_rules.html', rules=rules)


@admin_bp.route('/pricing-rules/new', methods=['GET', 'POST'])
@login_required
@admin_required
def pricing_rule_new():
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    segments = CustomerSegment.query.order_by(CustomerSegment.name).all()
    if request.method == 'POST':
        rule = PricingRule(
            name=request.form['name'].strip(),
            product_id=request.form.get('product_id') or None,
            min_quantity=int(request.form.get('min_quantity', 1)),
            max_quantity=int(request.form['max_quantity']) if request.form.get('max_quantity') else None,
            segment_id=request.form.get('segment_id') or None,
            start_date=date.fromisoformat(request.form['start_date']) if request.form.get('start_date') else None,
            end_date=date.fromisoformat(request.form['end_date']) if request.form.get('end_date') else None,
            discount_type=request.form['discount_type'],
            discount_value=float(request.form.get('discount_value', 0)),
            priority=int(request.form.get('priority', 0)),
            is_active='is_active' in request.form,
        )
        db.session.add(rule)
        db.session.commit()
        flash('Pricing rule created.', 'success')
        return redirect(url_for('admin.pricing_rules'))
    return render_template('admin/pricing_rule_form.html', rule=None,
                            products=products, segments=segments)


@admin_bp.route('/pricing-rules/<int:rid>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def pricing_rule_edit(rid):
    rule = PricingRule.query.get_or_404(rid)
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    segments = CustomerSegment.query.order_by(CustomerSegment.name).all()
    if request.method == 'POST':
        rule.name = request.form['name'].strip()
        rule.product_id = request.form.get('product_id') or None
        rule.min_quantity = int(request.form.get('min_quantity', 1))
        rule.max_quantity = int(request.form['max_quantity']) if request.form.get('max_quantity') else None
        rule.segment_id = request.form.get('segment_id') or None
        rule.start_date = date.fromisoformat(request.form['start_date']) if request.form.get('start_date') else None
        rule.end_date = date.fromisoformat(request.form['end_date']) if request.form.get('end_date') else None
        rule.discount_type = request.form['discount_type']
        rule.discount_value = float(request.form.get('discount_value', 0))
        rule.priority = int(request.form.get('priority', 0))
        rule.is_active = 'is_active' in request.form
        db.session.commit()
        flash('Pricing rule updated.', 'success')
        return redirect(url_for('admin.pricing_rules'))
    return render_template('admin/pricing_rule_form.html', rule=rule,
                            products=products, segments=segments)


@admin_bp.route('/pricing-rules/<int:rid>/delete', methods=['POST'])
@login_required
@admin_required
def pricing_rule_delete(rid):
    rule = PricingRule.query.get_or_404(rid)
    db.session.delete(rule)
    db.session.commit()
    flash('Pricing rule deleted.', 'info')
    return redirect(url_for('admin.pricing_rules'))


# ── Users ─────────────────────────────────────────────────────────────────────

@admin_bp.route('/users')
@login_required
@admin_required
def users():
    users = User.query.order_by(User.name).all()
    return render_template('admin/users.html', users=users)


@admin_bp.route('/users/new', methods=['GET', 'POST'])
@login_required
@admin_required
def user_new():
    if request.method == 'POST':
        if User.query.filter_by(email=request.form['email'].strip().lower()).first():
            flash('Email already in use.', 'error')
            return redirect(url_for('admin.user_new'))
        user = User(
            email=request.form['email'].strip().lower(),
            name=request.form['name'].strip(),
            role=request.form['role'],
        )
        user.set_password(request.form['password'])
        db.session.add(user)
        db.session.commit()
        flash(f'User "{user.name}" created.', 'success')
        return redirect(url_for('admin.users'))
    return render_template('admin/user_form.html', user=None)


@admin_bp.route('/users/<int:uid>/edit', methods=['GET', 'POST'])
@login_required
@admin_required
def user_edit(uid):
    user = User.query.get_or_404(uid)
    if request.method == 'POST':
        user.name = request.form['name'].strip()
        user.email = request.form['email'].strip().lower()
        user.role = request.form['role']
        user.is_active = 'is_active' in request.form
        if request.form.get('password'):
            user.set_password(request.form['password'])
        db.session.commit()
        flash(f'User "{user.name}" updated.', 'success')
        return redirect(url_for('admin.users'))
    return render_template('admin/user_form.html', user=user)


# ── Customer Segments ─────────────────────────────────────────────────────────

@admin_bp.route('/segments', methods=['GET', 'POST'])
@login_required
@admin_required
def segments():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'create':
            seg = CustomerSegment(
                name=request.form['name'].strip(),
                description=request.form.get('description', '').strip(),
                discount_percentage=float(request.form.get('discount_percentage', 0))
            )
            db.session.add(seg)
            db.session.commit()
            flash('Segment created.', 'success')
        elif action == 'delete':
            seg = CustomerSegment.query.get_or_404(int(request.form['id']))
            db.session.delete(seg)
            db.session.commit()
            flash('Segment deleted.', 'info')
        elif action == 'edit':
            seg = CustomerSegment.query.get_or_404(int(request.form['id']))
            seg.name = request.form['name'].strip()
            seg.description = request.form.get('description', '').strip()
            seg.discount_percentage = float(request.form.get('discount_percentage', 0))
            db.session.commit()
            flash('Segment updated.', 'success')
        return redirect(url_for('admin.segments'))
    segs = CustomerSegment.query.order_by(CustomerSegment.name).all()
    return render_template('admin/segments.html', segments=segs)


# ── Tax Rates ─────────────────────────────────────────────────────────────────

@admin_bp.route('/tax-settings', methods=['GET', 'POST'])
@login_required
@admin_required
def tax_settings():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'create':
            if request.form.get('is_default'):
                TaxRate.query.update({'is_default': False})
            tax = TaxRate(
                name=request.form['name'].strip(),
                region=request.form.get('region', '').strip(),
                rate=float(request.form.get('rate', 0)),
                is_default='is_default' in request.form
            )
            db.session.add(tax)
            db.session.commit()
            flash('Tax rate created.', 'success')
        elif action == 'delete':
            tax = TaxRate.query.get_or_404(int(request.form['id']))
            db.session.delete(tax)
            db.session.commit()
            flash('Tax rate deleted.', 'info')
        elif action == 'set_default':
            TaxRate.query.update({'is_default': False})
            tax = TaxRate.query.get_or_404(int(request.form['id']))
            tax.is_default = True
            db.session.commit()
            flash(f'"{tax.name}" set as default.', 'success')
        return redirect(url_for('admin.tax_settings'))
    taxes = TaxRate.query.order_by(TaxRate.name).all()
    return render_template('admin/tax_settings.html', taxes=taxes)


# ── Discount Thresholds ───────────────────────────────────────────────────────

@admin_bp.route('/discount-thresholds', methods=['GET', 'POST'])
@login_required
@admin_required
def discount_thresholds():
    if request.method == 'POST':
        thresholds = {
            'sales_rep': float(request.form.get('sales_rep', 10)),
            'manager': float(request.form.get('manager', 25)),
            'admin': 100.0,
        }
        AppSettings.set('discount_thresholds', thresholds)
        flash('Discount thresholds updated.', 'success')
        return redirect(url_for('admin.discount_thresholds'))
    thresholds = AppSettings.get('discount_thresholds', {'sales_rep': 10, 'manager': 25, 'admin': 100})
    return render_template('admin/discount_thresholds.html', thresholds=thresholds)


# ── Email Templates ───────────────────────────────────────────────────────────

@admin_bp.route('/email-templates', methods=['GET', 'POST'])
@login_required
@admin_required
def email_templates():
    if request.method == 'POST':
        tmpl_id = request.form.get('id')
        if tmpl_id:
            tmpl = EmailTemplate.query.get_or_404(int(tmpl_id))
            tmpl.subject = request.form['subject'].strip()
            tmpl.body = request.form['body']
            db.session.commit()
            flash('Template updated.', 'success')
        else:
            tmpl = EmailTemplate(
                name=request.form['name'].strip(),
                subject=request.form['subject'].strip(),
                body=request.form['body']
            )
            db.session.add(tmpl)
            db.session.commit()
            flash('Template created.', 'success')
        return redirect(url_for('admin.email_templates'))
    templates = EmailTemplate.query.order_by(EmailTemplate.name).all()
    return render_template('admin/email_templates.html', templates=templates)


# ── Audit Log ─────────────────────────────────────────────────────────────────

@admin_bp.route('/audit-log')
@login_required
@admin_required
def audit_log():
    page = request.args.get('page', 1, type=int)
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).paginate(page=page, per_page=50)
    return render_template('admin/audit_log.html', logs=logs)


# ── Theme & Branding ───────────────────────────────────────────────────────────

@admin_bp.route('/theme', methods=['GET', 'POST'])
@login_required
@admin_required
def theme():
    if request.method == 'POST':
        AppSettings.set('logo_url',          request.form.get('logo_url', '').strip())
        AppSettings.set('theme_sidebar_bg',  request.form.get('theme_sidebar_bg', '#0f172a').strip())
        AppSettings.set('theme_primary',     request.form.get('theme_primary',    '#3b82f6').strip())
        AppSettings.set('theme_accent',      request.form.get('theme_accent',     '#6366f1').strip())
        db.session.commit()
        flash('Theme updated successfully.', 'success')
        return redirect(url_for('admin.theme'))

    settings = {
        'logo_url':         AppSettings.get('logo_url',         ''),
        'theme_sidebar_bg': AppSettings.get('theme_sidebar_bg', '#0f172a'),
        'theme_primary':    AppSettings.get('theme_primary',    '#3b82f6'),
        'theme_accent':     AppSettings.get('theme_accent',     '#6366f1'),
    }
    return render_template('admin/theme.html', settings=settings)
