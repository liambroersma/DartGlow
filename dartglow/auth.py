import os
import sys
import time
import json
import requests
from dartglow.config import load
CFG = load(ready=True)
import subprocess
from pathlib import Path

TOKEN_FILE = Path.home() / ".config/darts-caller/tokens.json"
COOLDOWN = Path(os.environ["XDG_RUNTIME_DIR"]) / "dartglow-signin-restart"

URL = (
    "https://api.autodarts.com/bs/v0/boards/" +
    CFG["board_id"]
)

def caller_active():
    return subprocess.run(
        ["systemctl", "--user", "is-active",
         "--quiet", "dartglow-caller.service"]
    ).returncode == 0

def check():
    try:
        token = json.loads(TOKEN_FILE.read_text())["access_token"]
        response = requests.get(
            URL,
            headers={"Authorization": "Bearer " + token},
            timeout=5,
            allow_redirects=False
        )
        return response.status_code, token
    except Exception:
        return None, None

def main():
    if not caller_active():
        return

    status, token = check()

    if "--check-only" in sys.argv:
        print("Autodarts API HTTP-status:", status)
        return

    if status != 401:
        return

    time.sleep(CFG["auth_confirm_seconds"])

    status2, token2 = check()

    if status2 != 401 or token2 != token:
        return

    if COOLDOWN.exists():
        if time.monotonic() - float(COOLDOWN.read_text()) < CFG["auth_cooldown"]:
            return

    if caller_active():
        COOLDOWN.write_text(str(time.monotonic()))
        print("Authentication failure confirmed. Restarting Darts-Caller.")
        subprocess.run(
            ["systemctl", "--user", "--no-block",
             "try-restart", "dartglow-caller.service"],
            check=True
        )

if __name__ == "__main__":
    main()
