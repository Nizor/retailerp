# Production deployment

The application targets Python 3.13 and Django 6.0. Use the project's `.venv`
or the included Docker image; the separate parent `venv` may contain an older
Django release.

## AWS Lightsail MVP

Use one Ubuntu Lightsail instance with at least 2 GB RAM for the web process and
PostgreSQL container. This is a low-cost single-node deployment, not a highly
available architecture. Use a static IP, attach a domain, and allow inbound
ports 80 and 443. Restrict SSH to trusted IP addresses. Caddy obtains and
renews TLS certificates automatically.

Install Docker Engine and the Docker Compose plugin, then copy the project to
the instance. Create a private environment file:

```sh
cp .env.production.example .env.production
```

Set `DOMAIN`, `SECRET_KEY`, `POSTGRES_PASSWORD`, and `PAYSTACK_SECRET_KEY` in
`.env.production`. Generate the two random secrets on the server (for example
with `openssl rand -hex 32`); do not commit or send them in chat. The PostgreSQL
password is hexadecimal so it is safe in the compose connection URL.

Create the initial schema and start the services:

```sh
docker compose --env-file .env.production build
docker compose --env-file .env.production run --rm web python manage.py migrate --noinput
docker compose --env-file .env.production up -d
```

The first business owner signs up through the public registration page. Set the
Paystack webhook URL to
`https://<DOMAIN>/billing/paystack/webhook/`. Paystack must send its standard
`x-paystack-signature` header; the application verifies it using the secret
key. Annual plan prices are charged per seat: Standard ₦8,000, Premium ₦10,000,
and Ultimate ₦12,000 per user per month, paid for twelve months at checkout.

The plan feature split is:

* **Standard:** sales/POS, inventory, purchasing, customers, and suppliers.
* **Premium:** Standard plus expenses and accounting.
* **Ultimate:** all features, including reports and analytics.

## Backups

Attach a narrowly scoped AWS identity to the instance or configure AWS CLI
credentials for a dedicated backup identity. Grant only the required S3 upload
permissions and enable bucket encryption and a retention lifecycle policy.
Then run a daily backup (the script streams a PostgreSQL custom-format dump
directly to S3):

```sh
./ops/backup_postgres.sh YOUR_PRIVATE_BACKUP_BUCKET
```

Run a restore drill periodically into a separate database before relying on
backups. Do not restore over the live database without first taking a fresh
backup and explicitly planning the cutover.

Example restore drill (replace the S3 key with an existing backup):

```sh
docker compose --env-file .env.production exec -T db \
  createdb -U retail_erp retail_erp_restore_test
set -o pipefail
aws s3 cp s3://YOUR_PRIVATE_BACKUP_BUCKET/retail-erp/TIMESTAMP.dump - |
  docker compose --env-file .env.production exec -T db \
    pg_restore --exit-on-error --no-owner --no-acl \
    -U retail_erp -d retail_erp_restore_test
docker compose --env-file .env.production exec -T db \
  psql -U retail_erp -d retail_erp_restore_test -c '\dt'
```

After confirming the restored tables and sample records, remove only the
temporary test database:

```sh
docker compose --env-file .env.production exec -T db \
  dropdb -U retail_erp retail_erp_restore_test
```

## Operational checks

* Keep `.env.production` out of source control and rotate keys if exposed.
* Set `SECURE_HSTS_SECONDS` only after HTTPS is confirmed working for the
  production domain.
* Apply migrations during a deployment before routing traffic to the new
  release.
* Monitor application, Caddy, and PostgreSQL logs and disk space.
* Configure Lightsail instance snapshots in addition to the database backups.
