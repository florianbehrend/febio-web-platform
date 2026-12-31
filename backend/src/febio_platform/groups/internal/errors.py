"""Exceptions of the groups module. No message names a group, except "already exists"."""


class GroupNotFound(LookupError):
    """No group with this ID exists."""


class MemberNotFound(LookupError):
    """The account is not a member of the group."""


class AccountUnknown(LookupError):
    """No account with this ID exists."""


class AccountInactive(Exception):
    """A deactivated account cannot be added or made a manager (REQ-GR-004, REQ-GR-081)."""


class GroupNameTaken(Exception):
    """Another group has this name, ignoring letter case (REQ-GR-003). Readable message."""


class NotGroupManager(Exception):
    """The actor is not a manager of the group (REQ-GR-009)."""


class LastManager(Exception):
    """The change would leave the group without a manager (REQ-GR-007)."""
