# Deployment architecture

What is deployed on AWS for this repository, what it costs per day, and how the parts connect.

## How this was gathered (read first)

This was **not** taken from the AWS console. No AWS CLI, credentials or console session were available.
Every fact is tagged with where it came from:

- **[VM]** read from the running EC2 instance over SSH (its own instance metadata, `docker compose ps`, `df`, `ss`, `crontab`). No secrets or `.env` contents were read.
- **[repo]** read from this repository (`docker-compose*.yml`, `infra/`, `.github/workflows/ci-cd.yml`).
- **[price]** taken from public AWS pricing pages or third-party price trackers, found via web search. Marked "verify" where I could not confirm the AWS figure.
- **[unverified]** could not be checked without the console. Confirm these yourself.

Snapshot date: 2026-12-05/06. The memory, disk and service figures below were re-measured on 2026-12-11, after the scraper was retired (task T062); the cost tables are unchanged.

## AWS resources

| Resource | Detail | Source |
|---|---|---|
| Region / zone | `ap-southeast-1` (Singapore), AZ `ap-southeast-1c` | [VM] |
| EC2 instance | `t3.small`, 2 vCPU, 2 GB RAM (1.9 GB usable), x86_64, Ubuntu 24.04 LTS | [VM] |
| Root volume | 30 GB NVMe block device (EBS), 29 GB root partition, 8.2 GB used (30%) on 2026-12-11 | [VM] |
| Volume type | gp3 assumed (current default); gp2 vs gp3 not confirmed | [unverified] |
| Swap | 2 GB `/swapfile` on the root volume, added 2026-12-05 | [VM] |
| Public address | One public IPv4 (documented as an Elastic IP) | [repo] docs/DEPLOYMENT.md, [unverified] |
| IAM role on the instance | `jobapp-ec2-backup-role` (instance profile). Docs describe SSM core plus an S3 write-only backup policy | [VM] name, [repo] policy |
| Systems Manager | Instance is managed by SSM; deploys run through `aws ssm send-command` | [repo] `infra/scripts/ssm-deploy.sh` |
| GitHub-to-AWS auth | GitHub Actions assumes an IAM role via OIDC (short-lived credentials), role ARN in a repo secret | [repo] `ci-cd.yml` |
| S3 backup bucket | Backups copy to `BACKUP_S3_URI` when set. Whether it is set, and the bucket name, are not known | [repo] `backup-prod.sh`, [unverified] |
| Security group | Documented as 22, 80, 443 open. Observed listening ports are 22, 80 and 443 only. Source CIDRs (is SSH restricted?) not known | [VM] ports, [unverified] rules |

Not seen anywhere (and so assumed absent): load balancer, NAT gateway, RDS, ElastiCache, CloudFront, Route 53, CloudWatch alarms, EBS snapshots. If any exist in the console, add them to the cost table.

## Services on the instance

Everything runs in Docker Compose on one host (`docker compose -f docker-compose.yml -f docker-compose.prod.yml`), Docker 29.9.3 / Compose 5.7.0. [VM]

| Service | Image | Role | Memory limit [repo] |
|---|---|---|---|
| `nginx` | `nginx:stable-alpine` | TLS termination, reverse proxy, rate limits, security headers. Only service with published ports (80, 443) | 192 MB |
| `frontend` | `ghcr.io/…/frontend` (Next.js) | Web UI | 512 MB |
| `backend` | `ghcr.io/…/backend` (FastAPI) | REST API, auth, RBAC, audit log | 512 MB |
| `worker` | same backend image | Celery `private` queue: resume parsing, mail, cover letters. Calls the Gemini API and SMTP | 768 MB |
| `beat` | same backend image | Celery scheduler: queued account mail every 30 s, due reminders, weekly check-in nudges, inactive-account clean-up and audit-row purge | 256 MB |
| `postgres` | `postgres:16-alpine` | Primary database | 512 MB |
| `redis` | `redis:7-alpine` | Celery broker and rate-limit store | 256 MB |

