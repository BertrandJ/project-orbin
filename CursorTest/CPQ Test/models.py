from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from flask_bcrypt import Bcrypt
import json
import secrets

db = SQLAlchemy()
bcrypt = Bcrypt()


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), nullable=False, default='sales_rep')  # admin, manager, sales_rep
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    quotes = db.relationship('Quote', backref='rep', lazy=True, foreign_keys='Quote.rep_id')
    customers = db.relationship('Customer', backref='creator', lazy=True)

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode('utf-8')

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

    @property
    def max_discount(self):
        thresholds = AppSettings.get('discount_thresholds', {'sales_rep': 10, 'manager': 25, 'admin': 100})
        return thresholds.get(self.role, 0)

    @property
    def role_label(self):
        return {'admin': 'Admin', 'manager': 'Manager', 'sales_rep': 'Sales Rep'}.get(self.role, self.role)


class CustomerSegment(db.Model):
    __tablename__ = 'customer_segments'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    discount_percentage = db.Column(db.Float, default=0)

    customers = db.relationship('Customer', backref='segment', lazy=True)
    pricing_rules = db.relationship('PricingRule', backref='segment', lazy=True)


class Customer(db.Model):
    __tablename__ = 'customers'
    id = db.Column(db.Integer, primary_key=True)
    company = db.Column(db.String(255))
    contact_name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255))
    phone = db.Column(db.String(50))
    segment_id = db.Column(db.Integer, db.ForeignKey('customer_segments.id'))
    address = db.Column(db.Text)
    notes = db.Column(db.Text)
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    quotes = db.relationship('Quote', backref='customer', lazy=True)

    @property
    def display_name(self):
        return self.company or self.contact_name


class ProductCategory(db.Model):
    __tablename__ = 'product_categories'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)

    products = db.relationship('Product', backref='category', lazy=True)


class Product(db.Model):
    __tablename__ = 'products'
    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(100), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    category_id = db.Column(db.Integer, db.ForeignKey('product_categories.id'))
    base_price = db.Column(db.Float, nullable=False, default=0)
    cost = db.Column(db.Float, default=0)
    image_url = db.Column(db.String(500))
    is_active = db.Column(db.Boolean, default=True)
    is_recurring = db.Column(db.Boolean, default=False)
    recurring_period = db.Column(db.String(20), default='monthly')  # monthly, annual
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    options = db.relationship('ProductOption', backref='product', lazy=True, cascade='all, delete-orphan')
    line_items = db.relationship('QuoteLineItem', backref='product', lazy=True)


class ProductOption(db.Model):
    __tablename__ = 'product_options'
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    option_type = db.Column(db.String(20), nullable=False, default='dropdown')  # dropdown, checkbox, quantity
    is_required = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)

    values = db.relationship('ProductOptionValue', backref='option', lazy=True, cascade='all, delete-orphan')


class ProductOptionValue(db.Model):
    __tablename__ = 'product_option_values'
    id = db.Column(db.Integer, primary_key=True)
    option_id = db.Column(db.Integer, db.ForeignKey('product_options.id'), nullable=False)
    label = db.Column(db.String(100), nullable=False)
    price_modifier = db.Column(db.Float, default=0)
    modifier_type = db.Column(db.String(20), default='fixed')  # fixed, percentage
    sort_order = db.Column(db.Integer, default=0)


class PricingRule(db.Model):
    __tablename__ = 'pricing_rules'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=True)
    min_quantity = db.Column(db.Integer, default=1)
    max_quantity = db.Column(db.Integer, nullable=True)
    segment_id = db.Column(db.Integer, db.ForeignKey('customer_segments.id'), nullable=True)
    start_date = db.Column(db.Date, nullable=True)
    end_date = db.Column(db.Date, nullable=True)
    discount_type = db.Column(db.String(20), nullable=False, default='percentage')  # percentage, fixed, override
    discount_value = db.Column(db.Float, nullable=False, default=0)
    priority = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)

    product = db.relationship('Product', backref='pricing_rules')


class TaxRate(db.Model):
    __tablename__ = 'tax_rates'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    region = db.Column(db.String(100))
    rate = db.Column(db.Float, nullable=False, default=0)
    is_default = db.Column(db.Boolean, default=False)

    quotes = db.relationship('Quote', backref='tax_rate', lazy=True)


