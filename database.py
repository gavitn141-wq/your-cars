import sqlite3
from datetime import datetime
from flask import g
from werkzeug.security import generate_password_hash

from config import Config

SQL_CREATE = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    profile_image TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cars (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    info TEXT NOT NULL,
    image_url TEXT NOT NULL,
    price_per_day REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rentals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    car_id INTEGER NOT NULL,
    days INTEGER NOT NULL,
    total_price REAL NOT NULL,
    status TEXT NOT NULL,
    rented_at TEXT NOT NULL,
    payment_method TEXT NOT NULL DEFAULT 'cash',
    payment_status TEXT NOT NULL DEFAULT 'Pending',
    paid_at TEXT,
    renter_name TEXT,
    phone_number TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(car_id) REFERENCES cars(id)
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rental_id INTEGER NOT NULL,
    amount REAL NOT NULL,
    method TEXT NOT NULL,
    status TEXT NOT NULL,
    paid_at TEXT,
    FOREIGN KEY(rental_id) REFERENCES rentals(id)
);

CREATE TABLE IF NOT EXISTS payment_proofs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rental_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    from_name TEXT NOT NULL,
    utr TEXT NOT NULL,
    proof_image_url TEXT NOT NULL,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'Pending',
    admin_remarks TEXT,
    created_at TEXT NOT NULL,
    verified_at TEXT,
    FOREIGN KEY(rental_id) REFERENCES rentals(id),
    FOREIGN KEY(user_id) REFERENCES users(id)
);
"""


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(Config.DATABASE, detect_types=sqlite3.PARSE_DECLTYPES)
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(SQL_CREATE)
    ensure_schema(db)
    admin = db.execute("SELECT id FROM users WHERE email = ?", (Config.ADMIN_EMAIL,)).fetchone()
    if admin is None:
        db.execute(
            "INSERT INTO users (name, email, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                "Admin",
                Config.ADMIN_EMAIL,
                generate_password_hash(Config.ADMIN_PASSWORD),
                1,
                datetime.utcnow().isoformat(),
            ),
        )
    db.commit()


def query_db(query, args=(), one=False):
    db = get_db()
    cur = db.execute(query, args)
    rv = cur.fetchall()
    cur.close()
    return (rv[0] if rv else None) if one else rv


def ensure_schema(db):
    rental_table = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'rentals'"
    ).fetchone()
    if rental_table is None:
        db.execute(
            """
            CREATE TABLE rentals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                car_id INTEGER NOT NULL,
                days INTEGER NOT NULL,
                total_price REAL NOT NULL,
                status TEXT NOT NULL,
                rented_at TEXT NOT NULL,
                payment_method TEXT NOT NULL DEFAULT 'cash',
                payment_status TEXT NOT NULL DEFAULT 'Pending',
                paid_at TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id),
                FOREIGN KEY(car_id) REFERENCES cars(id)
            )
            """
        )

    payment_table = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'payments'"
    ).fetchone()
    if payment_table is None:
        db.execute(
            """
            CREATE TABLE payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rental_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                method TEXT NOT NULL,
                status TEXT NOT NULL,
                paid_at TEXT,
                FOREIGN KEY(rental_id) REFERENCES rentals(id)
            )
            """
        )

    rental_columns = {
        row["name"] for row in db.execute("PRAGMA table_info(rentals)").fetchall()
    }

    if "payment_method" not in rental_columns:
        db.execute("ALTER TABLE rentals ADD COLUMN payment_method TEXT NOT NULL DEFAULT 'cash'")
    if "payment_status" not in rental_columns:
        db.execute("ALTER TABLE rentals ADD COLUMN payment_status TEXT NOT NULL DEFAULT 'Pending'")
    if "paid_at" not in rental_columns:
        db.execute("ALTER TABLE rentals ADD COLUMN paid_at TEXT")
    if "renter_name" not in rental_columns:
        db.execute("ALTER TABLE rentals ADD COLUMN renter_name TEXT")
    if "phone_number" not in rental_columns:
        db.execute("ALTER TABLE rentals ADD COLUMN phone_number TEXT")

    user_columns = {
        row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()
    }

    if "profile_image" not in user_columns:
        db.execute("ALTER TABLE users ADD COLUMN profile_image TEXT")

    db.execute("UPDATE rentals SET payment_method = 'cash' WHERE payment_method IS NULL OR TRIM(payment_method) = ''")
    db.execute("UPDATE rentals SET payment_status = 'Pending' WHERE payment_status IS NULL OR TRIM(payment_status) = ''")
    db.execute("UPDATE rentals SET payment_status = 'Paid' WHERE payment_status = 'Completed'")
    db.commit()
