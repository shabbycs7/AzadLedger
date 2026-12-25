"""Create backend/.env with freshly generated secrets:  python -m app.setup_env"""
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    target, template = ROOT / ".env", ROOT / ".env.example"
    if target.exists() and "--force" not in sys.argv:
        print(f"{target} already exists; leaving it unchanged. (--force replaces it, but data encrypted "
              "with the old key becomes unreadable.)")
        return 0
    text = template.read_text(encoding="utf-8")
    text = text.replace("CHANGE_ME_SECRET_KEY", secrets.token_urlsafe(48))
    text = text.replace("CHANGE_ME_ENCRYPTION_KEY", Fernet.generate_key().decode())
    target.write_text(text, encoding="utf-8")
    print(f"Created {target} with new random secrets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
