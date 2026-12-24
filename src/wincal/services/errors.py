"""Errors shared by the connectors, so the sync layer can tell 'offline' from 'sign in again'."""


class ServiceError(Exception):
    """The service answered with an unexpected error."""


class AuthRequired(ServiceError):
    """Credentials are missing, revoked or expired: the user must connect again."""


class ServiceUnavailable(ServiceError):
    """Network problem or service outage: retry later, keep using cached data."""


class NotSent(ServiceUnavailable):
    """The request certainly had no effect. A plain ServiceUnavailable may be a lost answer."""


class NotFound(ServiceError):
    """The item is not there (any more): deleted elsewhere, or never existed."""


class Forbidden(ServiceError):
    """The account may not do this, e.g. change an event someone else organizes."""


class AlreadyExists(ServiceError):
    """An item with this id was created before: an earlier try did get through."""


class Conflict(ServiceError):
    """The item changed elsewhere since the user opened it: saving would overwrite that change."""


def check_conflict(
    what: str,
    touched: set[str],
    original: dict[str, object],
    current: dict[str, object],
    wanted: dict[str, object] | None = None,
) -> None:
    """Refuse a save when a field the user changed is no longer as they saw it. Fields only the other
    side changed are fine: the save leaves them out. So is a field that already has the value `wanted`:
    an earlier try got through, or both sides made the same change."""
    clashing = [
        name
        for name in original
        if name in touched
        and original[name] != current[name]
        and not (wanted is not None and wanted[name] == current[name])
    ]
    if clashing:
        raise Conflict(
            f"The {' and '.join(clashing)} of this {what} changed elsewhere in the meantime. "
            "Close this form and open it again to see the latest version."
        )
