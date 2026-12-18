#!/usr/bin/env bash
# Forced command for the GitHub Actions deploy key. Install it OUTSIDE the repo checkout at
# /srv/stickman/ci-deploy.sh (root-owned, mode 755) and tie the key to it in /root/.ssh/authorized_keys:
#   command="/srv/stickman/ci-deploy.sh",no-pty,no-port-forwarding,no-X11-forwarding,no-agent-forwarding ssh-ed25519 AAAA...
# The key can then do exactly one thing: deploy a commit that is already on origin/main.
# One-time setup of the checkout this script reads (studio-app only, with a READ access GitHub key):
#   git clone --filter=blob:none --sparse <repo url> /srv/stickman/repo
#   git -C /srv/stickman/repo sparse-checkout set studio-app
#   ssh <host> <40-hex commit sha>
set -euo pipefail
ROOT=${STICKMAN_ROOT:-/srv/stickman}
REPO="$ROOT/repo"
sha="${SSH_ORIGINAL_COMMAND:-}"
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || { echo "ci-deploy: expected a 40-character commit sha" >&2; exit 2; }

exec 9>"$ROOT/.ci-deploy.lock"
flock -n 9 || { echo "ci-deploy: another deploy is running" >&2; exit 3; }

log="$ROOT/ci-deploy-${sha:0:12}-$(date -u +%Y%m%dT%H%M%SZ).log"
exec > >(tee -a "$log") 2>&1
echo "ci-deploy: $sha"

git -C "$REPO" fetch -q origin main
git -C "$REPO" cat-file -e "$sha^{commit}" || { echo "ci-deploy: unknown commit" >&2; exit 4; }
git -C "$REPO" merge-base --is-ancestor "$sha" origin/main || { echo "ci-deploy: $sha is not on origin/main" >&2; exit 5; }
git -C "$REPO" checkout -q --detach "$sha"
[[ -z "$(git -C "$REPO" status --porcelain)" ]] || { echo "ci-deploy: checkout is not clean" >&2; exit 6; }

# Named after the studio-app folder alone, so a commit that changes nothing in the studio redeploys nothing.
tree=$(git -C "$REPO" rev-parse "$sha:studio-app")
current=$(readlink "$ROOT/current" 2>/dev/null | xargs -r basename || true)
if [[ "$current" == "$tree" ]]; then echo "ci-deploy: $tree is already deployed"; exit 0; fi

dir="$ROOT/releases/$tree"
if [[ ! -d "$dir" ]]; then
  tmp="$dir.partial"    # an interrupted unpack must never be mistaken for a release
  [[ ! -d "$tmp" ]] || { chmod -R u+w "$tmp"; rm -rf "$tmp"; }
  mkdir "$tmp"
  git -C "$REPO" archive "$sha" studio-app | tar -x -C "$tmp"
  chmod -R a-w "$tmp"/*
  mv "$tmp" "$dir"
fi
# deploy.sh sets the deploy-time backup retention itself (DEPLOY_KEEP_BACKUPS, default 3) and checks free space first.
"$dir/studio-app/deploy/deploy.sh" "$tree"
echo "ci-deploy: done $tree"
