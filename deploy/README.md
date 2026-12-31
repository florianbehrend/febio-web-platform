# deploy/

Files for the staging instance (spec [005-staging-deployment](../specs/005-staging-deployment/spec.md),
[ADR-012](../docs/adr/ADR-012-deployment-target.md)). How to use them is in the README section
"Staging instance"; the interfaces are in
[contracts/deployment.md](../specs/005-staging-deployment/contracts/deployment.md).

| File | Purpose |
| ---- | ------- |
| `compose.prod.yaml` | Production override of `../compose.yaml`: images from GHCR, Caddy, closed internal ports, secure cookies |
| `compose.ci.yaml` | The same stack for CI and local checks: built locally, Caddy on <http://localhost:8080> |
| `Caddyfile` | HTTPS for `SITE_ADDRESS`, proxy to the frontend |
| `scripts/deploy.sh` | Pull and start one image tag (called by the deploy workflow) |
| `scripts/backup.sh` | Consistent backup of the database and `filedata` |
| `scripts/restore.sh` | Restore such a backup |

On the VM, `compose.yaml`, `compose.prod.yaml`, the `Caddyfile` and `scripts/` are copied side
by side into `/opt/febio`, next to an `.env` that never leaves the VM.

## First administrator

A new instance has no administrator. Name the first one on the VM; after that,
administrators manage accounts in the app (spec
[013-administrator-role](../specs/013-administrator-role/spec.md), REQ-AD-002):

```bash
docker compose exec api python -m febio_platform.app.accounts create \
  --sign-in-name NAME --display-name NAME
docker compose exec api python -m febio_platform.app.accounts grant-admin --sign-in-name NAME
```

The commands refuse to deactivate the last active administrator or to take the role from
them; an administrator who still has a temporary password does not count (REQ-AD-004). `set-password` stays the way back in when no administrator can sign in
(REQ-AD-024).
