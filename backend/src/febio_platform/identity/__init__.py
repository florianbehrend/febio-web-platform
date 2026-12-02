"""Identity: accounts, sessions and sign-in; the only module that knows about authentication.

Public interface: see ``specs/004-user-auth/contracts/identity-module.md``. Other modules use
only the names exported here; everything else is in ``internal/`` (ADR-006). Layer: below the
feature modules and above ``core`` (research R9), so every feature may import this module's
public surface, but this module never imports a feature.
"""
