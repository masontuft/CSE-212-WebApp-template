#!/bin/bash
# invite_members.sh — invite every existing "outside collaborator" of the org to become a member.
# A one-time setup helper (uses the GitHub CLI `gh`). Runs in dry-run mode by default — pass "force"
# to actually send invites. Not part of the grading flow; used when setting up a class.
#   Usage:  bash scripts/invite_members.sh         (dry run — just prints who it would invite)
#           bash scripts/invite_members.sh force    (actually sends the invites)

ORG="byui-cse-212"

# Check GitHub authentication
echo "Checking GitHub CLI authentication..."
auth_status=$(gh auth status 2>&1)

if ! echo "$auth_status" | grep -q "✓ Logged in to github.com account"; then
  echo "❌ You are not logged in to GitHub CLI. Please run:"
  echo "   gh auth login"
  exit 1
fi

echo "✅ GitHub authentication verified."

# Check for 'force' argument
if [ "$1" == "force" ]; then
  DRY_RUN=false
  echo "⚠️  FORCE MODE ENABLED — invitations will be sent."
else
  DRY_RUN=true
  echo "🧪 Dry-run mode — no invitations will be sent."
  echo "To actually send invites, run:"
  echo "  $0 force"
fi

page=1
while true; do
  echo "Fetching page $page of outside collaborators..."

  collaborators=$(gh api \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "/orgs/$ORG/outside_collaborators?page=$page")

  # Stop if no collaborators on this page
  if [ "$(echo "$collaborators" | jq length)" -eq 0 ]; then
    echo "No more collaborators found on page $page. Stopping."
    break
  fi

  echo "$collaborators" | jq -r '.[] | "\(.login) (\(.id))"' | while read -r user_info; do
    user_login=$(echo "$user_info" | awk '{print $1}')
    user_id=$(echo "$user_info" | awk '{print $2}' | tr -d '()')

    if [ -n "$user_id" ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "[DRY RUN] Would invite: $user_login (ID: $user_id)"
      else
        echo "Inviting: $user_login (ID: $user_id)..."
        gh api \
          --method POST \
          -H "Accept: application/vnd.github+json" \
          -H "X-GitHub-Api-Version: 2022-11-28" \
          "/orgs/$ORG/invitations" \
          -F "invitee_id=$user_id" \
          -f "role=direct_member"
      fi
    fi
  done

  page=$((page + 1))
done

echo "✅ Script complete."
