from flask import (Blueprint, render_template, redirect, url_for, request,
                   flash, jsonify, abort, make_response, send_file)
from flask_login import login_required, current_user
from models import (db, Quote, QuoteLineItem, QuoteLineItemOption,
                     QuoteVersion, QuoteActivity, ApprovalRequest,
                     Customer, Product, TaxRate, AppSettings, PricingRule,
                     CustomerSegment)
from utils.decorators import sales_required, manager_required
from utils.pdf import generate_quote_pdf
from datetime import datetime, date, timedelta
import json
import secrets

quotes_bp = Blueprint('quotes', __name__)


def _next_quote_number():
    fmt = AppSettings.get('quote_number_format', 'Q-{YEAR}-{SEQ:04d}')
    year = datetime.utcnow().year
    last = Quote.query.order_by(Quote.id.desc()).first()
    seq = (last.id + 1) if last else 1
    return fmt.replace('{YEAR}', str(year)).replace('{SEQ:04d}', f'{seq:04d}')


def _apply_pricing_rules(product_id, quantity, segment_id):
    """Return the best discount percentage for a line item."""
    today = date.today()
    rules = PricingRule.query.filter(
        PricingRule.is_active == True,
        (PricingRule.product_id == product_id) | (PricingRule.product_id == None),
        (PricingRule.segment_id == segment_id) | (PricingRule.segment_id == None),
        (PricingRule.min_quantity <= quantity),
        (PricingRule.start_date <= today) | (PricingRule.start_date == None),
        (PricingRule.end_date >= today) | (PricingRule.end_date == None),
    ).order_by(PricingRule.priority.desc()).all()

    best_discount = 0.0
    for rule in rules:
        if rule.max_quantity and quantity > rule.max_quantity:
            continue
        if rule.discount_type == 'percentage':
            best_discount = max(best_discount, rule.discount_value)
        elif rule.discount_type == 'fixed':
            product = Product.query.get(product_id)
            if product and product.base_price > 0:
                pct = rule.discount_value / product.base_price * 100
                best_discount = max(best_discount, pct)
    return best_discount


def _calc_line_total(unit_price, quantity, manual_discount, manual_discount_type):
    subtotal = unit_price * quantity
    if manual_discount_type == 'percentage':
        discount = subtotal * (manual_discount / 100)
    else:
        discount = manual_discount
    return max(0, subtotal - discount)


def _save_version(quote, user_id):
    version_num = len(quote.versions) + 1
    version = QuoteVersion(
        quote_id=quote.id,
        version_number=version_num,
        snapshot_data=json.dumps(quote.to_snapshot()),
        created_by_id=user_id,
    )
    db.session.add(version)


def _log_activity(quote_id, action, details=''):
    act = QuoteActivity(
        quote_id=quote_id,
        user_id=current_user.id,
        action=action,
        details=details,
    )
    db.session.add(act)


def _build_quote_from_post(quote, form_data):
    """Populate a Quote and its line items from JSON post data."""
    quote.customer_id = form_data.get('customer_id') or None
    quote.notes = form_data.get('notes', '')
    quote.terms = form_data.get('terms', '')
    quote.currency = form_data.get('currency', 'USD')
    quote.validity_days = int(form_data.get('validity_days', 30))
    quote.valid_until = date.today() + timedelta(days=quote.validity_days)
    tax_rate_id = form_data.get('tax_rate_id') or None
    quote.tax_rate_id = int(tax_rate_id) if tax_rate_id else None

    # Remove existing line items
    for li in list(quote.line_items):
        db.session.delete(li)

    items_data = form_data.get('line_items', [])
    subtotal = 0.0
    for idx, item_data in enumerate(items_data):
        unit_price = float(item_data.get('unit_price', 0))
        quantity = float(item_data.get('quantity', 1))
        manual_discount = float(item_data.get('manual_discount', 0))
        manual_discount_type = item_data.get('manual_discount_type', 'percentage')
        line_total = _calc_line_total(unit_price, quantity, manual_discount, manual_discount_type)

        li = QuoteLineItem(
            quote_id=quote.id,
            product_id=item_data.get('product_id') or None,
            section=item_data.get('section', 'Main'),
            description=item_data.get('description', ''),
            quantity=quantity,
            unit_price=unit_price,
            manual_discount=manual_discount,
            manual_discount_type=manual_discount_type,
            line_total=line_total,
            is_recurring=bool(item_data.get('is_recurring', False)),
            recurring_period=item_data.get('recurring_period', 'monthly'),
            notes=item_data.get('notes', ''),
            sort_order=idx,
        )
        db.session.add(li)
        subtotal += line_total

        # Options
        for opt_data in item_data.get('options', []):
            opt_selection = QuoteLineItemOption(
                line_item_id=0,  # Will be set after flush
                option_id=opt_data.get('option_id'),
                option_value_id=opt_data.get('option_value_id') or None,
                custom_value=opt_data.get('custom_value', ''),
            )
            db.session.add(opt_selection)

    # Flush to get IDs, then update option line_item_ids
    db.session.flush()
    for li, item_data in zip(quote.line_items, items_data):
        for opt_sel, li_obj in zip(li.selected_options if hasattr(li, 'selected_options') else [], []):
            opt_sel.line_item_id = li.id

    quote.subtotal = subtotal
    # Apply tax
    if quote.tax_rate_id:
        tax_rate = TaxRate.query.get(quote.tax_rate_id)
        quote.tax_amount = subtotal * (tax_rate.rate / 100) if tax_rate else 0
    else:
        quote.tax_amount = 0
    quote.discount_amount = 0
    quote.total = subtotal + quote.tax_amount
    quote.updated_at = datetime.utcnow()


