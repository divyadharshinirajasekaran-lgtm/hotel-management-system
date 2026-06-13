from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id           = db.Column(db.Integer, primary_key=True)
    username     = db.Column(db.String(80), unique=True, nullable=False)
    email        = db.Column(db.String(120), unique=True, nullable=False)
    password     = db.Column(db.String(256), nullable=False)
    is_admin     = db.Column(db.Boolean, default=False)
    is_locked    = db.Column(db.Boolean, default=False)
    fail_count   = db.Column(db.Integer, default=0)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
    bookings     = db.relationship('Booking', backref='user', lazy=True)

class Room(db.Model):
    __tablename__ = 'rooms'
    id             = db.Column(db.Integer, primary_key=True)
    room_number    = db.Column(db.String(10), unique=True, nullable=False)
    room_type      = db.Column(db.String(50), nullable=False)   # Standard, Deluxe, Suite
    capacity       = db.Column(db.Integer, nullable=False)
    price_per_night= db.Column(db.Float, nullable=False)
    status         = db.Column(db.String(20), default='available')  # available, occupied, maintenance
    description    = db.Column(db.Text)
    amenities      = db.Column(db.String(500))
    image_url      = db.Column(db.String(300))
    created_at     = db.Column(db.DateTime, default=datetime.utcnow)
    bookings       = db.relationship('Booking', backref='room', lazy=True)

class Guest(db.Model):
    __tablename__ = 'guests'
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    name       = db.Column(db.String(120), nullable=False)
    email      = db.Column(db.String(120), unique=True, nullable=False)
    phone      = db.Column(db.String(20))
    address    = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    bookings   = db.relationship('Booking', backref='guest', lazy=True)

class Booking(db.Model):
    __tablename__ = 'bookings'
    id          = db.Column(db.Integer, primary_key=True)
    user_id     = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    room_id     = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=False)
    guest_id    = db.Column(db.Integer, db.ForeignKey('guests.id'), nullable=True)
    check_in    = db.Column(db.Date, nullable=False)
    check_out   = db.Column(db.Date, nullable=False)
    total_price = db.Column(db.Float, nullable=False)
    status      = db.Column(db.String(20), default='pending')   # pending, confirmed, cancelled, checked_out
    guests_count= db.Column(db.Integer, default=1)
    special_req = db.Column(db.Text)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def nights(self):
        return (self.check_out - self.check_in).days
 
