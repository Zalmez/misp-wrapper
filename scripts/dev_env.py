"""Create docker/.env with random secrets for the local MISP test stack (never overwrites)."""

import secrets
import string
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / "docker" / ".env"
ALNUM = string.ascii_letters + string.digits


def token(length: int) -> str:
    return "".join(secrets.choice(ALNUM) for _ in range(length))


def main() -> None:
    if ENV.exists():
        print(f"{ENV} already exists; delete it to regenerate (and wipe the stack volumes).")
        return
    ENV.write_text(
        "\n".join([
            f"ADMIN_KEY={token(40)}",
            f"ADMIN_PASSWORD={token(20)}Aa1!",
            f"DB_PASSWORD={token(24)}",
            f"DB_ROOT_PASSWORD={token(24)}",
            f"REDIS_PASSWORD={token(24)}",
            f"ENCRYPTION_KEY={token(32)}",
            "MISP_HTTPS_PORT=18443",
            "",
        ]),
        encoding="utf-8",
    )
    print(f"Wrote {ENV}")


if __name__ == "__main__":
    main()
