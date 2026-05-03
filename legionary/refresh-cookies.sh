#!/usr/bin/env bash
# Refresh the TwinSpires session cookies and verify the scraper still works.
#
# Usage:
#   ./refresh-cookies.sh        # paste blob from stdin then Ctrl-D
#   ./refresh-cookies.sh "_abck=xxx; ..."   # cookies as first arg
#   pbpaste | ./refresh-cookies.sh          # macOS clipboard
#   xclip -o | ./refresh-cookies.sh         # Linux X11 clipboard
#
# After cookies are saved, runs the scraper once with --force to validate.

set -euo pipefail
COOKIE_FILE="${HOME}/.config/derby-scraper/cookies.txt"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -n "${1:-}" ]]; then
    blob="$1"
else
    echo "Paste the full cookie blob from your browser. Press Ctrl-D when done."
    blob=$(cat)
fi

blob="$(echo -n "$blob" | tr -d '\n')"

if [[ ${#blob} -lt 100 ]]; then
    echo "ERROR: cookie blob looks too short (${#blob} chars). aborting." >&2
    exit 1
fi
if [[ "$blob" != *"JWT_Session="* ]]; then
    echo "ERROR: cookie blob is missing JWT_Session=. Make sure you're logged in." >&2
    exit 1
fi

mkdir -p "$(dirname "$COOKIE_FILE")"
echo -n "$blob" > "$COOKIE_FILE"
chmod 600 "$COOKIE_FILE"
echo "✅ cookies saved to $COOKIE_FILE ($(wc -c < "$COOKIE_FILE") bytes)"
echo
echo "Validating with a force-scrape against CT R8 (or current live track)..."

# Pick a US TB track that's currently live; if none, just do a CD scrape attempt.
SCRIPT_DIR_ABS="$SCRIPT_DIR" "${SCRIPT_DIR}/.venv/bin/python" - <<'PY'
import sys, json, os
from pathlib import Path
sys.path.insert(0, os.environ["SCRIPT_DIR_ABS"])
from scrape import make_session, parse_cookie_string, pull_race

cookie_text = Path("/home/logan/.config/derby-scraper/cookies.txt").read_text().strip()
cookies = parse_cookie_string(cookie_text)
s = make_session(cookies, "https://www.twinspires.com/bet/program/todays-races/time")

# Try CT R8 — if that's not live, the system still validates auth
snap = pull_race(s, "CT", 8)
omp = snap["endpoints"].get("oddsmtppost", {})
err = omp.get("error") or omp.get("Error")
if err:
    print(f"❌ Auth failed: {err}", file=sys.stderr)
    sys.exit(1)
entries = omp.get("WinOdds", {}).get("Entries", [])
if entries:
    print(f"✅ {len(entries)} live entries pulled — auth working.")
    print(f"   sample: #{entries[0]['ProgramNumber']} @ {entries[0]['TextOdds'].strip()}")
else:
    print("⚠ Auth works but no entries (race may be over or pre-wagering)")
PY

echo
echo "Cookies refreshed. Next scrape fires in ≤5 min via systemd timer."
