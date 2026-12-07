from datetime import datetime
from flask import request
from flask_login import current_user
from flask_socketio import emit, join_room
from .bidding import BidRejected, place_bid_atomic
from .models import Auction


def countdown_sync_payload(auction):
    return {
        "auction_id": auction.id,
        "server_now": datetime.utcnow().isoformat(),
        "starts_at": auction.starts_at.isoformat() if auction.starts_at else None,
        "ends_at": auction.ends_at.isoformat(),
        "status": auction.status,
    }


def register_socket_events(socketio):
    @socketio.on("connect")
    def connect():
        if current_user.is_authenticated:
            join_room(f"user_{current_user.id}")

    @socketio.on("join_auction")
    def join_auction(data):
        auction = Auction.query.get(data.get("auction_id"))
        if not auction:
            emit("bid_error", {"message": "Auction room not found."})
            return
        room = f"auction_{auction.id}"
        join_room(room)
        emit("toast", {"title": "Live room joined", "message": "Realtime bid stream connected."})
        emit("countdown_sync", countdown_sync_payload(auction))

    @socketio.on("sync_countdown")
    def sync_countdown(data):
        auction = Auction.query.get(data.get("auction_id"))
        if not auction:
            return
        emit("countdown_sync", countdown_sync_payload(auction))

    @socketio.on("place_bid")
    def place_bid(data):
        if not current_user.is_authenticated:
            emit("bid_error", {"message": "Please sign in before bidding."})
            return
        try:
            result = place_bid_atomic(data.get("auction_id"), current_user, data.get("amount"), request.remote_addr)
        except BidRejected as exc:
            emit("bid_error", {"message": str(exc)})
            return
        payload = {
            "auction_id": result.auction.id,
            "amount": str(result.bid.amount),
            "bidder": current_user.name,
            "bidder_id": current_user.id,
            "minimum_next_bid": str(result.minimum_next_bid),
            "server_now": datetime.utcnow().isoformat(),
            "ends_at": result.auction.ends_at.isoformat(),
        }
        emit("bid_update", payload, room=f"auction_{result.auction.id}")
        if result.previous_bidder_id and result.previous_bidder_id != current_user.id:
            emit("outbid_alert", {
                "auction_id": result.auction.id,
                "title": result.auction.title,
                "amount": str(result.bid.amount),
                "bidder": current_user.name,
                "minimum_next_bid": str(result.minimum_next_bid),
            }, room=f"user_{result.previous_bidder_id}")
