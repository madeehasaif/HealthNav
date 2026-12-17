"""Creates .env from .env.example with a freshly generated secret key."""
import secrets
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
target, template = root / ".env", root / ".env.example"
if target.exists():
    print(".env already exists - leaving it unchanged.")
    sys.exit(0)
text = template.read_text(encoding="utf-8").replace("SECRET_KEY=change-me", "SECRET_KEY=" + secrets.token_urlsafe(50))
target.write_text(text, encoding="utf-8")
print("Created .env")
