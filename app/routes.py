import os
from datetime import datetime, timedelta
from functools import wraps
from time import time
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired
from sqlalchemy import or_
from werkzeug.utils import secure_filename
from .bidding import BidRejected, minimum_next_bid, place_bid_atomic
from .emailer import send_email_notification
from .extensions import db
from .forms import AuctionForm, LoginForm, PasswordResetForm, PasswordResetRequestForm, ProfileForm, RegisterForm
from .models import Auction, AuditLog, Bid, EmailLog, Notification, SecurityEvent, User
from .security import clean_user_text, decrypt_text, encrypt_text, looks_like_xss, make_token, read_token, sha256_text, valid_image_signature
from .security_monitor import log_security_event, suspicious_event_count

main_bp = Blueprint("main", __name__)
auth_bp = Blueprint("auth", __name__, url_prefix="/auth")
auction_bp = Blueprint("auction", __name__, url_prefix="/auctions")
buyer_bp = Blueprint("buyer", __name__, url_prefix="/buyer")
seller_bp = Blueprint("seller", __name__, url_prefix="/seller")
admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
profile_bp = Blueprint("profile", __name__, url_prefix="/profile")
RATE_BUCKETS = {}
DEFAULT_AUCTION_IMAGE = "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?auto=format&fit=crop&w=1200&q=80"


def rate_limit(limit=5, window=60):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            key = f"{request.remote_addr or 'unknown'}:{request.endpoint}"
            now_ts = time()
            hits = [hit for hit in RATE_BUCKETS.get(key, []) if now_ts - hit < window]
            if len(hits) >= limit:
                log_security_event("rate_limit", f"Rate limit exceeded on {request.endpoint}", "high")
                db.session.commit()
                flash("Too many attempts. Please wait a moment and try again.", "warning")
                return redirect(request.referrer or url_for("main.index"))
            hits.append(now_ts)
            RATE_BUCKETS[key] = hits
            return view(*args, **kwargs)
        return wrapped
    return decorator


def role_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in roles:
                flash("You do not have permission to access that area.", "warning")
                return redirect(url_for("main.index"))
            return view(*args, **kwargs)
        return wrapped
    return decorator


def audit(action, entity=None, entity_id=None):
    actor_id = current_user.id if current_user.is_authenticated else None
    raw = f"{actor_id}:{action}:{entity}:{entity_id}:{datetime.utcnow().isoformat()}"
    db.session.add(AuditLog(actor_id=actor_id, action=action, entity=entity, entity_id=entity_id, integrity_hash=sha256_text(raw)))


def allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]


def save_product_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_image(file_storage.filename):
        log_security_event("upload_rejected", "Rejected upload with invalid extension", "medium", file_storage.filename)
        db.session.commit()
        flash("Unsupported image type. Use JPG, PNG, WEBP, or GIF.", "warning")
        return None
    if not valid_image_signature(file_storage):
        log_security_event("upload_rejected", "Rejected upload with invalid image signature", "high", file_storage.filename)
        db.session.commit()
        flash("Uploaded file does not look like a valid image.", "danger")
        return None
    upload_folder = os.path.join(current_app.root_path, "static", "uploads")
    os.makedirs(upload_folder, exist_ok=True)
    safe_name = secure_filename(file_storage.filename)
    filename = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}_{safe_name}"
    file_storage.save(os.path.join(upload_folder, filename))
    return filename


def safe_image_url(url):
    if not url:
        return DEFAULT_AUCTION_IMAGE
    if url.startswith("https://"):
        return url[:255]
    log_security_event("unsafe_image_url", "Rejected non-HTTPS product image URL", "medium", url)
    flash("External product image URLs must start with https://.", "warning")
    return DEFAULT_AUCTION_IMAGE


def set_auction_schedule_status(item, commit=False):
    if item.status == "draft":
        return False
    now_utc = datetime.utcnow()
    changed = False
    if item.ends_at <= now_utc and item.status != "ended":
        winning_bid = Bid.query.filter_by(auction_id=item.id).order_by(Bid.amount.desc(), Bid.created_at.asc()).first()
        item.status = "ended"
        item.ended_at = now_utc
        item.winner_id = winning_bid.bidder_id if winning_bid else None
        changed = True
        if winning_bid:
            db.session.add(Notification(user_id=winning_bid.bidder_id, title="Auction won", message=f"You won {item.title} with a bid of ${winning_bid.amount}."))
            db.session.add(Notification(user_id=item.seller_id, title="Auction ended", message=f"{item.title} ended. Winner: {winning_bid.bidder.name}."))
            send_email_notification(winning_bid.bidder.email, "You won a SecureBid auction", f"You won {item.title} with a bid of ${winning_bid.amount}.")
            send_email_notification(item.seller.email, "Your SecureBid auction ended", f"{item.title} ended. Winner: {winning_bid.bidder.name}.")
    elif item.starts_at and item.starts_at > now_utc and item.status != "pending":
        item.status = "pending"
        changed = True
    elif (not item.starts_at or item.starts_at <= now_utc) and item.ends_at > now_utc and item.status != "live":
        item.status = "live"
        changed = True
    if changed:
        audit("auction_status_updated", "auction", item.id)
        if commit:
            db.session.commit()
    return changed


