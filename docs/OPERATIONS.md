# Operating NexScholar

## First administrator

Run this on the host. It asks for a password, creates the account, and records it in the audit log:

```bash
docker compose -f docker-compose.prod.yml --env-file /opt/nexscholar/.env run --rm api \
  python -m app.cli create-admin --super --email you@your-domain.example --name "Your Name"
```

A super administrator can save provider keys and make other people administrators. The administrator pages open only after two-step sign-in is set up under Account, and that session ends after 12 hours.

## Monitoring

- **Errors:** set `SENTRY_DSN`. Request bodies and personal details are not sent.
- **Uptime:** point an outside checker at `/readyz`. It answers 503 when the database is down. With only Redis down it still answers 200, because pages keep working, but `checks.redis` says `unavailable`: alert on that too, since background jobs stop.
- **Host and database:** the CloudFormation stack mails `AlarmEmail` when the host fails its status check, the database runs low on disk, or its CPU stays above 80 percent.
- **AI spending:** the administrator dashboard shows cost per user, model and skill. Also set a monthly limit in the Claude Console, because it holds even if the app has a fault.
- **Research features:** Administration, Features shows how often each one was used this month. A feature that costs too much can be limited or switched off there.
- **Scheduler:** run exactly one `scheduler` container. Without it there are no reminders and no research alerts.

## Logs

Every container writes to standard output, and Docker keeps ten files of 20 MB each. To send them to CloudWatch, change `x-logging` in `docker-compose.prod.yml` to the `awslogs` driver. The host's role already allows it.

## Backups

| What | How | Kept |
|---|---|---|
| Database | RDS automatic backups, restore to any minute | 14 days |
| Database | Nightly dump to the backups bucket | 35 days |
| Documents | S3 versioning | 30 days after deletion |

Install the nightly dump on the host:

```bash
cat >/etc/cron.d/nexscholar-backup <<'CRON'
15 2 * * * root set -a; . /opt/nexscholar/backup.env; set +a; /opt/nexscholar/app/infra/backup/backup.sh 2>&1 | logger -t nexscholar-backup
CRON
```

`/opt/nexscholar/backup.env` (mode 600) holds `PGHOST`, `PGUSER`, `PGDATABASE`, `PGPASSWORD`, `PGSSLMODE=require` and `BACKUP_BUCKET`.

A person's deleted data stays in backups for up to 35 days. The privacy policy must say so.

### Restore drill, every three months

1. Create an empty database, never the live one.
2. Run `infra/backup/restore.sh s3://<bucket>/postgres/<file>.dump` with `PGDATABASE` set to it. The script refuses a database that has tables.
3. Start the app against it, sign in, and open a project.
4. Write down how long it took.

## When something goes wrong

- **A secret leaked:** replace it at the provider, change `.env`, run `up -d` again. Replacing `SECRET_KEY` signs everyone out. To replace `MASTER_KEY`, put the old value in `MASTER_KEY_PREVIOUS` until the provider keys have been saved again.
- **The AI provider is down:** the assistant reports an error and records no charge. Nothing else depends on it.
- **A payment is missing:** find it in the provider's dashboard and resend its webhook. Webhooks are safe to deliver twice.
- **Suspected break-in:** stop the proxy container, keep the disks, take a database snapshot, then read the audit log. You may have to notify users and authorities within a legal deadline (72 hours under the GDPR).
