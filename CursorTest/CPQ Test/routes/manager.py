from flask import (Blueprint, render_template, redirect, url_for, request,
                   flash, jsonify)
from flask_login import login_required, current_user
from models import db, Quote, ApprovalRequest, User, QuoteActivity, Customer
from utils.decorators import manager_required
from sqlalchemy import func
from datetime import datetime

manager_bp = Blueprint('manager', __name__, url_prefix='/manager')


@manager_bp.route('/')
@login_required
@manager_required
def dashboard():
    # All quotes summary
    all_quotes = Quote.query.all()
    won = [q for q in all_quotes if q.status == 'won']
    pipeline = [q for q in all_quotes if q.status in ('draft', 'sent', 'viewed', 'negotiating')]

    total_revenue = sum(q.total for q in won)
    pipeline_value = sum(q.total for q in pipeline)
    pending_approvals = Quote.query.filter_by(status='pending_approval').count()

    # By stage for funnel
    stages = ['draft', 'sent', 'viewed', 'negotiating', 'won', 'lost']
    stage_counts = {}
    stage_values = {}
    for s in stages:
        qs = [q for q in all_quotes if q.status == s]
        stage_counts[s] = len(qs)
        stage_values[s] = sum(q.total for q in qs)

    # Rep leaderboard
    reps = User.query.filter(User.role.in_(['sales_rep', 'manager'])).all()
    leaderboard = []
    for rep in reps:
        rep_quotes = [q for q in all_quotes if q.rep_id == rep.id]
        rep_won = [q for q in rep_quotes if q.status == 'won']
        leaderboard.append({
            'rep': rep,
            'sent': len(rep_quotes),
            'won': len(rep_won),
            'revenue': sum(q.total for q in rep_won),
            'win_rate': round(len(rep_won) / len(rep_quotes) * 100, 1) if rep_quotes else 0,
        })
    leaderboard.sort(key=lambda x: x['revenue'], reverse=True)

    recent_quotes = Quote.query.order_by(Quote.updated_at.desc()).limit(10).all()
    approval_queue = ApprovalRequest.query.filter_by(status='pending')\
        .order_by(ApprovalRequest.created_at.desc()).all()

    return render_template('manager/dashboard.html',
        total_revenue=total_revenue, pipeline_value=pipeline_value,
        pending_approvals=pending_approvals, stage_counts=stage_counts,
        stage_values=stage_values, leaderboard=leaderboard,
        recent_quotes=recent_quotes, approval_queue=approval_queue,
        stages=stages)


@manager_bp.route('/approvals')
@login_required
@manager_required
def approvals():
    pending = ApprovalRequest.query.filter_by(status='pending')\
        .order_by(ApprovalRequest.created_at.desc()).all()
    reviewed = ApprovalRequest.query.filter(ApprovalRequest.status != 'pending')\
        .order_by(ApprovalRequest.reviewed_at.desc()).limit(20).all()
    return render_template('manager/approvals.html', pending=pending, reviewed=reviewed)


@manager_bp.route('/approvals/<int:aid>/approve', methods=['POST'])
@login_required
@manager_required
def approval_approve(aid):
    approval = ApprovalRequest.query.get_or_404(aid)
    comment = request.form.get('comment', '')
    approval.status = 'approved'
    approval.reviewed_by_id = current_user.id
    approval.reviewed_at = datetime.utcnow()
    approval.comments = comment
    approval.quote.status = 'draft'
    act = QuoteActivity(
        quote_id=approval.quote_id,
        user_id=current_user.id,
        action='Approval Granted',
        details=f'Approved by {current_user.name}. {comment}',
    )
    db.session.add(act)
    db.session.commit()
    flash(f'Quote {approval.quote.quote_number} approved.', 'success')
    return redirect(url_for('manager.approvals'))


@manager_bp.route('/approvals/<int:aid>/reject', methods=['POST'])
@login_required
@manager_required
def approval_reject(aid):
    approval = ApprovalRequest.query.get_or_404(aid)
    comment = request.form.get('comment', '')
    approval.status = 'rejected'
    approval.reviewed_by_id = current_user.id
    approval.reviewed_at = datetime.utcnow()
    approval.comments = comment
    approval.quote.status = 'draft'
    act = QuoteActivity(
        quote_id=approval.quote_id,
        user_id=current_user.id,
        action='Approval Rejected',
        details=f'Rejected by {current_user.name}. {comment}',
    )
    db.session.add(act)
    db.session.commit()
    flash(f'Quote {approval.quote.quote_number} rejected. Rep has been notified.', 'info')
    return redirect(url_for('manager.approvals'))
