CREATE DATABASE IF NOT EXISTS secure_auction CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE secure_auction;

CREATE TABLE user (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(160) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(20) DEFAULT 'buyer',
  phone_encrypted TEXT,
  address_encrypted TEXT,
  reputation FLOAT DEFAULT 5,
  is_active_account BOOLEAN DEFAULT TRUE,
  email_verified BOOLEAN DEFAULT FALSE,
  email_verified_at DATETIME,
  password_changed_at DATETIME,
  last_login_at DATETIME,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX ix_user_email (email),
  INDEX ix_user_role (role)
);

CREATE TABLE auction (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(180) NOT NULL,
  description TEXT NOT NULL,
  category VARCHAR(80),
  image_url VARCHAR(255),
  image_filename VARCHAR(255),
  starting_price DECIMAL(12,2) NOT NULL,
  current_price DECIMAL(12,2) NOT NULL,
  reserve_price_hash VARCHAR(64),
  status VARCHAR(20) DEFAULT 'live',
  starts_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  ends_at DATETIME NOT NULL,
  ended_at DATETIME,
  seller_id INT NOT NULL,
  winner_id INT,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (seller_id) REFERENCES user(id),
  FOREIGN KEY (winner_id) REFERENCES user(id),
  INDEX ix_auction_status (status),
  INDEX ix_auction_ends_at (ends_at)
);

CREATE TABLE bid (
  id INT AUTO_INCREMENT PRIMARY KEY,
  auction_id INT NOT NULL,
  bidder_id INT NOT NULL,
  amount DECIMAL(12,2) NOT NULL,
  amount_hash VARCHAR(64) NOT NULL,
  ip_hash VARCHAR(64),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (auction_id) REFERENCES auction(id),
  FOREIGN KEY (bidder_id) REFERENCES user(id),
  INDEX ix_bid_created_at (created_at)
);

CREATE TABLE notification (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  title VARCHAR(160) NOT NULL,
  message TEXT NOT NULL,
  is_read BOOLEAN DEFAULT FALSE,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES user(id)
);

CREATE TABLE audit_log (
  id INT AUTO_INCREMENT PRIMARY KEY,
  actor_id INT,
  action VARCHAR(120) NOT NULL,
  entity VARCHAR(80),
  entity_id INT,
  integrity_hash VARCHAR(64) NOT NULL,
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (actor_id) REFERENCES user(id)
);

CREATE TABLE security_event (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT,
  ip_hash VARCHAR(64),
  category VARCHAR(80) NOT NULL,
  severity VARCHAR(20) DEFAULT 'medium',
  message VARCHAR(255) NOT NULL,
  metadata_hash VARCHAR(64),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES user(id),
  INDEX ix_security_event_ip_hash (ip_hash),
  INDEX ix_security_event_category (category),
  INDEX ix_security_event_severity (severity),
  INDEX ix_security_event_created_at (created_at)
);

CREATE TABLE email_log (
  id INT AUTO_INCREMENT PRIMARY KEY,
  recipient VARCHAR(160) NOT NULL,
  subject VARCHAR(180) NOT NULL,
  status VARCHAR(20) DEFAULT 'queued',
  error VARCHAR(255),
  created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
  INDEX ix_email_log_recipient (recipient),
  INDEX ix_email_log_status (status),
  INDEX ix_email_log_created_at (created_at)
);
