# Inbox Brief

**Your day in email, summarized into one calm daily read.**

Inbox Brief is a desktop app for **macOS and Windows**, built with **Python + CustomTkinter**. It connects to your Gmail account, reads **today's inbox** the moment you open it, and turns the whole day's mail into a short, skimmable brief: a one-paragraph TL;DR, the action items and deadlines waiting on you, and a one-line gist of every message.

Everything is summarized **locally on your computer** with transparent, deterministic rules — no email text and no credentials are ever sent to a third-party AI service.

---

## Highlights

- **Auto-summarizes every launch.** Open the app and it fetches today's messages, builds a fresh brief and shows it — no "summarize" button to remember.
- **A short daily prompt, not another feed.** A two-sentence TL;DR, stat row (emails / need action / read time), action items with deadlines, "Top of the day" highlights and a compact "Also in your inbox" list that still covers newsletters and social notices.
- **Deadlines surfaced automatically.** Dates like "by Friday", "due 20 Dec", "within 3 days", "EOD" and "this Saturday" become due-date pills and are copied into the plain-text brief.
- **Copy or email the digest.** One click copies a tidy plain-text brief to the clipboard; another emails a designed HTML + plain-text version to your chosen address via Gmail SMTP.
- **Private by design.**
  - Reads Gmail **read-only** over IMAP and uses `BODY.PEEK[]`, so opening Inbox Brief never marks messages as read.
  - Your Google **App Password** lives in the **macOS Keychain** or **Windows Credential Manager**, never in a file.
  - Only non-secret settings and today's cached brief are written to the platform's app-data folder with owner-only permissions where supported.
  - Email leaves your computer only when you explicitly click **Email digest**.
- **Preview mode.** `--demo` runs a realistic sample inbox through the real summarizer so you can try the app before connecting Gmail.
- **Friendly failure handling.** Network, sign-in and credential-store errors are plain-language messages. If a refresh fails, Inbox Brief falls back to today's saved brief with a banner, or offers a retry screen when there is nothing cached yet.
- **Installers for both platforms.** macOS gets a drag-and-drop `.dmg` (Apple Silicon and Intel); Windows gets an Inno Setup installer plus a portable `.zip`. GitHub Actions builds and publishes them automatically.

---

## Install from a release

Every version is published as **two releases** on the repository's **Releases** page:

- **Inbox Brief `<version>` for macOS** — `Inbox-Brief-<version>-macOS-arm64.dmg` (Apple Silicon) and `Inbox-Brief-<version>-macOS-x64.dmg` (Intel)
- **Inbox Brief `<version>` for Windows** — `Inbox-Brief-<version>-windows-x64-Setup.exe` and `Inbox-Brief-<version>-windows-x64-portable.zip`

### macOS

1. Open the `.dmg`.
2. Drag **Inbox Brief** onto the **Applications** shortcut.
3. Open **Inbox Brief** from Applications.
4. On first launch, connect Gmail with a Google App Password (see below).

The macOS app is signed **ad-hoc**, not with a paid Apple Developer certificate. On another Mac, Gatekeeper may block the first launch with a message such as *"Apple cannot check it for malicious software"*.

- **Right-click (or Control-click) "Inbox Brief" in Applications → Open → Open.** This is only needed once.
- If macOS says the app is damaged or won't open after downloading, clear the quarantine flag in Terminal:

  ```bash
  xattr -dr com.apple.quarantine "/Applications/Inbox Brief.app"
  ```

Only bypass Gatekeeper for a DMG from a source you trust.

### Windows

1. Run `Inbox-Brief-<version>-windows-x64-Setup.exe` and follow the installer.
2. Launch **Inbox Brief** from the Start menu or desktop shortcut.
3. Or unzip the portable package and run `Inbox Brief.exe` without installing.

The Windows build is **not code-signed**. SmartScreen may show *"Windows protected your PC"* on first run; choose **More info → Run anyway** only if you trust the download. The installer itself is a standard Inno Setup package and can be uninstalled from **Settings → Apps**.

Requirements: **macOS 11+** (Apple Silicon or Intel) or **Windows 10/11 64-bit**.

