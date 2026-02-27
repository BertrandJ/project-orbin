"""
Seed the CPQ database with realistic demo data.
Run: python seed.py
"""
from app import create_app, init_db
from models import (db, User, Customer, CustomerSegment, ProductCategory,
                     Product, ProductOption, ProductOptionValue, PricingRule,
                     TaxRate, Quote, QuoteLineItem, QuoteVersion, QuoteActivity,
                     AppSettings)
from datetime import datetime, date, timedelta
import json, secrets, random

app = create_app()

with app.app_context():
    init_db(app)

    print('Seeding demo data...')

    # ── Users ──────────────────────────────────────────────────────────────────
    users_data = [
        ('sarah.manager@cpq.local', 'Sarah Johnson', 'manager', 'demo123'),
        ('tom.rep@cpq.local', 'Tom Wilson', 'sales_rep', 'demo123'),
        ('lisa.rep@cpq.local', 'Lisa Chen', 'sales_rep', 'demo123'),
        ('mark.rep@cpq.local', 'Mark Davis', 'sales_rep', 'demo123'),
    ]
    created_users = {}
    for email, name, role, pwd in users_data:
        if not User.query.filter_by(email=email).first():
            u = User(email=email, name=name, role=role)
            u.set_password(pwd)
            db.session.add(u)
            created_users[email] = u
    db.session.flush()
    for email, name, role, pwd in users_data:
        created_users[email] = User.query.filter_by(email=email).first()
    admin = User.query.filter_by(email='admin@cpq.local').first()
    all_reps = [created_users.get('tom.rep@cpq.local'),
                created_users.get('lisa.rep@cpq.local'),
                created_users.get('mark.rep@cpq.local'), admin]
    all_reps = [u for u in all_reps if u]

    # ── Segments ───────────────────────────────────────────────────────────────
    segs_data = [
        ('Enterprise', 'Large enterprise accounts (500+ employees)', 15.0),
        ('SMB', 'Small & medium business (10-500 employees)', 5.0),
        ('Startup', 'Early-stage startups', 20.0),
        ('Partner', 'Reseller and referral partners', 25.0),
        ('Government', 'Government and public sector', 10.0),
    ]
    segments = {}
    for name, desc, disc in segs_data:
        if not CustomerSegment.query.filter_by(name=name).first():
            s = CustomerSegment(name=name, description=desc, discount_percentage=disc)
            db.session.add(s)
    db.session.flush()
    for name, _, _ in segs_data:
        segments[name] = CustomerSegment.query.filter_by(name=name).first()

    # ── Product Categories ─────────────────────────────────────────────────────
    cat_data = ['Software Licenses', 'Professional Services', 'Hardware', 'Support & Maintenance']
    cats = {}
    for name in cat_data:
        if not ProductCategory.query.filter_by(name=name).first():
            c = ProductCategory(name=name, description=f'{name} products')
            db.session.add(c)
    db.session.flush()
    for name in cat_data:
        cats[name] = ProductCategory.query.filter_by(name=name).first()

    # ── Products ───────────────────────────────────────────────────────────────
    products_data = [
        ('SW-ENT-001', 'Enterprise Suite', 'Full-featured enterprise platform', 'Software Licenses', 2999.00, 500, True, 'monthly'),
        ('SW-PRO-001', 'Pro Edition', 'Professional-grade tooling for growing teams', 'Software Licenses', 799.00, 150, True, 'monthly'),
        ('SW-STR-001', 'Starter Plan', 'Perfect for small teams and pilots', 'Software Licenses', 199.00, 40, True, 'monthly'),
        ('SW-API-001', 'API Access Add-on', 'Full REST API access with rate limits removed', 'Software Licenses', 299.00, 50, True, 'monthly'),
        ('PS-IMP-001', 'Implementation Services', 'On-site implementation and configuration', 'Professional Services', 4500.00, 1200, False, 'monthly'),
        ('PS-TRN-001', 'Training Package', 'Remote training sessions (5 days)', 'Professional Services', 2500.00, 600, False, 'monthly'),
        ('PS-CSM-001', 'Dedicated CSM', 'Dedicated Customer Success Manager', 'Professional Services', 1200.00, 300, True, 'monthly'),
        ('HW-SRV-001', 'Edge Server Unit', 'On-premise compute for air-gapped deployments', 'Hardware', 12000.00, 4000, False, 'monthly'),
        ('HW-STO-001', 'NAS Storage 10TB', 'Network-attached storage, 10TB', 'Hardware', 3500.00, 1200, False, 'monthly'),
        ('SUP-GOL-001', 'Gold Support', '24/7 phone & email support, 4hr SLA', 'Support & Maintenance', 999.00, 200, True, 'annual'),
        ('SUP-PLT-001', 'Platinum Support', '24/7 dedicated support, 1hr SLA', 'Support & Maintenance', 2499.00, 500, True, 'annual'),
        ('SW-SEC-001', 'Security Module', 'Advanced SSO, audit logs, DLP features', 'Software Licenses', 499.00, 100, True, 'monthly'),
    ]
    product_objs = {}
    for sku, name, desc, cat_name, price, cost, recurring, period in products_data:
        if not Product.query.filter_by(sku=sku).first():
            p = Product(sku=sku, name=name, description=desc,
                        category_id=cats[cat_name].id,
                        base_price=price, cost=cost,
                        is_active=True, is_recurring=recurring, recurring_period=period)
            db.session.add(p)
    db.session.flush()
    for sku, name, *_ in products_data:
        product_objs[sku] = Product.query.filter_by(sku=sku).first()

    # Add options to Enterprise Suite
    ent = product_objs.get('SW-ENT-001')
    if ent and not ent.options:
        opt1 = ProductOption(product_id=ent.id, name='User Tier', option_type='dropdown', is_required=True, sort_order=1)
        db.session.add(opt1)
        db.session.flush()
        for label, mod in [('Up to 50 users', 0), ('Up to 200 users', 500), ('Unlimited users', 1200)]:
            db.session.add(ProductOptionValue(option_id=opt1.id, label=label, price_modifier=mod, modifier_type='fixed'))

        opt2 = ProductOption(product_id=ent.id, name='Region', option_type='dropdown', is_required=False, sort_order=2)
        db.session.add(opt2)
        db.session.flush()
        for label, mod in [('US', 0), ('EU (GDPR)', 10), ('APAC', 10)]:
            db.session.add(ProductOptionValue(option_id=opt2.id, label=label, price_modifier=mod, modifier_type='percentage'))

    # ── Pricing Rules ──────────────────────────────────────────────────────────
    rules_data = [
        ('Enterprise Segment Discount', None, segments['Enterprise'].id, 1, None, 'percentage', 15.0, 10),
        ('Partner Discount', None, segments['Partner'].id, 1, None, 'percentage', 25.0, 10),
        ('Volume Discount 10+', None, None, 10, 49, 'percentage', 5.0, 5),
        ('Volume Discount 50+', None, None, 50, None, 'percentage', 12.0, 8),
        ('Starter Plan - Startup Promo', product_objs['SW-STR-001'].id if product_objs.get('SW-STR-001') else None,
         segments['Startup'].id if segments.get('Startup') else None, 1, None, 'percentage', 30.0, 9),
    ]
    for name, prod_id, seg_id, min_q, max_q, dtype, dval, priority in rules_data:
        if not PricingRule.query.filter_by(name=name).first():
            r = PricingRule(name=name, product_id=prod_id, segment_id=seg_id,
                            min_quantity=min_q, max_quantity=max_q,
                            discount_type=dtype, discount_value=dval,
                            priority=priority, is_active=True)
            db.session.add(r)

    # ── Tax Rates ──────────────────────────────────────────────────────────────
    if not TaxRate.query.filter_by(name='US Sales Tax (8%)').first():
        db.session.add(TaxRate(name='US Sales Tax (8%)', region='US', rate=8.0))
    if not TaxRate.query.filter_by(name='EU VAT (20%)').first():
        db.session.add(TaxRate(name='EU VAT (20%)', region='EU', rate=20.0))
    db.session.flush()

    # ── Customers ──────────────────────────────────────────────────────────────
    customers_data = [
        ('TechCorp Global', 'Alice Reynolds', 'alice@techcorp.com', '+1 415 555 0101', 'Enterprise', '1 Tech Plaza\nSan Francisco, CA 94105'),
        ('Startup Hub LLC', 'Brian Park', 'brian@startuphub.io', '+1 650 555 0202', 'Startup', '42 Innovation Dr\nMountain View, CA'),
        ('MidWest Manufacturing', 'Carol Smith', 'carol@midwestmfg.com', '+1 312 555 0303', 'SMB', '100 Industrial Blvd\nChicago, IL 60601'),
        ('DataVault Partners', 'David Lim', 'david@datavault.co', '+1 212 555 0404', 'Partner', '200 Park Ave\nNew York, NY 10166'),
        ('City of Springfield', 'Emma White', 'emma.white@springfield.gov', '+1 217 555 0505', 'Government', 'City Hall, 1 Main St\nSpringfield, IL'),
        ('GrowthCo Inc', 'Frank Miller', 'frank@growthco.com', '+1 512 555 0606', 'SMB', '300 Congress Ave\nAustin, TX 78701'),
        ('CloudFirst Solutions', 'Grace Kim', 'grace@cloudfirst.io', '+1 206 555 0707', 'Startup', '400 Union St\nSeattle, WA 98101'),
        ('Apex Retail Group', 'Henry Brown', 'henry@apexretail.com', '+1 404 555 0808', 'Enterprise', '500 Peachtree St\nAtlanta, GA 30308'),
    ]
    customer_objs = []
    for company, contact, email, phone, seg_name, address in customers_data:
        if not Customer.query.filter_by(email=email).first():
            c = Customer(company=company, contact_name=contact, email=email, phone=phone,
                          segment_id=segments[seg_name].id if seg_name in segments else None,
                          address=address, created_by_id=random.choice(all_reps).id)
            db.session.add(c)
    db.session.flush()
    customer_objs = Customer.query.all()

    # ── Quotes ─────────────────────────────────────────────────────────────────
    default_tax = TaxRate.query.filter_by(is_default=True).first()

    statuses = ['won', 'won', 'sent', 'draft', 'negotiating', 'lost', 'viewed', 'won', 'sent', 'draft',
                'won', 'lost', 'negotiating', 'sent', 'won']

    def make_quote(i, customer, rep, status, line_item_specs):
        q = Quote(
            quote_number=f'Q-2024-{i:04d}',
            customer_id=customer.id,
            rep_id=rep.id,
            status=status,
            currency='USD',
            validity_days=30,
            valid_until=date.today() + timedelta(days=random.randint(-10, 60)),
            notes='Demo quote created by seed data.',
            terms='Payment due within 30 days.',
        )
        q.generate_token()
        if status == 'won':
            q.customer_signature = customer.contact_name
            q.signed_at = datetime.utcnow() - timedelta(days=random.randint(1, 30))
        db.session.add(q)
        db.session.flush()

        subtotal = 0
        for prod_sku, qty, disc in line_item_specs:
            prod = product_objs.get(prod_sku)
            if not prod:
                continue
            unit_price = prod.base_price
            discounted = unit_price * qty * (1 - disc / 100)
            li = QuoteLineItem(
                quote_id=q.id, product_id=prod.id,
                section='Main', description=prod.name,
                quantity=qty, unit_price=unit_price,
                manual_discount=disc, manual_discount_type='percentage',
                line_total=discounted,
                is_recurring=prod.is_recurring, recurring_period=prod.recurring_period,
                sort_order=0,
            )
            db.session.add(li)
            subtotal += discounted

        q.subtotal = subtotal
        q.tax_amount = subtotal * (default_tax.rate / 100) if default_tax else 0
        q.total = q.subtotal + q.tax_amount

        act = QuoteActivity(quote_id=q.id, user_id=rep.id, action='Quote Created', details='Created via seed data')
        db.session.add(act)
        ver = QuoteVersion(quote_id=q.id, version_number=1,
                            snapshot_data=json.dumps(q.to_snapshot()), created_by_id=rep.id)
        db.session.add(ver)
        return q

    sample_line_items = [
        [('SW-ENT-001', 1, 0), ('PS-IMP-001', 1, 0)],
        [('SW-PRO-001', 5, 5), ('SUP-GOL-001', 1, 0)],
        [('SW-STR-001', 1, 20), ('PS-TRN-001', 1, 0)],
        [('HW-SRV-001', 2, 10), ('HW-STO-001', 3, 5), ('SUP-PLT-001', 1, 0)],
        [('SW-ENT-001', 1, 15), ('SW-SEC-001', 1, 0), ('PS-CSM-001', 1, 0)],
        [('SW-PRO-001', 10, 12), ('SW-API-001', 10, 0)],
        [('SW-STR-001', 3, 0)],
        [('PS-IMP-001', 1, 5), ('PS-TRN-001', 1, 10)],
        [('SW-ENT-001', 1, 0), ('SW-SEC-001', 1, 5), ('SUP-PLT-001', 1, 0), ('PS-CSM-001', 1, 0)],
        [('SW-PRO-001', 20, 8), ('SUP-GOL-001', 1, 0)],
        [('HW-SRV-001', 1, 0), ('HW-STO-001', 2, 0)],
        [('SW-STR-001', 5, 10)],
        [('SW-ENT-001', 2, 0), ('PS-IMP-001', 2, 0)],
        [('SW-API-001', 1, 0), ('SW-PRO-001', 3, 5)],
        [('PS-CSM-001', 12, 0)],
    ]

    if not Quote.query.filter(Quote.quote_number.like('Q-2024-%')).first():
        for i, (status, line_specs) in enumerate(zip(statuses, sample_line_items), start=1):
            customer = random.choice(customer_objs)
            rep = random.choice(all_reps)
            make_quote(i, customer, rep, status, line_specs)

    db.session.commit()
    print('Seed complete!')
    print(f'   Users: {User.query.count()}')
    print(f'   Customers: {Customer.query.count()}')
    print(f'   Products: {Product.query.count()}')
    print(f'   Quotes: {Quote.query.count()}')
    print('\nSample accounts:')
    print('  admin@cpq.local    / admin123   (Admin)')
    print('  sarah.manager@cpq.local / demo123  (Manager)')
    print('  tom.rep@cpq.local  / demo123    (Sales Rep)')
