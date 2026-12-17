import os 
import sqlite3 
from pathlib import Path 
 
def audit_project(): 
    print("=" * 60) 
    print("?? YOUTUBE AUTOMATION PROJECT AUDIT (v34)") 
    print("=" * 60) 
    root_dir = Path(".") 
    folders = ["app", "config", "data", "reports"] 
    print("\n[1] Checking Directory Structure:") 
    for folder in folders: 
        path = root_dir / folder 
        status = "? FOUND" if path.exists() and path.is_dir() else "? MISSING" 
        print(f"   - /{folder}: {status}") 
    print("\n[2] Checking Core Modules (/app):") 
    for f in ["topic_intelligence.py", "approval_engine_v1.py"]: 
        print(f"   - {f}: {'? Present' if (root_dir / 'app' / f).exists() else '? Missing'}") 
    print("\n[3] Checking Database:") 
    db_path = root_dir / "data" / "research" / "youtube_universe.db" 
    print(f"   - youtube_universe.db: {'? Present' if db_path.exists() else '? Missing'}") 
 
if __name__ == "__main__": 
    audit_project() 
