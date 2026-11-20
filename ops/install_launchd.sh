#!/bin/bash
# Render ops/rest.ipe.play-rest-journal.plist.template for this user (__HOME__ -> $HOME, __PUSH__ -> 0|1), lint it, write it to ~/Library/LaunchAgents.
# It does NOT load the job — launchctl bootstrap is a separate, deliberate step (_ipe/site/play/JOURNAL_PUBLISH.md).
#   bash ops/install_launchd.sh            # PLAY_PUSH=0 (commit only, no push)
#   PLAY_PUSH=1 bash ops/install_launchd.sh # push on
# Test hooks: PLAY_LAUNCH_AGENTS_DIR (target dir), PLAY_HOME (value for __HOME__, default $HOME).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
home="${PLAY_HOME:-$HOME}"
push="${PLAY_PUSH:-0}"
dest_dir="${PLAY_LAUNCH_AGENTS_DIR:-$HOME/Library/LaunchAgents}"
dest="$dest_dir/rest.ipe.play-rest-journal.plist"
case "$push" in 0|1) ;; *) echo "install_launchd: PLAY_PUSH must be 0 or 1" >&2; exit 1;; esac
case "$home" in /*) ;; *) echo "install_launchd: HOME must be an absolute path (got '$home')" >&2; exit 1;; esac
case "$home" in *'#'*|*'&'*|*'|'*|*'\'*|*$'\n'*) echo "install_launchd: unsupported character (# & | backslash newline) in HOME path" >&2; exit 1;; esac
mkdir -p "$dest_dir" "$home/.ipe/logs"
sed -e "s#__HOME__#$home#g" -e "s#__PUSH__#$push#g" "$here/rest.ipe.play-rest-journal.plist.template" > "$dest.tmp"
if grep -q '__[A-Z]*__' "$dest.tmp"; then rm -f "$dest.tmp"; echo "install_launchd: unreplaced placeholder" >&2; exit 1; fi
if command -v plutil >/dev/null 2>&1 && ! plutil -lint "$dest.tmp" >/dev/null; then
  rm -f "$dest.tmp"; echo "install_launchd: rendered plist failed plutil -lint" >&2; exit 1
fi
mv "$dest.tmp" "$dest"
echo "wrote $dest (PLAY_PUSH=$push)"
