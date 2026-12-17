import sqlite3
from pathlib import Path

db = Path("data/research/youtube_universe_v35_us/youtube_universe.db")
if not db.exists():
    raise SystemExit(f"Database not found: {db}")

con = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

tables = con.execute("""
    SELECT name FROM sqlite_master
    WHERE type='table' AND name NOT LIKE 'sqlite_%'
    ORDER BY name
""").fetchall()

print("DATABASE:", db)
print("TABLE COUNT:", len(tables))

keywords = ("topic", "candidate", "rank", "score", "video", "approval")

for item in tables:
    name = item["name"]
    safe = '"' + name.replace('"', '""') + '"'
    cols = con.execute(f"PRAGMA table_info({safe})").fetchall()
    names = [c["name"] for c in cols]

    if not any(k in (name + " " + " ".join(names)).lower() for k in keywords):
        continue

    count = con.execute(f"SELECT COUNT(*) FROM {safe}").fetchone()[0]
    print(f"\nTABLE: {name} | ROWS: {count}")
    print("COLUMNS:", ", ".join(names))

    selected = [c for c in names if any(
        k in c.lower() for k in
        ("topic", "video_id", "title", "status", "rank", "score",
         "category", "format", "approval", "reason")
    )]

    if selected and count:
        fields = ", ".join('"' + c.replace('"', '""') + '"' for c in selected[:12])
        rows = con.execute(
            f"SELECT {fields} FROM {safe} LIMIT 4"
        ).fetchall()
        for row in rows:
            print(dict(row))

con.close()