@quotes_bp.route('/quote/new', methods=['GET'])
@login_required
@sales_required
def quote_new():
    customers = Customer.query.order_by(Customer.company, Customer.contact_name).all()
    tax_rates = TaxRate.query.order_by(TaxRate.name).all()
    default_tax = TaxRate.query.filter_by(is_default=True).first()
    settings = {
        'validity_days': AppSettings.get('validity_days', 30),
        'default_terms': AppSettings.get('default_terms', ''),
        'currency': AppSettings.get('currency', 'USD'),
    }
    return render_template('quotes/builder.html',
                            quote=None,
                            customers=customers,
                            tax_rates=tax_rates,
                            default_tax=default_tax,
                            settings=settings)


@quotes_bp.route('/quote/new', methods=['POST'])
@login_required
@sales_required
def quote_new_save():
    try:
        data = request.get_json()
        quote = Quote(
            quote_number=_next_quote_number(),
            rep_id=current_user.id,
            status='draft',
        )
        quote.generate_token()
        db.session.add(quote)
        db.session.flush()
        _build_quote_from_post(quote, data)

        # Check discount threshold
        max_disc = current_user.max_discount
        line_items = data.get('line_items', [])
        max_given = max((float(li.get('manual_discount', 0))
                          for li in line_items
                          if li.get('manual_discount_type', 'percentage') == 'percentage'), default=0)
        if max_given > max_disc and current_user.role != 'admin':
            quote.status = 'pending_approval'
            approval = ApprovalRequest(
                quote_id=quote.id,
                requested_by_id=current_user.id,
                discount_percentage=max_given,
            )
            db.session.add(approval)
            _log_activity(quote.id, 'Approval Requested',
                           f'Discount {max_given:.1f}% exceeds threshold {max_disc:.1f}%')
        else:
            _log_activity(quote.id, 'Quote Created', f'Quote {quote.quote_number} created as draft')

        _save_version(quote, current_user.id)
        db.session.commit()
        return jsonify({'ok': True, 'id': quote.id, 'quote_number': quote.quote_number,
                         'status': quote.status})
    except Exception as e:
        db.session.rollback()
        return jsonify({'ok': False, 'error': str(e)}), 400


@quotes_bp.route('/quote/<int:qid>')
@login_required
@sales_required
def quote_detail(qid):
    quote = Quote.query.get_or_404(qid)
    if current_user.role == 'sales_rep' and quote.rep_id != current_user.id:
        abort(403)
    approval = ApprovalRequest.query.filter_by(
        quote_id=qid, status='pending').first()
    return render_template('quotes/detail.html', quote=quote, approval=approval)


@quotes_bp.route('/quote/<int:qid>/edit', methods=['GET'])
@login_required
@sales_required
def quote_edit(qid):
    quote = Quote.query.get_or_404(qid)
    if current_user.role == 'sales_rep' and quote.rep_id != current_user.id:
        abort(403)
    if quote.status in ('won', 'lost'):
        flash('Cannot edit a closed quote.', 'warning')
        return redirect(url_for('quotes.quote_detail', qid=qid))
    customers = Customer.query.order_by(Customer.company, Customer.contact_name).all()
    tax_rates = TaxRate.query.order_by(TaxRate.name).all()
    default_tax = TaxRate.query.filter_by(is_default=True).first()
    settings = {
        'validity_days': AppSettings.get('validity_days', 30),
        'default_terms': AppSettings.get('default_terms', ''),
        'currency': AppSettings.get('currency', 'USD'),
    }
    return render_template('quotes/builder.html',
                            quote=quote,
                            customers=customers,
                            tax_rates=tax_rates,
                            default_tax=default_tax,
                            settings=settings)


