from datetime import datetime, timedelta
from flask import Blueprint, render_template, redirect, url_for, request, jsonify, flash, abort, current_app
from flask_login import current_user, login_user, logout_user, login_required
from sqlalchemy import func
from app import db
from app.models import User, VisitorEntry
from functools import wraps

bp = Blueprint('main', __name__)

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if current_user.role != 'admin':
            # Returns a Forbidden error
            abort(403)
        return f(*args, **kwargs)
    return decorated_function


from functools import wraps
from flask import request, jsonify


def api_key_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({"error": "Missing or invalid token"}), 401

        token = auth_header.split(' ')[1]
        if token != current_app.config['EXTERNAL_API_KEY']:
            return jsonify({"error": "Unauthorized"}), 401

        return f(*args, **kwargs)

    return decorated_function


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))

    if request.method == 'POST':
        user = User.query.filter_by(username=request.form.get('username')).first()
        if user and user.check_password(request.form.get('password')):
            login_user(user)
            return redirect(url_for('main.dashboard'))
        flash('Invalid username or password')

    return render_template('login.html')


@bp.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('main.login'))

@bp.route('/users')
@login_required
@admin_required
def manage_users():
    users = User.query.all()
    return render_template('users.html', users=users)


@bp.route('/users/add', methods=['POST'])
@login_required
@admin_required
def add_user():
    username = request.form.get('username')
    password = request.form.get('password')
    role = request.form.get('role')

    if User.query.filter_by(username=username).first():
        flash(f'User {username} already exists.', 'danger')
    else:
        new_user = User(username=username, role=role)
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()
        flash(f'User {username} created successfully.', 'success')

    return redirect(url_for('main.manage_users'))


@bp.route('/users/delete/<int:user_id>', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash('You cannot delete your own account.', 'danger')
    else:
        db.session.delete(user)
        db.session.commit()
        flash(f'User {user.username} deleted.', 'success')

    return redirect(url_for('main.manage_users'))


@bp.route('/')
@login_required
def dashboard():
    return render_template('dashboard.html')

@bp.route('/api/filters')
@login_required
def get_filters():
    pairs = db.session.query(VisitorEntry.location, VisitorEntry.camera_id).distinct().all()

    location_hierarchy = {}
    for loc, cam in pairs:
        if loc not in location_hierarchy:
            location_hierarchy[loc] = []
        location_hierarchy[loc].append(cam)

    zones = [r[0] for r in db.session.query(VisitorEntry.zone).distinct().all()]

    return jsonify({"hierarchy": location_hierarchy, "zones": zones})

@bp.route('/api/stats')
@login_required
def get_stats():
    location = request.args.get('location', 'all')
    camera = request.args.get('camera', 'all')
    zone = request.args.get('zone', 'all')
    timeframe = request.args.get('timeframe', 'day')

    now = datetime.utcnow()

    if timeframe == 'hour':
        start_time = now - timedelta(hours=1)
        trunc_date = func.date_trunc('minute', VisitorEntry.timestamp)
    elif timeframe == 'month':
        start_time = now - timedelta(days=30)
        trunc_date = func.date_trunc('day', VisitorEntry.timestamp)
    elif timeframe == 'year':
        start_time = now - timedelta(days=365)
        trunc_date = func.date_trunc('month', VisitorEntry.timestamp)
    else:
        start_time = now - timedelta(days=1)
        trunc_date = func.date_trunc('hour', VisitorEntry.timestamp)

    query = db.session.query(
        trunc_date.label('time_bucket'),
        func.max(VisitorEntry.visitor_count).label('peak_visitors')
    ).filter(VisitorEntry.timestamp >= start_time)

    if location != 'all':
        query = query.filter(VisitorEntry.location == location)
    if camera != 'all':
        query = query.filter(VisitorEntry.camera_id == camera)
    if zone != 'all':
        query = query.filter(VisitorEntry.zone == zone)

    stats = query.group_by('time_bucket').order_by('time_bucket').all()

    time_format = "%Y-%m-%d %H:%M" if timeframe in ['hour', 'day'] else "%Y-%m-%d"

    data = {
        "labels": [s.time_bucket.strftime(time_format) for s in stats if s.time_bucket],
        "counts": [s.peak_visitors for s in stats if s.time_bucket],
    }
    return jsonify(data)