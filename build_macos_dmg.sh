#!/bin/bash
#
# Build "Inbox Brief.app" and a drag-and-drop installer DMG for macOS.
#
# Usage:  ./build_macos_dmg.sh
#
# Output: dist/Inbox Brief.dmg
#
set -euo pipefail

cd "$(dirname "$0")"

APP_NAME="Inbox Brief"
BUNDLE_ID="com.tejaswini.inboxbrief"
VERSION="${APP_VERSION:-1.0.0}"
VENV=".build-venv"
PYTHON_BIN="${PYTHON:-python3}"
VERSION_FILE="inbox_brief/_version.py"

if ! printf '%s' "$VERSION" | grep -Eq '^[0-9A-Za-z][0-9A-Za-z.+_-]*$'; then
    echo "Invalid APP_VERSION: $VERSION" >&2
    exit 1
fi
printf '__version__ = "%s"\n' "$VERSION" > "$VERSION_FILE"
cleanup_version_file() {
    rm -f "$VERSION_FILE"
}
trap cleanup_version_file EXIT

if [ ! -x "$VENV/bin/python" ]; then
    echo "Creating build virtual environment..."
    "$PYTHON_BIN" -m venv "$VENV"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

echo "Installing build dependencies..."
python -m pip install --quiet --upgrade pip
python -m pip install --quiet -r requirements.txt pyinstaller

echo "Generating app icon..."
python build/make_icon.py

echo "Building the .app bundle..."
rm -rf dist build/pyinstaller-work
python -m PyInstaller \
    --noconfirm --clean \
    --windowed \
    --name "$APP_NAME" \
    --osx-bundle-identifier "$BUNDLE_ID" \
    --icon "$(pwd)/build/AppIcon.icns" \
    --add-data "$(pwd)/assets/app_icon.png:assets" \
    --collect-all customtkinter \
    --hidden-import PIL._tkinter_finder \
    --distpath dist \
    --workpath build/pyinstaller-work \
    --specpath build \
    main.py

echo "Setting bundle metadata..."
PLIST="dist/$APP_NAME.app/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $VERSION" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :CFBundleShortVersionString string $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion $VERSION" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :CFBundleVersion string $VERSION" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :LSApplicationCategoryType public.app-category.productivity" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :LSApplicationCategoryType string public.app-category.productivity" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :NSHighResolutionCapable true" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :NSHighResolutionCapable bool true" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :LSMinimumSystemVersion 11.0" "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :LSMinimumSystemVersion string 11.0" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :NSHumanReadableCopyright Inbox Brief — your day in email, summarized privately on your Mac." "$PLIST" 2>/dev/null || \
    /usr/libexec/PlistBuddy -c "Add :NSHumanReadableCopyright string Inbox Brief — your day in email, summarized privately on your Mac." "$PLIST"

# Ad-hoc signature: lets the app run locally without developer tools.
echo "Signing the app (ad-hoc)..."
xattr -cr "dist/$APP_NAME.app" || true
codesign --force --deep --sign - "dist/$APP_NAME.app"
codesign --verify --deep --strict "dist/$APP_NAME.app"

echo "Running the packaged self-test (offline)..."
"dist/$APP_NAME.app/Contents/MacOS/$APP_NAME" --self-test

echo "Preparing the DMG contents..."
rm -rf dist/dmg-staging
mkdir -p dist/dmg-staging
cp -R "dist/$APP_NAME.app" "dist/dmg-staging/"
ln -s /Applications "dist/dmg-staging/Applications"
cp build/AppIcon.icns "dist/dmg-staging/.VolumeIcon.icns"

cat > "dist/dmg-staging/Read Me.txt" <<'TXT'
Inbox Brief for macOS
=====================

Your day in email, summarized into one calm daily read.

Install
-------
1. Drag "Inbox Brief" onto the Applications folder shortcut.
2. Open "Inbox Brief" from Applications.
3. On first launch, connect your Gmail account with a Google App Password.

If macOS blocks the first launch
--------------------------------
This app is signed ad-hoc (not with a paid Apple Developer certificate), so
Gatekeeper may warn about it the first time. Right-click (or Control-click)
"Inbox Brief" in Applications, choose "Open", then click "Open" again.
Only do this if you downloaded the DMG from a source you trust.

What you need
-------------
A Google account with 2-Step Verification turned on, and a 16-character
Google App Password created at https://myaccount.google.com/apppasswords

Inbox Brief reads today's inbox over Gmail IMAP (read-only), summarizes the
messages locally on your Mac, and only sends an email if you click
"Email digest" (via Gmail SMTP).

Where is my data?
-----------------
Settings and today's cached brief:
  ~/Library/Application Support/Inbox Brief/settings.json
  ~/Library/Application Support/Inbox Brief/digest.json

Your App Password is stored in the macOS Keychain, never in these files.
Choose "Disconnect Gmail" in Settings to remove the Keychain item, settings
and cached brief. Uninstalling the app does not delete them automatically.

Try it without connecting Gmail
-------------------------------
Open Terminal and run:
  open -a "Inbox Brief" --args --demo
TXT

if command -v SetFile >/dev/null 2>&1; then
    SetFile -a C "dist/dmg-staging" || true
fi

echo "Creating the DMG..."
rm -f "dist/$APP_NAME.dmg"
hdiutil create \
    -volname "$APP_NAME" \
    -srcfolder dist/dmg-staging \
    -ov -format UDZO \
    "dist/$APP_NAME.dmg" >/dev/null

echo
echo "Done!"
echo "  App: dist/$APP_NAME.app"
echo "  DMG: dist/$APP_NAME.dmg"
ARCH="$(uname -m)"
VERSIONED_DMG="dist/Inbox-Brief-${VERSION}-macOS-${ARCH}.dmg"
cp "dist/$APP_NAME.dmg" "$VERSIONED_DMG"
echo "  Release DMG: $VERSIONED_DMG"
