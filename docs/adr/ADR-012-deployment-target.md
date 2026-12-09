---
status: accepted
date: 2026-12-03
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent, spike for issue #22)
informed: Course supervisors, project partner contact
---

# ADR-012: Deploy the Compose stack to one VM, with Caddy for HTTPS

## Context and Problem Statement

The course minimum requires "a running and deployed system whose structure matches the
documentation", with CI/CD and releases with changelogs. The mid-term presentation is on
2026-12-16, the final one on 2027-02-03. Today the stack runs only locally with
`docker compose up`.

The stack in [`compose.yaml`](../../compose.yaml):

- `db` (PostgreSQL 17) and `broker` (Valkey 8);
- `migrate`, a one-shot container that runs `alembic upgrade head`; `api`, `worker` and
  `scheduler` start only after it succeeds (REQ-BF-022, REQ-BF-023);
- `api` (FastAPI/Uvicorn), `worker` (Celery) and `scheduler` (Celery beat), all from one
  backend image;
- the named volume `filedata`, mounted by `api` and `worker` (spec 003, research R6);
- `frontend` (Angular behind nginx), which proxies `/api/` to `api` on the same origin
  (ADR-009). It has a fixed address (`PROXY_ADDRESS`) on a fixed subnet, and only that address
  is trusted for `X-Forwarded-For` (`FORWARDED_ALLOW_IPS`, spec 004 research R5).

The deployment must also give the session cookie (`Secure`, `SameSite=Strict`, ADR-011) one
HTTPS origin, run migrations on each release, keep PostgreSQL and `filedata` on durable
storage with backups, and later run long, CPU-bound FEBio jobs (minutes to an hour) in the
worker.

The project partner named Kubernetes and Azure App Service as possible platforms. The team will not pay
with its own money, and the Azure for Students credit of the person who drafted this has
expired.

Where and how do we deploy the stack until 2027-02-03?

## Decision Drivers

1. **Cost**: zero out-of-pocket cost for about two months (December 2026 to early February
   2027).
2. **Fit to the stack**: Compose services, a one-shot migration, a volume shared by `api` and
   `worker`, the fixed proxy address, same-origin HTTPS.
3. **Structure matches the documentation**: what runs in the deployment should be what
   `compose.yaml`, the specs and the ADRs describe, not a re-modelled version of it.
4. **Effort** for a student team in the weeks before the mid-term (2026-12-16).
5. **Room for FEBio**: long CPU-bound jobs need whole cores, enough memory and no hard
   request or job timeouts; FEBio must run on the CPU architecture.
6. **Operations**: backups, basic monitoring, migrations on release, access for several team
   members without sharing personal accounts.

## Considered Options

- **A. One VM + Docker Compose + Caddy** (reverse proxy with automatic Let's Encrypt
  certificates), on one of these hosts:
  - A1. Azure for Students VM in one team member's subscription (x86_64)
  - A2. LRZ Compute Cloud or a TUM ITO VM through the supervising chair (x86_64)
  - A3. A team member's own x86_64 computer, published with Tailscale Funnel or a Cloudflare
    Tunnel
  - A4. Oracle Cloud Infrastructure (OCI) Always Free, Ampere A1 (arm64)
  - A5. AWS Free plan or Google Cloud Free Trial VM (x86_64)
- **B. Azure Container Apps** with Azure Database for PostgreSQL and a managed Redis cache
- **C. Azure App Service** (Linux, custom containers / sidecars)
- **D. Kubernetes**: AKS, EKS, or k3s on a single VM
- **E. Free platform tiers**: GitHub (Codespaces, Actions, Pages), Render, Railway, Fly.io,
  Koyeb, Northflank, Heroku (GitHub Student Pack), Hugging Face Spaces, Google Cloud Run

Paid hosts such as Hetzner (from EUR 5.99 per month) were not considered further: the team
does not pay with its own money. No European provider (Scaleway, OVHcloud, IONOS, Hetzner,
Exoscale, STACKIT) has a student programme.

## Decision Outcome

Chosen option: **A. One VM + Docker Compose + Caddy**, hosted on **A5. a Google Cloud Free
Trial VM** (x86_64, e2-standard-2 with 2 vCPU and 8 GB in europe-west3, Frankfurt) from one
team member's trial. The instance ends with the trial (2027-03-03 at the latest), after the
final presentation. **Fallbacks**, only if the trial becomes unusable before then: A1. an
Azure for Students VM (x86_64) in a team member's subscription, A2. a VM from the supervising
chair, or A3. a team member's own x86_64 computer behind Tailscale Funnel.

Further decisions taken with this ADR (2026-12-03):

- **Domain**: a free domain from the GitHub Student Developer Pack (.tech or .me, free for one
  year), pointed at the VM's static IP address.
- **Images**: built by CI and pushed to the GitHub Container Registry (GHCR) as private
  packages, keeping the last two versions (see Required changes 3).
- **After the trial**: no move is planned; the instance ends with the trial. A backup and a
  tested restore still exist, so the team can move to a fallback host if needed.
- **Licences**: Caddy (`caddy:2`) is Apache-2.0 licensed, so commercial use is allowed. The
  fallback tunnels (Tailscale Funnel, Cloudflare Tunnel) are hosted services used under their
  providers' terms, not code dependencies.

