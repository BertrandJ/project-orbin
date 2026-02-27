from flask import Blueprint, render_template, request, make_response
from flask_login import login_required
from models import db, Quote, QuoteLineItem, Product, ProductCategory, Customer, CustomerSegment, User
from utils.decorators import manager_required
from sqlalchemy import func
import csv
import io

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')


@reports_bp.route('/')
@login_required
@manager_required
def index():
    # Conversion funnel
    statuses = ['draft', 'sent', 'viewed', 'negotiating', 'won', 'lost', 'expired']
    funnel = []
    for s in statuses:
        count = Quote.query.filter_by(status=s).count()
        value = db.session.query(func.sum(Quote.total)).filter_by(status=s).scalar() or 0
        funnel.append({'status': s.replace('_', ' ').title(), 'count': count, 'value': value})

    # Revenue by product (won quotes)
    revenue_by_product = db.session.query(
        Product.name,
        func.sum(QuoteLineItem.line_total).label('revenue'),
        func.count(QuoteLineItem.id).label('times_sold')
    ).join(QuoteLineItem, Product.id == QuoteLineItem.product_id)\
     .join(Quote, Quote.id == QuoteLineItem.quote_id)\
     .filter(Quote.status == 'won')\
     .group_by(Product.name)\
     .order_by(func.sum(QuoteLineItem.line_total).desc())\
     .limit(10).all()

    # Revenue by category
    revenue_by_cat = db.session.query(
        ProductCategory.name,
        func.sum(QuoteLineItem.line_total).label('revenue')
    ).join(Product, ProductCategory.id == Product.category_id)\
     .join(QuoteLineItem, Product.id == QuoteLineItem.product_id)\
     .join(Quote, Quote.id == QuoteLineItem.quote_id)\
     .filter(Quote.status == 'won')\
     .group_by(ProductCategory.name)\
     .order_by(func.sum(QuoteLineItem.line_total).desc()).all()

    # Revenue by segment
    revenue_by_seg = db.session.query(
        CustomerSegment.name,
        func.sum(Quote.total).label('revenue'),
        func.count(Quote.id).label('won_quotes')
    ).join(Customer, CustomerSegment.id == Customer.segment_id)\
     .join(Quote, Customer.id == Quote.customer_id)\
     .filter(Quote.status == 'won')\
     .group_by(CustomerSegment.name)\
     .order_by(func.sum(Quote.total).desc()).all()

    # Discount analysis by rep
    discount_by_rep = db.session.query(
        User.name,
        func.avg(QuoteLineItem.manual_discount).label('avg_discount'),
        func.count(Quote.id).label('quote_count')
    ).join(Quote, User.id == Quote.rep_id)\
     .join(QuoteLineItem, Quote.id == QuoteLineItem.quote_id)\
     .filter(QuoteLineItem.manual_discount > 0)\
     .group_by(User.name)\
     .order_by(func.avg(QuoteLineItem.manual_discount).desc()).all()

    # Avg deal size
    avg_deal = db.session.query(func.avg(Quote.total)).filter_by(status='won').scalar() or 0

    # Convert SQLAlchemy Row objects to plain lists for JSON serialization
    revenue_by_product = [(r[0], float(r[1] or 0), int(r[2] or 0)) for r in revenue_by_product]
    revenue_by_cat = [(r[0], float(r[1] or 0)) for r in revenue_by_cat]
    revenue_by_seg = [(r[0], float(r[1] or 0), int(r[2] or 0)) for r in revenue_by_seg]
    discount_by_rep = [(r[0], float(r[1] or 0), int(r[2] or 0)) for r in discount_by_rep]

    return render_template('reports/index.html',
        funnel=funnel, revenue_by_product=revenue_by_product,
        revenue_by_cat=revenue_by_cat, revenue_by_seg=revenue_by_seg,
        discount_by_rep=discount_by_rep, avg_deal=avg_deal)


@reports_bp.route('/export/csv')
@login_required
@manager_required
def export_csv():
    report_type = request.args.get('type', 'quotes')
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == 'quotes':
        writer.writerow(['Quote #', 'Customer', 'Rep', 'Status', 'Subtotal',
                          'Discount', 'Tax', 'Total', 'Currency', 'Created', 'Valid Until'])
        quotes = Quote.query.order_by(Quote.created_at.desc()).all()
        for q in quotes:
            writer.writerow([
                q.quote_number,
                q.customer.display_name if q.customer else '',
                q.rep.name if q.rep else '',
                q.status,
                f'{q.subtotal:.2f}', f'{q.discount_amount:.2f}',
                f'{q.tax_amount:.2f}', f'{q.total:.2f}',
                q.currency,
                q.created_at.strftime('%Y-%m-%d'),
                q.valid_until.strftime('%Y-%m-%d') if q.valid_until else '',
            ])
    elif report_type == 'products':
        writer.writerow(['Product', 'Category', 'SKU', 'Base Price', 'Revenue (Won)', 'Times Sold'])
        rows = db.session.query(
            Product.name, ProductCategory.name, Product.sku, Product.base_price,
            func.sum(QuoteLineItem.line_total), func.count(QuoteLineItem.id)
        ).outerjoin(ProductCategory, Product.category_id == ProductCategory.id)\
         .outerjoin(QuoteLineItem, Product.id == QuoteLineItem.product_id)\
         .outerjoin(Quote, Quote.id == QuoteLineItem.quote_id)\
         .filter((Quote.status == 'won') | (Quote.id == None))\
         .group_by(Product.id).all()
        for r in rows:
            writer.writerow([r[0], r[1] or '', r[2], f'{r[3]:.2f}',
                              f'{(r[4] or 0):.2f}', r[5] or 0])

    output.seek(0)
    resp = make_response(output.getvalue())
    resp.headers['Content-Type'] = 'text/csv'
    resp.headers['Content-Disposition'] = f'attachment; filename="{report_type}_report.csv"'
    return resp
