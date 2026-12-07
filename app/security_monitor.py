from datetime import datetime, timedelta
from flask import request
from flask_login import current_user
from .extensions import db
from .models import SecurityEvent
from .security import sha256_text


def current_ip_hash():
    return sha256_text(request.remote_addr or "unknown")


def log_security_event(category, message, severity="medium", metadata=""):
    user_id = current_user.id if current_user.is_authenticated else None
    event = SecurityEvent(
        user_id=user_id,
        ip_hash=current_ip_hash(),
        category=category,
        severity=severity,
        message=message[:255],
        metadata_hash=sha256_text(str(metadata)) if metadata else None,
    )
    db.session.add(event)
    return event


def suspicious_event_count(category, seconds=300):
    cutoff = datetime.utcnow() - timedelta(seconds=seconds)
    return SecurityEvent.query.filter(
        SecurityEvent.ip_hash == current_ip_hash(),
        SecurityEvent.category == category,
        SecurityEvent.created_at >= cutoff,
    ).count()
