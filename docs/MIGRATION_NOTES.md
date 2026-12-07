# Migration notes: Job Search Companion (migration 0012)

This file is the record for task T027 (quickstart Q-7, SC-006): did migration `0012_companion_additive` turn every
user's saved jobs and cover letters into applications and drafts, with nothing lost and nothing crossing between users?
It holds **counts only**. Never paste user ids, emails or text here.

## Why a rehearsal on a copy

The deploy pipeline already applied 0012 to production (`alembic upgrade head` runs on every deploy), and the old tables are
still there (they are dropped only by migration 0013, Phase 10). So the data can be checked, but users may have saved or
unsaved jobs since, which makes a comparison on the live database drift. The clean check is to restore a backup into a
throwaway database, rewind that copy to before 0012, run 0012 on it, and compare. Nothing here touches production data.

## Procedure (on the server, from the repository directory)

Needs the backup passphrase file (`/etc/jobapp/backup-passphrase`) and Docker. Every step below that changes anything
changes only the throwaway container `q7-copy`.

1. **Fresh backup** (also what T055 needs):

   ```bash
   sudo bash infra/scripts/backup-prod.sh
   NEWEST=$(sudo ls -1 /var/backups/jobapp | tail -1); echo "$NEWEST"
   sudo BACKUP_PASSPHRASE_FILE=/etc/jobapp/backup-passphrase bash infra/scripts/restore-test.sh "/var/backups/jobapp/$NEWEST"
   ```

   Expect `Restore OK: ... public tables, N users.` Note N.

2. **Restore that backup into a throwaway database on the compose network:**

   ```bash
   NET=$(docker inspect "$(docker compose ps -q postgres)" --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}')
   DUMP=$(sudo mktemp); sudo gpg --batch --yes --decrypt --passphrase-file /etc/jobapp/backup-passphrase -o "$DUMP" "/var/backups/jobapp/$NEWEST/postgres.dump.gpg"
   docker run -d --name q7-copy --network "$NET" -e POSTGRES_PASSWORD=q7copy -e POSTGRES_DB=restore \
     postgres:16-alpine@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139
   until docker exec q7-copy pg_isready -U postgres >/dev/null 2>&1; do sleep 1; done
   sudo cat "$DUMP" | docker exec -i q7-copy pg_restore -U postgres -d restore --no-owner --exit-on-error
   sudo shred -u "$DUMP"
   ```

3. **Rewind the copy to before 0012.** The downgrade only drops what 0012 and later added; the old tables are untouched.

   ```bash
   COPY_URL="postgresql+psycopg://postgres:q7copy@q7-copy:5432/restore"
   docker compose run --rm -T --no-deps -e DATABASE_URL="$COPY_URL" backend alembic current
   docker compose run --rm -T --no-deps -e DATABASE_URL="$COPY_URL" backend alembic downgrade 0011_remove_discontinued_sources
   ```

   Check `alembic current` printed a revision on the **copy** (`0012b_companion_audit_retention` before, `0011_...` after).
   If it shows anything unexpected, stop and `docker rm -f q7-copy`.

4. **"Before" counts** (old tables only, anonymised as u1, u2, ...):

   ```bash
   docker exec -i q7-copy psql -X -U postgres -d restore <<'SQL'
   SELECT 'u' || row_number() OVER (ORDER BY u.id) AS usr,
          (SELECT count(*) FROM saved_jobs s WHERE s.user_id = u.id) AS saved_jobs,
          (SELECT count(*) FROM cover_letters c WHERE c.user_id = u.id) AS cover_letters,
          (SELECT count(*) FROM application_history h WHERE h.user_id = u.id) AS history_rows
   FROM users u
   WHERE EXISTS (SELECT 1 FROM saved_jobs s WHERE s.user_id = u.id) OR EXISTS (SELECT 1 FROM cover_letters c WHERE c.user_id = u.id)
      OR EXISTS (SELECT 1 FROM application_history h WHERE h.user_id = u.id) ORDER BY u.id;
   SQL
   ```

5. **Run migration 0012 on the copy.** If a cover letter is longer than 8,000 characters the migration stops and prints how
   many; record that count and tell the owner (it needs a decision, nothing is truncated).

   ```bash
   docker compose run --rm -T --no-deps -e DATABASE_URL="$COPY_URL" backend alembic upgrade 0012_companion_additive
   ```

6. **"After" comparison** (read-only, anonymised; the script is `infra/scripts/q7-migration-check.sql`):

   ```bash
   docker exec -i q7-copy psql -X -v ON_ERROR_STOP=1 -U postgres -d restore < infra/scripts/q7-migration-check.sql
   ```

   Result 1 has one row per user, Result 2 the totals, Result 3 old rows whose job posting is missing. **Pass** means every
   `verdict` is `OK`, `total_problems` is 0 and `migrated_applications` equals `expected_applications`. Any `PROBLEM`
   row: stop, keep the copy, and report which problem column is non-zero (never the user's identity).

7. **Clean up:** `docker rm -f q7-copy`. Confirm no decrypted dump is left (`sudo ls /tmp`).

8. **Optional, on production itself:** the same script is read-only and can be run against the live database with
   `docker compose exec -T postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < infra/scripts/q7-migration-check.sql`.
   Differences there are expected if users saved or unsaved jobs after the migration ran (`missing_applications` for jobs saved
   later, `unexplained_applications` for jobs unsaved later). Use it as a sanity check, not as the pass test.

## Record the result here

Fill this in after step 6 (counts only), then tell Claude so T027 can be ticked and the T055 gate recorded.

| Item | Value |
|------|-------|
| Backup used (UTC timestamp folder name only) | |
| Date of rehearsal | |
| Users in the backup | |
| Users with old data (Result 2) | |
| Old saved jobs / cover letters / history rows | |
| Expected applications / migrated applications | |
| Total problems | |
| Cover letters over 8,000 characters | |
| Saved jobs or cover letters without a job posting | |
| Result | PASS / FAIL |

Per-user rows (anonymised) go below, pasted from Result 1:

```
(paste here)
```

## T055 gate (owner)

- [ ] Rehearsal above passed with zero problems.
- [ ] A fresh backup exists and the restore test printed `Restore OK` (step 1), taken at: ________
- [ ] Owner go-ahead to run Phase 10, which drops the old tables (migration 0013). This cannot be undone without the backup.
