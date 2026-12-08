# Quickstart: Staging Deployment

**Feature**: [spec.md](spec.md) | **Plan**: [plan.md](plan.md) |
**Interfaces**: [contracts/deployment.md](contracts/deployment.md)

Two parts: the one-time set-up (S), done by the Google Cloud project owner with a second team
member watching, and the validation scenarios (V) that prove the requirements on the real
instance. Placeholders: `<project>` (Google Cloud project ID), `<domain>` (Student Pack
domain), `<bucket>` (backup bucket name), `<owner>` (GitHub owner), `<name>` and `<address>`
(a team member's name and e-mail address).

## One-time set-up (project owner)

**Never upgrade the Free Trial to a paid account.**

- **S1 Budget alerts**: Billing → Budgets & alerts → budget USD 300 with alerts at 50 % and
  83 % (USD 150 and 250), e-mail to billing admins (REQ-DP-063).
- **S2 Static IP and VM**:

  ```bash
  gcloud config set project <project>
  gcloud compute addresses create febio-staging-ip --region=europe-west3
  gcloud iam service-accounts create febio-staging-vm
  gcloud compute instances create febio-staging \
    --zone=europe-west3-a --machine-type=e2-standard-2 \
    --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
    --boot-disk-size=30GB --boot-disk-type=pd-balanced \
    --address=febio-staging-ip --metadata=enable-oslogin=TRUE \
    --service-account=febio-staging-vm@<project>.iam.gserviceaccount.com \
    --scopes=cloud-platform --tags=febio-web
  ```

- **S3 Firewall**: allow TCP 80 and 443 from anywhere to tag `febio-web` (SSH on 22 is open
  in the default network; OS Login allows keys only).
- **S4 Docker on the VM**: install Docker Engine and the Compose plugin from Docker's apt
  repository; set `/etc/docker/daemon.json` to `{"log-driver": "local"}`; check
  `docker compose version` ≥ 2.24. Check `gcloud --version` (Google's Ubuntu images ship the
  Cloud CLI; `backup.sh` and `restore.sh` use it with the VM's service account).
- **S5 Domain**: in the Student Pack domain's DNS, an A record for `<domain>` → the static IP.
- **S6 Backup bucket**:

  ```bash
  gcloud storage buckets create gs://<bucket> --location=europe-west3 --uniform-bucket-level-access
  gcloud storage buckets update gs://<bucket> --lifecycle-file=lifecycle.json   # {"rule":[{"action":{"type":"Delete"},"condition":{"age":7}}]}
  gcloud storage buckets add-iam-policy-binding gs://<bucket> \
    --member=serviceAccount:febio-staging-vm@<project>.iam.gserviceaccount.com \
    --role=roles/storage.objectAdmin
  ```

- **S7 Team access**: for each member, `roles/compute.osAdminLogin`, `roles/compute.viewer`
  and `roles/monitoring.editor` on the project (REQ-DP-061).
- **S8 Deploy user and `.env`**: on the VM, create user `deploy` in group `docker`, add a new
  SSH public key to its `authorized_keys`, create `/opt/febio/` owned by `deploy`, and create
  `/opt/febio/.env` (mode 600) from `.env.example` with a generated `POSTGRES_PASSWORD`,
  matching `DATABASE_URL`, `SITE_ADDRESS=<domain>`, `IMAGE_REPOSITORY=ghcr.io/<owner>`,
  `BACKUP_BUCKET=<bucket>`.
- **S9 GitHub**: Environment `staging` with secrets `STAGING_SSH_KEY` (the deploy user's
  private key) and `STAGING_SSH_KNOWN_HOSTS` (`ssh-keyscan <ip>`); repository variables
  `STAGING_HOST` and `STAGING_URL` (set last: they switch the workflows on); Billing: budgets for Packages and Actions at USD 0 with "stop usage".
- **S10 Monitoring**: an uptime check on `https://<domain>/api/v1/health` every 5 minutes and
  an alert policy with one e-mail notification channel per team member (REQ-DP-050, 051):

  ```bash
  gcloud beta monitoring channels create --display-name="febio staging: <name>" \
    --type=email --channel-labels=email_address=<address>          # once per member
  gcloud monitoring uptime create febio-staging-health --resource-type=uptime-url \
    --resource-labels=host=<domain>,project_id=<project> --protocol=https --port=443 \
    --path=/api/v1/health --validate-ssl=true --period=5 --timeout=10 --status-codes=200 \
    --regions=europe,usa-oregon,asia-pacific
  ```

  Then the alert policy "febio staging down", in the console (Monitoring → Uptime checks →
  the check → *Create alert*) or with the Monitoring API
  (`POST https://monitoring.googleapis.com/v3/projects/<project>/alertPolicies`), with these
  settings:

  | Field | Value |
  | --- | --- |
  | Metric | `monitoring.googleapis.com/uptime_check/check_passed`, filtered on the check's `check_id`: the generated ID from `gcloud monitoring uptime list-configs` (the display name plus a suffix), not the display name `febio-staging-health` |
  | Per-series aligner | `ALIGN_NEXT_OLDER`, alignment period 600 s |
  | Cross-series reducer | `REDUCE_COUNT_FALSE`, grouped by `resource.label.host` |
  | Condition | `> 1` (fails from more than one region) for a duration of 300 s |
  | Auto-close | 1800 s |
  | Notification channels | every member's e-mail channel |

  Worst case from failure to e-mail: 5 min period + 10 min alignment + 5 min duration ≈ 20 min,
  within SC-005's 30 minutes. When a member joins (T036), add their channel to the policy.

## First deployment

Run `deploy-staging.yml` by hand (Actions → Deploy staging → Run workflow). Then create the
first account over SSH:

```bash
gcloud compute ssh febio-staging --zone=europe-west3-a
cd /opt/febio && docker compose -f compose.yaml -f compose.prod.yaml exec api \
  python -m febio_platform.app.accounts create --sign-in-name NAME --display-name NAME
```

## Validation scenarios

| ID | Steps | Expected | Requirements / SC |
| --- | --- | --- | --- |
| V1 | From a phone network, open `https://<domain>`; open `http://<domain>`; check the certificate | Sign-in screen; HTTP redirects to HTTPS; valid certificate | REQ-DP-001–003, SC-003 |
| V2 | Sign in, create a setup, upload a small STEP file, assign a material | Preview appears; session cookie shows `Secure` in the browser's dev tools | REQ-DP-005, 021, SC-001 |
| V3 | On the VM: `cat /opt/febio/DEPLOYED_COMMIT`; `docker compose ... logs api` | Commit of the last run; JSON log lines | REQ-DP-035, 053 |
| V4 | Deploy a branch with a deliberately failing migration by hand (`workflow_dispatch`), then redeploy `main` | Run fails at the deploy step; old version keeps answering; redeploy succeeds | REQ-DP-032, 033 |
| V5 | Before 2026-12-16: create a temporary second VM (S2–S4 with another name), run `restore.sh` with last night's backup, sign in there | Same accounts, setups, materials and previews; done in under 1 hour by someone who did not write the README; delete the temporary VM afterwards | REQ-DP-044, SC-004 |
| V6 | Check the bucket after two nights; run `backup-staging.yml` with `BACKUP_BUCKET` pointing to a missing bucket | Two backup folders; failed run opens "Staging backup failed" | REQ-DP-041–043 |
| V7 | Stop `api` on the VM for 20 minutes | Every team member gets the alert e-mail within 30 minutes; start `api` again | REQ-DP-050, 051, SC-005 |
| V8 | A second team member connects with `gcloud compute ssh` and creates a test account | Works with their own identity; no shared password | REQ-DP-061, 062 |
| V9 | Merge a small change to `main` | Live within 20 minutes, without anyone logging in to the VM | REQ-DP-030, SC-002 |
