from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
from functools import wraps
import requests as req_lib
from models import db, User, Room, Booking, Guest

app = Flask(__name__)
app.config['SECRET_KEY'] = 'hotel-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hotel.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

TRACKER_URL = 'https://login-tracker-v2.onrender.com/'

# ─── Helpers ──────────────────────────────────────────────────────────────────

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('Admin access required.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def track_login(username, status):
    ua_string = request.headers.get('User-Agent', '')
    try:
        from user_agents import parse as ua_parse
        ua = ua_parse(ua_string)
        browser = f"{ua.browser.family} {ua.browser.version_string}"
        os_info = f"{ua.os.family} {ua.os.version_string}"
        device  = 'Mobile' if ua.is_mobile else ('Tablet' if ua.is_tablet else 'Desktop')
    except Exception:
        browser = ua_string[:80]
        os_info = 'Unknown'
        device  = 'Unknown'

    payload = {
        "username":   username,
        "ip_address": request.remote_addr,
        "status":     status,
        "device":     device,
        "browser":    browser,
        "os":         os_info,
        "website":    "hotel"
    }
    try:
        req_lib.post(TRACKER_URL, json=payload, timeout=2)
    except Exception:
        pass   # never block login because tracker is down

# ─── Public routes ────────────────────────────────────────────────────────────

@app.route('/')
def home():
    featured = Room.query.filter_by(status='available').limit(6).all()
    return render_template('home.html', rooms=featured)

@app.route('/rooms')
def rooms():
    room_type = request.args.get('type', '')
    max_price = request.args.get('max_price', '')
    query = Room.query.filter_by(status='available')
    if room_type:
        query = query.filter_by(room_type=room_type)
    if max_price:
        try:
            query = query.filter(Room.price_per_night <= float(max_price))
        except ValueError:
            pass
    available_rooms = query.all()
    room_types = db.session.query(Room.room_type).distinct().all()
    room_types = [r[0] for r in room_types]
    return render_template('rooms.html', rooms=available_rooms, room_types=room_types,
                           selected_type=room_type, max_price=max_price)

@app.route('/room/<int:room_id>')
def room_detail(room_id):
    room = Room.query.get_or_404(room_id)
    return render_template('room_detail.html', room=room)

@app.route('/book/<int:room_id>', methods=['GET', 'POST'])
@login_required
def book_room(room_id):
    room = Room.query.get_or_404(room_id)
    if request.method == 'POST':
        check_in_str  = request.form.get('check_in')
        check_out_str = request.form.get('check_out')
        guests_count  = int(request.form.get('guests_count', 1))
        special_req   = request.form.get('special_req', '')
        try:
            check_in  = datetime.strptime(check_in_str, '%Y-%m-%d').date()
            check_out = datetime.strptime(check_out_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid dates.', 'danger')
            return redirect(url_for('book_room', room_id=room_id))
        if check_in >= check_out:
            flash('Check-out must be after check-in.', 'danger')
            return redirect(url_for('book_room', room_id=room_id))
        if check_in < date.today():
            flash('Check-in cannot be in the past.', 'danger')
            return redirect(url_for('book_room', room_id=room_id))
        nights      = (check_out - check_in).days
        total_price = nights * room.price_per_night
        booking = Booking(
            user_id=current_user.id, room_id=room.id,
            check_in=check_in, check_out=check_out,
            total_price=total_price, guests_count=guests_count,
            special_req=special_req, status='confirmed'
        )
        room.status = 'occupied'
        db.session.add(booking)
        db.session.commit()
        flash(f'Booking confirmed! Total: ₹{total_price:,.2f}', 'success')
        return redirect(url_for('guest_dashboard'))
    return render_template('booking.html', room=room, today=date.today().isoformat())

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('home'))
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(username=username).first()
        if user and user.is_locked:
            track_login(username, 'failed')
            flash('Account locked. Contact admin.', 'danger')
            return render_template('login.html')
        if user and check_password_hash(user.password, password):
            user.fail_count = 0
            db.session.commit()
            login_user(user)
            track_login(username, 'success')
            flash(f'Welcome back, {user.username}!', 'success')
            if user.is_admin:
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('guest_dashboard'))
        else:
            if user:
                user.fail_count += 1
                if user.fail_count >= 5:
                    user.is_locked = True
                    flash('Too many failed attempts. Account locked.', 'danger')
                db.session.commit()
            track_login(username, 'failed')
            flash('Invalid credentials.', 'danger')
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        name     = request.form.get('name', '').strip()
        phone    = request.form.get('phone', '').strip()
        if User.query.filter_by(username=username).first():
            flash('Username already taken.', 'danger')
            return render_template('register.html')
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')
        hashed = generate_password_hash(password)
        user   = User(username=username, email=email, password=hashed)
        db.session.add(user)
        db.session.flush()
        guest = Guest(user_id=user.id, name=name, email=email, phone=phone)
        db.session.add(guest)
        db.session.commit()
        flash('Registration successful! Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('home'))

# ─── Guest routes ─────────────────────────────────────────────────────────────

@app.route('/guest/dashboard')
@login_required
def guest_dashboard():
    bookings = Booking.query.filter_by(user_id=current_user.id).order_by(Booking.created_at.desc()).all()
    guest    = Guest.query.filter_by(user_id=current_user.id).first()
    return render_template('guest_dashboard.html', bookings=bookings, guest=guest)

@app.route('/guest/booking/<int:booking_id>')
@login_required
def guest_booking_detail(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if booking.user_id != current_user.id and not current_user.is_admin:
        flash('Unauthorized.', 'danger')
        return redirect(url_for('guest_dashboard'))
    return render_template('guest_booking_detail.html', booking=booking)

@app.route('/guest/cancel/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    if booking.user_id != current_user.id:
        flash('Unauthorized.', 'danger')
        return redirect(url_for('guest_dashboard'))
    if booking.status in ('confirmed', 'pending'):
        booking.status = 'cancelled'
        booking.room.status = 'available'
        db.session.commit()
        flash('Booking cancelled.', 'info')
    return redirect(url_for('guest_dashboard'))

@app.route('/guest/profile', methods=['GET', 'POST'])
@login_required
def guest_profile():
    guest = Guest.query.filter_by(user_id=current_user.id).first()
    if request.method == 'POST':
        if not guest:
            guest = Guest(user_id=current_user.id,
                          name=request.form.get('name',''),
                          email=current_user.email)
            db.session.add(guest)
        guest.name    = request.form.get('name', guest.name)
        guest.phone   = request.form.get('phone', guest.phone)
        guest.address = request.form.get('address', guest.address)
        db.session.commit()
        flash('Profile updated.', 'success')
    return render_template('guest_profile.html', guest=guest)

# ─── Admin routes ─────────────────────────────────────────────────────────────

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    total_rooms    = Room.query.count()
    occupied_rooms = Room.query.filter_by(status='occupied').count()
    total_bookings = Booking.query.count()
    total_guests   = Guest.query.count()
    today          = date.today()
    month_start    = today.replace(day=1)
    monthly_rev    = db.session.query(db.func.sum(Booking.total_price)).filter(
        Booking.created_at >= month_start,
        Booking.status.in_(['confirmed', 'checked_out'])
    ).scalar() or 0
    recent_bookings= Booking.query.order_by(Booking.created_at.desc()).limit(5).all()
    occupancy_rate = round((occupied_rooms / total_rooms * 100) if total_rooms else 0, 1)
    room_stats = {
        'available':   Room.query.filter_by(status='available').count(),
        'occupied':    occupied_rooms,
        'maintenance': Room.query.filter_by(status='maintenance').count(),
    }
    return render_template('admin_dashboard.html',
        total_rooms=total_rooms, occupied_rooms=occupied_rooms,
        total_bookings=total_bookings, total_guests=total_guests,
        monthly_rev=monthly_rev, recent_bookings=recent_bookings,
        occupancy_rate=occupancy_rate, room_stats=room_stats)

@app.route('/admin/rooms', methods=['GET', 'POST'])
@admin_required
def admin_rooms():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            room = Room(
                room_number=request.form['room_number'],
                room_type=request.form['room_type'],
                capacity=int(request.form['capacity']),
                price_per_night=float(request.form['price_per_night']),
                status=request.form.get('status', 'available'),
                description=request.form.get('description', ''),
                amenities=request.form.get('amenities', ''),
                image_url=request.form.get('image_url', '')
            )
            db.session.add(room)
            db.session.commit()
            flash('Room added.', 'success')
        elif action == 'edit':
            room = Room.query.get_or_404(int(request.form['room_id']))
            room.room_number    = request.form['room_number']
            room.room_type      = request.form['room_type']
            room.capacity       = int(request.form['capacity'])
            room.price_per_night= float(request.form['price_per_night'])
            room.status         = request.form['status']
            room.description    = request.form.get('description', '')
            room.amenities      = request.form.get('amenities', '')
            room.image_url      = request.form.get('image_url', '')
            db.session.commit()
            flash('Room updated.', 'success')
        elif action == 'delete':
            room = Room.query.get_or_404(int(request.form['room_id']))
            db.session.delete(room)
            db.session.commit()
            flash('Room deleted.', 'warning')
        return redirect(url_for('admin_rooms'))
    all_rooms = Room.query.order_by(Room.room_number).all()
    return render_template('admin_rooms.html', rooms=all_rooms)

@app.route('/admin/bookings')
@admin_required
def admin_bookings():
    status   = request.args.get('status', '')
    query    = Booking.query
    if status:
        query = query.filter_by(status=status)
    bookings = query.order_by(Booking.created_at.desc()).all()
    return render_template('admin_bookings.html', bookings=bookings, selected_status=status)

@app.route('/admin/booking/update/<int:booking_id>', methods=['POST'])
@admin_required
def update_booking_status(booking_id):
    booking    = Booking.query.get_or_404(booking_id)
    new_status = request.form.get('status')
    if new_status in ('confirmed', 'pending', 'cancelled', 'checked_out'):
        booking.status = new_status
        if new_status == 'checked_out':
            booking.room.status = 'available'
        elif new_status == 'cancelled':
            booking.room.status = 'available'
        db.session.commit()
        flash(f'Booking #{booking_id} updated to {new_status}.', 'success')
    return redirect(url_for('admin_bookings'))

@app.route('/admin/guests')
@admin_required
def admin_guests():
    guests = Guest.query.order_by(Guest.created_at.desc()).all()
    return render_template('admin_guests.html', guests=guests)

@app.route('/admin/revenue')
@admin_required
def admin_revenue():
    today       = date.today()
    month_start = today.replace(day=1)
    monthly = db.session.query(db.func.sum(Booking.total_price)).filter(
        Booking.created_at >= month_start,
        Booking.status.in_(['confirmed', 'checked_out'])
    ).scalar() or 0
    total = db.session.query(db.func.sum(Booking.total_price)).filter(
        Booking.status.in_(['confirmed', 'checked_out'])
    ).scalar() or 0
    bookings = Booking.query.filter(
        Booking.status.in_(['confirmed', 'checked_out'])
    ).order_by(Booking.created_at.desc()).all()
    return render_template('admin_revenue.html',
        monthly_rev=monthly, total_rev=total, bookings=bookings)

# ─── Seed & run ───────────────────────────────────────────────────────────────

def seed_data():
    if User.query.first():
        return
    admin = User(username='admin', email='admin@hotel.com',
                 password=generate_password_hash('admin123'), is_admin=True)
    db.session.add(admin)
    room_data = [
        ('101', 'Standard',  2, 2500,  'Cozy room with garden view',  'WiFi, AC, TV'),
        ('201', 'Deluxe',    2, 4500,  'Spacious room with city view', 'WiFi, AC, TV, Minibar'),
        ('301', 'Suite',     4, 8500,  'Luxury suite with sea view',   'WiFi, AC, TV, Minibar, Jacuzzi'),
        ('102', 'Standard',  2, 2500,  'Comfortable and modern',       'WiFi, AC, TV'),
        ('202', 'Deluxe',    3, 5000,  'Premium room with balcony',    'WiFi, AC, TV, Minibar'),
        ('302', 'Suite',     4, 9500,  'Presidential suite',           'WiFi, AC, TV, Minibar, Jacuzzi, Butler'),
    ]
    for rn, rt, cap, price, desc, amenities in room_data:
        db.session.add(Room(room_number=rn, room_type=rt, capacity=cap,
                            price_per_night=price, description=desc, amenities=amenities))
    db.session.commit()
    print("✅ Seed data added. Admin: admin / admin123")

with app.app_context():
    db.create_all()
    seed_data()

if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 5002))  # change default port for each
    app.run(debug=False, host='0.0.0.0', port=port)

