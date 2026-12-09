# Volunteer inbox bot: setup runbook

Everything the volunteer inbox bot needs before it can run, in the order it has to happen.
The code is already on `main`; this file is the operational half, written so it can be repeated from scratch if the grant is ever lost.

The steps are split by who runs them:

- **Owner-only steps (O1 to O7)** need the owner's Google account, the volunteer inbox's password, Discord admin rights or a decision only the owner can make.
  They produce every credential the bot needs and store each one in Secret Manager, so no credential ever passes through an agent or a chat.
- **Agent steps (A1 to A6)** wire those secrets into Cloud Run, create the scheduler jobs and switch the bot to `draft`.
  They are production changes, so an agent runs them only after the owner has finished their steps and said to go ahead.

Read `docs/superpowers/specs/2026-09-29-email-channel-design.md` for why any of this is shaped the way it is.

## What the bot can and cannot do after this

Once the steps below are done and `EMAIL_BOT_MODE` is set to `draft`, the bot reads the volunteer inbox twice a day and, for each new mail, does exactly three things: applies Gmail labels, saves a suggested reply as a Gmail draft inside the thread, and forwards anything that needs a person to one configured address with a Discord notice.

In `draft` it sends nothing to a member of the public.
Only `auto` sends, and only sign-up replies, confident FAQ answers and holding messages, in-thread, in the languages listed in `EMAIL_BOT_AUTO_LANGUAGES`, one reply per thread, and under the daily and per-sender caps; a reply held back by any of those is drafted instead.
`GmailTransport.send_reply` is the only send path in the repository, and a test fails if a second one appears.
Do not set `auto` until the loop test and the canary week below have been done.

## What it stores

The bot does not keep a copy of anyone's mail, and nothing it stores is encrypted by the app; running without app-level encryption is a deliberate decision.
For each inbound mail the database keeps only Gmail ids, a hash of the sender, the triage category, tier, confidence and language, and what the bot did; the subject, body and sender address stay in Gmail.
The bot's own suggested replies are stored as plain text, because the draft-acceptance metric compares them against what was eventually sent.
They are the bot's own drafts, but an FAQ answer is generated from the inbound question and can restate details from the sender's mail.

Nothing in this setup needs an encryption key.
The encrypted conversation records proposed in pull request #87 are a separate, optional change and are not part of turning the bot on.

## Before you start

The owner needs:

- Owner access to the Google Cloud project `refined-vector-457419-n6`, with `gcloud` signed in to it.
- The password for the volunteer inbox Gmail account (`vietnam.hearts.volunteering@gmail.com`).
- Admin rights on the Discord server that should receive escalations.
- A TypeSafe account for the Jev classifier key.

Set aside an uninterrupted hour.
Step O3 involves a consent screen that only issues a refresh token the first time, so being rushed is how it gets done twice.

The commands below use these names throughout:

```bash
PROJECT=refined-vector-457419-n6
SERVICE=vietnam-hearts-automation
REGION=northamerica-northeast1          # Cloud Run
SCHEDULER_REGION=asia-southeast1        # Cloud Scheduler jobs live here, not in the Cloud Run region
BASE_URL=https://vietnam-hearts-automation-367619842919.northamerica-northeast1.run.app
```

They match `scripts/deploy.config`, which is the source of truth if they ever differ.

## Owner-only steps

### Step O1: Create a Desktop OAuth client

The Gmail API is already enabled on the project.

1. Google Cloud console > **APIs & Services** > **Credentials** > **Create credentials** > **OAuth client ID**.
2. Application type: **Desktop app**. Name it something like `vietnam-hearts-inbox-bot`.
3. Download the JSON. Keep it out of the repository; it is a credential.

This is deliberately a **new, separate** client from the web client in `GOOGLE_OAUTH_CLIENT_ID`, which Supabase auth uses for admin sign-in.
Two reasons: this one holds a single Gmail scope and nothing else, and it can be revoked without breaking anyone's ability to log in to the dashboard.

