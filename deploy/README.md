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