class Quote(db.Model):
    __tablename__ = 'quotes'
    id = db.Column(db.Integer, primary_key=True)
    quote_number = db.Column(db.String(50), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'))
    rep_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    status = db.Column(db.String(50), default='draft')
    # statuses: draft, sent, viewed, negotiating, won, lost, expired, pending_approval
    subtotal = db.Column(db.Float, default=0)
    discount_amount = db.Column(db.Float, default=0)
    tax_rate_id = db.Column(db.Integer, db.ForeignKey('tax_rates.id'), nullable=True)
    tax_amount = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    currency = db.Column(db.String(10), default='USD')
    notes = db.Column(db.Text)
    terms = db.Column(db.Text)
    validity_days = db.Column(db.Integer, default=30)
    valid_until = db.Column(db.Date, nullable=True)
    public_token = db.Column(db.String(100), unique=True)
    win_loss_reason = db.Column(db.Text)
    customer_signature = db.Column(db.String(255))
    signed_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    line_items = db.relationship('QuoteLineItem', backref='quote', lazy=True,
                                  cascade='all, delete-orphan',
                                  order_by='QuoteLineItem.sort_order')
    versions = db.relationship('QuoteVersion', backref='quote', lazy=True,
                                order_by='QuoteVersion.version_number.desc()')
    activities = db.relationship('QuoteActivity', backref='quote', lazy=True,
                                  order_by='QuoteActivity.created_at.desc()')
    approval_requests = db.relationship('ApprovalRequest', backref='quote', lazy=True)

    def generate_token(self):
        self.public_token = secrets.token_urlsafe(32)

    @property
    def mrr(self):
        return sum(i.line_total for i in self.line_items
                   if i.is_recurring and i.recurring_period == 'monthly')

    @property
    def arr(self):
        monthly = sum(i.line_total for i in self.line_items
                      if i.is_recurring and i.recurring_period == 'monthly')
        annual = sum(i.line_total for i in self.line_items
                     if i.is_recurring and i.recurring_period == 'annual')
        return monthly * 12 + annual

    @property
    def status_color(self):
        colors = {
            'draft': 'gray', 'sent': 'blue', 'viewed': 'indigo',
            'negotiating': 'yellow', 'won': 'green', 'lost': 'red',
            'expired': 'orange', 'pending_approval': 'purple'
        }
        return colors.get(self.status, 'gray')

    @property
    def status_label(self):
        return self.status.replace('_', ' ').title()

    def to_snapshot(self):
        return {
            'id': self.id,
            'quote_number': self.quote_number,
            'status': self.status,
            'subtotal': self.subtotal,
            'discount_amount': self.discount_amount,
            'tax_amount': self.tax_amount,
            'total': self.total,
            'currency': self.currency,
            'notes': self.notes,
            'terms': self.terms,
            'line_items': [
                {
                    'product_id': li.product_id,
                    'description': li.description,
                    'quantity': li.quantity,
                    'unit_price': li.unit_price,
                    'manual_discount': li.manual_discount,
                    'manual_discount_type': li.manual_discount_type,
                    'line_total': li.line_total,
                    'is_recurring': li.is_recurring,
                    'recurring_period': li.recurring_period,
                    'section': li.section,
                    'notes': li.notes,
                }
                for li in self.line_items
            ]
        }


class QuoteVersion(db.Model):
    __tablename__ = 'quote_versions'
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey('quotes.id'), nullable=False)
    version_number = db.Column(db.Integer, nullable=False)
    snapshot_data = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))

    created_by = db.relationship('User')


class QuoteLineItem(db.Model):
    __tablename__ = 'quote_line_items'
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey('quotes.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=True)
    section = db.Column(db.String(100), default='Main')
    description = db.Column(db.Text)
    quantity = db.Column(db.Float, default=1)
    unit_price = db.Column(db.Float, default=0)
    manual_discount = db.Column(db.Float, default=0)
    manual_discount_type = db.Column(db.String(20), default='percentage')  # percentage, fixed
    line_total = db.Column(db.Float, default=0)
    is_recurring = db.Column(db.Boolean, default=False)
    recurring_period = db.Column(db.String(20), default='monthly')
    notes = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0)

    selected_options = db.relationship('QuoteLineItemOption', backref='line_item',
                                        lazy=True, cascade='all, delete-orphan')


class QuoteLineItemOption(db.Model):
    __tablename__ = 'quote_line_item_options'
    id = db.Column(db.Integer, primary_key=True)
    line_item_id = db.Column(db.Integer, db.ForeignKey('quote_line_items.id'), nullable=False)
    option_id = db.Column(db.Integer, db.ForeignKey('product_options.id'))
    option_value_id = db.Column(db.Integer, db.ForeignKey('product_option_values.id'), nullable=True)
    custom_value = db.Column(db.String(255))

    option = db.relationship('ProductOption')
    option_value = db.relationship('ProductOptionValue')


class QuoteActivity(db.Model):
    __tablename__ = 'quote_activities'
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey('quotes.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(100), nullable=False)
    details = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User')


class ApprovalRequest(db.Model):
    __tablename__ = 'approval_requests'
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey('quotes.id'), nullable=False)
    requested_by_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    discount_percentage = db.Column(db.Float)
    comments = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    reviewed_at = db.Column(db.DateTime, nullable=True)

    requested_by = db.relationship('User', foreign_keys=[requested_by_id])
    reviewed_by = db.relationship('User', foreign_keys=[reviewed_by_id])


class AppSettings(db.Model):
    __tablename__ = 'app_settings'
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)

    @classmethod
    def get(cls, key, default=None):
        setting = cls.query.filter_by(key=key).first()
        if setting and setting.value:
            try:
                return json.loads(setting.value)
            except (json.JSONDecodeError, ValueError):
                return setting.value
        return default

    @classmethod
    def set(cls, key, value):
        setting = cls.query.filter_by(key=key).first()
        if not setting:
            setting = cls(key=key)
            db.session.add(setting)
        if isinstance(value, (dict, list, bool, int, float)):
            setting.value = json.dumps(value)
        else:
            setting.value = str(value) if value is not None else None
        db.session.commit()


class EmailTemplate(db.Model):
    __tablename__ = 'email_templates'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    subject = db.Column(db.String(255))
    body = db.Column(db.Text)


class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    action = db.Column(db.String(100))
    model_type = db.Column(db.String(100))
    model_id = db.Column(db.Integer)
    old_value = db.Column(db.Text)
    new_value = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User')
