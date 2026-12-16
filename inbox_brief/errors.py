"""User-facing error types.

Every error that reaches the UI carries a clear, non-technical message.  Raw
exception details are never shown to the user (and passwords are never logged).
"""


class InboxBriefError(Exception):
    """Base class for errors that are safe and useful to show in the UI."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ValidationError(InboxBriefError):
    """The user typed something that needs correcting."""


class AuthenticationError(InboxBriefError):
    """Gmail rejected the Gmail address / App Password pair."""


class ConnectionFailure(InboxBriefError):
    """Gmail could not be reached or the session was interrupted."""


class FetchError(InboxBriefError):
    """Gmail was reached, but the inbox could not be read."""


class SendError(InboxBriefError):
    """The digest could not be delivered over SMTP."""


class CredentialStorageError(InboxBriefError):
    """The OS credential store could not be read or written."""


class StorageError(InboxBriefError):
    """Local settings or cache files could not be read or written."""
