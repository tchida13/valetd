#!/usr/bin/env bash
# Install llama-server and the Slack bot as launchd LaunchAgents (start at login, restart on exit).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
AGENTS="$HOME/Library/LaunchAgents"
UID_=$(id -u)
mkdir -p "$AGENTS" "$ROOT/logs"

write_plist() { # label, command...
  local label=$1; shift
  local args=""; for a in "$@"; do args+="    <string>$a</string>"$'\n'; done
  cat > "$AGENTS/$label.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>
$args  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$ROOT/logs/${label##*.}.log</string>
  <key>StandardErrorPath</key><string>$ROOT/logs/${label##*.}.log</string>
</dict>
</plist>
PLIST
}

write_plist com.valetd.llama "$ROOT/scripts/run_llama.sh"
write_plist com.valetd.bot "$(command -v uv)" run --project "$ROOT" valetd

# Hourly log rotation (runs and exits, so no KeepAlive).
cat > "$AGENTS/com.valetd.logrotate.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>com.valetd.logrotate</string>
  <key>ProgramArguments</key>
  <array><string>$ROOT/scripts/rotate_logs.sh</string></array>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>3600</integer>
</dict>
</plist>
PLIST

for label in com.valetd.llama com.valetd.bot com.valetd.logrotate; do
  launchctl bootout "gui/$UID_/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$UID_" "$AGENTS/$label.plist"
  echo "loaded $label"
done
