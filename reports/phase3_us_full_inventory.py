import sqlite3
from pathlib import Path

root = Path("data/research/youtube_universe_v35_us")
db = root / "youtube_universe.db"

print("\n========== ALL DATABASE TABLES ==========")
con = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

tables = con.execute("""
    SELECT name FROM sqlite_master
    WHERE type='table' AND name NOT LIKE 'sqlite_%'
    ORDER BY name
""").fetchall()

for item in tables:
    name = item["name"]
    safe = '"' + name.replace('"', '""') + '"'
    cols = con.execute(f"PRAGMA table_info({safe})").fetchall()
    count = con.execute(f"SELECT COUNT(*) FROM {safe}").fetchone()[0]

    print(f"\nTABLE: {name} | ROWS: {count}")
    print("COLUMNS:", ", ".join(c["name"] for c in cols))

    if count:
        rows = con.execute(f"SELECT * FROM {safe} LIMIT 2").fetchall()
        for row in rows:
            print("SAMPLE:", dict(row))

con.close()

print("\n========== USA RESEARCH FILE INVENTORY ==========")
if not root.exists():
    raise SystemExit("USA research directory missing")

for path in sorted(root.rglob("*")):
    if not path.is_file() or path.name == "youtube_universe.db":
        continue

    print(f"{path} | {path.stat().st_size} bytes")

    if path.suffix.lower() in (".csv", ".md", ".json"):
        try:
            if path.suffix.lower() == ".csv":
                with path.open("r", encoding="utf-8-sig") as f:
                    print("  HEADER:", f.readline().strip()[:500])
            elif path.suffix.lower() == ".md":
                with path.open("r", encoding="utf-8-sig") as f:
                    print("  PREVIEW:", f.read(700).replace("\n", " ")[:700])
            elif path.suffix.lower() == ".json":
                import json
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict):
                    print("  JSON KEYS:", list(data.keys())[:30])
                elif isinstance(data, list):
                    print("  JSON LIST LENGTH:", len(data))
                    if data:
                        print("  FIRST ITEM:", str(data[0])[:500])
        except Exception as exc:
            print("  READ NOTE:", type(exc).__name__, str(exc)[:200])
