-- =============================================================================
-- STACK MARKET — Live Technology Auction Platform
-- Supabase PostgreSQL Migration 001: Complete Relational Schema + Constraints
-- Run in Supabase SQL Editor (Dashboard -> SQL Editor -> New Query)
-- =============================================================================

-- Enable UUID helper extension if needed
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. Admins (Super Admin / Role-Based Access)
CREATE TABLE IF NOT EXISTS admins (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(64) UNIQUE NOT NULL,
    email           VARCHAR(255) UNIQUE,
    full_name       VARCHAR(128) NOT NULL DEFAULT 'Super Admin',
    role            VARCHAR(32) NOT NULL DEFAULT 'super_admin' CHECK (role IN ('super_admin', 'moderator')),
    assigned_group_id INTEGER,
    password_hash   TEXT NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Categories (Stack 01 through Stack 08 — identical sequence across all groups)
CREATE TABLE IF NOT EXISTS categories (
    id              SERIAL PRIMARY KEY,
    code            VARCHAR(32) UNIQUE NOT NULL,
    name            VARCHAR(128) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    sequence_number INTEGER UNIQUE NOT NULL CHECK (sequence_number >= 1),
    base_price      INTEGER NOT NULL CHECK (base_price >= 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 3. Groups (A, B, C, D — independent simultaneous auction rooms)
CREATE TABLE IF NOT EXISTS groups (
    id                      SERIAL PRIMARY KEY,
    group_code              VARCHAR(16) UNIQUE NOT NULL,
    group_name              VARCHAR(64) UNIQUE NOT NULL,
    status                  VARCHAR(32) NOT NULL DEFAULT 'idle'
                            CHECK (status IN ('idle', 'live', 'paused', 'awaiting_allocation', 'completed')),
    current_category_id     INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    completed_categories_count INTEGER NOT NULL DEFAULT 0,
    started_at              TIMESTAMPTZ,
    completed_at            TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Teams (40 teams, 10 per group, 500 SC starting budget)
CREATE TABLE IF NOT EXISTS teams (
    id              SERIAL PRIMARY KEY,
    team_code       VARCHAR(32) UNIQUE NOT NULL,
    team_name       VARCHAR(128) NOT NULL,
    group_id        INTEGER NOT NULL REFERENCES groups(id) ON DELETE RESTRICT,
    password_hash   TEXT NOT NULL,
    wallet_balance  INTEGER NOT NULL DEFAULT 500 CHECK (wallet_balance >= 0),
    starting_budget INTEGER NOT NULL DEFAULT 500 CHECK (starting_budget >= 0),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_teams_group_id ON teams(group_id);
CREATE INDEX IF NOT EXISTS idx_teams_team_code ON teams(team_code);

-- 5. Products (inventory slots configured per group; total slots per category >= 10)
CREATE TABLE IF NOT EXISTS products (
    id              SERIAL PRIMARY KEY,
    category_id     INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    product_name    VARCHAR(128) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    base_price      INTEGER NOT NULL CHECK (base_price >= 0),
    available_slots INTEGER NOT NULL DEFAULT 2 CHECK (available_slots >= 1),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (category_id, product_name)
);

CREATE INDEX IF NOT EXISTS idx_products_category_id ON products(category_id);

-- 6. Event Settings (global auction configuration controlled by Super Admin)
CREATE TABLE IF NOT EXISTS event_settings (
    id                          INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    event_name                  VARCHAR(128) NOT NULL DEFAULT 'STACK MARKET',
    tagline                     VARCHAR(255) NOT NULL DEFAULT 'Bid Smart. Build Better. Think Beyond.',
    starting_budget             INTEGER NOT NULL DEFAULT 500 CHECK (starting_budget >= 0),
    min_bid_increment           INTEGER NOT NULL DEFAULT 10 CHECK (min_bid_increment >= 1),
    auction_duration_seconds    INTEGER NOT NULL DEFAULT 60 CHECK (auction_duration_seconds >= 10),
    extension_seconds           INTEGER NOT NULL DEFAULT 15 CHECK (extension_seconds >= 5),
    anti_snipe_enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    anti_snipe_window_seconds   INTEGER NOT NULL DEFAULT 10 CHECK (anti_snipe_window_seconds >= 1),
    anti_snipe_extend_seconds   INTEGER NOT NULL DEFAULT 10 CHECK (anti_snipe_extend_seconds >= 1),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Auctions (individual product lot auctions per group)
CREATE TABLE IF NOT EXISTS auctions (
    id                          SERIAL PRIMARY KEY,
    group_id                    INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    category_id                 INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    product_id                  INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    slot_number                 INTEGER NOT NULL DEFAULT 1 CHECK (slot_number >= 1),
    status                      VARCHAR(24) NOT NULL DEFAULT 'pending'
                                CHECK (status IN ('pending', 'live', 'paused', 'closed', 'cancelled')),
    base_price                  INTEGER NOT NULL CHECK (base_price >= 0),
    min_increment               INTEGER NOT NULL DEFAULT 10 CHECK (min_increment >= 1),
    current_highest_bid         INTEGER CHECK (current_highest_bid IS NULL OR current_highest_bid >= 0),
    highest_bidder_team_id      INTEGER REFERENCES teams(id) ON DELETE SET NULL,
    anti_snipe_enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    anti_snipe_window_seconds   INTEGER NOT NULL DEFAULT 10,
    anti_snipe_extend_seconds   INTEGER NOT NULL DEFAULT 10,
    extension_count             INTEGER NOT NULL DEFAULT 0,
    ending_soon_notified        BOOLEAN NOT NULL DEFAULT FALSE,
    remaining_seconds_on_pause  DOUBLE PRECISION,
    starts_at                   TIMESTAMPTZ,
    ends_at                     TIMESTAMPTZ,
    closed_at                   TIMESTAMPTZ,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (group_id, product_id, slot_number)
);

CREATE INDEX IF NOT EXISTS idx_auctions_group_status ON auctions(group_id, status);
CREATE INDEX IF NOT EXISTS idx_auctions_group_cat ON auctions(group_id, category_id);
CREATE INDEX IF NOT EXISTS idx_auctions_ends_at ON auctions(status, ends_at);

-- 8. Bids (complete immutable bid history)
CREATE TABLE IF NOT EXISTS bids (
    id              SERIAL PRIMARY KEY,
    auction_id      INTEGER NOT NULL REFERENCES auctions(id) ON DELETE CASCADE,
    team_id         INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    bid_amount      INTEGER NOT NULL CHECK (bid_amount >= 0),
    status          VARCHAR(24) NOT NULL DEFAULT 'active_highest'
                    CHECK (status IN ('active_highest', 'outbid', 'won', 'lost', 'cancelled')),
    idempotency_key VARCHAR(128),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (auction_id, team_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_bids_auction_id ON bids(auction_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_bids_team_id ON bids(team_id, created_at DESC);

-- 9. Purchases (winning allocation — strictly ONE product per team per category!)
CREATE TABLE IF NOT EXISTS purchases (
    id              SERIAL PRIMARY KEY,
    group_id        INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
    team_id         INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    category_id     INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    product_id      INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    auction_id      INTEGER REFERENCES auctions(id) ON DELETE SET NULL,
    winning_amount  INTEGER NOT NULL CHECK (winning_amount >= 0),
    allocation_type VARCHAR(24) NOT NULL DEFAULT 'auction'
                    CHECK (allocation_type IN ('auction', 'admin_allocation', 'admin_override')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (team_id, category_id)
);

CREATE INDEX IF NOT EXISTS idx_purchases_group_cat ON purchases(group_id, category_id);
CREATE INDEX IF NOT EXISTS idx_purchases_team ON purchases(team_id);

-- 10. Transactions (immutable atomic wallet ledger)
CREATE TABLE IF NOT EXISTS transactions (
    id                  SERIAL PRIMARY KEY,
    team_id             INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    transaction_type    VARCHAR(32) NOT NULL
                        CHECK (transaction_type IN ('initial_credit', 'purchase', 'allocation', 'admin_adjustment', 'refund', 'override')),
    amount              INTEGER NOT NULL,
    balance_after       INTEGER NOT NULL CHECK (balance_after >= 0),
    reference_id        VARCHAR(128),
    description         TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_transactions_team_id ON transactions(team_id, created_at DESC);

-- 11. Notifications (real-time + persisted per team or broadcast per group)
CREATE TABLE IF NOT EXISTS notifications (
    id              SERIAL PRIMARY KEY,
    team_id         INTEGER REFERENCES teams(id) ON DELETE CASCADE,
    group_id        INTEGER REFERENCES groups(id) ON DELETE CASCADE,
    category        VARCHAR(48) NOT NULL DEFAULT 'info',
    title           VARCHAR(128) NOT NULL,
    message         TEXT NOT NULL,
    severity        VARCHAR(16) NOT NULL DEFAULT 'info'
                    CHECK (severity IN ('info', 'success', 'warning', 'error')),
    is_read         BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_notifications_team ON notifications(team_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_group ON notifications(group_id, created_at DESC);

-- 12. Audit Logs (immutable record of every administrative action & override)
CREATE TABLE IF NOT EXISTS audit_logs (
    id              SERIAL PRIMARY KEY,
    admin_id        INTEGER REFERENCES admins(id) ON DELETE SET NULL,
    admin_username  VARCHAR(64) NOT NULL DEFAULT 'system',
    action          VARCHAR(96) NOT NULL,
    target_type     VARCHAR(48),
    target_id       VARCHAR(64),
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON audit_logs(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action);

-- =============================================================================
-- Row Level Security (RLS)
-- Backend uses a trusted server-side connection (service/postgres role).
-- Lock down direct anon/authenticated PostgREST access so credentials,
-- wallets, bids, and audit logs can never be modified from the browser.
-- =============================================================================
ALTER TABLE admins ENABLE ROW LEVEL SECURITY;
ALTER TABLE teams ENABLE ROW LEVEL SECURITY;
ALTER TABLE groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE categories ENABLE ROW LEVEL SECURITY;
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE event_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE auctions ENABLE ROW LEVEL SECURITY;
ALTER TABLE bids ENABLE ROW LEVEL SECURITY;
ALTER TABLE purchases ENABLE ROW LEVEL SECURITY;
ALTER TABLE transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Deny all direct client access by default (only FastAPI backend operates on tables)
-- Optionally expose read-only public catalog via explicit backend API /public endpoints.