Two hard requirements decide the host: it must be **free for the students** (a payment card
for verification is acceptable, but it must never be charged), and it must have **no
CPU-architecture problems** (x86_64, so that the official FEBio build and
its fast Pardiso solver with Intel MKL work; see the appendix for what arm64 costs).

Option A is the only option that runs the stack as documented: the deployed services, volumes
and network are the ones in `compose.yaml`, plus Caddy in front of the frontend. It fits the
whole stack on one machine and needs only skills the team already uses every day (Docker
Compose). Options B, C and D each require re-modelling the stack (managed database, file
shares instead of a local volume, no fixed proxy address) and cost more per month than one
student credit covers. No free platform tier (E) can run an always-on worker, PostgreSQL and a
shared volume with about 3 GB of memory, and GitHub's terms forbid production-facing hosting
on Codespaces and Actions.

Google Cloud Free Trial over Azure for Students, because it gives the most computing power
for free in the period that matters:

- USD 300 for 90 days, enough for a non-burstable 2 vCPU / 8 GB VM for the whole trial
  (about USD 65 per month in Frankfurt with disk and IP; an estimate, not checked against the
  price list). The trial was started on 2026-12-03; it covers the final presentation on
  2027-02-03 and ends on 2027-03-03 at the latest. One Azure credit pays for a VM of this
  size for only about five weeks.
- The card is never charged unless someone upgrades manually: "You will not be billed for
  any Google Cloud usage during your Free Trial", sign-up places only a temporary
  authorisation hold, and the trial account "auto-closes if you spend the $300 credit or 90
  days pass from signup and you don't upgrade to a Paid billing account".

Azure for Students is the follow-up because it needs no card and every team member can
activate their own USD 100 credit (12 months each): a B2s (2 vCPU, 4 GiB) with disk and IP
costs about USD 44 per month. AWS's Free plan also never charges (the account closes when the
credit is used up or after six months), but gives less: USD 100, plus up to USD 100 for
completed activities, which pays for an eligible 8 GiB m7i-flex.large for one to two months.

