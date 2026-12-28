import random
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB = Path(__file__).resolve().parent / "repairs.db"

SEED_TICKETS = [
    ("101", "Ali", "iPhone 14", "Cracked screen", "Ready for pickup", "PKR 24,000"),
    ("102", "Sara", "Dell XPS 13", "Battery replacement", "Waiting for parts", "PKR 18,500"),
    ("103", "Bilal", "Samsung S23", "Charging port", "Diagnosing", "TBD"),
]


def get_connection(db_path: Path = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DEFAULT_DB) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                device TEXT NOT NULL,
                issue TEXT NOT NULL,
                status TEXT NOT NULL,
                cost TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                booking_id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                contact TEXT NOT NULL,
                device_issue TEXT NOT NULL,
                preferred_time TEXT NOT NULL
            )
            """
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO tickets
                (ticket_id, customer_name, device, issue, status, cost)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            SEED_TICKETS,
        )
        conn.commit()


def check_repair_status(ticket_id: str, db_path: Path = DEFAULT_DB) -> dict[str, Any]:
    init_db(db_path)
    clean_id = ticket_id.strip().lstrip("#")
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM tickets WHERE ticket_id = ?",
            (clean_id,),
        ).fetchone()
    if not row:
        return {"found": False, "ticket_id": clean_id, "message": "Ticket not found."}
    return {"found": True, **dict(row)}


def get_repair_estimate(device_and_issue: str) -> dict[str, Any]:
    query = device_and_issue.lower()
    is_laptop = any(
        w in query
        for w in ("laptop", "dell", "hp", "lenovo", "asus", "acer", "macbook")
    )
    is_iphone = "iphone" in query
    is_samsung = "samsung" in query
    is_android = is_samsung or any(
        w in query
        for w in ("oppo", "vivo", "xiaomi", "redmi", "realme", "android")
    )

    if is_laptop and any(w in query for w in ("screen", "display", "lcd")):
        if "macbook" in query:
            return {
                "match": "macbook screen",
                "estimate": "PKR 65,000–145,000 (1–3 days after inspection)",
            }
        return {
            "match": "laptop screen",
            "estimate": "PKR 16,000–32,000 (same day or next day)",
        }
    if is_laptop and "battery" in query:
        return {
            "match": "laptop battery",
            "estimate": "PKR 15,000–26,000 (1–2 days)",
        }
    if is_laptop and any(w in query for w in ("keyboard", "keypad")):
        return {
            "match": "laptop keyboard",
            "estimate": "PKR 8,000–16,000 (same day, 2–3 hours)",
        }
    if is_iphone and any(w in query for w in ("screen", "display", "lcd")):
        return {
            "match": "iphone screen",
            "estimate": "PKR 18,000–35,000 (same day, 2–3 hours)",
        }
    if is_iphone and "battery" in query:
        return {
            "match": "iphone battery",
            "estimate": "PKR 11,000–16,000 (same day, ~1 hour)",
        }
    if is_iphone and ("back glass" in query or "back" in query):
        return {
            "match": "iphone back glass",
            "estimate": "PKR 8,000–15,000 (same day, 3–4 hours)",
        }
    if is_samsung and any(w in query for w in ("screen", "display", "lcd")):
        return {
            "match": "samsung screen",
            "estimate": "PKR 22,000–42,000 (same day, 2–4 hours)",
        }
    if is_android and any(w in query for w in ("screen", "display", "lcd")):
        return {
            "match": "android screen",
            "estimate": "PKR 7,000–22,000 (same day after inspection)",
        }
    if is_android and "battery" in query:
        return {
            "match": "android battery",
            "estimate": "PKR 4,500–9,000 (same day, 1–2 hours)",
        }
    if any(w in query for w in ("charging", "port", "dc jack", "usb-c")):
        return {
            "match": "charging port",
            "estimate": "PKR 5,000–15,000 (same day)",
        }

    return {
        "match": None,
        "estimate": "Free diagnostic required; exact quote after inspecting the device.",
    }


def book_repair_appointment(
    customer_name: str,
    contact: str,
    device_issue: str,
    preferred_time: str,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    init_db(db_path)
    booking_id = f"BK-{random.randint(1000, 9999)}"
    record = {
        "booking_id": booking_id,
        "customer_name": customer_name.strip(),
        "contact": contact.strip(),
        "device_issue": device_issue.strip(),
        "preferred_time": preferred_time.strip(),
    }
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO appointments
                (booking_id, customer_name, contact, device_issue, preferred_time)
            VALUES (:booking_id, :customer_name, :contact, :device_issue, :preferred_time)
            """,
            record,
        )
        conn.commit()
    return {"confirmed": True, **record}


def update_repair_appointment(
    booking_id: str,
    device_issue: str | None = None,
    preferred_time: str | None = None,
    db_path: Path = DEFAULT_DB,
) -> dict[str, Any]:
    init_db(db_path)
    bid = booking_id.strip()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM appointments WHERE booking_id = ?",
            (bid,),
        ).fetchone()
        if not row:
            return {"updated": False, "booking_id": bid, "message": "Booking not found."}

        new_issue = device_issue.strip() if device_issue else row["device_issue"]
        new_time = preferred_time.strip() if preferred_time else row["preferred_time"]
        conn.execute(
            """
            UPDATE appointments
            SET device_issue = ?, preferred_time = ?
            WHERE booking_id = ?
            """,
            (new_issue, new_time, bid),
        )
        conn.commit()
    return {
        "updated": True,
        "booking_id": bid,
        "customer_name": row["customer_name"],
        "contact": row["contact"],
        "device_issue": new_issue,
        "preferred_time": new_time,
    }