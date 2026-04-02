import sqlite3
import os
import logging
from cloud.config import CLOUD_DB_PATH

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def migrate_db():
    if not os.path.exists(CLOUD_DB_PATH):
        logger.error(f"Database not found at {CLOUD_DB_PATH}. Run the system first to create it.")
        return

    logger.info(f"Connecting to database at {CLOUD_DB_PATH}")
    conn = sqlite3.connect(CLOUD_DB_PATH)
    cursor = conn.cursor()

    try:
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='cloud_violations'")
        if not cursor.fetchone():
            logger.warning("Table 'cloud_violations' not found. Skipping migration.")
            return

        # Check current violation types
        cursor.execute("SELECT DISTINCT violation_type FROM cloud_violations")
        types = cursor.fetchall()
        logger.info(f"Current violation types in DB before migration: {[t[0] for t in types]}")

        # Update specific mappings to standard snake_case
        updates = [
            ("No_Helmet", "rider_no_helmet"),
            ("No Helmet Pillion", "pillion_no_helmet"),
            ("no_helmet_pillion", "pillion_no_helmet"),
            ("no_helmet", "rider_no_helmet"),
            ("rider_pillion_no_helmet", "rider_no_helmet"), # Assign to rider by default to not break foreign constraints simply
            ("Signal Jump", "signal_jump")
        ]

        total_updated_specific = 0
        for old_type, new_type in updates:
            cursor.execute("UPDATE cloud_violations SET violation_type = ? WHERE violation_type = ?", (new_type, old_type))
            total_updated_specific += cursor.rowcount
            if cursor.rowcount > 0:
                logger.info(f"Updated '{old_type}' to '{new_type}' for {cursor.rowcount} rows.")
        
        if total_updated_specific > 0:
            logger.info(f"Completed specific type mappings. Total rows updated: {total_updated_specific}")

        # General update for remaining types: convert to lowercase and replace spaces with underscores
        cursor.execute("UPDATE cloud_violations SET violation_type = LOWER(REPLACE(violation_type, ' ', '_'))")
        
        updated_rows_general = cursor.rowcount
        if updated_rows_general > 0:
            logger.info(f"Applied general formatting (lowercase, spaces to underscores) to {updated_rows_general} rows.")

        conn.commit()

        # Check violation types after migration
        cursor.execute("SELECT DISTINCT violation_type FROM cloud_violations")
        types_after = cursor.fetchall()
        logger.info(f"Violation types in DB after migration: {[t[0] for t in types_after]}")

        logger.info(f"Migration successful! Total rows affected by specific and general updates.")
    except Exception as e:
        logger.error(f"Migration Failed: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == "__main__":
    migrate_db()