def sync_auction_statuses():
    candidates = Auction.query.filter(Auction.status.in_(["pending", "live", "scheduled"])).all()
    changed = False
    for item in candidates:
        changed = set_auction_schedule_status(item) or changed
    if changed:
        db.session.commit()


@main_bp.before_app_request
def refresh_auction_lifecycle():
    if request.endpoint != "static":
        sync_auction_statuses()


@main_bp.route("/")
def index():
    featured = Auction.query.filter_by(status="live").order_by(Auction.created_at.desc()).limit(3).all()
    return render_template("index.html", featured=featured)


@auth_bp.route("/login", methods=["GET", "POST"])
@rate_limit(limit=8, window=300)
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        if user and user.check_password(form.password.data):
            if not user.email_verified:
                flash("Please verify your email before signing in.", "warning")
                return redirect(url_for("auth.verification_sent", email=user.email))
            user.last_login_at = datetime.utcnow()
            db.session.commit()
            login_user(user)
            flash("Welcome back. Secure session started.", "success")
            if user.role == "admin":
                return redirect(url_for("admin.dashboard"))
            if user.role == "seller":
                return redirect(url_for("seller.dashboard"))
            return redirect(url_for("buyer.dashboard"))
        log_security_event("failed_login", "Invalid email or password submitted", "medium", form.email.data)
        if suspicious_event_count("failed_login", seconds=300) >= 5:
            log_security_event("suspicious_activity", "Multiple failed login attempts from same IP", "high")
        db.session.commit()
        flash("Invalid email or password.", "danger")
    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
