#!/usr/bin/env bash
set -euo pipefail
for label in com.valetd.bot com.valetd.llama com.valetd.logrotate; do
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/$label.plist"
  echo "removed $label"
done
