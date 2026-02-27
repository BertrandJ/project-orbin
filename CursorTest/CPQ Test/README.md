# CPQ Platform — Configure, Price, Quote

A full-featured, local CPQ application built with Python/Flask + SQLite.

## Quick Start (3 steps)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) Load sample data
python seed.py

# 3. Start the app
python app.py
```

Open **http://localhost:5000** in your browser.

**Default login:** `admin@cpq.local` / `admin123`

## Features

| Module | Features |
|--------|----------|
| **Auth** | Login/logout, 3 roles (Admin / Manager / Sales Rep), role-based access |
| **Admin** | Product catalog, pricing rules, configurator, users, segments, tax, email templates, audit log |
| **Sales** | Customer manager, quote builder with real-time pricing, discount thresholds |
| **Quotes** | PDF export, public link, e-signature, version history, approval workflow |
| **Manager** | Approval queue, pipeline funnel, rep leaderboard |
| **Reports** | Conversion funnel, revenue by product/segment, discount analysis, CSV export |
| **API** | REST JSON endpoints at `/api/v1/` |

## Roles & Permissions

| Role | Max Discount | Capabilities |
|------|-------------|--------------|
| Sales Rep | 10% (configurable) | Customers, own quotes |
| Manager | 25% (configurable) | All quotes, approvals, reports |
| Admin | Unlimited | Full access including admin panel |

## Project Structure

```
├── app.py              # Entry point
├── models.py           # All database models
├── config.py           # Configuration
├── seed.py             # Demo data seeder
├── routes/             # Flask blueprints
│   ├── auth.py
│   ├── admin.py
│   ├── sales.py
│   ├── quotes.py
│   ├── manager.py
│   ├── reports.py
│   ├── settings_bp.py
│   └── api.py
├── utils/
│   ├── decorators.py   # Role decorators
│   └── pdf.py          # ReportLab PDF generator
└── templates/          # Jinja2 HTML templates
```

## Tech Stack

- **Backend:** Python 3.9+, Flask 3.0, SQLAlchemy
- **Database:** SQLite (file: `cpq.db`)
- **Frontend:** Jinja2, Tailwind CSS (CDN), Chart.js (CDN), Vanilla JS
- **PDF:** ReportLab
- **Auth:** Flask-Login + bcrypt