OCI Always Free (A4) is the strongest alternative on cost (free with no time limit, 12 GB),
but it is arm64. The spike showed that the web stack runs on arm64 unchanged, while FEBio
needs a self-built binary without Pardiso, and its skyline solver took 30 minutes for a
69,000-equation test model (see the appendix). It also needs a credit card for verification.
It becomes the better choice only if the solver spike (#21) shows that the O-ring models stay
small and work with the skyline solver, and someone accepts the card check.

Change the host, keeping the same Compose setup, if:

- the trial becomes unusable before the final presentation (credit used up, account closed):
  restore the backup into an Azure for Students VM (A1);
- the Azure for Students subscription does not allow a European region or a 2-vCPU VM
  (student subscriptions reportedly have a per-user region list and a small vCPU quota;
  check under Policy, "Allowed locations", and Usage + quotas before building anything):
  go to A2 or A3;
- the chair offers a VM (A2): prefer it, because it does not run out with a credit;
- FEBio jobs need more CPU or memory than the credit pays for: ask the chair (A2), or use a
  team member's desktop (A3) as the host.

Because the deployment is plain Docker Compose, moving between hosts means restoring a
database dump and the `filedata` archive and switching the DNS name; nothing in the
application changes.

### Consequences

- Good, because the deployed system is `compose.yaml` plus a small production override, so
  its structure matches the documentation (course requirement, driver 3).
- Good, because the fixed proxy subnet, `PROXY_ADDRESS` and `FORWARDED_ALLOW_IPS` keep
  working as designed in spec 004 research R5; the `filedata` volume stays a local Docker
  volume shared by `api` and `worker`.
- Good, because `migrate` already runs before `api`, `worker` and `scheduler` start, so
  `docker compose up -d` after pulling new images is the migration-on-release step.
- Good, because Caddy obtains and renews Let's Encrypt certificates on its own, so the
  session cookie gets HTTPS on one origin with a few lines of configuration.
- Good, because long FEBio jobs run in the Celery worker without the request or replica
  timeouts of PaaS platforms.
- Bad, because the worker shares the VM's 2 vCPUs with PostgreSQL, Valkey, the API, the
  scheduler and the proxies; nothing reserves cores for it. A long FEBio job can slow down
  requests. When FEBio runs (#21), limit the worker's CPU (Compose `cpus`) or choose a larger
  VM.
- Good, because x86_64 avoids any architecture work: one image per service, built on the
  standard GitHub runners, and FEBio can later use its official Linux build with Pardiso.
- Bad, because one VM is a single point of failure, and the team operates it: OS updates,
  disk space, Docker upgrades, backups. For a course project with tens of users this is
  acceptable.
- Bad, because the free period ends: the Google trial closes after 90 days (or USD 300), and
  its resources are deleted 30 days later; an Azure for Students subscription is disabled
  when its USD 100 are used. The team needs budget alerts and a documented, tested restore
  into the next host.
- Bad, because the trial or subscription belongs to one person. Access for the rest of the
  team goes through IAM roles in that project (Google) or resource group (Azure) and SSH keys
  on the VM, never through a shared password. Nobody may upgrade the trial to a paid account.
- Bad, because the Azure follow-up uses burstable B-series VMs: long solver runs use up CPU
  credits and are then throttled to the baseline.
- Neutral, because the project partner mentioned Kubernetes and Azure App Service. The same images
  can later run on either; this ADR only decides the course deployment.

### Required changes (input for #23 staging and #24 release v0.1.0)

Not implemented in this spike; listed so the follow-up issues can start:

1. **Production override** `compose.prod.yaml` (or `deploy/compose.yaml`):
   - `image:` from the container registry instead of `build:`;
   - a `caddy` service (image `caddy:2`) that publishes 80 and 443, with a fixed address in
     `STACK_SUBNET` outside `STACK_IP_RANGE`, a `Caddyfile` with
     `reverse_proxy frontend:8080`, and volumes for its certificates (`caddy_data`);
   - no published ports on `api` (8000) and `frontend` (4200): only Caddy is reachable. An
     override cannot drop ports by leaving them out, because Compose merges `ports` from all
     files; use `ports: !reset []` on both services (Compose 2.24 or later) and check with
     `docker compose -f compose.yaml -f compose.prod.yaml config` (checked in this spike: 2
     published ports without the reset, 0 with it);
   - `SESSION_COOKIE_SECURE=true`, `DUMMY_JOBS_ENABLED=false`, real secrets from a `.env`
     on the VM that is not in the repository.
2. **Client address behind two proxies**: nginx now replaces `X-Forwarded-For` with its own
   `$remote_addr`, which would be Caddy's address for every user. Configure nginx's real-IP
   module to trust only Caddy's fixed address (`set_real_ip_from <caddy address>;
   real_ip_header X-Forwarded-For;`), so `$remote_addr` is the browser again; then the API's
   `FORWARDED_ALLOW_IPS` stays as it is. Pass `X-Forwarded-Proto` from Caddy through. Extend
   the existing e2e test for the logged `client_address` to cover this path. This is a
   behaviour change of spec 004 research R5 and needs the spec updated in the same PR.
3. **Images**: a workflow that builds the backend and frontend images for `linux/amd64` and
   pushes them to GHCR as private packages (`ghcr.io/<owner>/febio-backend`, `…/febio-frontend`)
   with the commit SHA (and the version tag for releases, #24). Only if the team moves to an
   arm64 host (A4) add `linux/arm64`, preferably on a native `ubuntu-24.04-arm` runner rather
   than QEMU emulation (slow for the Angular and Python builds). Mind the quotas: the repository
   is private, so GitHub Packages storage counts against the owner's plan (500 MB on GitHub
   Free, 2 GB on GitHub Pro) and Actions minutes against the included compute usage. The backend
   image is about 1.5 GB uncompressed (CAD kernel and VTK); its Python packages alone are about
   280 MB compressed (vtk 146 MB, cadquery-ocp 67 MB), so a pushed backend version is roughly
   400 MB and the frontend about 25 MB (estimates). The owner's account has GitHub Pro (2 GB).
   Keep only the last two versions (for example with `actions/delete-package-versions`), and
   set the GitHub budget for Packages to USD 0 with "stop usage", so that exceeding the quota
   blocks pushes instead of charging a card.
4. **Deploy job**: after the images are pushed, connect over SSH with a deploy key stored as a
   secret of a GitHub Environment (`staging`) and run
   `docker compose -f compose.yaml -f compose.prod.yaml pull && … up -d --wait`. The
   `migrate` service applies migrations before the application starts; a failed migration
   leaves the old containers stopped and fails the job.
5. **Backups**: a nightly backup of PostgreSQL (`pg_dump`) and of the `filedata` volume (`tar`),
   kept for 7 days and copied off the VM (for example to a Cloud Storage bucket in the same
   Google Cloud project, or to a team member's machine). Uploads and imports change the database
   and the files in separate steps (including preview renames), so a dump and an archive taken
   while the app writes can disagree. Take both while `api`, `worker` and `scheduler` are
   stopped (a pause of about a minute at night), then start them again; the database and broker
   keep running. Document and test one restore before the mid-term.
6. **Monitoring**: a scheduled GitHub Actions workflow (or a free uptime service) that calls
   `GET /api/v1/health` over HTTPS and fails visibly; `docker compose logs` keeps the JSON
   logs (ADR-004), with log rotation configured in the Docker daemon.
7. **Admin account**: created once over SSH with the existing
   `python -m febio_platform.app.accounts create` command.
8. **Documentation**: README section on deploying and reaching the instance; new variables
   (for example `CADDY_ADDRESS`, `SITE_ADDRESS`) in `Settings` only if the backend reads them,
   otherwise in `.env.example` and `contracts/configuration-and-logs.md`.

### Decided Questions

The open questions of the spike were settled on 2026-12-03:

1. **Who hosts**: a team member's Google Cloud Free Trial, started 2026-12-03, ending
   2027-03-03 at the latest. Never upgrade it to a paid account; set budget alerts (for
   example at USD 150 and 250). Team members get access through IAM roles in the project and
   their own SSH keys.
2. **Region**: europe-west3 (Frankfurt).
3. **VM size**: e2-standard-2 (2 vCPU, 8 GB), x86_64.
4. **Domain**: a free GitHub Student Developer Pack domain (.tech or .me).
5. **Images**: GHCR, private packages, last two versions kept, Packages budget USD 0.
6. **Environments**: one instance for staging and the v0.1.0 release (#24).
7. **After the trial**: the instance ends with the trial; no follow-up host is planned.

### Confirmation

This decision is followed when:

- the deployed instance runs the services of `compose.yaml` (plus Caddy) from images built by
  CI, and the README describes exactly that;
- the instance is reachable only over HTTPS on one origin, and the API port is not published;
- a release tag triggers the build and deployment, and the `migrate` service runs on every
  deployment;
- a restore from the backup has been tested once.

## Pros and Cons of the Options

### A. One VM + Docker Compose + Caddy

- Good, because it runs `compose.yaml` unchanged plus an override; local, CI e2e and
  deployment use the same definition. (Drivers 2, 3)
- Good, because the volume, the fixed subnet and the one-shot migration work as they do
  locally. (Driver 2)
- Good, because there is no new platform to learn; Caddy needs about five lines of
  configuration. (Driver 4)
- Good, because CPU-bound jobs have no platform timeouts. (Driver 5)
- Bad, because the team must do OS updates, backups and monitoring itself. (Driver 6)
- Bad, because there is no automatic scaling or failover (not needed for tens of users).

#### A1. Azure for Students VM (x86_64)

- Good, because it needs no credit card: USD 100 credit for 12 months per student, renewable
  while the person is a student, and every team member can activate their own. (Driver 1)
- Good, because it is x86_64, so official FEBio Linux binaries and Pardiso (MKL) work.
  (Driver 5)
- Neutral, because a B2s (2 vCPU, 4 GiB) with a 64 GiB Standard SSD and a static IP costs
  about USD 44 per month, about USD 87 of the USD 100 credit until early February.
- Bad, because B-series VMs are burstable: long solver runs use up CPU credits and are then
  throttled to the baseline. A non-burstable D2as v6 costs about USD 89 per month with disk
  and IP, so one credit lasts about five weeks. (Driver 5)
- Bad, because student subscriptions reportedly allow only a small, per-user set of regions
  and a small vCPU quota without increases (community answers, not official docs), and
  resources are removed when the credit is used up. (Driver 6)
- Bad, because each credit is a separate subscription: moving to the next member's credit
  means a restore, not a transfer.

#### A2. LRZ Compute Cloud or TUM ITO VM via the chair

- Good, because it is x86_64 (Intel Xeon), in Munich, run by the university, and does not
  expire with a credit. Free for the students if the chair agrees to it. (Drivers 1, 5)
- Bad, because individual students cannot get access. LRZ needs a project of the chair whose
  head signs the application and whose master user enables accounts; LRZ bills the chair
  (since 2024-04, free only for projects with SuperMUC access). TUM ITO VMs are for chairs and
  service offices, by default 2 CPUs and 2-4 GB, "not intended for resource-intensive tasks".
  (Drivers 1, 4)
- Bad, because it depends on the supervisors' time: unknown whether it can be ready before
  the mid-term.

#### A3. A team member's own x86_64 computer, published with a tunnel

- Good, because it is free and runs the stack unchanged, with as much CPU and memory as the
  machine has; a desktop could run FEBio with Pardiso. (Drivers 1, 2, 5)
- Good, because Tailscale Funnel (free on all plans, beta) gives a stable `*.ts.net` HTTPS
  name without buying a domain and works behind home routers without a public IP. A
  Cloudflare Tunnel works too but needs a domain added to Cloudflare; its quick tunnels change
  their name on every start and are meant for testing.
- Bad, because availability depends on one private machine (sleep, reboots, power, a laptop
  being carried around), and long FEBio jobs load the owner's computer. (Driver 6)
- Bad, because the machine and its home network are exposed to the internet through the app;
  home or dormitory network terms may forbid running servers (not checked).
- Neutral, because Tailscale Funnel allows only ports 443, 8443 and 10000 and has bandwidth
  limits that Tailscale does not publish.

#### A4. OCI Always Free (Ampere A1, arm64)

- Good, because it is free without a time limit: 1,500 OCPU hours and 9,000 GB hours of A1 per
  month, "equivalent to 2 OCPUs and 12 GB of memory", 200 GB block volume, 10 TB outbound
  traffic per month. (Driver 1)
- Good, because 12 GB of memory and 2 dedicated cores leave room for FEBio next to the web
  stack. (Driver 5)
- Neutral, because the free A1 allowance was halved in 2026 (from 4 OCPU / 24 GB); the
  current docs state the numbers above.
- Bad, because it is arm64: FEBio has no official build for it (see the appendix). (Driver 5)
- Bad, because sign-up requires a credit card or a debit card that works like one (no prepaid
  or virtual cards) for verification, and only one free account per person is allowed.
- Bad, because of capacity: "out of host capacity" errors for A1 are common, and Oracle says
  it "might take several days".
- Bad, because idle instances (7 days below 20 % CPU, network and memory) may be reclaimed,
  and idle accounts (30 days) may be terminated. (Driver 6)

#### A5. AWS Free plan or Google Cloud Free Trial (x86_64)

- Good, because both give real x86_64 VMs that run the stack unchanged: AWS gives new
  accounts USD 100 (plus up to USD 100 for completed activities) for six months, and an
  m7i-flex.large (2 vCPU, 8 GiB, about USD 84 per month) is eligible; Google gives USD 300 for
  90 days. (Drivers 2, 5)
- Good, because both free plans never charge: the account closes when the credit or the
  period ends (AWS also after six months; Google deletes resources 30 days after the trial).
- Neutral, because both require a payment card at sign-up for verification; neither charges
  it unless someone upgrades to a paid account manually. (Driver 1)
- Bad, because one person's sign-up per provider; AWS Educate offers only labs, AWS Academy
  Learner Lab and Google teaching credits (USD 50 per student) need a lecturer to apply.

### B. Azure Container Apps

- Good, because it is a managed container platform with scale-to-zero and jobs (a manual job
  fits `migrate`). (Driver 2)
- Bad, because the always-on worker and scheduler cannot scale to zero: one worker with 1 vCPU
  and 2 GiB running all month costs about USD 79 (Germany West Central) to 110 (West Europe);
  the free grant covers only about 50 vCPU hours. With PostgreSQL Flexible Server B1ms (about
  USD 15 plus storage) and a managed Redis cache (about USD 14), the stack costs roughly USD
  130 to 190 per month. A new environment-management meter (USD 0.10 per hour) appears in the
  price list from 2026-11-01; whether it applies to Consumption environments is unclear.
  (Driver 1)
- Bad, because the shared volume becomes an Azure Files share (SMB, or NFS with a custom
  VNet), the fixed proxy address does not exist in that form, and PostgreSQL and Valkey become
  separate managed services: the deployment no longer matches `compose.yaml`. (Drivers 2, 3)
- Bad, because consumption replicas are limited to 4 vCPU / 8 GiB, and platform maintenance
  can interrupt long-running jobs. (Driver 5)

### C. Azure App Service

- Good, because it is the simplest Azure option for one web container (B1 about USD 13, B2
  about USD 26 per month).
- Bad, because its Docker Compose support is a preview feature that "will be retired on March
  31, 2027"; it ignores `depends_on`, exposes only ports 80 and 8080 and cannot map volumes to
  Azure Storage. The replacement (sidecars) does not model a one-shot migration or separate
  worker processes. (Drivers 2, 3)
- Bad, because Celery workers and beat do not fit an HTTP-centred app model, and PostgreSQL
  and Redis are again separate paid services (about USD 60 to 90 per month in total).
  (Drivers 1, 5)

### D. Kubernetes (AKS, EKS, or k3s on a VM)

- Good, because it is a standard platform that the project partner mentioned, with jobs, volumes and
  health checks.
- Bad, because the team would write and maintain manifests or Helm charts parallel to
  `compose.yaml`: two descriptions of the same system. (Drivers 3, 4)
- Bad, because AKS still needs paid nodes (the Free tier has no control-plane fee, but nodes,
  disks and a load-balancer IP cost about USD 45 to 85 per month; a new USD 0.05 per hour
  meter for Free-tier clusters appears from 2026-10-01). Student subscriptions reportedly
  cannot raise AKS quotas. (Driver 1)
- Bad, because Amazon EKS charges USD 0.10 per cluster per hour (about USD 73 per month) for
  the control plane alone, before any node: an AWS credit of USD 100 would last about six
  weeks without running anything. (Driver 1)
- Neutral, because k3s on a single VM would cost nothing extra (k3s needs 2 cores and 2 GB for
  a server), but adds a cluster to operate for no benefit at this scale. (Driver 4)

### E. Free platform tiers

None of them can run an always-on worker and scheduler, PostgreSQL, Valkey and a shared file
volume with about 3 GB of memory for free. (Drivers 1, 2)

- **GitHub Codespaces**: runs the full Compose stack and can forward a public port, but a
  codespace stops after an idle timeout (at most 240 minutes) and has a maximum lifetime of
  12 hours; GitHub's terms forbid "any kind of production-facing application". Useful only for
  a supervised live demo.
- **GitHub Actions**: jobs end after 6 hours (self-hosted: 5 days), and the terms allow it only
  "to develop and test your application(s)". **GitHub Pages**: static files only.
- **Render** free: 512 MB, spins down after 15 minutes, no free background workers or disks,
  free PostgreSQL expires after 30 days. **Koyeb** free: one 512 MB instance that scales to
  zero, no volumes. **Railway**: a one-off USD 5 trial, then 0.5 GB per service.
  **Fly.io**: USD 5 per month after adding a card, less than 3 GB costs.
- **Heroku** via the GitHub Student Developer Pack: USD 13 per month for 24 months (card
  required), 512 MB dynos, an ephemeral filesystem that dynos cannot share.
- **Northflank** Sandbox: always on with volumes, but needs a card, allows one add-on (not
  both PostgreSQL and Valkey) and is "not for production".
- **Hugging Face Spaces**: Docker Spaces now need a paid PRO account; free Spaces are static.
- **Google Cloud Run**: request-driven, no always-on worker or shared volume. Google's Always
  Free e2-micro has 1 GB of memory and runs only in US regions.

### Cost for about two months (2026-12 to 2027-02-03)

Azure prices: USD, pay-as-you-go, Linux, Germany West Central, from the Azure Retail Prices
API; AWS prices: eu-central-1 on-demand Linux, from the price file behind the EC2 pricing page;
all read on 2026-12-03, monthly = hourly x 730. Estimates are marked "approx.".

| Option | Monthly | ~2 months | Paid by |
| ------ | ------- | --------- | ------- |
| A1. Azure B2s (2 vCPU, 4 GiB) + E6 64 GiB Standard SSD + static IP | USD 44 | USD 87 | one member's USD 100 student credit |
| A1. Azure B2as v2 (2 vCPU, 8 GiB) + E6 + static IP | USD 72 | USD 143 | two members' credits, one after the other |
| A1. Azure D2as v6 (2 vCPU, 8 GiB, non-burstable) + E6 + static IP | USD 89 | USD 178 | two members' credits |
| A2. LRZ Compute Cloud / TUM ITO VM | prices only after login | unknown | the chair |
| A3. Own computer + Tailscale Funnel | 0 | 0 | nobody (electricity) |
| A4. OCI Always Free, A1 2 OCPU / 12 GB, up to 200 GB disk | 0 | 0 | nobody (card for verification) |
| A5. AWS m7i-flex.large (2 vCPU, 8 GiB) | approx. USD 84 + disk | approx. USD 170 | USD 100-200 free-plan credit (card for verification) |
| A5. Google Cloud e2-standard-2 (2 vCPU, 8 GB) + disk + IP | approx. USD 65 (estimate) | approx. USD 130; 90 days approx. USD 200 | USD 300 trial credit, never charged (card for verification) |
| B. Azure Container Apps + PostgreSQL B1ms + Redis | approx. USD 130-190 | approx. USD 260-380 | exceeds credit |
| C. Azure App Service + PostgreSQL + Redis | approx. USD 60-90 | approx. USD 120-180 | exceeds credit |
| D. AKS (1 node B2s) + disk + LB IP | approx. USD 45-85 | approx. USD 90-170 | borderline/exceeds |
| D. EKS control plane alone | USD 73 | USD 146 | exceeds credit |
| E. Free platform tiers | 0 | 0 | do not fit the stack |
| Reference: Hetzner CX23 (2 vCPU x86, 4 GB) | EUR 5.99 | EUR 12 | would be own money |

## More Information

Sources (all read on 2026-12-03):

- OCI Always Free resources (A1 allowance, block volume, egress, idle reclamation, home
  region): <https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm>
- OCI Free Tier FAQ (cards, capacity, idle accounts, A1 after the trial):
  <https://www.oracle.com/cloud/free/faq/>; sign-up notes:
  <https://docs.oracle.com/iaas/Content/FreeTier/freetier.htm>
- Report on the 2026 A1 reduction (InfoQ, 2026-07):
  <https://www.infoq.com/news/2026/07/oracle-cloud-free-tier-limits/>
- Azure for Students: <https://learn.microsoft.com/en-us/azure/education-hub/about-azure-for-students>,
  FAQ: <https://learn.microsoft.com/en-us/azure/education-hub/azure-dev-tools-teaching/program-faq>;
  region policy (community answers, not official docs):
  <https://learn.microsoft.com/en-us/answers/questions/5870175/azure-for-students-requestdisallowedbyazure-policy>
- Azure prices: <https://prices.azure.com/api/retail/prices> (Retail Prices API)
- Azure Container Apps billing: <https://learn.microsoft.com/en-us/azure/container-apps/billing>,
  storage mounts: <https://learn.microsoft.com/en-us/azure/container-apps/storage-mounts>,
  jobs: <https://learn.microsoft.com/en-us/azure/container-apps/jobs>, workload profiles:
  <https://learn.microsoft.com/en-us/azure/container-apps/workload-profiles-overview>
- App Service Docker Compose retirement and sidecars:
  <https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container>,
  <https://learn.microsoft.com/en-us/azure/app-service/migrate-sidecar-multi-container-apps>
- AKS pricing tiers: <https://learn.microsoft.com/en-us/azure/aks/free-standard-pricing-tiers>;
  k3s requirements: <https://docs.k3s.io/installation/requirements>
- GitHub Student Developer Pack (no DigitalOcean offer listed):
  <https://education.github.com/pack>
- LRZ Compute Cloud access and budgeting: <https://doku.lrz.de/faq-10745941.html>,
  <https://doku.lrz.de/budgeting-574291973.html>
- Hetzner Cloud prices: <https://www.hetzner.com/cloud/cost-optimized/>
- AWS Free plan: <https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html>,
  eligible instance types: <https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html>,
  EC2 prices: <https://aws.amazon.com/ec2/pricing/on-demand/>, EKS prices:
  <https://aws.amazon.com/eks/pricing/>, AWS Educate: <https://aws.amazon.com/education/awseducate/>,
  AWS Academy: <https://aws.amazon.com/training/awsacademy/>
- Google Cloud free programme (trial, Always Free, Cloud Run):
  <https://docs.cloud.google.com/free/docs/free-cloud-features>; teaching credits:
  <https://cloud.google.com/edu/faculty>
- Azure for Students offer terms: <https://azure.microsoft.com/en-us/pricing/offers/ms-azr-0170p>;
  student subscription quotas (community discussion):
  <https://techcommunity.microsoft.com/discussions/microsoft-learn-for-educators/sku-quota-and-policy-restrictions-on-azure-for-students-and-free-subscriptions/4525160>
- LRZ project application: <https://doku.lrz.de/antrag-auf-ein-lrz-projekt-10333386.html>;
  TUM ITO services for chairs:
  <https://www.cit.tum.de/ito/fuer-administrierende/dienste-fuer-lehrstuehle-und-servicebueros/>
- GitHub Codespaces limits and terms:
  <https://docs.github.com/en/codespaces/about-codespaces/understanding-the-codespace-lifecycle>,
  <https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features>;
  Actions limits: <https://docs.github.com/en/actions/reference/limits>
- Free platform tiers: <https://render.com/docs/free>,
  <https://docs.railway.com/reference/pricing/plans>, <https://docs.fly.io/about/pricing>,
  <https://www.koyeb.com/pricing>, <https://northflank.com/pricing>,
  <https://www.heroku.com/github-students>, <https://huggingface.co/pricing>
- Tunnels: Tailscale Funnel <https://tailscale.com/kb/1223/funnel>; Cloudflare Tunnel
  <https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/>
- GitHub plans (Packages storage, Actions compute):
  <https://docs.github.com/en/get-started/learning-about-github/githubs-plans>; Packages
  billing: <https://docs.github.com/en/billing/concepts/product-billing/github-packages>;
  arm64 runners for private repositories:
  <https://docs.github.com/en/actions/reference/runners/github-hosted-runners>
- Let's Encrypt rate limits and the Public Suffix List:
  <https://letsencrypt.org/docs/rate-limits/>, <https://publicsuffix.org/list/>
- FEBio: releases <https://github.com/febiosoftware/FEBio/releases>, build guide
  <https://github.com/febiosoftware/FEBio/blob/develop/BUILD.md>, skyline solver
  <https://febiosoftware.github.io/febio-feature-manual/features/core_linearsolver_skyline>,
  Pardiso <https://febiosoftware.github.io/febio-feature-manual/features/core_linearsolver_pardiso>
- Intel oneMKL system requirements (Intel processors only):
  <https://www.intel.com/content/www/us/en/developer/articles/system-requirements/oneapi-math-kernel-library-system-requirements.html>;
  Panua Pardiso (licensed, Intel and Arm): <https://panua.ch/pardiso/>

Not verified: the region list and vCPU quota of a given Azure for Students subscription (check
in the portal); whether a payment card is required for every AWS Free plan sign-up; Tailscale
Funnel bandwidth limits; whether the 12-month free VM hours of a normal Azure free account apply
to student accounts; what the new ACA and AKS meters charge for; whether Pay As You Go OCI
accounts keep the former 4 OCPU / 24 GB free (user reports only); LRZ prices.

**Revisit this decision** when the solver spike (#21) settles how FEBio runs, if the chosen
host becomes unavailable, or if the project continues after the course and needs an
environment owned by the project partner.

## Appendix: spike measurements (2026-12-03)

Machine: Apple M3 Pro (arm64), Docker Desktop with Docker Engine 29.1.2, BuildKit 0.26.2.
Builds for `linux/arm64` therefore ran natively, not under QEMU; they show what an Ampere A1
VM would build and run, not how fast it would be.

### Base images

`docker buildx imagetools inspect` lists a `linux/arm64` variant for every image the stack
uses: `postgres:17`, `valkey/valkey:8`, `python:3.13-slim`, `ghcr.io/astral-sh/uv:0.13`,
`node:26.14.0-alpine3.24`, `nginxinc/nginx-unprivileged:1.30.6-alpine3.24`, and `caddy:2`.

### Backend dependencies

Every package in `backend/uv.lock` with native code has a CPython 3.13 (or abi3)
`manylinux` aarch64 wheel, so nothing is compiled from source: argon2-cffi-bindings, cffi,
psycopg-binary, pydantic-core, sqlalchemy, uvloop, httptools, watchfiles, websockets,
markupsafe, pyyaml, numpy, pillow, contourpy, kiwisolver, fonttools, matplotlib,
**cadquery-ocp 8.0.1.1.0 (`cp313-manylinux_2_28_aarch64`)** and **vtk 9.6.2
(`cp313-manylinux_2_28_aarch64`)**; development tools (ruff, mypy, coverage, grimp) too.

### Backend image for linux/arm64

```bash
cd backend
docker buildx build --platform linux/arm64 --load -t febio-backend:arm64-spike .
# finished in 3 min 25 s (cold cache for this platform), image 1.57 GB
docker run --rm --platform linux/arm64 febio-backend:arm64-spike python -c "
import platform, OCP, vtk
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
b = BRepPrimAPI_MakeBox(10, 20, 30).Shape(); p = GProp_GProps()
BRepGProp.VolumeProperties_s(b, p)
print(platform.machine(), 'OCP ok, box volume', p.Mass(), 'vtk', vtk.vtkVersion.GetVTKVersion())
import febio_platform.app.main"
# aarch64 OCP ok, box volume 6000.0 vtk 9.6.2   (application import ok)
```

Result: **works**. `libgl1` from Debian arm64 satisfies the CAD kernel as on x86_64.

### Frontend image for linux/arm64

The frontend image (Angular build in `node:26.14.0-alpine3.24`, nginx runtime) built as part
of `docker compose up --build` on the arm64 host (66 MB). Starting the whole stack was not
completed: the local Docker disk was full (`initdb: No space left on device` in `db`), which is
unrelated to the architecture. To be repeated on the target VM in #23.

### FEBio on aarch64

Facts from public sources:

- Latest release: FEBio 4.13 (2026-08-04), MIT licence. The README offers pre-compiled
  executables for Windows, macOS and Linux through the FEBio Studio installer; no Linux
  aarch64 build was found. FEBio's own CI (`febiosoftware/febio-workflows`) builds on x64
  runners, `ci/macOS/cmake.sh` sets `CMAKE_OSX_ARCHITECTURES=x86_64`, and the repository's
  `docker-compose.yml` pins `linux/amd64`. Recent commits on `develop` (2026-11) add arm64 macOS
  support with Apple's Accelerate solver, which does not exist on Linux.
- `BUILD.md`: MKL is optional; "In the absence of MKL, FEBio will default to using the
  Skyline linear solver", and Pardiso "is significantly faster and more memory-efficient".
- Solvers in `NumCore/NumCore.cpp` (v4.13): `pardiso`, `pardiso_64` and `mkl_dss` exist only
  with MKL; `fgmres` and `cg` use MKL's iterative solver interface; `boomeramg` and `hypre_*`
  need HYPRE (open source, has to be built); `superlu_mt` needs SuperLU_MT (open source);
  `pardiso-project` needs Panua Pardiso (licensed per machine, offers Arm builds);
  `accelerate` is macOS only. On Linux without these, the default is `skyline`.
- The skyline solver works only with symmetric matrices and is "not recommended for large
  problems" (FEBio feature manual). Contact formulations with a non-symmetric stiffness need a
  symmetric option or another solver.
- Intel lists only Intel processors in the oneMKL system requirements; FEBio's CMake has no
  option for Arm Performance Libraries or OpenBLAS.

What the spike did, in an `ubuntu:24.04` container on `linux/arm64` (GCC 13, CMake 3.28):

```bash
git clone --depth 1 --branch v4.13 https://github.com/febiosoftware/FEBio.git FEBio413
cd FEBio413
cmake . -B cmbuild -DCMAKE_BUILD_TYPE=Release -DUSE_MKL=OFF -DUSE_ZLIB=ON
cd cmbuild && make -j10
```

1. **Compile: works.** All libraries compiled on aarch64 without errors (about 2.5 minutes of
   wall time on 10 cores; the build directory is 119 MB).
2. **Link: fails** at `bin/febio4` with undefined references to OpenMP symbols
   (`omp_init_lock`, `GOMP_parallel`, …) from `libfecore.so` and `libfebiomech.so`. Without
   MKL, `CMakeLists.txt` links OpenMP only into `numcore` and `febioopt`. This looks
   independent of the architecture (a non-MKL Linux build is not part of FEBio's CI); not yet
   reported upstream.
3. **Workaround: works.** Re-running CMake with
   `-DCMAKE_SHARED_LINKER_FLAGS=-fopenmp -DCMAKE_EXE_LINKER_FLAGS=-fopenmp` links an
   `AArch64` ELF executable. It needs `LD_LIBRARY_PATH` set to the build's `lib/` (or an
   install step) to find its shared libraries.
4. **Solve: works.** Test model: a rubber cube (Mooney-Rivlin, c1 = 0.5, c2 = 0.05, k = 50),
   hex8 elements, bottom fixed, top pressed down by 25 % in 10 steps; no contact. It is a
   stand-in until the solver spike (#21) has a real O-ring model. Run with `OMP_NUM_THREADS=2`
   to resemble a 2-OCPU VM; default skyline solver; all runs ended with "NORMAL TERMINATION",
   4 equilibrium iterations per step on average.

| Mesh | Equations | Time in linear solver | Total |
| ---- | --------- | --------------------- | ----- |
| 6 x 6 x 6 | 784 | 0.04 s | 0.08 s |
| 12 x 12 x 12 | 5,746 | 2.7 s | 3.0 s |
| 20 x 20 x 20 | 25,578 | 79 s | 82 s |
| 20 x 20 x 20, `optimize_bw` on | 25,578 | 313 s | 321 s |
| 28 x 28 x 28 | 68,962 | 1,810 s (30 min) | 1,821 s |

The time grows much faster than the number of equations, as expected for a banded direct
solver on a 3D mesh. Bandwidth optimisation (`optimize_bw`) made this regular mesh slower (it
ran in parallel with the 28 x 28 x 28 case, so its time is only indicative). The M3 Pro cores
are faster than Ampere A1 cores, so expect longer times on OCI. No x86_64 Pardiso comparison
was possible on this machine; FEBio's documentation and an old FEBio forum benchmark (skyline
6 min 47 s versus 8 s for a Pardiso-class solver on one problem) show the gap is one to two
orders of magnitude for larger models.

**Conclusion for FEBio on arm64**: possible, but only with a self-built binary, a small
build patch, and a solver that is adequate for small models only. A small O-ring model with
contact (5,000 to 20,000 equations, more iterations than this test) should solve in seconds to
a few minutes; larger 3D models would take tens of minutes or more. Options to improve it,
each to be checked in #21: build with HYPRE (`boomeramg`) or SuperLU_MT; Panua Pardiso
(licence needed); or run the solver worker on an x86_64 machine with the official build and
MKL Pardiso (the fallback host). Because `worker` and `api` share the `filedata` volume, a
worker on another machine would need shared storage; that is a reason to keep everything on
one host of the right architecture.
