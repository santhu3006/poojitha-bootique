CREATE TABLE IF NOT EXISTS users (
  id BIGSERIAL PRIMARY KEY,
  full_name VARCHAR(120) NOT NULL,
  email VARCHAR(190) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_sessions (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  token_hash CHAR(64) NOT NULL UNIQUE,
  ip_address VARCHAR(45),
  user_agent VARCHAR(255),
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_sessions_user_id ON user_sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_user_sessions_expires_at ON user_sessions (expires_at);

CREATE TABLE IF NOT EXISTS orders (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  order_type VARCHAR(20) NOT NULL CHECK (order_type IN ('boutique', 'custom')),
  collection_name VARCHAR(80),
  outfit_type VARCHAR(120),
  design_title VARCHAR(120),
  design_notes TEXT,
  size_details VARCHAR(255) NOT NULL,
  occasion VARCHAR(120),
  contact_phone VARCHAR(30),
  address_line1 VARCHAR(160),
  address_line2 VARCHAR(160),
  city VARCHAR(80),
  state_name VARCHAR(80),
  postal_code VARCHAR(20),
  country VARCHAR(80),
  order_total NUMERIC(10, 2),
  currency CHAR(3),
  payment_method VARCHAR(20) NOT NULL DEFAULT 'pay_later'
    CHECK (payment_method IN ('pay_later', 'razorpay')),
  payment_status VARCHAR(20) NOT NULL DEFAULT 'not_required'
    CHECK (payment_status IN ('not_required', 'pending', 'paid', 'failed')),
  gateway_order_id VARCHAR(80),
  gateway_payment_id VARCHAR(80),
  gateway_signature VARCHAR(255),
  payment_verified_at TIMESTAMPTZ,
  quoted_amount NUMERIC(10, 2),
  quoted_advance_amount NUMERIC(10, 2),
  quoted_currency CHAR(3),
  estimated_delivery_days INT,
  quotation_notes TEXT,
  quotation_sent_at TIMESTAMPTZ,
  quotation_accepted_at TIMESTAMPTZ,
  approved_at TIMESTAMPTZ,
  status VARCHAR(20) NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'reviewing', 'confirmed', 'completed', 'cancelled')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders (user_id);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status);

CREATE OR REPLACE FUNCTION set_updated_at_timestamp()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = CURRENT_TIMESTAMP;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_users_updated_at ON users;
CREATE TRIGGER trg_users_updated_at
BEFORE UPDATE ON users
FOR EACH ROW
EXECUTE FUNCTION set_updated_at_timestamp();

DROP TRIGGER IF EXISTS trg_orders_updated_at ON orders;
CREATE TRIGGER trg_orders_updated_at
BEFORE UPDATE ON orders
FOR EACH ROW
EXECUTE FUNCTION set_updated_at_timestamp();
