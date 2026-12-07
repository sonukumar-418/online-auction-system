from datetime import datetime, timedelta
from app import create_app
from app.extensions import db
from app.models import Auction, User

app = create_app()

with app.app_context():
    if not User.query.filter_by(email="admin@securebid.local").first():
        admin = User(name="System Admin", email="admin@securebid.local", role="admin", email_verified=True)
        admin.set_password("admin123")
        seller = User(name="Premium Seller", email="seller@securebid.local", role="seller", email_verified=True)
        seller.set_password("seller123")
        buyer = User(name="Demo Buyer", email="buyer@securebid.local", role="buyer", email_verified=True)
        buyer.set_password("buyer123")
        db.session.add_all([admin, seller, buyer])
        db.session.flush()

        lots = [
            ("Rare fintech prototype", "Electronics", "A verified hardware security module prototype with escrow-backed transfer.", 12500),
            ("Luxury chronograph set", "Luxury", "Authenticated watch collection with full provenance and sealed documentation.", 27800),
            ("Signed digital art vault", "Art", "Limited edition digital art bundle with creator verification and audit trail.", 8600),
        ]
        for title, category, description, price in lots:
            item = Auction(
                title=title,
                category=category,
                description=description,
                starting_price=price,
                current_price=price,
                ends_at=datetime.utcnow() + timedelta(days=3),
                seller_id=seller.id,
            )
            item.set_reserve_price(price * 1.2)
            db.session.add(item)
        db.session.commit()
        print("Seeded demo users and auctions.")
    else:
        print("Seed data already exists.")
