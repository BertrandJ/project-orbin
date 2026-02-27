from flask import Blueprint, jsonify, request
from flask_login import login_required
from models import db, Product, Customer, Quote, ProductOption, ProductOptionValue
from sqlalchemy import or_

api_bp = Blueprint('api', __name__, url_prefix='/api/v1')


@api_bp.route('/products')
@login_required
def products():
    search = request.args.get('q', '')
    query = Product.query.filter_by(is_active=True)
    if search:
        query = query.filter(
            Product.name.ilike(f'%{search}%') |
            Product.sku.ilike(f'%{search}%') |
            Product.description.ilike(f'%{search}%')
        )
    products = query.order_by(Product.name).limit(20).all()
    return jsonify([{
        'id': p.id,
        'sku': p.sku,
        'name': p.name,
        'description': p.description,
        'base_price': p.base_price,
        'is_recurring': p.is_recurring,
        'recurring_period': p.recurring_period,
        'category': p.category.name if p.category else None,
        'has_options': len(p.options) > 0,
    } for p in products])


@api_bp.route('/products/<int:pid>')
@login_required
def product_detail(pid):
    p = Product.query.get_or_404(pid)
    return jsonify({
        'id': p.id,
        'sku': p.sku,
        'name': p.name,
        'description': p.description,
        'base_price': p.base_price,
        'cost': p.cost,
        'is_recurring': p.is_recurring,
        'recurring_period': p.recurring_period,
        'category': p.category.name if p.category else None,
        'options': [
            {
                'id': opt.id,
                'name': opt.name,
                'option_type': opt.option_type,
                'is_required': opt.is_required,
                'values': [
                    {
                        'id': v.id,
                        'label': v.label,
                        'price_modifier': v.price_modifier,
                        'modifier_type': v.modifier_type,
                    }
                    for v in sorted(opt.values, key=lambda x: x.sort_order)
                ]
            }
            for opt in sorted(p.options, key=lambda x: x.sort_order)
        ]
    })


@api_bp.route('/customers')
@login_required
def customers():
    search = request.args.get('q', '')
    query = Customer.query
    if search:
        query = query.filter(
            Customer.contact_name.ilike(f'%{search}%') |
            Customer.company.ilike(f'%{search}%') |
            Customer.email.ilike(f'%{search}%')
        )
    customers = query.order_by(Customer.company, Customer.contact_name).limit(20).all()
    return jsonify([{
        'id': c.id,
        'display_name': c.display_name,
        'company': c.company,
        'contact_name': c.contact_name,
        'email': c.email,
        'segment_id': c.segment_id,
        'segment_name': c.segment.name if c.segment else None,
    } for c in customers])


@api_bp.route('/quotes')
@login_required
def quotes():
    page = request.args.get('page', 1, type=int)
    quotes = Quote.query.order_by(Quote.created_at.desc()).paginate(page=page, per_page=20)
    return jsonify({
        'items': [{
            'id': q.id,
            'quote_number': q.quote_number,
            'customer': q.customer.display_name if q.customer else None,
            'rep': q.rep.name if q.rep else None,
            'status': q.status,
            'total': q.total,
            'currency': q.currency,
            'created_at': q.created_at.isoformat(),
        } for q in quotes.items],
        'total': quotes.total,
        'pages': quotes.pages,
        'page': quotes.page,
    })


@api_bp.route('/quotes/<int:qid>')
@login_required
def quote_detail(qid):
    q = Quote.query.get_or_404(qid)
    return jsonify({
        'id': q.id,
        'quote_number': q.quote_number,
        'customer_id': q.customer_id,
        'customer': q.customer.display_name if q.customer else None,
        'rep': q.rep.name if q.rep else None,
        'status': q.status,
        'subtotal': q.subtotal,
        'discount_amount': q.discount_amount,
        'tax_amount': q.tax_amount,
        'total': q.total,
        'currency': q.currency,
        'notes': q.notes,
        'terms': q.terms,
        'valid_until': q.valid_until.isoformat() if q.valid_until else None,
        'line_items': [
            {
                'id': li.id,
                'product_id': li.product_id,
                'product_name': li.product.name if li.product else li.description,
                'description': li.description,
                'quantity': li.quantity,
                'unit_price': li.unit_price,
                'manual_discount': li.manual_discount,
                'manual_discount_type': li.manual_discount_type,
                'line_total': li.line_total,
                'is_recurring': li.is_recurring,
                'recurring_period': li.recurring_period,
                'section': li.section,
            }
            for li in q.line_items
        ],
    })
