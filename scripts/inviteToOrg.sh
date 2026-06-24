#!/usr/bin/env bash
set -euo pipefail

# Batch-invite a list of email addresses to a GitHub Organization using gh CLI
# Requirements:
#   - GitHub CLI (gh) installed and authenticated: gh auth login
#   - You must be an org owner (admin) for $ORG
#
# Usage:
#   ./invite_members_from_file.sh -o ORG -i emails.txt [-r ROLE] [--dry-run]
#     -o ORG        GitHub organization login (e.g. my-org)
#     -i FILE       Path to file containing one email per line
#     -r ROLE       Role for invitees: direct_member (default) | admin | billing_manager
#     --dry-run     Print what would happen without calling the API
#
# Notes:
#   - Blank lines and lines starting with # are ignored.
#   - If an email already has a pending invite or is already a member, GitHub returns 422; we report and continue.
#   - API: POST /orgs/{org}/invitations accepts -f email= and -f role=
#

ROLE="direct_member"
ORG=""
FILE=""
DRY_RUN=0

print_help() {
  sed -n '1,50p' "$0" | sed -e 's/^# \{0,1\}//'
}

# --- Parse args ---
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o|--org)
      ORG=${2:-}; shift 2;;
    -i|--input|--file)
      FILE=${2:-}; shift 2;;
    -r|--role)
      ROLE=${2:-}; shift 2;;
    --dry-run)
      DRY_RUN=1; shift;;
    -h|--help)
      print_help; exit 0;;
    *)
      echo "Unknown argument: $1" >&2; print_help; exit 2;;
  esac
done

if [[ -z "$ORG" || -z "$FILE" ]]; then
  echo "❌ Missing required -o ORG and/or -i FILE" >&2
  print_help
  exit 2
fi

if [[ ! -f "$FILE" ]]; then
  echo "❌ Input file not found: $FILE" >&2
  exit 2
fi

case "$ROLE" in
  direct_member|admin|billing_manager) :;;
  *) echo "❌ Invalid role: $ROLE (expected direct_member|admin|billing_manager)" >&2; exit 2;;
esac   # (was a typo "endsac" — a case block ends with "esac"; the script wouldn't run until fixed)

# --- Pre-flight checks ---
if ! command -v gh >/dev/null 2>&1; then
  echo "❌ gh (GitHub CLI) not found. Install from https://cli.github.com and run 'gh auth login'." >&2
  exit 1
fi

echo "🔐 Checking GitHub CLI authentication..."
if ! gh auth status >/dev/null 2>&1; then
  echo "❌ Not logged in. Run: gh auth login" >&2
  exit 1
fi

# Verify org exists and we can access it
if ! gh api -H "Accept: application/vnd.github+json" "/orgs/$ORG" >/dev/null 2>&1; then
  echo "❌ Unable to access org '$ORG'. Ensure it exists and you have permission." >&2
  exit 1
fi

echo "✅ Auth OK. Target org: $ORG  Role: $ROLE"
[[ $DRY_RUN -eq 1 ]] && echo "(dry-run mode)"

# --- Helpers ---
trim() { sed -e 's/^\s\+//' -e 's/\s\+$//'; }

invite_email() {
  local email="$1"
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "• would invite $email as $ROLE"
    return 0
  fi

  # Use -i to get response headers so we can read HTTP status
  local resp status
  if ! resp=$(gh api \
      --method POST \
      -H "Accept: application/vnd.github+json" \
      -H "X-GitHub-Api-Version: 2022-11-28" \
      "/orgs/$ORG/invitations" \
      -f email="$email" \
      -f role="$ROLE" \
      -i 2>/dev/null); then
    # gh already printed an error; try to parse a message
    echo "✗ $email — request failed" >&2
    return 1
  fi

  status=$(printf '%s' "$resp" | awk 'NR==1{print $2}')
  case "$status" in
    201)
      echo "✓ $email — invitation created"
      ;;
    202)
      echo "✓ $email — invitation accepted/processing"
      ;;
    422)
      # Unprocessable entity: often already invited or already a member
      local msg
      msg=$(printf '%s' "$resp" | awk 'BEGIN{p=0} /^\r$/{p=1;next} p{print}' | jq -r '.errors[0].message // .message' 2>/dev/null || true)
      if [[ -z "$msg" ]]; then msg="already invited or member"; fi
      echo "• $email — skipped ($msg)"
      ;;
    403)
      echo "✗ $email — forbidden (check org admin permissions)" >&2
      ;;
    *)
      echo "? $email — unexpected status: $status" >&2
      ;;
  esac
}

# --- Process file ---
count=0
while IFS= read -r line || [[ -n "$line" ]]; do
  email=$(printf '%s' "$line" | trim)
  # skip blank lines and comments
  [[ -z "$email" || "$email" =~ ^# ]] && continue
  invite_email "$email"
  count=$((count+1))
  # Be nice to the API
  sleep 0.2
done < "$FILE"

echo "\n✅ Done. Processed $count line(s)."

