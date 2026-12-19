# Handover checklist (owner actions)

Status 2026-12-19: the work is **merged to `main` and deployed** (pull requests #138 to #143, CI green on each) and the first **production data refresh succeeded** (6 sources, 5 marts). Items marked done were done during that rollout; the rest are what only **you** can do. State of every task is in `specs/001-job-search-companion/tasks.md`.

Done during rollout: merge and deploy; pipeline database role created through a one-time workflow (since deleted, D-07); memory guard lowered to 512 MB (D-06); production network fix (D-08); schema-creation fix (D-09); first data load.

## 0. Know what is and is not proven

- Proven: backend suite on PostgreSQL (1,143 tests), pipeline and ML tests, frontend lint, typecheck, build and node tests, the live pipeline against the real data.gov.sg hosts, a hardened pipeline image run, a 27-step live API walk-through, a browser walk-through, and a green CI run on this branch by manual dispatch.
- Not proven: anything on your AWS host, the 1 GB free-memory target on the t3.small, real-user behaviour, accuracy of the email model on real mail.
- Estimates only: retrenchment benefit and CPF figures are advisory, from public rules the agent verified on your instruction.

## 1. Review before merging (about 1 hour)

- [ ] Skim `CHANGELOG.md` (top entry) and `docs/DECISIONS.md` (D-01 to D-05) to confirm they match what you decided.
- [ ] Spot-check the rule files against the official pages: `backend/app/data/rules/retrenchment.yml`, `schemes.yml`, `cpf.yml` (each rule has a source URL and `verified_on`). The 2027 CPF table has no end date, so set a reminder to re-check it each January.
- [ ] Read `docs/THREAT_REVIEW.md` (agent self-review, not independent), then review and tick `specs/001-job-search-companion/checklists/security-privacy.md` yourself (T195). It is deliberately unticked.
- [ ] Read the limits in `README.md` ("Limits, stated plainly") and `docs/ML.md`, and confirm you are comfortable describing them that way in an application. The email model is worse than the keyword rules on unseen synthetic templates and was never tested on real mail; the red-flag results are optimistic.
- [ ] Check authorship on the commits you will publish: `git log --format='%an <%ae> | %cn <%ce>' origin/main..HEAD` should show only your identity and no `Co-authored-by` trailers.

## 2. Merge and let CI run on `main` (DONE 2026-12-19)

CI runs on push to `main`, on pull requests to `main`, on manual dispatch and weekly. Publishing images and deploying only happen from `main`.

- [ ] Open a pull request from `claude/brave-bell-dcrxf9` into `main` (the template, if any, applies). CI will run on the pull request without publishing or deploying.
- [ ] Wait for all jobs green: Backend Tests, Database Migration Check, Frontend Checks, Pipeline And ML Tests, Security Checks, Build And Scan Release Images. A manual run on this branch was green on 2026-12-19.
- [ ] **Before merging, decide whether you want it deployed now.** Merging to `main` runs the deploy job (images pushed to GHCR, OIDC role, SSM deploy) and applies migrations `0014` and `0014a`. Both are additive; the deploy script retains them if a later step fails (`infra/scripts/deploy.sh`).
- [ ] Take a backup first (`docs/DEPLOYMENT.md` section on backups) and confirm you can restore one.

## 3. Production configuration for the new features (partly done)

Set these on the host (values only you hold; never commit them or paste them into chat):

- [x] `PIPELINE_DB_PASSWORD` and `PIPELINE_DATABASE_URL`: done by the one-time provisioning workflow (generated on the server, never printed). The older `.env` is kept on the host as `.env.bak-pipeline-<timestamp>`; **delete that backup** once you are satisfied, because it holds the previous production settings.
- [x] Database roles confirmed on 2026-12-19: `jobapp_pipeline` signs in, can create in `lake_raw` and cannot read `public.users`.
- [ ] `FRONTEND_BASE_URL` is your real https origin (the CSRF origin check rejects other origins).
- [ ] Reminder emails for Rights Check deadlines use your existing SMTP settings and only go to users who opted in; check them in a staging run if you use them.

## 4. First data load (DONE 2026-12-19; check the site)

- [x] The **Refresh Labour-Market Data** workflow ran successfully (run 50519214723): 6 sources promoted, 5 marts built. It checks free memory first (the guard is now a workflow input, default 512 MB, because the host has about 675 MB free) and keeps the last good data if a file fails.
- [ ] Open `/insights` (charts should show 54.9% six-month re-entry for 2026 Q2, matching MOM) and, signed in as admin, `/admin/data` (run, checks, source freshness, no user data).
- [ ] Confirm `/benchmarks` finds occupations (it returns "not available" until the first load).
- [ ] Record `free -m` and `docker stats` on the host for the acceptance record (SC-111, T197). The workflow now runs by itself on the 5th of each month.

## 5. Acceptance run on the real host (T197)

- [ ] From a machine that can reach the site, run `python infra/scripts/acceptance-live.py https://YOUR-DOMAIN --admin-email ADMIN_EMAIL` with `ADMIN_PASSWORD` set in the environment. It registers throwaway users, runs 27 API checks and deletes them. The script signs in the admin through first-time two-factor setup, so use a fresh admin account created for the test (it cannot log in to an admin that already has two-factor, because it would need your authenticator code).
- [ ] Walk `specs/001-job-search-companion/quickstart.md` Q-1 to Q-7 in a browser once and note the date and commit in the progress log of `tasks.md`.
- [ ] Confirm at least 1 GB of host memory stays free in normal use; tick T197 only if it does. **On 2026-12-19 the production host showed about 673 to 698 MB available; after the tuning in D-10 it shows about 898 MB, still about 125 MB short.** The remaining option is a larger instance (t3.medium, 4 GB), which you do in the AWS console; then re-run the Host Memory Report workflow and update `docs/deploymentarchitecture.md` (hand-maintained, and it still lists the removed `beat` container).

## 6. The pilot (D-04: you chose yes; T190, T191)

- [ ] Edit and approve the consent text in `docs/PILOT.md` and add a contact line.
- [ ] Recruit at least 10 consenting job-seekers. Each must accept the consent text before creating an account. If fewer consent, report the real number and claim nothing broader.
- [ ] Run it for 2 weeks. The product records label, confidence, sender domain, date and a 200-character excerpt only; it never stores email bodies.
- [ ] Collect: suggestions shown, accepted, corrected, dismissed, confident-band accuracy, time to update, usefulness (1 to 5). Use the measurement sheet in `docs/PILOT.md`; report counts only for groups of 5 or more.
- [ ] Write the results in `docs/PILOT.md` whatever they are (SC-112), then ask the agent to update `README.md`, `docs/ML.md` and the model card with them. If no pilot happens, `docs/PILOT.md` must keep saying "NOT RUN".

## 7. Real data for the model (T152, T153, T156)

- [ ] T152: ask classmates or friends for consent to use their own job-search emails, redact them, label with `ml/data/LABELLING_GUIDE.md` and add them as a separate evaluation set (never training data from product users).
- [ ] T153: have a second person label a sample of the same emails; the agent can then compute Cohen's kappa.
- [ ] T156 (optional): decide whether to compare against an LLM zero-shot classifier. It needs a provider key added through the environment's secure credential prompt (never pasted in chat) and your approval to send test text out. Skip it and say so if you prefer.
- [ ] Retrain and re-evaluate only after this (`ml/model_cards/email_classifier_v1.md`, "Reproduce"); update the model card with the real numbers.

## 8. Portfolio polish (T192, T193)

- [ ] Add the live demo URL to the top of `README.md`.
- [ ] If you do user interviews, put the notes in `docs/PRODUCT_RESEARCH.md` (hypothesis log has H1 to H4 awaiting evidence). Otherwise keep the section saying none were done.
- [ ] Optionally add 2 to 3 screenshots (rights check, benchmarks, insights) to the README.
- [ ] In applications, describe results as they are in `docs/ANALYSIS.md`, `docs/ML.md` and `ml/reports/` (including the negative result), not as product impact: there are no users yet.

## 9. Finish the spec tooling (T196)

- [ ] If you install the Spec Kit `analyze` and `converge` skills, ask the agent to run both and reconcile any gaps. Until then T196 stays open (a manual ID and format check was done).

## 10. Known follow-ups the agent noted

- Pre-existing Gitleaks hits in old test files in early commits (26 findings in history, not reached by CI's shallow checkout). If you ever scan full history in CI, add a reviewed allowlist.
- The old `Risk Engine` link on the admin dashboard points at a page from the earlier product; check it still resolves.
- `docs/deploymentarchitecture.md` is hand-maintained and was not changed; update it yourself if you add the pipeline container or the monthly job to your cost and architecture record.
- No stretch classifier exists for red flags (rules only); the test set is agent-written, so treat the numbers as optimistic.

## Stop rules

Do not paste passwords, 2FA codes, card details or API keys into any chat or file. Do not open port 22 to `0.0.0.0/0`. Do not commit `.env`, keys or certificates.
