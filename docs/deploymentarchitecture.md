# Deployment architecture

What is deployed on AWS for this repository, what it costs per day, and how the parts connect.

## How this was gathered (read first)

This was **not** taken from the AWS console. No AWS CLI, credentials or console session were available.
Every fact is tagged with where it came from:

- **[VM]** read from the running EC2 instance over SSH (its own instance metadata, `docker compose ps`, `df`, `ss`, `crontab`). No secrets or `.env` contents were read.
- **[repo]** read from this repository (`docker-compose*.yml`, `infra/`, `.github/workflows/ci-cd.yml`).
- **[price]** taken from public AWS pricing pages or third-party price trackers, found via web search. Marked "verify" where I could not confirm the AWS figure.
- **[unverified]** could not be checked without the console. Confirm these yourself.

Snapshot date: 2026-12-05/06.

## AWS resources

| Resource | Detail | Source |
|---|---|---|
| Region / zone | `ap-southeast-1` (Singapore), AZ `ap-southeast-1c` | [VM] |
| EC2 instance | `t3.small`, 2 vCPU, 2 GB RAM (1.9 GB usable), x86_64, Ubuntu 24.04 LTS | [VM] |
| Root volume | 30 GB NVMe block device (EBS), 29 GB root partition, about 50% used after cleanup | [VM] |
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
| `beat` | same backend image | Celery scheduler: weekly scrape Sundays 18:00 UTC, pick up admin-queued scrape runs and deliver queued mail every 30 s | 256 MB |
| `scraper` | `ghcr.io/…/scraper` (Chromium + Selenium) | Celery `scraping` queue, one task at a time, worker recycled after each task | 1536 MB |
| `scraper-proxy` | `ubuntu/squid` | Egress allowlist for the scraper. Only job-portal hosts are reachable | 128 MB |
| `postgres` | `postgres:16-alpine` | Primary database | 512 MB |
| `redis` | `redis:7-alpine` | Celery broker and rate-limit store | 256 MB |

Sum of limits is about 4.7 GB against 1.9 GB of RAM. Limits are ceilings, not reservations; at rest the stack uses roughly 0.9 GB plus swap. This is the main capacity risk (see Risks).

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
    scraper[scraper<br/>Celery + Chromium]
    proxy[scraper-proxy<br/>Squid allowlist]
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
    scraper --> redis
    scraper --> pg
    scraper --> proxy
  end

  proxy -->|allowlisted hosts only| portals([MyCareersFuture<br/>JobsLah])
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
| `data` | yes | backend, worker, beat, scraper, postgres, redis |
| `scrape` | yes | scraper, scraper-proxy |
| `outbound` | **no** (internet egress) | backend, worker (Gemini, SMTP) and scraper-proxy (portals) |

Postgres, Redis, frontend, beat and the scraper are on internal networks only, so none can reach the internet directly (the scraper only via Squid). The backend and worker do have egress. The scraper has no direct internet: Chromium goes through Squid, which allows only `mycareersfuture.gov.sg`, `jobslah.com`, a few CDNs, and two JobsLah API hosts.

### Request and job flows

- **Web request:** browser, nginx (TLS, `limit_req` zones for `/api/auth/` and `/api/`), then `frontend:3000` for pages and `backend:8000` for `/api/`.
- **Resume upload:** backend stores the file in `resume_storage`, queues `extract_resume` on Redis; the worker parses it and may call Gemini with a minimised extract.
- **Scrape:** beat queues the weekly task (and any admin-queued run every 30 s); the scraper runs MyCareersFuture and JobsLah one at a time through Squid and writes normalised jobs to Postgres.
- **Deploy:** push to `main` triggers CI (tests, Semgrep/Bandit/Gitleaks/Trivy, image build), push to GHCR, then the `production` environment assumes an AWS role via OIDC and runs `deploy.sh` on the instance through SSM. `deploy.sh` pulls digests, takes a pre-deploy backup, runs migrations, brings the stack up, recreates `scraper-proxy`, runs a smoke test, and rolls back on failure. After a successful deploy it prunes images older than 7 days. [repo]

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
- **CPU credit surcharge:** `t3` instances default to "unlimited" mode, so sustained CPU above the baseline (about 20% per vCPU) bills extra vCPU-hours. Heavy scraping is the likely trigger; check `CPUSurplusCreditsCharged` in CloudWatch.

## Risks and notes

- **Memory:** 1.9 GB RAM with limits summing to about 4.7 GB. Swap was at about 0.5 GB used when sampled. A `t3.medium` (4 GB) removes most of the pressure for roughly double the compute cost.
- **Single host, single AZ:** no redundancy. Recovery is restore-from-backup (see `infra/scripts/restore-test.sh`).
- **Disk:** deploys used to leave old images behind and filled the disk to 100% on 2026-12-05. The prune step in `deploy.sh` addresses this; keep an eye on `df -h /`.
- **Scraping scope:** only MyCareersFuture and JobsLah are scraped. FastJobs and JobStreet were removed because they block automated access.
- **Verify in the console:** security-group source ranges (especially SSH on 22), volume type, S3 bucket and lifecycle rules, Elastic IP association, and whether any resources exist beyond those listed.
