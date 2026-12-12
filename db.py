import json
import os
import sqlite3
from contextlib import contextmanager

DATABASE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cgpa.db")

DEFAULT_GRADE_POINTS = {
    "O": 10.0,
    "A+": 9.0,
    "A": 8.0,
    "B+": 7.0,
    "B": 6.0,
    "C": 5.0,
    "U": 0.0,
}

DEFAULT_SETTINGS = {
    "credit_mode": "manual",
    "auto_credit_value": "3",
    "grade_mode": "auto",
    "grade_points": json.dumps(DEFAULT_GRADE_POINTS),
    "institution_name": "Student Academic Portal",
    "theme": "light",
}


@contextmanager
def get_db():
    """Yield a SQLite connection with foreign keys enabled and dict-like rows."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Initialize database tables and seed default settings if missing."""
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_name TEXT NOT NULL,
                register_number TEXT NOT NULL,
                semester TEXT NOT NULL,
                gpa REAL NOT NULL,
                total_credits REAL NOT NULL,
                total_grade_points REAL NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_records_reg
                ON records(register_number);

            CREATE INDEX IF NOT EXISTS idx_records_name
                ON records(student_name);

            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                record_id INTEGER NOT NULL,
                subject_name TEXT NOT NULL,
                credits REAL NOT NULL,
                grade TEXT NOT NULL,
                grade_point REAL NOT NULL,
                FOREIGN KEY (record_id) REFERENCES records(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )

        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?);",
                (key, value),
            )
