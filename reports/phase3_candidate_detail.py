import sqlite3
from pathlib import Path

db = Path("data/research/youtube_universe_v35_us/youtube_universe.db")
con = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

ids = ["xAGyhkWoDX8", "ADfzbzxqz4c"]

for video_id in ids:
    r = con.execute(
        "SELECT * FROM videos WHERE video_id = ?", (video_id,)
    ).fetchone()

    print("\n" + "=" * 85)
    if not r:
        print("NOT FOUND:", video_id)
        continue

    for key in r.keys():
        print(f"{key}: {r[key]}")

con.close()
