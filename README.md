# Secure Online Auction System

Premium Flask + Bootstrap 5 auction platform with buyer, seller, and admin interfaces.

## Folder Structure

```text
Secure ONline Auction System/
  app/
    static/css/style.css
    static/js/app.js
    templates/
      auth/
      auction/
      buyer/
      seller/
      admin/
      profile/
    __init__.py
    extensions.py
    forms.py
    models.py
    routes.py
    security.py
    sockets.py
  config.py
  requirements.txt
  schema.sql
  seed.py
  run.py
  .env.example
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python seed.py
python run.py
```

For MySQL, create the database with `schema.sql`, then set `DATABASE_URL` in `.env`.

## Demo Logins

- Admin: `admin@securebid.local` / `admin123`
- Seller: `seller@securebid.local` / `seller123`
- Buyer: `buyer@securebid.local` / `buyer123`

## Authentication Features

- Register, login, logout
- Buyer/seller/admin role authorization
- Email verification with signed expiring links
- Password reset with signed one-hour links
- Bcrypt password hashing
- CSRF protection through Flask-WTF
- Secure session cookie settings
- Basic in-memory rate limiting on sensitive auth routes
- Encrypted profile phone/address fields

## Included Pages

Landing, login, register, buyer dashboard, seller dashboard, admin dashboard, auction listing, auction details, create auction, edit auction, profile, notifications, live bidding UI, animated countdowns, glass cards, toasts, modals-ready visual system, and responsive premium styling.

## Auction Features

- Create, edit, and delete seller/admin auctions
- Upload product images into `app/static/uploads`
- Optional external image URL fallback
- Draft, pending, live, and ended status states
- Automatic start/end lifecycle checks on requests
- Automatic winner selection from highest bid when an auction ends
- Winner/seller notifications on auction close
- Form and SocketIO bid blocking when auctions are not live

## Bidding Engine

- Atomic bid placement through `app/bidding.py`
- Current highest bid stored on the auction row
- Minimum increment validation via `MIN_BID_INCREMENT`
- Seller self-bidding rejection
- Expired and non-live auction rejection
- Spam bid prevention via `SPAM_BID_LIMIT` and `SPAM_BID_WINDOW_SECONDS`
- Row locking with `SELECT ... FOR UPDATE` on databases that support it
- Shared validation for normal form bids and SocketIO live bids

## Flask-SocketIO Features

- Auction rooms for live bid broadcasts
- User-specific rooms for instant outbid alerts
- Server-clock countdown synchronization on auction detail pages
- Realtime current bid and minimum-next-bid updates
- SocketIO bidding reuses the same atomic bidding engine as form bids

## Security Features

- AES/Fernet encryption helper for sensitive profile fields
- SHA-256 integrity hashes for bids, reserve prices, audit logs, and IP metadata
- CSRF protection on forms through Flask-WTF
- SQL injection protection through SQLAlchemy parameterized queries
- XSS hardening with Jinja autoescape, text cleanup, suspicious payload logging, and CSP headers
- Secure uploads with extension allow-list, secure filenames, size limits, and image signature checks
- Audit logging for important business actions
- Suspicious activity detection for failed login bursts, rate limits, unsafe uploads, self-bids, spam bids, expired bids, and XSS-like payloads
- Admin dashboard security-event stream

## Admin Features

- Admin dashboard with users, auctions, bids, volume, and email counts
- User management with role, active/blocked, and email verification controls
- Manual in-app and email notifications to users
- Auction monitoring with status filters and publish/end/cancel actions
- Full audit log, security-event log, and email-delivery log pages
- Email notifications for verification, password reset, new bids, outbid alerts, and auction winners
- SMTP-ready email helper with console fallback for development
