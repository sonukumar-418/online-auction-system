import smtplib
from email.message import EmailMessage
from flask import current_app
from .extensions import db
from .models import EmailLog


def send_email_notification(recipient, subject, body):
    log = EmailLog(recipient=recipient, subject=subject, status="queued")
    db.session.add(log)
    config = current_app.config

    if not config["MAIL_SERVER"]:
        log.status = "console"
        print(f"\n--- SecureBid email ---\nTo: {recipient}\nSubject: {subject}\n{body}\n--- end email ---\n")
        return log

    message = EmailMessage()
    message["From"] = config["MAIL_DEFAULT_SENDER"]
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(config["MAIL_SERVER"], config["MAIL_PORT"]) as smtp:
            if config["MAIL_USE_TLS"]:
                smtp.starttls()
            if config["MAIL_USERNAME"]:
                smtp.login(config["MAIL_USERNAME"], config["MAIL_PASSWORD"])
            smtp.send_message(message)
        log.status = "sent"
    except Exception as exc:
        log.status = "failed"
        log.error = str(exc)[:255]
    return log
