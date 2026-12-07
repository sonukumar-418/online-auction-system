from datetime import datetime
from flask_login import UserMixin
from .extensions import bcrypt, db
from .security import sha256_text


class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="buyer", index=True)
    phone_encrypted = db.Column(db.Text)
    address_encrypted = db.Column(db.Text)
    reputation = db.Column(db.Float, default=5.0)
    is_active_account = db.Column(db.Boolean, default=True)
    email_verified = db.Column(db.Boolean, default=False)
    email_verified_at = db.Column(db.DateTime)
    password_changed_at = db.Column(db.DateTime)
    last_login_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    auctions = db.relationship("Auction", foreign_keys="Auction.seller_id", backref="seller", lazy=True)
    bids = db.relationship("Bid", backref="bidder", lazy=True)

    @property
    def is_active(self):
        return self.is_active_account

    def set_password(self, password):
        self.password_hash = bcrypt.generate_password_hash(password).decode("utf-8")

    def check_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)


class Auction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(80), index=True)
    image_url = db.Column(db.String(255), default="https://images.unsplash.com/photo-1516321318423-f06f85e504b3?auto=format&fit=crop&w=1200&q=80")
    image_filename = db.Column(db.String(255))
    starting_price = db.Column(db.Numeric(12, 2), nullable=False)
    current_price = db.Column(db.Numeric(12, 2), nullable=False)
    reserve_price_hash = db.Column(db.String(64))
    status = db.Column(db.String(20), default="live", index=True)
    starts_at = db.Column(db.DateTime, default=datetime.utcnow)
    ends_at = db.Column(db.DateTime, nullable=False, index=True)
    ended_at = db.Column(db.DateTime)
    seller_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    winner_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    bids = db.relationship("Bid", backref="auction", lazy=True, cascade="all, delete-orphan")
    winner = db.relationship("User", foreign_keys=[winner_id])

    def set_reserve_price(self, reserve_price):
        self.reserve_price_hash = sha256_text(str(reserve_price))


class Bid(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    auction_id = db.Column(db.Integer, db.ForeignKey("auction.id"), nullable=False)
    bidder_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    amount_hash = db.Column(db.String(64), nullable=False)
    ip_hash = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    @staticmethod
    def hash_amount(amount):
        return sha256_text(str(amount))


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship("User", backref="notifications")


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    action = db.Column(db.String(120), nullable=False)
    entity = db.Column(db.String(80))
    entity_id = db.Column(db.Integer)
    integrity_hash = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class SecurityEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    ip_hash = db.Column(db.String(64), index=True)
    category = db.Column(db.String(80), nullable=False, index=True)
    severity = db.Column(db.String(20), default="medium", index=True)
    message = db.Column(db.String(255), nullable=False)
    metadata_hash = db.Column(db.String(64))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    user = db.relationship("User", backref="security_events")


class EmailLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    recipient = db.Column(db.String(160), nullable=False, index=True)
    subject = db.Column(db.String(180), nullable=False)
    status = db.Column(db.String(20), default="queued", index=True)
    error = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
