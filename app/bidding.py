from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from flask import current_app
from sqlalchemy.exc import SQLAlchemyError
from .emailer import send_email_notification
from .extensions import db
from .models import Auction, AuditLog, Bid, Notification
from .security import sha256_text
from .security_monitor import log_security_event


class BidRejected(Exception):
    def __init__(self, message, category=None, severity="medium", metadata=""):
        super().__init__(message)
        self.category = category
        self.severity = severity
        self.metadata = metadata


@dataclass
class BidResult:
    auction: Auction
    bid: Bid
    minimum_next_bid: Decimal
    previous_bidder_id: int | None = None
    previous_bidder_name: str | None = None


def money_decimal(value):
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise BidRejected("Enter a valid bid amount.")


def bid_increment():
    return money_decimal(current_app.config["MIN_BID_INCREMENT"])


def minimum_next_bid(auction):
    return money_decimal(auction.current_price) + bid_increment()


def _recent_bid_count(auction_id, bidder_id):
    cutoff = datetime.utcnow() - timedelta(seconds=current_app.config["SPAM_BID_WINDOW_SECONDS"])
    return Bid.query.filter(
        Bid.auction_id == auction_id,
        Bid.bidder_id == bidder_id,
        Bid.created_at >= cutoff,
    ).count()


def _audit_bid(user_id, auction_id, amount):
    raw = f"{user_id}:bid_created:auction:{auction_id}:{amount}:{datetime.utcnow().isoformat()}"
    db.session.add(AuditLog(actor_id=user_id, action="bid_created", entity="auction", entity_id=auction_id, integrity_hash=sha256_text(raw)))


def _reject(category, message, severity="medium", metadata=""):
    raise BidRejected(message, category, severity, metadata)


def place_bid_atomic(auction_id, bidder, amount, ip_address="unknown"):
    amount = money_decimal(amount)
    if amount <= 0:
        raise BidRejected("Bid amount must be greater than zero.")

    try:
        with db.session.begin_nested():
            auction = (
                db.session.query(Auction)
                .filter(Auction.id == auction_id)
                .with_for_update()
                .one_or_none()
            )
            if not auction:
                raise BidRejected("Auction not found.")

            now_utc = datetime.utcnow()
            if auction.seller_id == bidder.id:
                _reject("self_bid", "Sellers cannot bid on their own auction.", "high", auction.id)
            if auction.status != "live" or (auction.starts_at and auction.starts_at > now_utc):
                _reject("closed_auction_bid", "This auction is not open for bidding.", "medium", auction.id)
            if auction.ends_at <= now_utc:
                auction.status = "ended"
                auction.ended_at = now_utc
                _reject("expired_auction_bid", "This auction has expired.", "high", auction.id)

            if _recent_bid_count(auction.id, bidder.id) >= current_app.config["SPAM_BID_LIMIT"]:
                _reject("spam_bid", "Too many bids too quickly. Please slow down.", "high", auction.id)

            required = minimum_next_bid(auction)
            if amount < required:
                _reject("invalid_bid_increment", f"Minimum bid is ${required}.", "medium", f"{auction.id}:{amount}")

            previous_bid = Bid.query.filter_by(auction_id=auction.id).order_by(Bid.amount.desc(), Bid.created_at.asc()).first()
            previous_bidder_id = previous_bid.bidder_id if previous_bid else None
            previous_bidder_name = previous_bid.bidder.name if previous_bid else None
            bid = Bid(
                auction_id=auction.id,
                bidder_id=bidder.id,
                amount=amount,
                amount_hash=Bid.hash_amount(amount),
                ip_hash=sha256_text(ip_address or "unknown"),
            )
            auction.current_price = amount
            db.session.add(bid)
            db.session.add(Notification(user_id=auction.seller_id, title="New bid received", message=f"{bidder.name} bid ${amount} on {auction.title}."))
            if previous_bidder_id and previous_bidder_id != bidder.id:
                db.session.add(Notification(user_id=previous_bidder_id, title="You were outbid", message=f"{bidder.name} outbid you on {auction.title} with ${amount}."))
                send_email_notification(previous_bid.bidder.email, "You were outbid on SecureBid", f"{bidder.name} outbid you on {auction.title} with ${amount}. Minimum next bid is ${amount + bid_increment()}.")
            send_email_notification(auction.seller.email, "New bid received on SecureBid", f"{bidder.name} bid ${amount} on {auction.title}.")
            _audit_bid(bidder.id, auction.id, amount)

        db.session.commit()
        return BidResult(auction=auction, bid=bid, minimum_next_bid=minimum_next_bid(auction), previous_bidder_id=previous_bidder_id, previous_bidder_name=previous_bidder_name)
    except BidRejected as exc:
        db.session.rollback()
        if exc.category:
            log_security_event(exc.category, str(exc), exc.severity, exc.metadata)
            db.session.commit()
        raise
    except SQLAlchemyError as exc:
        db.session.rollback()
        raise BidRejected("Bid could not be placed safely. Please try again.") from exc