Sum of limits is about 3.0 GB against 1.9 GB of RAM. Limits are ceilings, not reservations. Measured on 2026-12-11 with all seven services healthy [VM]:

| Container | Memory in use | Limit | CPU at rest |
|---|---|---|---|
| `backend` | 102 MiB | 512 MiB | 0.14% |
| `beat` | 101 MiB | 256 MiB | 0.00% |
| `frontend` | 82 MiB | 512 MiB | 0.00% |
| `nginx` | 9 MiB | 192 MiB | 0.00% |
| `postgres` | 33 MiB | 512 MiB | 0.00% |
| `redis` | 9 MiB | 256 MiB | 0.55% |
| `worker` | 153 MiB | 768 MiB | 0.19% |
| **All containers** | **about 489 MiB** | | |

Host (`free -m`): 1905 MB total, 1057 MB used, 848 MB available, swap 316 MB used of 2047 MB. Load average 0.00, 0.03, 0.06. Disk: 8.2 GB of 29 GB used. Docker: 8 images (2.26 GB, 31% reclaimable), 10 volumes (396 MB). The containers account for about half of the memory in use; the rest is the operating system, Docker, and the SSM agent (`dockerd` alone holds about 170 MB). This is a quiet sample, not a load test.

Persistent Docker volumes: `postgres_data`, `redis_data`, `resume_storage` (uploaded resumes, kept outside any public path), `risk_engine_data`. [VM]

## Architecture

```mermaid
flowchart TB
  user([Browser]) -->|HTTPS 443 / HTTP 80| nginx

  subgraph EC2["EC2 t3.small, ap-southeast-1c  (Docker Compose, one host)"]
    direction TB
    nginx[nginx<br/>TLS, rate limits, headers]
    frontend[frontend<br/>Next.js]
    backend[backend<br/>FastAPI]
    worker[worker<br/>Celery: resumes, mail]
    beat[beat<br/>scheduler]
    pg[(postgres 16)]
    redis[(redis 7)]
    files[(resume_storage<br/>volume)]

    nginx --> frontend
    nginx --> backend
    backend --> pg
    backend --> redis
    backend --> files
    beat --> redis
    worker --> redis
    worker --> pg
    worker --> files
  end

  worker -->|HTTPS| gemini([Gemini API<br/>resume extraction])
  worker -->|SMTP| smtp([Mail provider])

  cron[[host cron:<br/>02:30 backup, cert renew, 5-min monitor]] --> EC2
  EC2 -->|encrypted backups| s3[(S3 bucket<br/>if BACKUP_S3_URI set)]

  gh([GitHub Actions]) -->|build + scan + push| ghcr[(GHCR images)]
  gh -->|OIDC role, ssm send-command| ssm[AWS Systems Manager]
  ssm -->|runs infra/scripts/deploy.sh| EC2
  EC2 -->|docker pull| ghcr
```

### Networks (compose) [repo]

| Network | Internal (no internet)? | Who is on it |
|---|---|---|
| `edge` | **no** | nginx only; carries the published ports 80 and 443 |
| `web` | yes | nginx, frontend |
| `ingress` | yes (`172.29.0.0/24`) | nginx, backend; backend trusts forwarded headers only from this range |
| `data` | yes | backend, worker, beat, postgres, redis |
| `outbound` | **no** (internet egress) | backend, worker (Gemini, SMTP) |

Postgres, Redis, frontend and beat are on internal networks only, so none can reach the internet directly. The backend and worker do have egress (Gemini and SMTP).

### Request and job flows

