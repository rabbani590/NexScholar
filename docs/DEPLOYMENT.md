# Deploying NexScholar

One application host runs the containers. PostgreSQL runs on RDS, and documents and backups live in private, encrypted S3 buckets. This is enough for a first release. "Growing past one host" below says what changes later.

```
browser ──HTTPS──> Caddy ──/api/*──> FastAPI ──> RDS PostgreSQL
                     │                  │  └───> S3 documents
                     └──everything──> Next.js    │
                                        Redis <──┴──> Celery worker ──> research engine
```

## Before you start

You need these accounts and keys. The app starts without the optional ones, and the feature then says that it is not configured.

| What | Needed for | Required |
|---|---|---|
| AWS account and a domain name | Hosting | Yes |
| Anthropic API key | The assistant and every AI feature | Yes for AI |
| Cashfree keys, or Razorpay or Stripe keys and webhook secret | Selling subscriptions | One of them |
| SMTP account (Amazon SES works) | Verification and password reset mail | Yes |
| OpenAlex key (free) | Literature search and Research Alerts, which soon reach the limit without one | Recommended |
| Google OAuth client | "Continue with Google" | No |
| Sentry project | Error monitoring | Recommended |

A Claude Pro or Max subscription cannot pay for API use. Use a key from the Claude Console, and set a spending limit there as a second guard besides the app's own budgets.

## 1. Create the AWS base

```bash
aws cloudformation deploy \
  --template-file infra/aws/nexscholar.yaml --stack-name nexscholar \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides VpcId=vpc-... PublicSubnetId=subnet-... \
    DbSubnetIds=subnet-a...,subnet-b... AlarmEmail=ops@your-domain.example
aws cloudformation describe-stacks --stack-name nexscholar --query 'Stacks[0].Outputs'
```

Confirm the alarm subscription in the mail that arrives. Point your domain's A record at `HostAddress`. No SSH port is open. Open a shell with `aws ssm start-session --target <HostId>`.

## 2. Build and store the images

In the repository's settings, under Actions variables, set `SITE_URL` (such as `https://your-domain`), `CONTACT_EMAIL`, `CONTACT_PHONE` and `LEGAL_NAME` (your registered business name). They are built into the web image. Then push a version tag such as `v1.0.0`. The Release workflow builds both images and stores them in the GitHub container registry. On the host, sign in once with a token that can only read packages: `docker login ghcr.io`.

## 3. Configure the host

```bash
cd /opt/nexscholar
git clone git@github.com:rabbani590/NexScholar.git app   # a private repository needs a read-only deploy key
install -m 600 app/.env.example .env      # then fill it in
```

`.env.example` explains every value. Create `SECRET_KEY` and `MASTER_KEY` with `openssl rand -hex 32`, one value each. Keep a copy of `MASTER_KEY` outside the server: without it a restored backup cannot read the saved provider keys. The database password is in the Secrets Manager entry named by `DatabaseSecret`. URL-encode it when you put it in `DATABASE_URL`, and add `?ssl=require`. RDS rotates this password every seven days by default. Either create a separate database user for the app, which is better, or turn rotation off.

```sql
CREATE ROLE nexscholar_app LOGIN PASSWORD '...';
GRANT ALL ON SCHEMA public TO nexscholar_app;
```

## 4. Start it

```bash
cd /opt/nexscholar/app
docker compose -f docker-compose.prod.yml --env-file /opt/nexscholar/.env up -d
curl -fsS https://your-domain/readyz
```

Migrations run first, and the API waits for them. Caddy gets the TLS certificate by itself once DNS points at the host.

## 5. Connect the outside services

- **Cashfree:** set `CASHFREE_APP_ID`, `CASHFREE_SECRET_KEY` and `BILLING_DEFAULT_PROVIDER=cashfree`. In the Cashfree dashboard, under Developers, Webhooks, Subscriptions, add `https://your-domain/api/v1/billing/webhooks/cashfree` with all subscription events. See "Cashfree" below.
- **Razorpay or Stripe:** create a webhook to `https://your-domain/api/v1/billing/webhooks/razorpay` (or `/stripe`) and copy its secret to `.env`. Test with the provider's test keys first.
- **Google:** the redirect address is `https://your-domain/api/v1/auth/google/callback`.
- **First administrator:** see "First administrator" in the [operations guide](OPERATIONS.md).

### Cashfree

- **Test first.** `CASHFREE_ENVIRONMENT` is `sandbox` until you change it to `production`, and each has its own keys. A plan published with one set of keys does not exist in the other.
- **Two prices.** Cashfree does not take dollar subscriptions on cards issued in India. Under Admin, Plans, create a second plan in INR for customers in India, and publish both to Cashfree. Dollar plans need international payments switched on in your Cashfree account.
- **Above 15,000 rupees** the customer approves every charge, and Cashfree may hide cards and UPI until it enables that for your account. The limit counts the full amount, with tax.
- **The first payment** follows a day or two after the customer approves the plan. The approval itself takes 1 rupee or 1 dollar and gives it back. Premium starts with the approval, and stops if the first payment fails.
- **What Cashfree cannot do here:** more than one seat, a move to a dearer plan, or a new card on a running subscription. The customer cancels and subscribes again, and the app says so.

The integration was written from Cashfree's documentation and its Python kit, and tested against a stand-in. It has not yet talked to Cashfree. In the sandbox, check a purchase by card and by UPI, a renewal, a failed renewal, a cancellation, closing the payment page halfway, a cheaper plan, and a refund.

## 6. Check the release

Run the acceptance test against a staging copy, never against production, because it creates users:

```bash
python tests/e2e/acceptance.py --base-url https://staging.your-domain
```

Then do one real purchase and one refund with test keys, and send yourself a verification mail.

## Updating and going back

Set the new tags in `.env` and run the `up -d` command again. To go back, set the old tags. Database migrations are not undone by that, so take a backup first when a release changes the database.

## Growing past one host

The API and worker keep no state on the host when S3 is configured. Move Redis to ElastiCache, put both images on ECS behind a load balancer, and keep the same environment values. A load balancer needs an idle timeout of at least 10 minutes for streamed answers.

## What this setup does not include

No web application firewall, no second region and no formal penetration test. Arrange a security review and legal review of the privacy policy and terms before you sell to universities.
