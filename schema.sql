-- =========================
-- USERS TABLE
-- =========================
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL,
    role TEXT CHECK(role IN ('donor','hospital','admin')) NOT NULL
);

-- =========================
-- DONORS (PROFILE + MASTER)
-- =========================
CREATE TABLE IF NOT EXISTS donors (
    donor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE,
    blood_group TEXT,
    age INTEGER,
    weight INTEGER,
    phone TEXT,                -- ✅ NEW
    place TEXT,                -- ✅ NEW
    last_donation_date DATE,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

-- =========================
-- HOSPITAL DETAILS
-- =========================
CREATE TABLE IF NOT EXISTS hospitals (
    hospital_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER UNIQUE,
    hospital_name TEXT,
    location TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id)
);

-- =========================
-- BLOOD STOCK (ADMIN)
-- =========================
CREATE TABLE IF NOT EXISTS blood_stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    blood_group TEXT,
    units INTEGER,
    last_updated DATE
);

-- =========================
-- DONATION REQUESTS (DONOR → ADMIN)
-- =========================
CREATE TABLE IF NOT EXISTS donation_requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_id INTEGER,
    blood_group TEXT,
    request_date DATE,
    status TEXT DEFAULT 'Pending',
    FOREIGN KEY(donor_id) REFERENCES donors(donor_id)
);

-- =========================
-- DONATIONS (ACTUAL HISTORY)
-- =========================
CREATE TABLE IF NOT EXISTS donations (
    donation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_id INTEGER,
    donation_date DATE,
    blood_group TEXT,
    units INTEGER,
    FOREIGN KEY(donor_id) REFERENCES donors(donor_id)
);

-- =========================
-- SURGERY / DEMAND INPUT (HOSPITAL)
-- =========================
CREATE TABLE IF NOT EXISTS surgery_schedule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER,
    surgery_date DATE,
    required_units INTEGER,
    blood_group TEXT,
    FOREIGN KEY(hospital_id) REFERENCES hospitals(hospital_id)
);

-- =========================
-- AI PREDICTION RESULTS
-- =========================
CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prediction_date DATE,
    blood_group TEXT,
    predicted_units INTEGER,
    season TEXT
);

-- =========================
-- EMERGENCY ALERTS
-- =========================
CREATE TABLE IF NOT EXISTS alerts (
    alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    blood_group TEXT,
    message TEXT,
    created_at DATE,
    status TEXT DEFAULT 'Active'
);
