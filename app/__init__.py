from flask import Flask
from sqlalchemy import inspect, text
from .extensions import bcrypt, csrf, db, login_manager, migrate, socketio
from .models import User


def ensure_runtime_columns():
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    if "user" not in tables:
        return
    existing = {column["name"] for column in inspector.get_columns("user")}
    dialect = db.engine.dialect.name
    user_table = "`user`" if dialect == "mysql" else '"user"'
    column_defs = {
        "email_verified": "BOOLEAN DEFAULT 0",
        "email_verified_at": "DATETIME",
        "password_changed_at": "DATETIME",
        "last_login_at": "DATETIME",
    }
    for name, definition in column_defs.items():
        if name not in existing:
            db.session.execute(text(f"ALTER TABLE {user_table} ADD COLUMN {name} {definition}"))
    if "auction" in tables:
        existing = {column["name"] for column in inspector.get_columns("auction")}
        auction_defs = {
            "image_filename": "VARCHAR(255)",
            "ended_at": "DATETIME",
            "winner_id": "INTEGER",
        }
        for name, definition in auction_defs.items():
            if name not in existing:
                db.session.execute(text(f"ALTER TABLE auction ADD COLUMN {name} {definition}"))
    db.session.commit()


def create_app():
    app = Flask(__name__)
    app.config.from_object("config.Config")

    db.init_app(app)
    migrate.init_app(app, db)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*",async_mode="threading")

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    from .routes import main_bp, auth_bp, auction_bp, buyer_bp, seller_bp, admin_bp, profile_bp
    from .sockets import register_socket_events

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(auction_bp)
    app.register_blueprint(buyer_bp)
    app.register_blueprint(seller_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(profile_bp)
    register_socket_events(socketio)

    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "img-src 'self' https: data:; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
            "font-src 'self' https://cdn.jsdelivr.net https://fonts.gstatic.com; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdn.socket.io; "
            "connect-src 'self' ws: wss:;"
        )
        return response

    with app.app_context():
        db.create_all()
        ensure_runtime_columns()

    return app