**While you are on this page, rotate `GOOGLE_OAUTH_CLIENT_SECRET`** (repository issue #7: it leaked in public repository history).
Doing it in the same sitting is the only reliable way it gets done.

### Step O2: Configure the consent screen

1. **APIs & Services** > **OAuth consent screen**.
2. User type: **External**.
3. Publishing status: **Published** ("In production"). Do **not** submit for verification.
4. Scopes: add exactly one, `https://www.googleapis.com/auth/gmail.modify`. Nothing else.

Both of these choices matter and they are commonly conflated.

**Published, not Testing.** Google expires refresh tokens after 7 days for apps in *Testing* status.
That expiry is a property of the publishing status, not of verification, so publishing is what makes the token durable.
Step O7 is how you confirm it actually worked.

**Not submitted for verification.** `gmail.modify` is a restricted scope, but Google exempts an app used only by its owner from verification and from the CASA security assessment.
The volunteer inbox is granting access to its own mailbox, so that exemption applies.
You will see an "unverified app" warning during consent; that is expected, and you are the owner being warned about your own app.

### Step O3: Run the consent flow and store the Gmail secrets

Sign in to the browser as the **volunteer inbox account** first.
Check this twice: the grant is issued for whoever is signed in, and a token for the wrong mailbox fails in a confusing way much later.

```bash
uv run python scripts/gmail_oauth_consent.py --client-secrets ~/Downloads/client_secret_....json
```

A browser opens.
Approve the unverified-app warning.
The script prints a refresh token to the terminal and writes nothing to disk.

Store the client id and secret straight from the downloaded JSON, and the refresh token by pasting it at a hidden prompt, so none of them lands in your shell history:

```bash
CLIENT_JSON=~/Downloads/client_secret_....json

python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["installed"]["client_id"], end="")' "$CLIENT_JSON" \
  | gcloud secrets create gmail-oauth-client-id --project "$PROJECT" --replication-policy=automatic --data-file=-

python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["installed"]["client_secret"], end="")' "$CLIENT_JSON" \
  | gcloud secrets create gmail-oauth-client-secret --project "$PROJECT" --replication-policy=automatic --data-file=-

read -rsp 'Paste the refresh token, then Enter: ' VALUE; echo
printf '%s' "$VALUE" \
  | gcloud secrets create gmail-oauth-refresh-token --project "$PROJECT" --replication-policy=automatic --data-file=-
unset VALUE
```

Then delete the downloaded JSON from your machine.

If the script reports that Google returned no refresh token, the client has already been consented to once.
Revoke it at [myaccount.google.com/permissions](https://myaccount.google.com/permissions) and run the script again; Google only issues a refresh token on a first consent.

### Step O4: Discord webhook

1. In Discord, open the channel that should receive escalations > **Edit Channel** > **Integrations** > **Webhooks** > **New Webhook** > **Copy Webhook URL**.
2. Store it:

```bash
read -rsp 'Paste the Discord webhook URL, then Enter: ' VALUE; echo
printf '%s' "$VALUE" \
  | gcloud secrets create discord-webhook-url --project "$PROJECT" --replication-policy=automatic --data-file=-
unset VALUE
```

The Discord post is the fast notice and carries only the category, the tier, the confidence, a one-sentence summary and a link to the thread - never the sender's address and never the body, because a chat channel has a wider audience than a mailbox.
`safeguarding_legal` is prefixed `URGENT` and mentions `@here`.
The durable record is the forward to the escalation address set in step A3: the original mail, quoted in full, to one address.

### Step O5: Jev (TypeSafe) API key

Create a key at the TypeSafe console, then store it:

```bash
read -rsp 'Paste the TypeSafe API key, then Enter: ' VALUE; echo
printf '%s' "$VALUE" \
  | gcloud secrets create typesafe-api-key --project "$PROJECT" --replication-policy=automatic --data-file=-
unset VALUE
```

Jev is the deciding triage classifier.
If the key is missing the bot still works: it logs the mismatch loudly and decides with the LiteLLM classifier instead, so a missing key degrades quality rather than stopping the inbox from being triaged.
Skipping this step is allowed; say so to the agent, and it will leave `TYPESAFE_API_KEY` out of step A2.

### Step O6: Decide three values and give them to the agent

None of these is a credential, so they can be passed on in plain text:

1. **The escalation address**: the one mailbox escalated mail is forwarded to.
   The bot refuses to run at all while it is empty, because an escalation with nowhere to go would be dropped silently.
2. **The volunteer signup form link.**
   While it is empty the sign-up reply is not rendered at all and those mails go to a person instead, because a reply saying "fill out the form below" with no form below is worse than no reply.
3. **The knowledge base doc id**, if `KNOWLEDGE_BASE_DOC_ID` is not already set on the dashboard.
   This is one Google Doc, the only thing the bot answers FAQ questions from, shared read-only with the runtime service account (`SERVICE_ACCOUNT_EMAIL`).

Also confirm `SCHEDULE_TEACHING_DAYS`, `CLASS_START_TIME` and `CLASS_END_TIME` on the dashboard.
These render into the sign-up reply, so a wrong value is a wrong statement to a prospective volunteer.

The knowledge base doc's first section carries three rules, and they are rules about the doc rather than advice:

1. **Only facts the organisation is happy to state publicly.** Anything in this doc can be quoted back to a stranger.
2. **No personal data about anyone.** No names, no addresses, no phone numbers, no details about a volunteer or a child.
3. **A "never answer, always escalate" list**, mirroring the four executive categories: money and sponsorship, partnerships and press, safeguarding and legal, and whether an application was accepted.

The volunteer signup responses sheet, the schedule sheet and the volunteers table are **never** a retrieval source.
They hold passport numbers, dates of birth and addresses, and nothing in this design reads them.

Then tell the agent the owner steps are done and it may run the agent steps.

### Step O7: Confirm the token on day 8

Put a reminder in your calendar for **eight days** after step O3, then:

```bash
export GMAIL_OAUTH_CLIENT_ID=$(gcloud secrets versions access latest --secret gmail-oauth-client-id --project "$PROJECT")
export GMAIL_OAUTH_CLIENT_SECRET=$(gcloud secrets versions access latest --secret gmail-oauth-client-secret --project "$PROJECT")
export GMAIL_OAUTH_REFRESH_TOKEN=$(gcloud secrets versions access latest --secret gmail-oauth-refresh-token --project "$PROJECT")
uv run python scripts/gmail_oauth_consent.py --check
unset GMAIL_OAUTH_CLIENT_ID GMAIL_OAUTH_CLIENT_SECRET GMAIL_OAUTH_REFRESH_TOKEN
```

It prints the address the grant belongs to, and exits non-zero if the token has expired.

This check is the whole point of the 7-day distinction in step O2.
A token that still refreshes on day 8 proves the consent screen is genuinely published, which reading the console UI does not reliably tell you.
If it has expired, the screen is still in Testing: fix the publishing status and follow "Re-consent" below.

The bot keeps running in `draft` between steps A6 and O7; if the token does expire on day 7, the bot turns itself off and alerts, as "Re-consent" describes.

## Agent steps

Run these only after the owner has finished steps O1 to O6 and said to go ahead.
Each command names the project explicitly, so nothing depends on the active `gcloud` configuration.
None of them prints a secret value.

### Step A1: Check the owner's secrets exist and let the service read them

```bash
RUNTIME_SA=$(gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" \
  --format='value(spec.template.spec.serviceAccountName)')

for s in gmail-oauth-client-id gmail-oauth-client-secret gmail-oauth-refresh-token discord-webhook-url typesafe-api-key; do
  gcloud secrets describe "$s" --project "$PROJECT" --format='value(name)' || echo "MISSING: $s"
done
```

Stop and ask the owner if a Gmail secret or `discord-webhook-url` is missing; `typesafe-api-key` may be missing only if the owner skipped step O5.

The runtime service account has `roles/editor` on the project, which does **not** include reading secret payloads, so grant it access to each secret:

```bash
for s in gmail-oauth-client-id gmail-oauth-client-secret gmail-oauth-refresh-token discord-webhook-url typesafe-api-key; do
  gcloud secrets add-iam-policy-binding "$s" --project "$PROJECT" \
    --member="serviceAccount:$RUNTIME_SA" --role=roles/secretmanager.secretAccessor
done
```

### Step A2: Wire the secrets into Cloud Run and set `EMAIL_BOT_ENABLED=true`

Each secret is pinned to its current version number rather than `latest`, so the serving revision records exactly which version it reads and a rotation is always a visible configuration change:

```bash
v() { gcloud secrets versions list "$1" --project "$PROJECT" --filter=state:enabled \
        --sort-by=~createTime --limit=1 --format='value(name.basename())'; }

gcloud run services update "$SERVICE" --region "$REGION" --project "$PROJECT" \
  --update-secrets="GMAIL_OAUTH_CLIENT_ID=gmail-oauth-client-id:$(v gmail-oauth-client-id),GMAIL_OAUTH_CLIENT_SECRET=gmail-oauth-client-secret:$(v gmail-oauth-client-secret),GMAIL_OAUTH_REFRESH_TOKEN=gmail-oauth-refresh-token:$(v gmail-oauth-refresh-token),DISCORD_WEBHOOK_URL=discord-webhook-url:$(v discord-webhook-url),TYPESAFE_API_KEY=typesafe-api-key:$(v typesafe-api-key)" \
  --update-env-vars=EMAIL_BOT_ENABLED=true
```

Drop the `TYPESAFE_API_KEY=...` entry if the owner skipped step O5.

This is safe before anything else is set: `EMAIL_BOT_MODE` defaults to `off`, so with the bot enabled every poll still answers `{"status": "off"}` and builds no Gmail client.
`EMAIL_BOT_ENABLED` is the operator-level stop and lives outside the database.
The deploy workflow never resets environment variables or secrets (`gcloud run deploy` there passes only the image), so these survive later deploys.

Confirm the new revision is serving and the grant works.
In production the service checks the Gmail grant at startup, on a background thread, and `/admin/health` reports the result:

```bash
KEY=$(gcloud run services describe "$SERVICE" --region "$REGION" --project "$PROJECT" --format=json | python3 -c '
import json, subprocess, sys
env = json.load(sys.stdin)["spec"]["template"]["spec"]["containers"][0]["env"]
e = next(e for e in env if e["name"] == "SUPABASE_SECRET_KEY")
if "value" in e:
    print(e["value"], end="")
else:
    ref = e["valueFrom"]["secretKeyRef"]
    cmd = ["gcloud", "secrets", "versions", "access", ref["key"], "--secret", ref["name"], "--project", sys.argv[1]]
    print(subprocess.run(cmd, check=True, capture_output=True, text=True).stdout, end="")
' "$PROJECT")
: "${KEY:?SUPABASE_SECRET_KEY not resolved}"

curl -s "$BASE_URL/admin/health" -H "apikey: $KEY" \
  | python3 -c 'import json,sys; print([c for c in json.load(sys.stdin)["services"]["startup_checks"]["checks"] if c["check"]=="gmail_bot_grant"])'
```

The lookup reads the key whether the service holds it as a plain value or as a Secret Manager reference, and never prints it.
If it stops with `SUPABASE_SECRET_KEY not resolved`, do not go on: steps A3 to A6 and both scheduler jobs would run with an empty key and get a 401.

The `gmail_bot_grant` check must read `ok`.
`rejected` means the token is wrong or for another client: stop and send the owner to step O3 again.
If the list is empty the checks have not finished yet; wait a minute and repeat.

### Step A3: Settings on the dashboard's settings table

`KEY` is the one from step A2.
Settings are read fresh at every poll, so none of this needs a deploy:

```bash
put() { curl -s -X PUT "$BASE_URL/settings/$1" -H "apikey: $KEY" -H 'Content-Type: application/json' \
          -d "$(python3 -c 'import json,sys; print(json.dumps({"value": sys.argv[1]}))' "$2")"; echo; }

put ESCALATION_OWNER_EMAIL '<the escalation address from step O6>'
put VOLUNTEER_SIGNUP_FORM_LINK '<the signup form link from step O6>'
put KNOWLEDGE_BASE_DOC_ID '<the doc id from step O6, only if it was not already set>'
```

Do not touch `EMAIL_BOT_MODE` yet; step A6 sets it last.

### Step A4: Populate the knowledge base

```bash
curl -s -X POST "$BASE_URL/admin/email-bot/sync-knowledge-base" -H "apikey: $KEY"; echo
```

It must answer with a success and a non-zero chunk count.
A `502` saying the document synced to zero chunks means the doc is empty or not shared with `SERVICE_ACCOUNT_EMAIL`: stop and ask the owner.

`scripts/reembed_knowledge_base.py` is a one-time migration for chunks embedded before the switch to `gemini-embedding-001`.
Run it with `--dry-run` first, against production credentials, and run it for real only if the dry run lists documents other than the knowledge base doc just synced.

### Step A5: Create the two scheduler jobs

Only these two jobs are needed, so create them directly instead of running `scripts/create-or-update-scheduler-jobs.sh`, which also rewrites the headers of every existing job from a local `.env`:

```bash
gcloud scheduler jobs create http poll-volunteer-inbox \
  --location="$SCHEDULER_REGION" --project "$PROJECT" \
  --schedule="0 8,18 * * *" --time-zone="Asia/Ho_Chi_Minh" \
  --uri="$BASE_URL/admin/email-bot/poll" --http-method=POST \
  --headers="Content-Type=application/json,apikey=$KEY" \
  --attempt-deadline=600s \
  --description="Triage the volunteer inbox: label every new mail, draft answers, forward escalations (twice daily)"

gcloud scheduler jobs create http sync-knowledge-base \
  --location="$SCHEDULER_REGION" --project "$PROJECT" \
  --schedule="0 5 * * *" --time-zone="Asia/Ho_Chi_Minh" \
  --uri="$BASE_URL/admin/email-bot/sync-knowledge-base" --http-method=POST \
  --headers="Content-Type=application/json,apikey=$KEY" \
  --attempt-deadline=300s \
  --description="Re-read the curated knowledge-base doc the inbox bot answers FAQ questions from (daily)"
```

The names, cadences, deadlines and descriptions match the script, so a later run of the script updates these jobs rather than creating duplicates.
The cadences are only bootstrap defaults; the live cadences are owned by the `CRON_POLL_INBOX` and `CRON_SYNC_KNOWLEDGE_BASE` settings and applied by pressing **Apply to Cloud Scheduler** on the dashboard.

Cloud Run's own request timeout on this service is 300 seconds, so a poll that runs longer is cut off there whatever the attempt deadline says.
A cut-off poll is safe: each mail is committed as it is handled, the rest stay unlabelled for the next run, and the run lock is treated as stale after 30 minutes.
If `GET /admin/email-bot/runs` shows runs with no `finished_at`, or Cloud Scheduler records the poll as failed with a 504, lower `EMAIL_BOT_PER_RUN_CAP` (default 20).

### Step A6: Switch to draft

With `KEY` from step A2 and `put` from step A3 still set:

```bash
put EMAIL_BOT_MODE draft
curl -s -X POST "$BASE_URL/admin/email-bot/poll" -H "apikey: $KEY"; echo
unset KEY
```

The manual poll is the first real run, so it is the one to read: it must answer `"status": "success"` with `"mode": "draft"` and `"sent": 0`.
`"status": "aborted"` names its reason; the commonest is an empty `ESCALATION_OWNER_EMAIL`.
Then check the volunteer inbox in Gmail for `VH-Bot/...` labels and drafts, and the **Inbox Bot** card on the dashboard.

Tell the owner the bot is in `draft`, and remind them of the day-8 check in step O7.

## Running it day to day

**Reviewing drafts.** Open the thread in Gmail and send, edit, or delete the draft.
All three are useful: the **Inbox Bot** card shows how often drafts are sent unchanged, per answer path, and that number is what decides whether automatic sending is ever turned on.

**Taking over a thread.** Just reply by hand.
The bot notices at the next poll, moves the thread to `paused_manual`, and deletes its own outstanding draft.
Only the **Resume bot** button on the dashboard hands the thread back.

**Stopping it.** Four stops, coarsest last:

| Stop | How | Effect |
|---|---|---|
| Mode | Set `EMAIL_BOT_MODE` to `off` on the dashboard | The next poll does nothing. No deploy. |
| Operator | `gcloud run services update "$SERVICE" --region "$REGION" --project "$PROJECT" --update-env-vars=EMAIL_BOT_ENABLED=false` | The endpoint does nothing and builds no Gmail client. |
| Scheduler | `gcloud scheduler jobs pause poll-volunteer-inbox --location="$SCHEDULER_REGION" --project "$PROJECT"` | No polls happen at all. |
| Grant | Revoke the app at [myaccount.google.com/permissions](https://myaccount.google.com/permissions) (owner) | The bot loses all access to the mailbox. |

**Reading the card.** Mode, today's sending against the caps, the last run's counters, when the knowledge base was last synced (with a warning once that is more than 36 hours ago), and open escalations with a link straight into Gmail.
A warning banner means the last run recorded a problem; it clears itself on the next clean run, so a banner that stays means the problem is still there.

## Re-consent

### How you will find out

The bot tells you.
When a poll gets `invalid_grant` back from Google it does three things, in this order:

1. Sets `EMAIL_BOT_MODE` to **off**.
   This is the only thing the bot ever changes about its own configuration, and it is justified because the alternative is failing twice a day in silence: a poll that always fails looks exactly like a quiet inbox.
2. Writes the reason to `EMAIL_BOT_LAST_ERROR`, which the dashboard shows as a banner on the Inbox Bot card.
3. Sends an **urgent** alert to Discord and to `ESCALATION_OWNER_EMAIL`, naming the hand-triage search below.

Only `invalid_grant` does this.
A network blip or a 503 from Google is transient and the next poll simply succeeds, because turning the bot off for one of those would take it down until somebody noticed.

### The most likely cause

A **password change on the volunteer inbox account**, which invalidates every existing refresh token.
A token also dies if it goes six months unused, or if the grant is revoked by hand at [myaccount.google.com/permissions](https://myaccount.google.com/permissions).

### The repair

Owner:

1. Confirm the consent screen is still **External and published**, not back in Testing (step O2).
2. Re-run `scripts/gmail_oauth_consent.py`, signed in as the volunteer inbox (step O3).
   If Google returns no refresh token, revoke the app at myaccount.google.com/permissions first: it only issues one on a first consent.
3. Add the new token as a new version of the existing secret:

   ```bash
   read -rsp 'Paste the refresh token, then Enter: ' VALUE; echo
   printf '%s' "$VALUE" | gcloud secrets versions add gmail-oauth-refresh-token --project "$PROJECT" --data-file=-
   unset VALUE
   ```

4. Confirm with `--check` (step O7), which prints the address the grant belongs to.

Agent, once the owner says the new token is stored:

5. Point the service at the new version, which rolls a new revision:

   ```bash
   gcloud run services update "$SERVICE" --region "$REGION" --project "$PROJECT" \
     --update-secrets="GMAIL_OAUTH_REFRESH_TOKEN=gmail-oauth-refresh-token:$(v gmail-oauth-refresh-token)"
   ```

   `v` is the helper from step A2.
6. Set `EMAIL_BOT_MODE` back to what it was before (the alert and the banner both name it): `draft`, or `auto` if it was in `auto` and the canary has already passed.
   The bot turned it off; it will not turn it back on by itself.

### It is not finished until you have triaged the gap by hand

**This is the one failure mode in the whole design where mail is silently missed, and this search is the whole remedy.**

The bot lists inbox mail from the last 7 days only.
That window is what makes a half-finished run self-healing, but it also means anything that stayed unlabelled for longer than the outage lasted is never triaged, never answered and never escalated by the bot at all.
It just sits in the inbox.

So after re-consenting, the owner searches the inbox for:

```
in:inbox -label:VH-Bot/Seen older_than:7d
```

and deals with those by hand.
Nothing else in this document will do it for you, and no later poll will pick them up.

## Engineer testing on throwaway accounts

Two disposable Gmail accounts, neither of them the real inbox:

- one to play the **inbox under test**, with its own consent token from step O3, kept in the engineer's local `.env` only;
- one to play the **public sender**, with an app password.

The real volunteer inbox is touched only by the owner's own consent in step O3 and by production.
Nothing in the test suite or the seeding script may point at it: `scripts/seed_test_inbox.py` refuses that address outright, and `tests/test_email_bot_live.py` reads the granted address back from `users.getProfile` and refuses to continue if it is the real one.

Seed the test inbox and run a poll against it:

```bash
uv run python scripts/seed_test_inbox.py \
    --corpus tests/fixtures/sample_corpus.yaml \
    --to <throwaway-inbox>@gmail.com \
    --from-address <throwaway-sender>@gmail.com \
    --i-confirm-this-is-a-throwaway-account

# then, against a local instance pointed at the throwaway inbox:
curl -X POST localhost:8080/admin/email-bot/poll -H "apikey: $SUPABASE_SECRET_KEY"
```

Inspect the result in the throwaway inbox's Gmail UI and in the test Discord channel, which is the closest an end user comes to this feature.
Payloads worth keeping are anonymised and committed under `tests/fixtures/gmail_recorded/`.

## Canary and loop test

Both happen before production ever sends, in this order.
Neither is needed for `draft`.
The loop test is the cheaper and the more important of the two: it is the one that proves two machines cannot end up talking to each other.

### The loop test, on the throwaway accounts

Never on the real inbox.

1. On the **throwaway sender**, turn on Gmail's vacation responder ("Vacation responder" under Settings > General), set to reply to everyone.
2. Send exactly one sign-up mail from that account to the throwaway inbox, by hand; the `signup-en-1` case in `tests/fixtures/sample_corpus.yaml` will do.
   Not `scripts/seed_test_inbox.py`, which sends the whole corpus.
3. With the local instance in `auto` mode against the throwaway inbox, run `POST /admin/email-bot/poll` **twice**, a minute apart.

What has to be true afterwards, in the throwaway inbox's Gmail UI:

- **Exactly one** bot reply in the sign-up thread. Not two, and not one per poll.
- The sender's vacation auto-reply carries `VH-Bot/Skipped` and got no reply of its own.

The second poll is the whole test.
The first sends the sign-up reply; the vacation responder answers it; and the second poll must recognise that answer as machine-generated and stop, rather than sending a holding message and starting a cycle.
Three separate controls have to hold for that: the `Auto-Submitted` header guard, the `automated` category as the second line of defence, and the one-reply-per-thread cap.

If you see two bot replies, stop and do not proceed to the canary.

Capture the vacation auto-reply's payload and commit it, anonymised, to `tests/fixtures/gmail_recorded/` so the guard tests carry a real one.

### The canary week, on production

Only after the loop test passes and the E2 evaluation gate is recorded, and only with the owner's word.

1. Set `EMAIL_BOT_DAILY_SEND_CAP` to **10** on the dashboard.
   Well below the design's 30, so a week of a wrong decision is ten mails and not two hundred.
2. Set `EMAIL_BOT_AUTO_LANGUAGES` per the sign-off.
   `en` alone unless a native speaker has signed off the Vietnamese copy.
3. Set `EMAIL_BOT_MODE` to `auto`.
4. **Read the audit table every day** for a week.
   The Inbox Bot card shows today's sending, the last run, and the open escalations; `GET /admin/email-bot/runs` has the per-run counters.

What to look for each day, and what it means:

| Look at | Wrong if |
|---|---|
| The `sent` count against what arrived | The bot is answering things it should be escalating |
| The `capped` count | Replies are being held back; either the cap is too low or something is looping |
| Open escalations | They are piling up unread, which is the failure mode that makes the bot worse than nothing |
| Any thread with more than one bot reply | The one-reply cap has failed. Set the mode to `off` immediately |
| Any reply on a thread you had answered | The "never talk over a human" control has failed. Set the mode to `off` immediately |

After a clean week, put `EMAIL_BOT_DAILY_SEND_CAP` back to 30.

Setting `EMAIL_BOT_MODE` to `off` on the dashboard stops sending at the next run, with no deploy.
That is the thing to reach for first if anything above looks wrong.

## Fallback: IMAP with the app password

If the consent in step O3 cannot be completed, the original approach stands as approved: `ImapSmtpTransport` implements the same `MailTransport` protocol over IMAP, using Gmail's `X-GM-THRID` and `X-GM-LABELS` extensions and the existing `GMAIL_APP_PASSWORD`.
Nothing above the transport changes.

It is documented, not built.
Build it only if the consent is actually refused, and say so in the pull request that does.
