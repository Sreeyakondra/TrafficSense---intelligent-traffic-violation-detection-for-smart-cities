import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "cloud_violations.db")

def migrate_db():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='cloud_violations'")
        if not cursor.fetchone():
            print("Table 'cloud_violations' not found.")
            return

        cursor.execute("UPDATE cloud_violations SET violation_type = LOWER(REPLACE(violation_type, ' ', '_'))")
        
        updated_rows = cursor.rowcount
        conn.commit()

        print(f"Migration successful! Updated {updated_rows} rows.")
    except Exception as e:
        print(f"Migration Failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_db()
