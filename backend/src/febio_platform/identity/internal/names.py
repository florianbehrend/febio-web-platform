"""Sign-in name normalisation, shared by accounts and sessions (REQ-AU-004)."""


def normalise_sign_in_name(sign_in_name: str) -> str:
    """Trim and case-fold, so that names differing only in case or spaces match."""
    return sign_in_name.strip().casefold()
