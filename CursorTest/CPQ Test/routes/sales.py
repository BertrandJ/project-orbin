from flask import (Blueprint, render_template, redirect, url_for, request,
                   flash, jsonify)
from flask_login import login_required, current_user
from models import db, Customer, CustomerSegment, Quote
from utils.decorators import sales_required

sales_bp = Blueprint('sales', __name__)


@sales_bp.route('/customers')
@login_required
@sales_required
def customers():
    search = request.args.get('q', '')
    seg_id = request.args.get('segment', '')
    query = Customer.query
    if search:
        query = query.filter(
            Customer.contact_name.ilike(f'%{search}%') |
            Customer.company.ilike(f'%{search}%') |
            Customer.email.ilike(f'%{search}%')
        )
    if seg_id:
        query = query.filter_by(segment_id=int(seg_id))
    customers = query.order_by(Customer.company, Customer.contact_name).all()
    segments = CustomerSegment.query.order_by(CustomerSegment.name).all()
    return render_template('sales/customers.html', customers=customers,
                            segments=segments, search=search, seg_id=seg_id)


@sales_bp.route('/customers/new', methods=['GET', 'POST'])
@login_required
@sales_required
def customer_new():
    segments = CustomerSegment.query.order_by(CustomerSegment.name).all()
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        # Duplicate check
        if email:
            dup = Customer.query.filter_by(email=email).first()
            if dup:
                flash(f'A customer with email {email} already exists: {dup.display_name}', 'warning')
        customer = Customer(
            company=request.form.get('company', '').strip(),
            contact_name=request.form['contact_name'].strip(),
            email=email,
            phone=request.form.get('phone', '').strip(),
            segment_id=request.form.get('segment_id') or None,
            address=request.form.get('address', '').strip(),
            notes=request.form.get('notes', '').strip(),
            created_by_id=current_user.id,
        )
        db.session.add(customer)
        db.session.commit()
        flash(f'Customer "{customer.display_name}" created.', 'success')
        next_url = request.args.get('next')
        if next_url:
            return redirect(next_url)
        return redirect(url_for('sales.customer_detail', cid=customer.id))
    return render_template('sales/customer_form.html', customer=None, segments=segments)


@sales_bp.route('/customers/<int:cid>')
@login_required
@sales_required
def customer_detail(cid):
    customer = Customer.query.get_or_404(cid)
    quotes = Quote.query.filter_by(customer_id=cid).order_by(Quote.created_at.desc()).all()
    return render_template('sales/customer_detail.html', customer=customer, quotes=quotes)


@sales_bp.route('/customers/<int:cid>/edit', methods=['GET', 'POST'])
@login_required
@sales_required
def customer_edit(cid):
    customer = Customer.query.get_or_404(cid)
    segments = CustomerSegment.query.order_by(CustomerSegment.name).all()
    if request.method == 'POST':
        customer.company = request.form.get('company', '').strip()
        customer.contact_name = request.form['contact_name'].strip()
        customer.email = request.form.get('email', '').strip().lower()
        customer.phone = request.form.get('phone', '').strip()
        customer.segment_id = request.form.get('segment_id') or None
        customer.address = request.form.get('address', '').strip()
        customer.notes = request.form.get('notes', '').strip()
        db.session.commit()
        flash(f'Customer "{customer.display_name}" updated.', 'success')
        return redirect(url_for('sales.customer_detail', cid=customer.id))
    return render_template('sales/customer_form.html', customer=customer, segments=segments)


@sales_bp.route('/quotes')
@login_required
@sales_required
def quotes():
    status_filter = request.args.get('status', '')
    search = request.args.get('q', '')
    rep_id = request.args.get('rep_id', '')
    page = request.args.get('page', 1, type=int)

    query = Quote.query
    if current_user.role == 'sales_rep':
        query = query.filter_by(rep_id=current_user.id)
    if status_filter:
        query = query.filter_by(status=status_filter)
    if search:
        query = query.join(Customer).filter(
            Quote.quote_number.ilike(f'%{search}%') |
            Customer.company.ilike(f'%{search}%') |
            Customer.contact_name.ilike(f'%{search}%')
        )
    if rep_id and current_user.role != 'sales_rep':
        query = query.filter_by(rep_id=int(rep_id))

    quotes = query.order_by(Quote.updated_at.desc()).paginate(page=page, per_page=20)
    from models import User
    reps = User.query.filter(User.role.in_(['sales_rep', 'manager', 'admin'])).all()
    statuses = ['draft', 'sent', 'viewed', 'negotiating', 'won', 'lost', 'expired', 'pending_approval']
    return render_template('sales/quotes.html', quotes=quotes, statuses=statuses,
                            status_filter=status_filter, search=search,
                            reps=reps, rep_id=rep_id)
