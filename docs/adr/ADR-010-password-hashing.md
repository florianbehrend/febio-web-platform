---
status: accepted
date: 2026-12-02
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent)
informed: Course supervisors
---

# ADR-010: Hash passwords with Argon2id using argon2-cffi

## Context and Problem Statement

Spec 004 (user authentication) adds local accounts with passwords. Passwords must be stored
only in a form from which they cannot be recovered (REQ-AU-026), sign-in must stay fast for
users and slow for someone guessing, and the response time for unknown accounts must match
that for wrong passwords (REQ-AU-003). Which algorithm and which library should we use?

## Decision Drivers

1. Current best practice for password storage (OWASP Password Storage Cheat Sheet, RFC 9106).
2. As little security-critical code of our own as possible.
3. Works on Python 3.13 in our `python:3.13-slim` image without a compiler.
4. Supports passwords up to 128 characters (REQ-AU-052).
5. Open-source licence that allows commercial use (constitution).

## Considered Options

- Argon2id with **argon2-cffi**
- scrypt with `hashlib.scrypt` (standard library)
- bcrypt with **bcrypt**
- **passlib** (multi-algorithm wrapper)
- **pwdlib** (wrapper around argon2-cffi and bcrypt)

## Decision Outcome

Chosen option: **Argon2id with argon2-cffi**, using its default `PasswordHasher` parameters
(RFC 9106 second recommendation: time cost 3, 64 MiB memory, parallelism 4). Hashes are stored
as PHC strings (`$argon2id$v=19$m=65536,t=3,p=4$...`), which carry their own salt and
parameters. On successful sign-in, `check_needs_rehash` upgrades hashes when the defaults
change.

### Consequences

- Good, because Argon2id is the first recommendation of OWASP and RFC 9106 and resists GPU
  guessing.
- Good, because the library handles salts, encoding, constant-time comparison and parameter
  upgrades; our code only calls `hash`, `verify` and `check_needs_rehash`.
- Good, because prebuilt wheels exist for CPython 3.13 on Linux x86-64 and arm64.
- Bad, because each verification uses 64 MiB of memory for about 50 ms. Tens of users make
  this irrelevant, but a flood of sign-in requests costs memory. Rate limiting (REQ-AU-040,
  REQ-AU-041) bounds it.
- Neutral, because it adds two small packages to the image (`argon2-cffi`,
  `argon2-cffi-bindings`) plus `cffi`/`pycparser`.

### Confirmation

- `argon2-cffi` is listed in `backend/pyproject.toml` and locked in `uv.lock`.
- Integration tests check that stored hashes start with `$argon2id$`, that a wrong password is
  refused, and that unknown and known accounts take a similar time (SC-003).

## Pros and Cons of the Options

### Argon2id with argon2-cffi

- Good, because it is the reference binding, actively maintained by the author of `attrs` and
  `structlog` (already used here, ADR-004).
- Good, because it has a small, hard-to-misuse API.
- Bad, because it is one more native dependency.

### scrypt with `hashlib.scrypt`

- Good, because it needs no dependency.
- Bad, because we would write our own salt handling, encoding, parameter storage and
  upgrade path: exactly the security-critical code we want to avoid.

### bcrypt

- Good, because it is widely used and well understood.
- Bad, because it silently ignores everything after 72 bytes, which conflicts with the
  128-character maximum and multibyte characters.

### passlib

- Bad, because it is unmaintained and relies on the `crypt` module, which Python 3.13 removed.

### pwdlib

- Good, because it has a neat API and is MIT-licensed.
- Bad, because it only wraps argon2-cffi for our single algorithm, so it adds a layer without
  adding value.

## More Information

- Spec: [specs/004-user-auth](../../specs/004-user-auth/spec.md); research R3 and R4.
- Licences: argon2-cffi (MIT), argon2-cffi-bindings (MIT), cffi (MIT-0), pycparser (BSD-3-Clause).
- Numbering: ADR-007 to ADR-009 are used on the branch `feat/simulation-input-setup` (spec
  003), which is not merged yet.