@rate_limit(limit=5, window=300)
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        if looks_like_xss(form.name.data):
            log_security_event("xss_attempt", "Possible XSS payload in registration name", "high", form.name.data)
            db.session.commit()
            flash("Please remove unsafe characters from your name.", "danger")
            return redirect(url_for("auth.register"))
        if User.query.filter_by(email=form.email.data.lower()).first():
            flash("That email is already registered.", "warning")
            return redirect(url_for("auth.register"))
        user = User(name=clean_user_text(form.name.data, 120), email=form.email.data.lower(), role=form.role.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Account created. Verify your email to activate login.", "success")
        return redirect(url_for("auth.verification_sent", email=user.email))
    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/verify-sent")
def verification_sent():
    email = request.args.get("email", "")
    token = make_token(email, "email-verify") if email else ""
    verify_url = url_for("auth.verify_email", token=token, _external=True) if token else ""
    if email and verify_url:
        send_email_notification(email, "Verify your SecureBid account", f"Use this link to verify your account:\n{verify_url}")
        db.session.commit()
    return render_template("auth/verify_sent.html", email=email, verify_url=verify_url)


@auth_bp.route("/verify/<token>")
@rate_limit(limit=10, window=300)
def verify_email(token):
    try:
        email = read_token(token, "email-verify", max_age=86400)
    except SignatureExpired:
        flash("Verification link expired. Request a new one.", "warning")
        return redirect(url_for("auth.resend_verification"))
    except BadSignature:
        flash("Invalid verification link.", "danger")
        return redirect(url_for("auth.login"))
    user = User.query.filter_by(email=email.lower()).first_or_404()
    user.email_verified = True
    user.email_verified_at = datetime.utcnow()
    audit("email_verified", "user", user.id)
    db.session.commit()
    flash("Email verified. You can now sign in.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/resend-verification", methods=["GET", "POST"])
@rate_limit(limit=3, window=300)
def resend_verification():
    form = PasswordResetRequestForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        if user and not user.email_verified:
            flash("A fresh verification link is ready below.", "info")
            return redirect(url_for("auth.verification_sent", email=user.email))
        flash("If that account needs verification, a link has been prepared.", "info")
        return redirect(url_for("auth.login"))
    return render_template("auth/resend_verification.html", form=form)


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
@rate_limit(limit=4, window=300)
def forgot_password():
    form = PasswordResetRequestForm()
    reset_url = None
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        if user:
            token = make_token(user.email, "password-reset")
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            send_email_notification(user.email, "Reset your SecureBid password", f"Use this one-hour link to reset your password:\n{reset_url}")
            db.session.commit()
        flash("If an account exists, a password reset link has been prepared.", "info")
    return render_template("auth/forgot_password.html", form=form, reset_url=reset_url)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
@rate_limit(limit=6, window=300)
def reset_password(token):
    try:
        email = read_token(token, "password-reset", max_age=3600)
    except SignatureExpired:
        flash("Password reset link expired.", "warning")
        return redirect(url_for("auth.forgot_password"))
    except BadSignature:
        flash("Invalid password reset link.", "danger")
        return redirect(url_for("auth.forgot_password"))
    user = User.query.filter_by(email=email.lower()).first_or_404()
    form = PasswordResetForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        user.password_changed_at = datetime.utcnow()
        user.email_verified = True
        audit("password_reset", "user", user.id)
        db.session.commit()
        flash("Password reset successful. Please sign in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/reset_password.html", form=form)


@auction_bp.route("/")
def list_auctions():
    category = request.args.get("category", "")
    q = request.args.get("q", "")
    query = Auction.query.filter(Auction.status != "draft")
    if category:
        query = query.filter_by(category=category)
    if q:
        query = query.filter(Auction.title.ilike(f"%{q}%"))
    auctions = query.order_by(Auction.ends_at.asc()).all()
    return render_template("auction/list.html", auctions=auctions, category=category, q=q)


@auction_bp.route("/<int:auction_id>", methods=["GET", "POST"])
def detail(auction_id):
    item = Auction.query.get_or_404(auction_id)
    set_auction_schedule_status(item, commit=True)
    if request.method == "POST":
        if not current_user.is_authenticated:
            flash("Please sign in to place a bid.", "warning")
            return redirect(url_for("auth.login"))
        try:
            result = place_bid_atomic(item.id, current_user, request.form.get("amount"), request.remote_addr)
            flash(f"Bid placed securely. New highest bid is ${result.bid.amount}.", "success")
        except BidRejected as exc:
            flash(str(exc), "danger")
        return redirect(url_for("auction.detail", auction_id=item.id))
    next_bid = minimum_next_bid(item) if item.status == "live" else None
    return render_template("auction/detail.html", item=item, bids=item.bids[-8:], next_bid=next_bid)


@seller_bp.route("/dashboard")
@login_required
@role_required("seller", "admin")
def dashboard():
    my_auctions = Auction.query.filter_by(seller_id=current_user.id).order_by(Auction.created_at.desc()).all()
    total_bids = sum(len(a.bids) for a in my_auctions)
    return render_template("seller/dashboard.html", auctions=my_auctions, total_bids=total_bids)


@seller_bp.route("/auctions/create", methods=["GET", "POST"])
@login_required
@role_required("seller", "admin")
def create_auction():
    form = AuctionForm()
    if form.validate_on_submit():
        starts_at = datetime.strptime(form.starts_at.data, "%Y-%m-%dT%H:%M")
        ends_at = datetime.strptime(form.ends_at.data, "%Y-%m-%dT%H:%M")
        if ends_at <= starts_at:
            flash("End time must be after start time.", "warning")
            return render_template("auction/form.html", form=form, mode="Create")
        image_filename = save_product_image(form.image_file.data)
        if form.image_file.data and form.image_file.data.filename and not image_filename:
            return render_template("auction/form.html", form=form, mode="Create")
        if looks_like_xss(form.title.data) or looks_like_xss(form.description.data):
            log_security_event("xss_attempt", "Possible XSS payload in auction create form", "high", f"{form.title.data}:{form.description.data}")
        item = Auction(
            title=clean_user_text(form.title.data, 180),
            category=form.category.data,
            description=clean_user_text(form.description.data, 5000),
            image_url=safe_image_url(form.image_url.data),
            image_filename=image_filename,
            starting_price=form.starting_price.data,
            current_price=form.starting_price.data,
            starts_at=starts_at,
            ends_at=ends_at,
            status="draft" if form.status.data == "draft" else "scheduled",
            seller_id=current_user.id,
        )
        item.set_reserve_price(form.reserve_price.data)
        db.session.add(item)
        db.session.flush()
        set_auction_schedule_status(item)
        audit("auction_created", "auction", item.id)
        db.session.commit()
        flash("Auction saved and schedule automation is active.", "success")
        return redirect(url_for("auction.detail", auction_id=item.id))
    return render_template("auction/form.html", form=form, mode="Create")


@seller_bp.route("/auctions/<int:auction_id>/edit", methods=["GET", "POST"])
@login_required
@role_required("seller", "admin")
def edit_auction(auction_id):
    item = Auction.query.get_or_404(auction_id)
    if current_user.role != "admin" and item.seller_id != current_user.id:
        flash("Only the seller can edit this auction.", "warning")
        return redirect(url_for("seller.dashboard"))
    form = AuctionForm(obj=item)
    if request.method == "GET":
        form.starts_at.data = item.starts_at.strftime("%Y-%m-%dT%H:%M") if item.starts_at else datetime.utcnow().strftime("%Y-%m-%dT%H:%M")
        form.ends_at.data = item.ends_at.strftime("%Y-%m-%dT%H:%M")
        form.status.data = "draft" if item.status == "draft" else "scheduled"
    if form.validate_on_submit():
        starts_at = datetime.strptime(form.starts_at.data, "%Y-%m-%dT%H:%M")
        ends_at = datetime.strptime(form.ends_at.data, "%Y-%m-%dT%H:%M")
        if ends_at <= starts_at:
            flash("End time must be after start time.", "warning")
            return render_template("auction/form.html", form=form, mode="Edit", item=item)
        image_filename = save_product_image(form.image_file.data)
        if form.image_file.data and form.image_file.data.filename and not image_filename:
            return render_template("auction/form.html", form=form, mode="Edit", item=item)
        if looks_like_xss(form.title.data) or looks_like_xss(form.description.data):
            log_security_event("xss_attempt", "Possible XSS payload in auction edit form", "high", f"{form.title.data}:{form.description.data}")
        item.title = clean_user_text(form.title.data, 180)
        item.category = form.category.data
        item.description = clean_user_text(form.description.data, 5000)
        item.image_url = safe_image_url(form.image_url.data) if form.image_url.data else item.image_url or DEFAULT_AUCTION_IMAGE
        if image_filename:
            item.image_filename = image_filename
        item.starting_price = form.starting_price.data
        item.starts_at = starts_at
        item.ends_at = ends_at
        item.status = "draft" if form.status.data == "draft" else "scheduled"
        item.ended_at = None
        item.winner_id = None
        item.set_reserve_price(form.reserve_price.data)
        set_auction_schedule_status(item)
        audit("auction_updated", "auction", item.id)
        db.session.commit()
        flash("Auction updated.", "success")
        return redirect(url_for("auction.detail", auction_id=item.id))
    return render_template("auction/form.html", form=form, mode="Edit", item=item)


@seller_bp.route("/auctions/<int:auction_id>/delete", methods=["POST"])
@login_required
@role_required("seller", "admin")
def delete_auction(auction_id):
    item = Auction.query.get_or_404(auction_id)
    if current_user.role != "admin" and item.seller_id != current_user.id:
        flash("Only the seller can delete this auction.", "warning")
        return redirect(url_for("seller.dashboard"))
    if item.status == "live" and item.bids:
        flash("Live auctions with bids cannot be deleted. Let them end automatically.", "warning")
        return redirect(url_for("auction.detail", auction_id=item.id))
    audit("auction_deleted", "auction", item.id)
    db.session.delete(item)
    db.session.commit()
    flash("Auction deleted.", "info")
    return redirect(url_for("seller.dashboard"))


@buyer_bp.route("/dashboard")
@login_required
def dashboard():
    watched = Auction.query.filter_by(status="live").order_by(Auction.ends_at.asc()).limit(6).all()
    my_bids = Bid.query.filter_by(bidder_id=current_user.id).order_by(Bid.created_at.desc()).limit(6).all()
    return render_template("buyer/dashboard.html", watched=watched, my_bids=my_bids)


@admin_bp.route("/dashboard")
@login_required
@role_required("admin")
def dashboard():
    stats = {
        "users": User.query.count(),
        "auctions": Auction.query.count(),
        "bids": Bid.query.count(),
        "volume": db.session.query(db.func.coalesce(db.func.sum(Bid.amount), 0)).scalar(),
        "emails": EmailLog.query.count(),
    }
    users = User.query.order_by(User.created_at.desc()).limit(6).all()
    auctions = Auction.query.order_by(Auction.created_at.desc()).limit(6).all()
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(8).all()
    security_events = SecurityEvent.query.order_by(SecurityEvent.created_at.desc()).limit(8).all()
    email_logs = EmailLog.query.order_by(EmailLog.created_at.desc()).limit(6).all()
    return render_template("admin/dashboard.html", stats=stats, users=users, auctions=auctions, logs=logs, security_events=security_events, email_logs=email_logs)


@admin_bp.route("/users")
@login_required
@role_required("admin")
def users():
    q = request.args.get("q", "")
    role = request.args.get("role", "")
    query = User.query
    if q:
        query = query.filter(or_(User.name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%")))
    if role:
        query = query.filter_by(role=role)
    users = query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=users, q=q, role=role)


@admin_bp.route("/users/<int:user_id>/update", methods=["POST"])
@login_required
@role_required("admin")
def update_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id and request.form.get("is_active_account") != "on":
        flash("You cannot deactivate your own admin account.", "warning")
        return redirect(url_for("admin.users"))
    user.role = request.form.get("role", user.role)
    user.is_active_account = request.form.get("is_active_account") == "on"
    user.email_verified = request.form.get("email_verified") == "on"
    audit("admin_user_updated", "user", user.id)
    db.session.commit()
    flash("User updated.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/notify", methods=["POST"])
@login_required
@role_required("admin")
def notify_user(user_id):
    user = User.query.get_or_404(user_id)
    subject = clean_user_text(request.form.get("subject", "SecureBid notification"), 180)
    message = clean_user_text(request.form.get("message", ""), 1000)
    if not message:
        flash("Notification message is required.", "warning")
        return redirect(url_for("admin.users"))
    db.session.add(Notification(user_id=user.id, title=subject, message=message))
    send_email_notification(user.email, subject, message)
    audit("admin_email_notification_sent", "user", user.id)
    db.session.commit()
    flash("Notification sent.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/auctions")
@login_required
@role_required("admin")
def auctions():
    status = request.args.get("status", "")
    query = Auction.query
    if status:
        query = query.filter_by(status=status)
    auctions = query.order_by(Auction.ends_at.asc()).all()
    return render_template("admin/auctions.html", auctions=auctions, status=status)


@admin_bp.route("/auctions/<int:auction_id>/status", methods=["POST"])
@login_required
@role_required("admin")
def update_auction_status(auction_id):
    item = Auction.query.get_or_404(auction_id)
    action = request.form.get("action")
    if action == "end":
        item.ends_at = datetime.utcnow()
        set_auction_schedule_status(item)
    elif action == "cancel":
        item.status = "cancelled"
    elif action == "publish":
        item.status = "scheduled"
        set_auction_schedule_status(item)
    else:
        flash("Unknown auction action.", "warning")
        return redirect(url_for("admin.auctions"))
    audit(f"admin_auction_{action}", "auction", item.id)
    db.session.commit()
    flash("Auction status updated.", "success")
    return redirect(url_for("admin.auctions"))


@admin_bp.route("/audit-logs")
@login_required
@role_required("admin")
def audit_logs():
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    security_events = SecurityEvent.query.order_by(SecurityEvent.created_at.desc()).limit(100).all()
    email_logs = EmailLog.query.order_by(EmailLog.created_at.desc()).limit(100).all()
    return render_template("admin/audit_logs.html", logs=logs, security_events=security_events, email_logs=email_logs)


@profile_bp.route("/", methods=["GET", "POST"])
@login_required
def profile():
    form = ProfileForm(obj=current_user)
    if request.method == "GET":
        form.phone.data = decrypt_text(current_user.phone_encrypted)
        form.address.data = decrypt_text(current_user.address_encrypted)
    if form.validate_on_submit():
        if looks_like_xss(form.name.data) or looks_like_xss(form.address.data):
            log_security_event("xss_attempt", "Possible XSS payload in profile form", "high")
        current_user.name = clean_user_text(form.name.data, 120)
        current_user.phone_encrypted = encrypt_text(clean_user_text(form.phone.data, 40))
        current_user.address_encrypted = encrypt_text(clean_user_text(form.address.data, 300))
        audit("profile_updated", "user", current_user.id)
        db.session.commit()
        flash("Profile updated with encrypted private fields.", "success")
        return redirect(url_for("profile.profile"))
    notes = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(10).all()
    return render_template("profile/profile.html", form=form, notes=notes)


@main_bp.app_context_processor
def inject_globals():
    unread = 0
    if current_user.is_authenticated:
        unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return {"now": datetime.utcnow(), "unread_notifications": unread, "timedelta": timedelta}
