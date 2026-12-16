"""Inbox Brief — a calm, local-first daily email digest."""

__version__ = "1.0.0"

try:  # Build scripts write this file so packaged apps report their real version.
    from ._version import __version__  # noqa: F811
except ImportError:  # pragma: no cover - normal source checkout
    pass

APP_NAME = "Inbox Brief"
BUNDLE_ID = "com.tejaswini.inboxbrief"