---

## Getting a Google App Password

Inbox Brief never asks for your regular Google password. It needs a 16-character **App Password**:

1. Open your Google Account → **Security**.
2. Turn on **2-Step Verification** (required by Google before App Passwords are available).
3. Visit <https://myaccount.google.com/apppasswords>.
4. Create an App Password (name it something like "Inbox Brief") and copy the 16-character code.
5. Paste it into Inbox Brief. Spaces are fine — they are removed automatically.

> If you use a Google Workspace account, your administrator may need to allow App Passwords. Accounts enrolled in Google's Advanced Protection Program cannot use App Passwords.

The token is stored by the operating system:

- **macOS:** login Keychain, service `com.tejaswini.inboxbrief.gmail`, account = your Gmail address.
- **Windows:** Windows Credential Manager, generic credential target `com.tejaswini.inboxbrief.gmail/<your-gmail-address>`.

---

## Why Gmail IMAP **and** SMTP?

Gmail's SMTP server (`smtp.gmail.com`) can only **send** mail — it cannot read your inbox. So Inbox Brief uses the two standard Gmail protocols, with the same address and App Password:

| Direction | Protocol | Server | Purpose |
|---|---|---|---|
| Read | IMAP over SSL | `imap.gmail.com:993` | Fetch today's INBOX messages read-only |
| Send | SMTP over SSL | `smtp.gmail.com:465` | Deliver the digest only when you click **Email digest** |

Reading is deliberately narrow: Inbox Brief opens `INBOX` in read-only mode, searches `SINCE <yesterday>` (to account for server time zones), fetches at most the 200 most recent candidates with `BODY.PEEK[]`, and keeps only messages whose received time falls on **today's local date**. Spam, Trash and custom labels are not read, and attachments are not opened.

---

## Using Inbox Brief