@quotes_bp.route('/quote/<int:qid>/edit', methods=['POST'])
@login_required
@sales_required
def quote_edit_save(qid):
    quote = Quote.query.get_or_404(qid)
    if current_user.role == 'sales_rep' and quote.rep_id != current_user.id:
        abort(403)
    try:
        data = request.get_json()
        _build_quote_from_post(quote, data)

        max_disc = current_user.max_discount
        line_items = data.get('line_items', [])
        max_given = max((float(li.get('manual_discount', 0))
                          for li in line_items
                          if li.get('manual_discount_type', 'percentage') == 'percentage'), default=0)
        if max_given > max_disc and current_user.role != 'admin' and quote.status != 'pending_approval':
            quote.status = 'pending_approval'
            approval = ApprovalRequest(
                quote_id=quote.id,
                requested_by_id=current_user.id,
                discount_percentage=max_given,
            )
            db.session.add(approval)
            _log_activity(quote.id, 'Approval Requested',
                           f'Discount {max_given:.1f}% exceeds threshold {max_disc:.1f}%')

        _save_version(quote, current_user.id)
        _log_activity(qid, 'Quote Updated', 'Quote edited and saved')
        db.session.commit()
        return jsonify({'ok': True, 'id': quote.id, 'quote_number': quote.quote_number,
                         'status': quote.status})
    except Exception as e:
        db.session.rollback()
        return jsonify({'ok': False, 'error': str(e)}), 400


@quotes_bp.route('/quote/<int:qid>/status', methods=['POST'])
@login_required
@sales_required
def quote_status(qid):
    quote = Quote.query.get_or_404(qid)
    if current_user.role == 'sales_rep' and quote.rep_id != current_user.id:
        abort(403)
    new_status = request.form.get('status')
    reason = request.form.get('reason', '')
    allowed = ['draft', 'sent', 'viewed', 'negotiating', 'won', 'lost', 'expired']
    if new_status not in allowed:
        flash('Invalid status.', 'error')
        return redirect(url_for('quotes.quote_detail', qid=qid))
    old_status = quote.status
    quote.status = new_status
    if reason:
        quote.win_loss_reason = reason
    _log_activity(qid, f'Status Changed', f'{old_status} → {new_status}' + (f': {reason}' if reason else ''))
    db.session.commit()
    flash(f'Quote status updated to {new_status.replace("_"," ").title()}.', 'success')
    return redirect(url_for('quotes.quote_detail', qid=qid))


@quotes_bp.route('/quote/<int:qid>/clone', methods=['POST'])
@login_required
@sales_required
def quote_clone(qid):
    original = Quote.query.get_or_404(qid)
    new_quote = Quote(
        quote_number=_next_quote_number(),
        customer_id=original.customer_id,
        rep_id=current_user.id,
        status='draft',
        currency=original.currency,
        notes=original.notes,
        terms=original.terms,
        validity_days=original.validity_days,
        valid_until=date.today() + timedelta(days=original.validity_days),
        tax_rate_id=original.tax_rate_id,
    )
    new_quote.generate_token()
    db.session.add(new_quote)
    db.session.flush()

    for li in original.line_items:
        new_li = QuoteLineItem(
            quote_id=new_quote.id,
            product_id=li.product_id,
            section=li.section,
            description=li.description,
            quantity=li.quantity,
            unit_price=li.unit_price,
            manual_discount=li.manual_discount,
            manual_discount_type=li.manual_discount_type,
            line_total=li.line_total,
            is_recurring=li.is_recurring,
            recurring_period=li.recurring_period,
            notes=li.notes,
            sort_order=li.sort_order,
        )
        db.session.add(new_li)

    new_quote.subtotal = original.subtotal
    new_quote.tax_amount = original.tax_amount
    new_quote.discount_amount = original.discount_amount
    new_quote.total = original.total
    _log_activity(new_quote.id, 'Quote Cloned', f'Cloned from {original.quote_number}')
    _save_version(new_quote, current_user.id)
    db.session.commit()
    flash(f'Quote cloned as {new_quote.quote_number}.', 'success')
    return redirect(url_for('quotes.quote_edit', qid=new_quote.id))


