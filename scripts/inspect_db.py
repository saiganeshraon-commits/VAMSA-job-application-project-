import sqlite3
import os

def inspect_sqlite(db_path="database/jobly.db"):
    if not os.path.exists(db_path):
        print(f"SQLite database not found at {db_path}")
        return {}

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    tables = ["admins", "candidates", "applications", "application_status_history", "password_reset_otps", "application_deletion_audit"]
    counts = {}
    print(f"=== Inspecting SQLite DB: {db_path} ===")
    for t in tables:
        try:
            cnt = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            counts[t] = cnt
            print(f"  {t}: {cnt} records")
            rows = cur.execute(f"SELECT * FROM {t} LIMIT 5").fetchall()
            for r in rows:
                print(f"    -> {dict(r)}")
        except Exception as e:
            print(f"  {t}: not present ({e})")
    conn.close()
    return counts

if __name__ == "__main__":
    inspect_sqlite()
