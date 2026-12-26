"""Shared settings. Thresholds live here so they are easy to review and change."""
from pathlib import Path

AS_OF = "2026-06-30"          # reporting date
FIRST_MONTH = "2024-12-01"    # opening readings; billing starts the month after
LAST_MONTH = "2026-06-01"
DUE_DAYS = 21

NAME_SIMILARITY = 0.88        # fuzzy match cut-off for duplicate customers

SQL_DIR = Path(__file__).parent / "sql"

# Monthly standing charge, rate per m3 and discount, by tariff and start date.
TARIFFS = [
    ("standard", "2024-04-01", 4.20, 1.95, 0.0),
    ("standard", "2025-04-01", 4.50, 2.10, 0.0),
    ("standard", "2026-04-01", 4.80, 2.26, 0.0),
    ("social", "2024-04-01", 4.20, 1.95, 0.5),
    ("social", "2025-04-01", 4.50, 2.10, 0.5),
    ("social", "2026-04-01", 4.80, 2.26, 0.5),
]
