#!/usr/bin/env python3
"""Inbox Brief — entry point.

Usage:
    python main.py              Launch the app (auto-summarizes today's inbox).
    python main.py --demo       Open a preview using the built-in sample inbox.
    python main.py --self-test  Run the offline smoke test without opening a window.
    python main.py --version    Print the version and exit.
"""

from __future__ import annotations

import argparse
import sys

from inbox_brief import APP_NAME, __version__


class _NullStream:
    """A tiny write-only stream for windowed bundles without a console."""

    encoding = "utf-8"

    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


def _ensure_standard_streams() -> None:
    """Windowed bundles on Windows have no stdout/stderr; avoid None writes."""

    if sys.stdout is not None and sys.stderr is not None:
        return
    if sys.stdout is None:
        sys.stdout = _NullStream()
    if sys.stderr is None:
        sys.stderr = _NullStream()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="inbox-brief",
        description=(
            "Inbox Brief connects to Gmail, reads today's inbox, and prepares "
            "a short daily digest on launch."
        ),
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Preview the app with the built-in sample inbox (no Gmail account needed).",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run an offline smoke test of the bundled app and exit.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {__version__}",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _ensure_standard_streams()
    args = _parse_args(argv)

    if args.self_test:
        # Imported lazily and kept free of Tk so this works in a headless
        # build environment and inside the packaged .app.
        from inbox_brief.self_test import run_self_test

        try:
            return run_self_test()
        except AssertionError as exc:
            print(f"Self-test failed: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # pragma: no cover - defensive top-level guard
            print(f"Self-test error: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1

    if sys.version_info < (3, 10):
        print(
            f"{APP_NAME} needs Python 3.10 or newer (found {sys.version.split()[0]}).",
            file=sys.stderr,
        )
        return 1

    try:
        from inbox_brief.ui.app import InboxBriefApp
    except Exception as exc:  # pragma: no cover - environment-specific fallback
        print(
            f"Couldn't load the {APP_NAME} interface: {exc}\n"
            "Install the requirements with: pip install -r requirements.txt",
            file=sys.stderr,
        )
        return 1

    try:
        app = InboxBriefApp(demo=args.demo)
    except Exception as exc:  # pragma: no cover - e.g. no display available
        print(f"Couldn't open the {APP_NAME} window: {exc}", file=sys.stderr)
        return 1

    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
