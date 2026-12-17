import sqlite3
from pathlib import Path

db = Path("data/research/youtube_universe_v35_us/youtube_universe.db")
con = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
con.row_factory = sqlite3.Row

print("\n========== RELEVANCE STATUS DISTRIBUTION ==========")
for r in con.execute("""
    SELECT relevance_status, COUNT(*) AS total
    FROM videos
    GROUP BY relevance_status
    ORDER BY total DESC
"""):
    print(f"{r['relevance_status']}: {r['total']}")

print("\n========== TOP 25 USA TOPIC CANDIDATES ==========")

rows = con.execute("""
    SELECT video_id, title, channel_name, published_at,
           duration_seconds, views, views_per_day,
           engagement_rate, category_matches, languages,
           relevance_score, relevance_status
    FROM videos
    WHERE relevance_status = 'RELEVANT_CANDIDATE'
      AND video_id != 'E1irX9cDX8U'
    ORDER BY relevance_score DESC,
             views_per_day DESC,
             views DESC
    LIMIT 25
""").fetchall()

for i, r in enumerate(rows, 1):
    print(f"\n{i}. {r['title']}")
    print("   VIDEO ID:", r["video_id"])
    print("   CHANNEL:", r["channel_name"])
    print("   RELEVANCE:", r["relevance_score"])
    print("   VIEWS:", r["views"], "| VIEWS/DAY:", r["views_per_day"])
    print("   ENGAGEMENT:", r["engagement_rate"])
    print("   DURATION:", r["duration_seconds"])
    print("   CATEGORIES:", r["category_matches"])
    print("   LANGUAGES:", r["languages"])

con.close()
