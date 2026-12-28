from pathlib import Path
from db import book_repair_appointment, check_repair_status, get_repair_estimate, init_db


def test_seed_and_lookup(tmp_path: Path) -> None:
    db_file = tmp_path / "test_repairs.db"
    init_db(db_file)

    found = check_repair_status("#101", db_file)
    assert found["found"] is True
    assert found["status"] == "Ready for pickup"

    missing = check_repair_status("999", db_file)
    assert missing["found"] is False


def test_estimate_matching() -> None:
    est = get_repair_estimate("iPhone 14 screen cracked")
    assert est["match"] == "iphone screen"


def test_booking_persists(tmp_path: Path) -> None:
    db_file = tmp_path / "test_repairs.db"
    result = book_repair_appointment(
        customer_name="Zain",
        contact="zain@example.com",
        device_issue="Laptop battery",
        preferred_time="Tomorrow 3 PM",
        db_path=db_file,
    )
    assert result["confirmed"] is True
    assert result["booking_id"].startswith("BK-")