- **Web request:** browser, nginx (TLS, `limit_req` zones for `/api/auth/` and `/api/`), then `frontend:3000` for pages and `backend:8000` for `/api/`.
- **Resume upload:** backend stores the file in `resume_storage`, queues `extract_resume` on Redis; the worker parses it and may call Gemini with a minimised extract.
- **Jobs:** users add their own jobs (pasted text, a link kept as plain text, or manual entry). Nothing is fetched from other websites.
- **Deploy:** push to `main` triggers CI (tests, Semgrep/Bandit/Gitleaks/Trivy, image build), push to GHCR, then the `production` environment assumes an AWS role via OIDC and runs `deploy.sh` on the instance through SSM. `deploy.sh` pulls digests, takes a pre-deploy backup, runs migrations, brings the stack up, runs a smoke test, and rolls back on failure. After a successful deploy it prunes images older than 7 days. [repo]

### Scheduled jobs on the host [VM]

| Schedule | Job |
|---|---|
| Daily 02:30 | `backup-prod.sh` (encrypted backup, 14-day local retention, optional S3 copy) |
| 03:17 and 15:17 | `renew-certs.sh` (Let's Encrypt renewal) |
| Every 5 min | `monitor.sh` |

## Cost per day (estimate)

Assumes the instance runs 24/7 on-demand, one public IPv4, one 30 GB volume, low traffic. All figures USD, before tax.

| Item | Basis | Per day | Source |
|---|---|---|---|
| EC2 `t3.small` on-demand, Linux | $0.0264 per hour x 24 | **$0.634** | [price] third-party tracker; AWS page shows only US-East ($0.0209), so verify |
| Public IPv4 / Elastic IP | $0.005 per hour x 24 | **$0.120** | [price] AWS public IPv4 charge since Feb 2024 |
| EBS 30 GB (gp3) | about $0.096 per GB-month x 30 GB / 30 days | **about $0.096** | [price] assumed, **verify** Singapore gp3 rate (gp2 would be about $0.12/day) |
| S3 backups | unknown size; about 1 GB would be well under $0.01/day | **under $0.01** | [unverified] bucket size and retention |
| Data transfer out | first 100 GB per month free across AWS | **$0.00** | [price] AWS free-tier allowance; beyond it about $0.12 per GB (third-party figure) |
| Systems Manager (Run Command), IAM, OIDC | no charge for these features | **$0.00** | general AWS pricing |
| **Total** | | **about $0.85 per day** | about $25.5 per 30-day month |

Not included, and billed elsewhere or unknown:

- **Gemini API** usage (billed by Google, per token; depends on how many resumes are parsed).
- **SMTP provider** fees, if any.
- **Domain name and DNS**, if you pay for one.
- **GitHub** (Actions minutes, GHCR storage) and Let's Encrypt (free).
- **AWS tax/GST**, support plan, and anything in the console I could not see (snapshots, CloudWatch, extra EBS volumes).
- **CPU credit surcharge:** `t3` instances default to "unlimited" mode, so sustained CPU above the baseline (about 20% per vCPU) bills extra vCPU-hours. Sustained load is the likely trigger; check `CPUSurplusCreditsCharged` in CloudWatch.

## Risks and notes

- **Memory:** 1.9 GB RAM. With the scraper gone the containers use about 0.5 GB and the host about 1.06 GB in total, with 0.3 GB of swap used (2026-12-11 sample). This fits a `t3.small`. A `t3.micro` (1 GB) would not fit without leaning on swap, because the operating system and Docker already take about 0.55 GB; stay on `t3.small`.
- **Single host, single AZ:** no redundancy. Recovery is restore-from-backup (see `infra/scripts/restore-test.sh`).
- **Disk:** deploys used to leave old images behind and filled the disk to 100% on 2026-12-05. The prune step in `deploy.sh` addresses this; keep an eye on `df -h /`.
- **No scraping:** the product no longer collects jobs from any website (Phase 10 retired the scraper, its proxy and the browser image).
- **Verify in the console:** security-group source ranges (especially SSH on 22), volume type, S3 bucket and lifecycle rules, Elastic IP association, and whether any resources exist beyond those listed.
