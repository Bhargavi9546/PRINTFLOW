"""Safe, additive database migration. Keeps all existing data.
Creates new tables and adds missing columns to old tables. Run:  python -m app.migrate
It also runs automatically when the backend starts."""
import logging
from sqlalchemy import inspect, text

from .database import Base, engine
from . import models  # noqa: F401  (registers all tables)

log = logging.getLogger("printflow")

# (table, column, SQL type + default) for columns added after the first release
NEW_COLUMNS = [
    ("businesses", "description", "TEXT"), ("businesses", "address", "VARCHAR(250)"),
    ("businesses", "city", "VARCHAR(80)"), ("businesses", "pincode", "VARCHAR(10)"),
    ("businesses", "phone", "VARCHAR(30)"), ("businesses", "email", "VARCHAR(120)"),
    ("businesses", "opening_hours", "VARCHAR(200)"), ("businesses", "latitude", "FLOAT"),
    ("businesses", "longitude", "FLOAT"), ("businesses", "logo_url", "VARCHAR(300)"),
    ("businesses", "listed", "BOOLEAN NOT NULL DEFAULT 1"),
    ("customers", "account_id", "INTEGER REFERENCES customer_accounts(id)"),
    ("orders", "conversation_id", "INTEGER REFERENCES conversations(id)"),
    ("conversation_messages", "conversation_id", "INTEGER REFERENCES conversations(id)"),
    # v3
    ("users", "active", "BOOLEAN NOT NULL DEFAULT 1"), ("users", "email", "VARCHAR(160)"),
    ("users", "notification_prefs", "JSON"), ("customer_accounts", "notification_prefs", "JSON"),
    ("orders", "fulfilment", "VARCHAR(20) NOT NULL DEFAULT 'pickup'"),
    ("orders", "priority", "VARCHAR(10) NOT NULL DEFAULT 'normal'"),
    ("orders", "needs_attention", "BOOLEAN NOT NULL DEFAULT 0"), ("orders", "attention_reason", "TEXT"),
    ("inventory", "supplier_id", "INTEGER REFERENCES suppliers(id)"), ("inventory", "unit_cost", "FLOAT"),
    ("production_slots", "stage", "VARCHAR(40) NOT NULL DEFAULT 'Printing'"),
    ("production_slots", "status", "VARCHAR(20) NOT NULL DEFAULT 'Scheduled'"),
    ("production_slots", "machine_id", "INTEGER REFERENCES machines(id)"),
    ("production_slots", "assignee_id", "INTEGER REFERENCES users(id)"),
    ("production_slots", "started_at", "DATETIME"), ("production_slots", "completed_at", "DATETIME"),
    ("uploaded_files", "version", "INTEGER NOT NULL DEFAULT 1"),
    ("uploaded_files", "superseded", "BOOLEAN NOT NULL DEFAULT 0"),
    ("uploaded_files", "review_status", "VARCHAR(30) NOT NULL DEFAULT 'Pending review'"),
    ("uploaded_files", "review_note", "TEXT"), ("uploaded_files", "reviewed_by", "VARCHAR(100)"),
    ("uploaded_files", "reviewed_at", "DATETIME"),
    ("audit_log", "actor_user_id", "INTEGER REFERENCES users(id)"),
    # v4 (QR ordering)
    ("businesses", "qr_scan_count", "INTEGER NOT NULL DEFAULT 0"),
    ("customers", "email", "VARCHAR(160)"),
    ("orders", "channel", "VARCHAR(20) NOT NULL DEFAULT 'web_chat'"),
    ("orders", "delivery_address", "TEXT"), ("orders", "customer_notes", "TEXT"),
]

# Value renames (idempotent)
DATA_FIXES = [
    "UPDATE payments SET status='Pending' WHERE status='Unpaid'",
    "UPDATE payments SET status='Partially Paid' WHERE status='Advance Paid'",
    "UPDATE users SET role='production' WHERE role='staff'",
    "UPDATE orders SET channel='marketplace' WHERE conversation_id IS NOT NULL AND channel='web_chat'",
]


def _rebuild_notifications(conn, insp):
    """notifications.order_id became optional (for low-stock alerts etc.). SQLite can't relax NOT NULL in place,
    so copy rows into a fresh table. Every existing row is kept."""
    cols = {c["name"]: c for c in insp.get_columns("notifications")}
    if not cols.get("order_id", {}).get("nullable", True) is False:
        return False
    conn.execute(text("ALTER TABLE notifications RENAME TO notifications_old"))
    models.Notification.__table__.create(conn)
    old = [c for c in cols]
    keep = ", ".join(c for c in old if c in models.Notification.__table__.c)
    conn.execute(text(f"INSERT INTO notifications ({keep}) SELECT {keep} FROM notifications_old"))
    conn.execute(text("DROP TABLE notifications_old"))
    return True


def migrate() -> list[str]:
    done = []
    Base.metadata.create_all(engine)  # new tables only; never drops anything
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, col, ddl in NEW_COLUMNS:
            if table in insp.get_table_names() and col not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
                done.append(f"{table}.{col}")
        if "notifications" in insp.get_table_names() and _rebuild_notifications(conn, insp):
            done.append("notifications.order_id now optional (rows kept)")
        for sql in DATA_FIXES:
            conn.execute(text(sql))
    if done:
        log.info("Migration added columns: %s", ", ".join(done))
    return done


if __name__ == "__main__":
    added = migrate()
    print("Migration complete." + (f" Added: {', '.join(added)}" if added else " Database already up to date."))
