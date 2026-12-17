"""Friendly database connection check used by setup.bat."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

if os.getenv("DB_ENGINE", "mysql").lower() == "sqlite":
    print("Using SQLite (testing mode). OK.")
    sys.exit(0)

import pymysql

cfg = dict(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306") or 3306),
           user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", ""), database=os.getenv("DB_NAME", "healthnav"))
try:
    conn = pymysql.connect(**cfg)
    cur = conn.cursor()
    cur.execute("SELECT VERSION()")
    print("Connected to MySQL", cur.fetchone()[0], "- database '%s' found. OK." % cfg["database"])
    conn.close()
except pymysql.err.OperationalError as exc:
    code = exc.args[0] if exc.args else 0
    print("\n[!] Could not connect to MySQL:", exc)
    if code == 1045:
        print("    -> Wrong MySQL user or password. Open the .env file and fix DB_USER / DB_PASSWORD.")
    elif code == 1049:
        print("    -> The database '%s' does not exist yet. Open database_setup.sql in MySQL Workbench and run it." % cfg["database"])
    elif code in (2003, 2002):
        print("    -> MySQL is not running or the host/port is wrong. Start the MySQL80 service (Windows 'Services' app) and check DB_HOST / DB_PORT in .env.")
    else:
        print("    -> See the Troubleshooting section of README.md.")
    sys.exit(1)
except RuntimeError as exc:
    print("\n[!]", exc)
    print("    -> Run:  pip install cryptography   (needed for MySQL 8 passwords), then run setup.bat again.")
    sys.exit(1)