### First launch
The onboarding screen explains the three steps (connect securely → open and it's done → act with clarity) and asks for your Gmail address and App Password. Credentials are **verified with Gmail before anything is saved**. If sign-in fails you stay on the form with a plain-language explanation; nothing is written to the credential store or disk.

### Every launch after that
Inbox Brief opens, shows a "Reading today's inbox…" state and automatically fetches, summarizes and displays today's brief.

- **TL;DR hero** — "10 emails arrived today, and 4 need your attention. Top of the list: …" plus emails / need-action / read-time stats.
- **Copy brief** — copies a formatted plain-text brief to the clipboard.
- **Email digest** — sends the digest over Gmail SMTP to the "Send digests to" address (defaults to your Gmail address).
- **↻ Refresh** — fetch and summarize again at any time.
- **Needs your attention** — each action request with sender, subject and a due-date pill. Shows "You're all clear" when nothing needs doing.
- **Top of the day** — full cards for high/normal-priority mail with sender avatar, category pill (Action needed, Work, Meetings, Finance, Personal, Updates, Social, Newsletters), subject, gist and time.
- **Also in your inbox** — compact rows for the remaining messages so the whole day is represented.

### If a refresh fails
- If **today's brief is already cached** (or was shown earlier in this session), Inbox Brief keeps showing it with a banner explaining what went wrong and when the saved brief was generated.
- If there is **no brief for today**, an error card offers **Try again** and **Open settings**.

### Settings
- Update your Gmail address, App Password, or digest delivery address. Changing the Gmail address requires its App Password; new credentials are verified with Gmail before saving, and a failed save rolls back the credential-store change.
- **Disconnect Gmail** removes the stored App Password, settings and cached brief, and returns to the onboarding screen.
- **On launch** and **Privacy & security** cards document the read-only, local-first behavior and show the data folder.

### Preview mode (no Gmail needed)

```bash
python main.py --demo
# or, once installed:
open -a "Inbox Brief" --args --demo          # macOS
```

Preview mode runs ten realistic sample emails through the real summarizer and shows a "Preview mode" badge. Copy works; clicking **Email digest** explains how to connect Gmail. **Settings** in preview mode opens the connect screen.

---

## Run from source

Requires **Python 3.10+** and Tk 8.6. The `python.org` installer, the system Python on macOS, and the python.org Windows installer all include Tk; CustomTkinter provides the modern widgets.

### macOS / Linux

```bash
cd email_summarizer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Generate the bundled icon if assets/ is missing
python build/make_icon.py

python main.py              # launch the app
python main.py --demo       # preview with the sample inbox
python main.py --self-test  # offline smoke test, no window, no network
python main.py --version    # print the version
```

### Windows (PowerShell)

```powershell
cd email_summarizer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python build\make_icon.py

python main.py
python main.py --demo
python main.py --self-test
python main.py --version
```

> Tkinter must be available in the Python you use. If `python main.py` reports that Tk is missing, install Python from python.org or use your distribution's `python3-tk` package.

### Tests

The test suite uses only the standard library's `unittest`:

```bash
python -m unittest discover -s tests -v
```

It covers text cleanup and validation, the summarizer's classification/action/deadline heuristics, Gmail MIME parsing and IMAP fetch logic (fake IMAP server), SMTP delivery (fake SMTP server), storage and credential-store wrappers (macOS Keychain and Windows Credential Manager), the service layer (connect/refresh/send/update/disconnect with rollback paths), exports, CLI flags, and headless CustomTkinter UI flows. GitHub Actions runs the suite on both the macOS and Windows runners as part of every release build.

---

## Build installers locally

### macOS DMG

```bash
cd email_summarizer
./build_macos_dmg.sh
```

What the script does:

1. Creates a local `.build-venv` and installs `requirements.txt` + PyInstaller.
2. Regenerates the app icon (`assets/app_icon.png`, `build/AppIcon.icns`, `build/AppIcon.ico`).
3. Builds `dist/Inbox Brief.app` with PyInstaller (`--windowed`, bundle ID `com.tejaswini.inboxbrief`, bundled icon asset, `--collect-all customtkinter`).
4. Sets `Info.plist` metadata (version, category, minimum macOS, copyright) and ad-hoc signs the app.
5. Runs the **packaged** app with `--self-test` to verify the frozen bundle works offline.
6. Stages **Inbox Brief.app**, an `/Applications` symlink, a volume icon and a Read Me file, then creates a compressed `dist/Inbox Brief.dmg` plus a versioned copy.

Set `APP_VERSION=1.2.3` to stamp a different version into the app and DMG name. Setting `PYTHON=/path/to/python` chooses the Python used for the build virtualenv.

### Windows executable + installer

```powershell
cd email_summarizer
.\build_windows.ps1
```

Requires **Inno Setup 6** (`ISCC.exe`). The script:

1. Creates `.build-venv`, installs `requirements.txt` + PyInstaller.
2. Regenerates `build/AppIcon.ico`.
3. Builds a one-folder `dist\Inbox Brief\Inbox Brief.exe` with PyInstaller.
4. Runs the packaged `--self-test`.
5. Creates `dist\Inbox-Brief-<version>-windows-x64-portable.zip`.
6. Compiles `dist\Inbox-Brief-<version>-windows-x64-Setup.exe` from `build/windows/InboxBrief.iss`.

Set `$env:APP_VERSION = "1.2.3"` before running to build a different version.

### GitHub Actions releases

The workflow at `.github/workflows/release.yml` builds all installers and publishes them to the repository's **Releases** page as two releases per version:

| Release title | Tag | Assets |
|---|---|---|
| `Inbox Brief <version> for macOS` | `v<version>-macos` | Apple Silicon DMG (`macos-latest`) + Intel DMG (`macos-15-intel`) |
| `Inbox Brief <version> for Windows` | `v<version>-windows` | x64 installer + portable zip (`windows-latest`) |

It runs when:

- you **push to `main`** — publishes/updates both releases for the version in `inbox_brief/__init__.py` (currently `1.0.0`);
- you **push a tag** such as `v1.0.0` — publishes that version as the macOS release and the Windows release;
- you click **Actions → Build and Release → Run workflow** and optionally type a version.

The first push to `main` creates both releases for the current version; later pushes update those two releases' assets. To publish a brand-new pair, bump `__version__` in `inbox_brief/__init__.py` (and optionally commit a tag) and push.

The workflow uses the automatic `GITHUB_TOKEN` with `contents: write`. If your organization restricts workflow permissions, enable **Read and write permissions** under **Settings → Actions → General → Workflow permissions**. No signing secrets are required; the builds are ad-hoc/unsigned and the release notes explain the first-launch prompts.

---

## Privacy & security in detail

| Concern | How Inbox Brief handles it |
|---|---|
| Password storage | Google App Password in the OS credential store: macOS login Keychain via `/usr/bin/security`, or Windows Credential Manager via `advapi32`/ctypes. No password is ever written to JSON, logs or error messages. |
| Inbox access | IMAP over TLS to `imap.gmail.com:993`, `SELECT INBOX` with `readonly=True`, `UID SEARCH SINCE` and `UID FETCH … BODY.PEEK[]` so messages stay unread. |
| Summarization | Local, deterministic extractive heuristics (no network calls, no generative model). Gists are extracted sentences — the app does not invent facts. |
| Email sending | Only on an explicit **Email digest** click. SMTP over TLS to `smtp.gmail.com:465`. |
| Local files | macOS: `~/Library/Application Support/Inbox Brief/`. Windows: `%APPDATA%\Inbox Brief\`. Contains `settings.json` (account, send-to address, timestamps) and `digest.json` (today's brief). Files are written atomically with owner-only permissions where the OS supports them. Override the folder with the `INBOX_BRIEF_DATA_DIR` environment variable. |
| Failure handling | A single malformed message cannot break the brief; a corrupt cache file is ignored; failed writes never lose the freshly generated brief. |
| Uninstall / reset | **Disconnect Gmail** in Settings removes the stored password, settings and cached brief. Deleting the app alone does not. |

---

## How the summarizer works

For each message, `inbox_brief/summarizer.py`:

1. **Cleans the body** — strips quoted replies, signatures, "sent from my…", unsubscribe and other bulk-mail footers; converts HTML to tidy text; drops scripts/styles.
2. **Classifies** the message into `work`, `meetings`, `finance`, `personal`, `updates`, `social` or `newsletters` using sender signals (no-reply/notification/newsletter addresses, social domains, `List-Unsubscribe`) and vocabulary cues.
3. **Finds an ask** — regex patterns for concrete requests ("please review…", "can you...", "need your approval", "are you free…", "please confirm your availability by…", payment/overdue prompts) while ignoring marketing "click here" language. A "No action is needed" marker overrides false positives.
4. **Extracts a deadline** — explicit markers ("by Friday", "due 20 Dec", "within 3 days", "EOD", "before December 22", "by 5 p.m. tomorrow"), then a plain weekday in the request itself ("this Saturday").
5. **Scores sentences extractively** — subject overlap, repeated salient words, category cues, numbers/dates, position and sentence shape choose the gist.
6. **Builds the digest** — sorts high → normal → low priority, collects action items, and writes a TL;DR that names the top two items.

Newsletters and social notices are always low priority and never become action items unless there is a genuinely urgent signal (for example a failed payment notice).

---

## Limitations

- Heuristics are tuned for **English** email and can miss implicit requests, sarcasm, or unusual date phrasing ("end of next week" is not resolved to a date).
- Gist quality depends on the email's own writing; it is extractive by design rather than abstractive.
- Only the **INBOX** label is read, not Spam/Trash/other labels; attachments are not read; at most the **200 most recent** candidate messages for today are fetched.
- Requires a Google account where App Passwords are allowed (2-Step Verification on; not Advanced Protection; Workspace admin policy permitting).
- Live Gmail sign-in/fetch/send have not been exercised against a real account in automated tests; they are covered with fake IMAP/SMTP servers and manual protocol review. Windows Credential Manager is exercised on the GitHub Actions Windows runner.
- The macOS app is ad-hoc signed; the Windows installer is unsigned. Neither is notarized/Authenticode-signed, so Gatekeeper/SmartScreen may prompt on first launch.
- The Windows build is **x64**. Windows on ARM can run it through x64 emulation. The macOS builds are native arm64 and x64.
- "Send digests to" accepts any address, but Gmail will only deliver from your account as Gmail permits.

---

## Project structure

```text
email_summarizer/
├── main.py                         # CLI entry point (app, --demo, --self-test, --version)
├── requirements.txt
├── build_macos_dmg.sh              # PyInstaller .app + DMG pipeline
├── build_windows.ps1               # PyInstaller .exe + Inno Setup installer pipeline
├── assets/app_icon.png             # Generated icon used in UI and bundles
├── build/
│   ├── make_icon.py                # Draws icon (Pillow) → PNG, .icns, .ico
│   └── windows/InboxBrief.iss      # Inno Setup installer script
├── .github/workflows/release.yml   # CI: macOS + Windows builds → two GitHub Releases
├── inbox_brief/
│   ├── __init__.py                 # APP_NAME, BUNDLE_ID, __version__
│   ├── errors.py                   # User-facing error types
│   ├── models.py                   # EmailMessage, EmailSummary, ActionItem, Digest
│   ├── text.py                     # Validation, HTML stripping, reply cleanup, sentences
│   ├── summarizer.py               # Classification, gist, actions, deadlines, TL;DR
│   ├── gmail.py                    # Read-only Gmail IMAP client + MIME parsing
│   ├── smtp_sender.py              # Gmail SMTP digest delivery
│   ├── formatting.py               # Date formatting, plain text / HTML / MIME exports
│   ├── storage.py                  # Atomic JSON settings + digest cache
│   ├── credentials.py              # macOS Keychain / Windows Credential Manager stores
│   ├── paths.py                    # App-data and bundled resource paths
│   ├── service.py                  # Connect / refresh / send / update / disconnect
│   ├── sample_data.py              # Ten sample emails for --demo and self-test
│   ├── self_test.py                # Offline verification for packaged apps
│   └── ui/
│       ├── theme.py                # Palette and typography (forest / paper / amber)
│       ├── widgets.py              # Reusable CustomTkinter helpers
│       ├── onboarding_view.py      # First-run connection screen
│       ├── brief_view.py           # Today's brief: loading, error, empty, content
│       ├── settings_view.py        # Connection, launch behavior, privacy
│       └── app.py                  # Window shell, sidebar, background worker queue
└── tests/                          # unittest suite
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Gmail rejected that sign-in…" | Make sure 2-Step Verification is on and you pasted a 16-character **App Password**, not your Google password. Create a fresh one and update it in Settings. |
| "Couldn't reach Gmail…" | Check your internet connection, then click **Refresh**. VPNs or firewall rules blocking ports 993/465 can also cause this. |
| "Your App Password is missing from the macOS Keychain…" | Unlock Keychain Access, then go to Settings and enter your App Password again (or reconnect Gmail). |
| "Your App Password is missing from Windows Credential Manager…" | Open Credential Manager → Windows Credentials and confirm the `com.tejaswini.inboxbrief.gmail/...` entry exists, then reconnect Gmail in Settings. |
| Digest email doesn't arrive | Check Spam/Promotions, confirm the "Send digests to" address in Settings, and try sending again. |
| macOS blocks the first launch | Right-click → Open, or clear quarantine with `xattr -dr com.apple.quarantine "/Applications/Inbox Brief.app"`. |
| Windows SmartScreen blocks the installer | Choose **More info → Run anyway**, or build from source. The binary is unsigned. |
| App shows an old brief with a yellow banner | A refresh failed; the banner shows why and the time of the saved brief. Click **↻ Refresh** to retry. |
| Want a clean reset | In the app: Settings → **Disconnect Gmail**. Manually: delete the platform app-data folder and the matching credential entry. |
| Preview mode shows sample data | That's expected with `--demo` or after clicking Settings from preview. Connect Gmail on the onboarding screen to switch to your inbox. |
| GitHub release did not appear | Check **Actions → Build and Release**. The workflow needs `contents: write` permission; see the release section above. |

---

## Version

**Inbox Brief 1.0.0** · Bundle ID `com.tejaswini.inboxbrief` · Built with Python & CustomTkinter for macOS and Windows.