@quotes_bp.route('/quote/<int:qid>/pdf')
@login_required
@sales_required
def quote_pdf(qid):
    quote = Quote.query.get_or_404(qid)
    if current_user.role == 'sales_rep' and quote.rep_id != current_user.id:
        abort(403)
    company_settings = {
        'company_name': AppSettings.get('company_name', 'Your Company'),
        'company_address': AppSettings.get('company_address', ''),
        'logo_url': AppSettings.get('logo_url', ''),
        'default_terms': AppSettings.get('default_terms', ''),
    }
    pdf_buffer = generate_quote_pdf(quote, company_settings)
    response = make_response(pdf_buffer.read())
    response.headers['Content-Type'] = 'application/pdf'
    response.headers['Content-Disposition'] = f'inline; filename="Quote-{quote.quote_number}.pdf"'
    return response


@quotes_bp.route('/quote/<int:qid>/versions')
@login_required
@sales_required
def quote_versions(qid):
    quote = Quote.query.get_or_404(qid)
    if current_user.role == 'sales_rep' and quote.rep_id != current_user.id:
        abort(403)
    return render_template('quotes/versions.html', quote=quote)


@quotes_bp.route('/quote/<int:qid>/request-approval', methods=['POST'])
@login_required
@sales_required
def request_approval(qid):
    quote = Quote.query.get_or_404(qid)
    discount_pct = float(request.form.get('discount_percentage', 0))
    note = request.form.get('note', '')
    approval = ApprovalRequest(
        quote_id=qid,
        requested_by_id=current_user.id,
        discount_percentage=discount_pct,
        comments=note,
    )
    db.session.add(approval)
    quote.status = 'pending_approval'
    _log_activity(qid, 'Approval Requested', f'{discount_pct:.1f}% discount requested')
    db.session.commit()
    flash('Approval request submitted.', 'info')
    return redirect(url_for('quotes.quote_detail', qid=qid))


# ── Public Quote ───────────────────────────────────────────────────────────────

@quotes_bp.route('/q/<token>')
def quote_public(token):
    quote = Quote.query.filter_by(public_token=token).first_or_404()
    if quote.status == 'sent':
        quote.status = 'viewed'
        act = QuoteActivity(
            quote_id=quote.id,
            action='Quote Viewed',
            details='Customer viewed the quote via public link',
        )
        db.session.add(act)
        db.session.commit()
    company_settings = {
        'company_name': AppSettings.get('company_name', 'Your Company'),
        'company_address': AppSettings.get('company_address', ''),
    }
    return render_template('quotes/public.html', quote=quote, company=company_settings)


@quotes_bp.route('/q/<token>/accept', methods=['POST'])
def quote_accept(token):
    quote = Quote.query.filter_by(public_token=token).first_or_404()
    signature = request.form.get('signature', '').strip()
    if not signature:
        flash('Please provide your signature (typed name).', 'error')
        return redirect(url_for('quotes.quote_public', token=token))
    quote.customer_signature = signature
    quote.signed_at = datetime.utcnow()
    quote.status = 'won'
    act = QuoteActivity(
        quote_id=quote.id,
        action='Quote Accepted',
        details=f'Signed by: {signature}',
    )
    db.session.add(act)
    db.session.commit()
    company_settings = {
        'company_name': AppSettings.get('company_name', 'Your Company'),
    }
    return render_template('quotes/accepted.html', quote=quote, company=company_settings)


@quotes_bp.route('/q/<token>/reject', methods=['POST'])
def quote_reject(token):
    quote = Quote.query.filter_by(public_token=token).first_or_404()
    reason = request.form.get('reason', '')
    quote.status = 'lost'
    quote.win_loss_reason = reason
    act = QuoteActivity(
        quote_id=quote.id,
        action='Quote Rejected',
        details=f'Customer declined. Reason: {reason}',
    )
    db.session.add(act)
    db.session.commit()
    return redirect(url_for('quotes.quote_public', token=token))


# ── Pricing Calculation API ────────────────────────────────────────────────────

@quotes_bp.route('/api/pricing/calculate', methods=['POST'])
@login_required
def calculate_pricing():
    data = request.get_json()
    product_id = data.get('product_id')
    quantity = float(data.get('quantity', 1))
    segment_id = data.get('segment_id')

    product = Product.query.get(product_id)
    if not product:
        return jsonify({'error': 'Product not found'}), 404

    rule_discount = _apply_pricing_rules(product_id, quantity, segment_id)
    base_price = product.base_price

    # Apply segment discount if no rule provides better
    if segment_id:
        seg = CustomerSegment.query.get(segment_id)
        if seg:
            rule_discount = max(rule_discount, seg.discount_percentage)

    discounted_price = base_price * (1 - rule_discount / 100)

    return jsonify({
        'base_price': base_price,
        'rule_discount_pct': rule_discount,
        'unit_price': round(discounted_price, 4),
        'line_total': round(discounted_price * quantity, 2),
    })
