#!/bin/zsh
# Create two Finder apps in ~/Applications:
# - "Book Study": desktop app (macos/BookStudyApp.swift) with its own window; it starts
#   the server on launch and stops it on Quit or when the window closes;
# - "Stop Book Study": fallback that only runs scripts/stop-app.sh.
# Re-run after moving the repo; the apps store the absolute repo path.
set -euo pipefail
umask 022

repo_dir="$(cd -- "$(dirname -- "$0")/.." && pwd)"
apps_dir="${APPS_DIR:-$HOME/Applications}"
mkdir -p "$apps_dir"
icon_file="$repo_dir/macos/AppIcon.icns"
if [[ ! -f "$icon_file" ]]; then
  print -u2 "Missing $icon_file; run scripts/generate-mac-icon.sh first."
  exit 1
fi

# Command Line Tools or Xcode provide swiftc and the macOS SDK.
if ! sdk_path="$(/usr/bin/xcrun --sdk macosx --show-sdk-path 2>/dev/null | tail -1)" || [[ ! -d "$sdk_path" ]] \
   || ! swiftc_bin="$(/usr/bin/xcrun --sdk macosx --find swiftc 2>/dev/null | tail -1)" || [[ ! -x "$swiftc_bin" ]]; then
  print -u2 "Missing Swift compiler or macOS SDK. Install them with: xcode-select --install"
  exit 1
fi

# write_plist <app path> <display name> <bundle id> <executable> <extra plist keys>
write_plist() {
  cat > "$1/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key>
  <string>$4</string>
  <key>CFBundleIdentifier</key>
  <string>$3</string>
  <key>CFBundleName</key>
  <string>$2</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon.icns</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
$5
</dict>
</plist>
PLIST
  /usr/bin/plutil -lint "$1/Contents/Info.plist" >/dev/null
}

# Never overwrite another app that happens to use the target display name.
# Accept both current and legacy bundle identifiers owned by this repo.
check_owned_bundle() {
  local bundle="$1" expected_id="$2" legacy_id="$3" actual_id
  [[ -e "$bundle" || -L "$bundle" ]] || return 0
  actual_id="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$bundle/Contents/Info.plist" 2>/dev/null || true)"
  if [[ "$actual_id" != "$expected_id" && "$actual_id" != "$legacy_id" ]]; then
    print -u2 "Cannot replace $bundle (bundle identifier: ${actual_id:-missing})"
    exit 1
  fi
}

# Desktop app: compiled Swift binary with a Dock icon and its own window (WKWebView).
# NSAllowsLocalNetworking lets the web view load the http://127.0.0.1 server.
main_app="$apps_dir/Book Study.app"
stop_app="$apps_dir/Stop Book Study.app"
check_owned_bundle "$main_app" com.local.bookstudy.open com.local.bookstudyassistant.open
check_owned_bundle "$stop_app" com.local.bookstudy.stop com.local.bookstudyassistant.stop

stage_dir="$(mktemp -d "$apps_dir/.book-study-install.XXXXXX")"
trap 'rm -rf -- "$stage_dir"' EXIT
main_stage="$stage_dir/Book Study.app"
stop_stage="$stage_dir/Stop Book Study.app"
mkdir -p "$main_stage/Contents/MacOS" "$main_stage/Contents/Resources"
write_plist "$main_stage" "Book Study" com.local.bookstudy.open BookStudy \
"  <key>CFBundleShortVersionString</key>
  <string>0.8</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSAppTransportSecurity</key>
  <dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
  </dict>
  <key>BookStudyRepoDir</key>
  <string>$repo_dir</string>"
cp "$icon_file" "$main_stage/Contents/Resources/AppIcon.icns"
"$swiftc_bin" -O -swift-version 5 -parse-as-library -sdk "$sdk_path" \
  -module-cache-path "${TMPDIR:-/tmp}/book-study-swift-module-cache" \
  -o "$main_stage/Contents/MacOS/BookStudy" "$repo_dir/macos/BookStudyApp.swift"

# Fallback stop app: shell wrapper around stop-app.sh.
mkdir -p "$stop_stage/Contents/MacOS" "$stop_stage/Contents/Resources"
write_plist "$stop_stage" "Stop Book Study" com.local.bookstudy.stop run ""
cp "$icon_file" "$stop_stage/Contents/Resources/AppIcon.icns"
cat > "$stop_stage/Contents/MacOS/run" <<LAUNCHER
#!/bin/zsh
exec "$repo_dir/scripts/stop-app.sh"
LAUNCHER
chmod 755 "$stop_stage/Contents/MacOS/run"

# Both bundles are complete before either installed app is replaced.
check_owned_bundle "$main_app" com.local.bookstudy.open com.local.bookstudyassistant.open
check_owned_bundle "$stop_app" com.local.bookstudy.stop com.local.bookstudyassistant.stop
[[ -e "$main_app" || -L "$main_app" ]] && rm -rf -- "$main_app"
mv "$main_stage" "$main_app"
print "Created $main_app"
[[ -e "$stop_app" || -L "$stop_app" ]] && rm -rf -- "$stop_app"
mv "$stop_stage" "$stop_app"
print "Created $stop_app"

# Retire only the old apps created by this installer. Leave unrelated bundles alone.
remove_old_bundle() {
  local old_bundle="$1" expected_id="$2" legacy_id="$3" actual_id
  [[ -e "$old_bundle" ]] || return 0
  actual_id="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "$old_bundle/Contents/Info.plist" 2>/dev/null || true)"
  if [[ "$actual_id" == "$expected_id" || "$actual_id" == "$legacy_id" ]]; then
    rm -rf -- "$old_bundle"
    print "Removed $old_bundle"
  else
    print -u2 "Kept $old_bundle (bundle identifier: ${actual_id:-missing})"
  fi
}
remove_old_bundle "$apps_dir/Book Study Assistant.app" com.local.bookstudy.open com.local.bookstudyassistant.open
remove_old_bundle "$apps_dir/Stop Book Study Assistant.app" com.local.bookstudy.stop com.local.bookstudyassistant.stop
remove_old_bundle "$apps_dir/Book Keeper.app" com.local.bookstudy.open com.local.bookstudyassistant.open
remove_old_bundle "$apps_dir/Stop Book Keeper.app" com.local.bookstudy.stop com.local.bookstudyassistant.stop
