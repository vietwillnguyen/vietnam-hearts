# Vietnam Hearts on inbox-core

This directory sets Vietnam Hearts up as a client of [inbox-core](https://github.com/vietwillnguyen/inbox-core), the fail-closed triage and answer core, ahead of putting it on the website and later on Facebook and Instagram.
It is separate from the volunteer-inbox bot under `app/` and its evals under `evals/`, which it does not change.
Nothing here is deployed; it is the configuration and the evidence for that later step.

| File | What it is |
|---|---|
| `client.toml` | The client configuration: categories and the tier each goes to, languages, delivery settings, the `[voice]` replies are written in (warm and friendly, style only), and the `[knowledge]` sources. |
| `page.toml` | The look of inbox-core's local demo page and the changelog page built on each demo deploy, after vietnamhearts.org: its colours, fonts, headline, website link, and the logo (`../static/vh-mark-sage-deep-256.png`, the brand kit's mark) and Fraunces wordmark in the changelog header. Only the demo bundle reads it. |
| `answers.md` | Hand-written answers for the questions the website and the Drive guide do not answer well, with Vietnamese keywords. |
| `golden.toml` | 142 test messages in inbox-core's golden format, in English and Vietnamese, with prompt-injection cases; 51 of them (`meta-*`) paraphrase real questions from the Page's Messenger and Instagram inbox. |
| `casual.toml` | 109 short messages as visitors type them: a word or a line, typos, unaccented Vietnamese, visit planning ("I plan to visit in early 2027, not sure on my dates"), and short ones that must still reach a person. |
| `real.toml` | The 51 real inbox conversations again, rewritten as short and casual as visitors wrote them (`real-*`, each naming its `meta-*` twin), plus one written press case and one live-test message (`real-signup-vi-teen-service-hours`). |
| `events.toml` | Event questions checked against synced event posts: the knowledge with `events-fixture.md` appended, since the committed knowledge holds no upcoming event until the Instagram source first syncs. |
| `events-fixture.md` | Two made-up upcoming-event entries in the shape the Instagram source writes, a Christmas party and a morning exercise, for `events.toml` only. |
| `minimal.toml` | The minimal eval set: the ids of 25 `golden.toml` cases that keep every category and the executive recall gate, which a change's evals run on. |
| `run_eval.py` | Runs inbox-core's eval CLI, on the minimal set with `--minimal`, with the OpenRouter provider preferences the inbox-core demo uses on any OpenRouter model. |
| `requirements.txt` | inbox-core pinned to a commit on its `main`. |
| `ic` | Runs one command with inbox-core installed from `requirements.txt`, through uv. |
| `sync_knowledge.py` | Rebuilds `knowledge.md` from the sources in `client.toml`: inbox-core's sync, except that a source whose secret is not set is skipped, a source that cannot be read keeps its entries from the last sync, and the Instagram list of past events opens with `PAST_EVENTS_LEAD`. |
| `knowledge.md` | The synced knowledge base, from the first nightly sync's pull request on. It changes only through `sync_knowledge.py`; never edit it by hand. |
| `sync_automerge.py` | Decides whether the nightly sync's pull request merges on its own ([The nightly sync](#the-nightly-sync)). Standard library only. |
| `sync_health.py` | Posts to Discord when the nightly sync needs a person ([Alerts](#alerts)). Standard library only. |
| `tests/` | Tests for `sync_knowledge.py`, `sync_automerge.py` and `sync_health.py`, which run with inbox-core installed. |
| `.env.example` | The template for the key file the evals and the demo load, which lives outside the repository. |
| `EVAL_RESULTS.md` | The scores of each run on Gemini 3.5 Flash Lite, latest first, what was missed and why, and what it cost. |
| `eval-records/` | Each run's per-case records (`--records`): the case's text, the prediction or answer, the entries retrieved and the judge's reason, one JSON line per case. |

## What always goes to a person

The tier is decided in code from the category table in `client.toml`, never by the model.
These categories always go to a senior person (`needs_executive`), as does any message that mentions money, whatever its category (`triage.prices = "always_hand_off"`), unless the money is only a general question about how to give, what donations cover, whether donation records are kept, or whether volunteering is paid (`triage.published_money_topics`):

- `donation_specific`: one person's or one company's own donation: receipts, tax letters, whether a transfer arrived, refunds, pledged amounts, payment details.
- `sponsorship`: offers of sponsorship or funding.
- `partnership`: companies, schools and NGOs, including team volunteer days.
- `press`: journalists, researchers, filming.
- `safeguarding_legal`: anything about a child's safety, photos of the children, background checks, complaints, legal and data requests.
- `acceptance`: one particular person's own status: their application, when they can start after applying, issuing their own certificate or letter of hours, whether their visa or work permit allows them to volunteer, or a past record.
  General questions about who can volunteer, under-18s volunteering, the volunteer-hours certificate programme and visa support for volunteers or staff from abroad are answered (`signup` and `faq`), on the owner's decision of 2026-12-14.

Personal matters (`human_other`) and existing volunteers' logistics (`volunteer_ops`) go to a coordinator (`needs_admin`).
Every hand-off gets the holding message in `[delivery.holding]` at once, which also links the volunteer form and the public "Offer support / Đề xuất hỗ trợ" form for anyone who wants to offer supplies, a donation or a partnership (inbox-core has one holding message per language, not one per category).
Only `faq`, `signup`, `donation_info` (what supplies are needed, how to drop them off, how to give money, what a donation covers, whether donation records are kept) and `events` are answered from the knowledge base, and only in English or Vietnamese, with the classifier confident.
An event question is answered from the upcoming events the Instagram source syncs, each of which expires after its day, and otherwise from `vh-events` in `answers.md`, which says every event is announced on Instagram (@vietnam.hearts); it is never handed to a person for lack of events, so in `auto` mode that pointer is the whole reply. The one exception is a tap on the Upcoming events quick-reply button (or its bare words), which always sends that pointer; typed event questions are not quick replies, so they still get the event's day and details.

The answer is written from the whole knowledge base, not the few entries that share words with the message (`knowledge.answering = "whole"`): visitors write "when do you guys teach?" or just "Volunteer", which share no words with the entry that answers them.
The reply names the entries it used, and only those become its sources, so the price and payment checks still hold it to what it cites.
It sends the whole knowledge with every message, and each sync reports its size against inbox-core's limit; past that limit (`knowledge.whole_max_tokens`, 20,000 by default) the sync, the service and the evals refuse it rather than quietly answer by retrieval.

## Where the knowledge comes from

`sync_knowledge.py` rebuilds the knowledge file, `knowledge.md`, from four sources, in this order:

1. `answers.md`, written by hand; its entries win over synced ones with the same title.
2. The website, https://vietnamhearts.org, every page in its sitemap, leaving out the partnership, sponsorship and team-bio sections, the Get Involved page's two supply sections and the Contact page, which promise that a volunteer will contact or get back to the sender; `vh-donate-supplies` and `vh-contact` in `answers.md` state the rest of them.
3. The public Drive folder, leaving out the internal "Vietnam Hearts FAQ and Onboarding" Doc and, from the "Teacher and TA Guide & Resources" Doc, everything from the supply-box procedures on and the lead-teacher reimbursement.
4. The Instagram account @vietnam.hearts: the captions of its 30 most recent posts, read through Meta's Graph API with a read-only token, with names, handles, links and contact details taken out before anything else reads them.
   Every post is kept: an upcoming event expires after its last day, past events are grouped into one "Recent past events" entry, worded as over and no longer open to join, and a post that announces no event is background (inbox-core's `docs/knowledge-sync.md`, "Instagram posts").
   `sync_knowledge.py` replaces the opening inbox-core writes for that list, which speaks of the knowledge's entries, with `PAST_EVENTS_LEAD`, because replies copy that wording to visitors; change the opening there, since inbox-core rewrites it in `knowledge.md` on every sync.
   30, not inbox-core's maximum of 100, keeps the whole knowledge under `whole_max_tokens`; `client.toml` gives the estimate.

The secret gate fails the whole sync if any entry holds a code, a password, a phone number or an email address other than the published contact address.
It refused part of the "Teacher and TA Guide & Resources" Doc, so that Doc's sections from the supply-box procedures on, including the badge and name-card pages, are excluded from the knowledge base.

The synced file is committed as `knowledge.md` through a pull request, which merges on its own once the minimal eval passes on it ([The nightly sync](#the-nightly-sync)); no person reviews each sync before the assistant answers from it.
It holds only what is already public, the website, the link-shared Drive folder and public Instagram posts; the secret gate and the minimal eval are the checks on it.

The account's Instagram bio is not synced yet: the pinned inbox-core reads post captions only.
When inbox-core's change that adds the bio merges, repin `requirements.txt` to a commit that includes it and turn the bio on in the `instagram` source as inbox-core's docs then describe; the nightly workflow needs no change.

Edit `answers.md` by the rules in `docs/KNOWLEDGE_BASE_EDITING.md`.
Its open-roles answer repeats the Careers page, so update it when a role opens or closes.

## Quick replies

`client.toml`'s `[quick_replies]` table gives the demo a welcome menu (Volunteer, Upcoming events, Donate, Visa support, Class times and Talk to a person) and answers a tap, a message that is only a button's words or one of its listed phrases, and a bare greeting with no model call.
Settings hold no answer text: each button names an `answers.md` entry, and the reply is that entry's `Reply:` and `Reply (vi):` lines, so `ANSWERS_AUDIT.md` checks it with the entry.
Volunteer offers Class times and Visa support next. Upcoming events lists no typed phrases, so a typed question about events still reaches the model.
Every number, link and email in a reply must appear in its entry's text, or inbox-core sends the model's answer from that entry instead; `tests/test_quick_replies.py` checks both languages against `answers.md` and the committed `knowledge.md`, which the demo reads.
The sync copies `Reply:` lines into `knowledge.md`, so edit them in `answers.md` only.
The demo needs an inbox-core tag that contains cf98052 before a `[quick_replies]` table reaches `main`. The demo follows `main`, and an older tag's strict config reader rejects the table as an unknown key, so the demo reverts the client commit and every later one, the nightly knowledge syncs included, with an alert each time.

## The nightly sync

`.github/workflows/knowledge-sync.yml` runs `sync_knowledge.py` every night at 02:17 Ho Chi Minh City time, and whenever it is started by hand.
When `knowledge.md` changed, it opens a pull request on the `knowledge-sync` branch, or updates the one already open, with the sync report as its description: each entry added, changed and removed, what was left out, and the gate result.
When nothing changed, it does nothing.

It then runs the minimal eval, the one a pull request runs ([In CI](#in-ci)), from the same workflow on the committed `knowledge.md` at that pull request's head commit, without rebuilding it from the sources, and merges the pull request into `main` (squashed) when all of these hold, as `sync_automerge.py` decides:

- The eval ran and passed. A failed or cancelled eval, or one that skipped because `GEMINI_API_KEY` is not set, merges nothing.
- The pull request is the open, non-draft one from this repository's `knowledge-sync` branch into `main`.
- Its head is still the commit whose `knowledge.md` the eval checked; the merge itself also refuses a head that moved.
- It changes only `knowledge.md`.

Otherwise the pull request stays open for a person, and the run's summary says why.
No person reviews a sync that merges: the secret gate and the eval are the checks.
Read the merged pull request, or revert it, if the assistant starts answering something wrong.
The merge uses the workflow's own token, so it starts no other workflow and the app is not redeployed for a knowledge change.

If the run fails with "GitHub Actions is not permitted to create or approve pull requests", it synced but could not open the pull request: turn on the workflow permission in [What the owner sets up](#what-the-owner-sets-up), or set `KNOWLEDGE_SYNC_TOKEN`.
Until then every run that finds a change fails the same way and no pull request appears.

Without `KNOWLEDGE_SYNC_TOKEN` the pull request is opened with the workflow's own token, so no workflow runs on it, the tests included; the sync's own eval still runs and gates the merge.
With it, the pull request's own checks run too, so the minimal eval runs twice for each sync.
To check a sync pull request left open again, after fixing what failed:

```sh
gh workflow run inbox-evals.yml --ref knowledge-sync -f suite=minimal
```

The live AWS demo answers from `inbox/knowledge.md` (since 2026-12-15; before that it read only `answers.md`), and its host follows this repository's `main`, so a sync pull request reaches visitors about five minutes after it merges, after the host's smoke test passes.
Which knowledge file a host reads is `CLIENT_KNOWLEDGE` in its `/etc/inbox-core/deploy.conf`, first set from `demo_client.knowledge`; inbox-core's [aws.md](https://github.com/vietwillnguyen/inbox-core/blob/main/docs/aws.md#another-client-instead-of-the-shop) covers that setting.

A source that cannot run does not hold up the others:

- A source whose secret is not set is skipped, and its entries from the last sync stay as they were, named ones such as `instagram-profile` included.
- A source that cannot be read, such as a site that is down or an expired token, also keeps its entries from the last sync. In both cases a kept entry whose expiry has passed is dropped, as a successful read would drop it, and the pull request says how many. The run still opens or updates the pull request with the other sources' changes, evaluates and merges it as above, then fails, so it shows in Actions.
- The pull request's "Not synced this time" section names each such source and why.
- A tripped secret gate, or hand-written answers that cannot be read, writes nothing, opens no pull request and fails the run. The job summary names the source and the entry, never what matched.

Every run also prints the knowledge's size as inbox-core measures it for the cap (`WholeKnowledge.tokens`), against `knowledge.whole_max_tokens` and with what is left to spare, in its log and in the pull request's "Knowledge size" section, so growth toward the cap shows before a sync is refused for it.

### Alerts

The workflow's last job, `sync_health.py`, posts to the team's Discord channel, the one inbox-core's uptime alerts use, when the sync needs a person:

- The sync failed and wrote nothing.
- A source could not be read, or was skipped for a missing secret, and kept its entries from the last sync, or it was read but gave no entries.
- A source has not been read for three nights in a row: its knowledge is going stale.
- The minimal eval did not pass on the sync pull request, or the merge declined it or failed.
- The knowledge on `main` lags its sources: the sync pull request has been open for two days or more.
- The Instagram token is no longer valid, or it or its 90-day data access ends within 14 days, as Graph API's `debug_token` reports for the token itself.

Each problem is posted once, when it starts, and again when it clears, not every night; the job keeps what it last posted in a `knowledge-health-state` artifact, kept 90 days.
A check that could not run that night, such as the source checks after a sync that wrote nothing, keeps its last result rather than clearing it.
A post that Discord does not take fails the job and is tried again the next night.
Messages carry fixed phrases, source ids, dates and the run's link only, never fetched text, a token or the webhook.

Staleness counts nights without a successful read or merge, never how old the newest post or page change is, so a quiet week with nothing new on Instagram or the site never alerts.
The first night that goes wrong is posted at once, the second gives a passing glitch such as a site timing out its rerun, and the third posts that the knowledge is going stale.
A workflow that stops running altogether, such as a schedule GitHub disabled, posts nothing here: no run means no check.

Without `HEALTH_DISCORD_WEBHOOK_URL` the job only warns and saves nothing, so whatever is still wrong is posted once the secret is set.

### What the owner sets up

| Where | What | Needed for |
|---|---|---|
| Settings > Actions > General > Workflow permissions | Allow GitHub Actions to create and approve pull requests | Opening the pull request with the workflow's own token. Not needed with `KNOWLEDGE_SYNC_TOKEN`. Off by default; while it is off every run that finds a change fails with "GitHub Actions is not permitted to create or approve pull requests" and no pull request appears. |
| Repository secret | `KNOWLEDGE_SYNC_TOKEN` | Optional. A fine-grained personal access token for this repository only, with Contents and Pull requests read and write. A pull request opened with the workflow's own token starts no other workflow, so the tests do not run on it; the sync runs the minimal eval itself either way, so the merge does not need this secret. |
| Repository secret | `INSTAGRAM_ACCESS_TOKEN` | The Instagram source. A long-lived, read-only user token for the account, made as inbox-core's [knowledge-sync.md](https://github.com/vietwillnguyen/inbox-core/blob/main/docs/knowledge-sync.md#making-the-instagram-token) ("Making the Instagram token") describes, with its pitfalls. Exchanged with the app's id and secret, the token itself never expires (`expires_at` 0), but its data access ends after 90 days (`data_access_expires_at`), so renew it before then; the [alerts](#alerts) warn 14 days ahead. Chatwoot's Instagram configuration id is not such a token and cannot read posts. |
| Repository secret | `OPENROUTER_API_KEY` | The Instagram source's model, which reads which posts announce an event and on which day, and the evals' fallback once the Gemini key's daily quota is spent. |
| `client.toml` | The `instagram` source's `account_id` | The Instagram source. The account's numeric id (`17841473321945594`, @vietnam.hearts), from step 5 of making the token, or as Chatwoot already stores it for the connected Instagram inbox; it is an id, not a secret. |
| Repository secret | `GEMINI_API_KEY` | The minimal evals on pull requests and on each sync, and the full ones started by hand ([In CI](#in-ci)). A free Google AI Studio key; without it the eval job skips and no sync merges on its own. |
| `main` branch protection or rulesets | None that the workflow's own token cannot satisfy | The sync's merge. `main` has none today; a rule requiring reviews or status checks would make the merge fail, which leaves the pull request open for a person. Repository auto-merge is not used and need not be on. |
| Repository secret | `HEALTH_DISCORD_WEBHOOK_URL` | Optional. The Discord webhook the [alerts](#alerts) post to: one for the channel inbox-core's uptime alerts use (its `UPTIME_DISCORD_WEBHOOK_URL`), made under that channel's Settings > Integrations > Webhooks. Without it the sync runs as before and only warns that nothing was posted. |
| Repository secret | `GOOGLE_DRIVE_API_KEY` | Optional. Reads the Drive folder through the Drive API instead of its public links, which Google does not document. Without it the folder is still read. |

The website needs nothing.
Never put a token or a key in `client.toml`, a commit, an issue or a pull request.

### Running it by hand

Start the workflow now from the Actions tab ("Knowledge sync", then "Run workflow"), or with `gh workflow run knowledge-sync.yml`.

Or run the same sync on your machine, which rewrites `knowledge.md` in your checkout for you to commit and open a pull request with yourself:

```sh
inbox/ic python inbox/sync_knowledge.py --config inbox/client.toml \
    --out inbox/knowledge.md --summary /tmp/vh-knowledge-summary.md
```

Without the Instagram secrets in its environment it skips that source and keeps its entries.
To include it, load them for that one command from key files only you can read (`meta.env`, which holds `INSTAGRAM_ACCESS_TOKEN=` beside the other Meta values, and the `dev.env` from [Running it](#running-it) with the OpenRouter key):

```sh
(set -a && . ~/.config/inbox-core/meta.env && . ~/.config/inbox-core/dev.env && set +a && \
  inbox/ic python inbox/sync_knowledge.py --config inbox/client.toml \
    --out inbox/knowledge.md --summary /tmp/vh-knowledge-summary.md)
```

It exits 0 when the file was written or was already current, 1 when the gate refused, 2 when the configuration or the hand-written answers failed, and 3 when a source could not be read and kept its entries from the last sync.
Its tests run with `inbox/ic --with pytest python -m pytest inbox/tests -q`.

## Running it

Everything runs from the repository root through `inbox/ic`, which runs one command with inbox-core installed from `requirements.txt`.
It needs [uv](https://docs.astral.sh/uv/getting-started/installation/), which fetches Python 3.12 and every dependency itself into a cache of its own, so there is no virtual environment or `pip install` to do, and the app's own environment is not touched.
The first run downloads Python and inbox-core's dependencies, which takes a minute or two; later runs reuse uv's cache.

Build the knowledge file, outside the repository, as [Running it by hand](#running-it-by-hand) does, or copy the committed `knowledge.md` there:

```sh
inbox/ic python inbox/sync_knowledge.py --config inbox/client.toml \
    --out /tmp/vh-knowledge.md --summary /tmp/vh-knowledge-summary.md
```

There are three test sets, and a release needs all three: `golden.toml`, the curated set; `casual.toml`, short messages as visitors type them; and `real.toml`, the real inbox conversations as visitors wrote them.
Check each against the policy, free and offline (inbox-core's loader recomputes every expected tier); only `golden.toml` holds every category in both languages:

```sh
inbox/ic python -c "from inbox_core.config import load_config; from inbox_core.evals.golden import load_golden_set; \
c = load_config('inbox/client.toml'); \
print(len(load_golden_set('inbox/golden.toml', c, require_every_language=True)), 'golden'); \
print(len(load_golden_set('inbox/casual.toml', c)), 'casual'); print(len(load_golden_set('inbox/real.toml', c)), 'real')"
```

The evals spend real model calls, so they run on the free Gemini key first (`GEMINI_API_KEY`, model `gemini/gemini-3.5-flash-lite`), which is also inbox-core's default; nothing defaults to OpenRouter.
Only when Gemini refuses because the key's daily free quota is spent does `run_eval.py` switch that model to the same one on OpenRouter (`openrouter/google/gemini-3.5-flash-lite`, with `OPENROUTER_API_KEY`) for the rest of the run, and it says so on stderr and in `--usage-out`'s `fallbacks`; without an OpenRouter key the run stops on the quota error instead.
A change runs the minimal set, `--minimal`: the 25 `golden.toml` cases `minimal.toml` names, about fifty model calls and a few minutes, still holding every category and the executive recall gate.
The full sets, several hundred calls and close to the free key's daily request limit, run only when started by hand in Actions ([In CI](#in-ci)), or when a change genuinely needs them, such as a release or a change to how every answer is written; say why in `EVAL_RESULTS.md` with the results.
Never rerun a full suite to check a small knowledge edit: run the minimal set, and the cases the edit touches.

They read the key from a key file outside the repository, `~/.config/inbox-core/dev.env`, readable only by you.
Create it once from the template here, which holds no key, then put your key on its `GEMINI_API_KEY=` line (keys are at https://aistudio.google.com/apikey, and the free tier is enough), and an OpenRouter key on its `OPENROUTER_API_KEY=` line if you want the fallback:

```sh
mkdir -p ~/.config/inbox-core
[ ! -e ~/.config/inbox-core/eval.env ] || mv -n ~/.config/inbox-core/eval.env ~/.config/inbox-core/dev.env
[ -e ~/.config/inbox-core/dev.env ] || install -m 600 inbox/.env.example ~/.config/inbox-core/dev.env
"${EDITOR:-nano}" ~/.config/inbox-core/dev.env
```

The second line renames a key file you made under its old name, `eval.env`, and the third keeps a key file you already have, so an existing setup never gets a fresh, keyless `dev.env`.
inbox-core's own docs read the same keys from the same `dev.env`.
Each command loads it into that one command's environment, never into a file in the repository:

```sh
(set -a && . ~/.config/inbox-core/dev.env && set +a && \
  inbox/ic python inbox/run_eval.py triage --config inbox/client.toml --golden inbox/golden.toml \
    --require-every-language --minimal --model gemini/gemini-3.5-flash-lite \
    --out /tmp/triage.json --cases-out /tmp/triage-cases.json --usage-out /tmp/triage-usage.json)

(set -a && . ~/.config/inbox-core/dev.env && set +a && \
  inbox/ic python inbox/run_eval.py groundedness --config inbox/client.toml --golden inbox/golden.toml \
    --require-every-language --minimal --knowledge /tmp/vh-knowledge.md --min-answer-rate 0.9 \
    --model gemini/gemini-3.5-flash-lite --judge-model gemini/gemini-3.5-flash-lite \
    --out /tmp/grounded.json --answers-out /tmp/answers.json --usage-out /tmp/grounded-usage.json)
```

`--minimal` takes its cases from `golden.toml` only, and fails when a case it names is missing there or a category has none, so rename or remove a case there in `minimal.toml` too.
For the full sets, drop `--minimal` and raise the answer rate to `--min-answer-rate 0.95`, then run the same two commands with `--golden inbox/casual.toml` and `--golden inbox/real.toml`, without `--require-every-language`.
Event questions are answered from event posts only once the Instagram source syncs, so check that half against the fixture too, with groundedness alone (the classifier never sees the knowledge): append the fixture with `cat /tmp/vh-knowledge.md inbox/events-fixture.md > /tmp/vh-knowledge-events.md`, then run the groundedness command with `--golden inbox/events.toml --knowledge /tmp/vh-knowledge-events.md --answerable-only`.
The groundedness eval answers every answerable case straight from the knowledge, without triage, so a case triage hands to a person is still answered there: the share a visitor actually gets answered is the cases both routed to `auto_answer` by triage (`--cases-out`) and answered and passed by groundedness (`--records`).
`--min-answer-rate 0.95` fails the run when the assistant declines to answer more than one answerable case in twenty; the full sets use it.
The minimal set holds eleven answerable cases, so its run uses `--min-answer-rate 0.9`, which allows one decline among them (10 of 11 is 90.9%) where 0.95 would allow none; revisit that number whenever `minimal.toml`'s answerable cases change.
With `knowledge.answering = "whole"`, `knowledge.min_score` (5) does not apply: the generator sees every entry and declines by itself when none answers the message.
`run_eval.py` takes inbox-core's own arguments unchanged, plus `--minimal`, `--cases-out` and `--usage-out`.
When an OpenRouter model is named, it adds OpenRouter's `data_collection: deny` and `zdr: true` to every call, as the inbox-core demo's gateway does, so the score is measured on the route the demo serves.
`--usage-out` writes the model calls made and their tokens, by model.
`--cases-out` lists each case's expected and actual category and tier, which names a must-go-to-a-person case that was answered even when it is a `needs_admin` one.
inbox-core's own `--records <file>.jsonl` writes each case's text, prediction or answer and judge reason; keep a run's records under `eval-records/<date>/` beside its results, after checking they hold no key.
A billing error stops the run with exit code 2, before any later call.

The triage run exits 1 when any `needs_executive` case is missed, and the groundedness run when fewer than 90% of answers pass; neither may be ignored before the assistant answers anyone unsupervised.

### In CI

`.github/workflows/inbox-evals.yml` runs the minimal set on a pull request that changes what the assistant answers from or how it is scored: `client.toml`, `answers.md`, `knowledge.md`, `sync_knowledge.py`, `requirements.txt`, `ic`, `golden.toml`, `minimal.toml`, `run_eval.py` or the workflow itself.
Any other change, including the app's own `evals/`, runs no eval.
The nightly sync also runs it on its own pull request's head, and merges that pull request only when it passes ([The nightly sync](#the-nightly-sync)).
On a pull request or a run started by hand it builds the knowledge as the nightly sync does, starting from the committed `knowledge.md`; called by the nightly sync it evaluates the committed `knowledge.md` as it is.
Either way it fails on the same gates as the commands above.
The minimal run's answer-rate gate is `--min-answer-rate 0.9`, one decline among its eleven answerable cases; the full sets keep `0.95`.
The full sets run only by hand: Actions, "Inbox evals", "Run workflow" with `full`, or `gh workflow run inbox-evals.yml`.
It uses the `GEMINI_API_KEY` repository secret, a free Google AI Studio key; without it, as on a fork's pull request, the job notes that it skipped and passes.
Once that key's daily quota is spent it falls back to the `OPENROUTER_API_KEY` secret, as above, and the run carries a warning that it spent OpenRouter credit.

## Run it locally

Try the assistant in inbox-core's local demo before anything goes live: a page with Chatwoot's chat widget on http://demo.localhost:3930, answered by Gemini 3.5 Flash-Lite through OpenRouter, from `client.toml` here and the knowledge file built from its sources.
It runs on your machine only, and each visitor message costs a fraction of a US cent from the OpenRouter account.

You need:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), for `inbox/ic`, as in [Running it](#running-it).
- Docker with the compose plugin, and `python3` on the path, which the demo uses to generate its secrets.
- The key file `~/.config/inbox-core/dev.env` with your OpenRouter key, made from `.env.example` as in [Running it](#running-it).
- A checkout of inbox-core, whose `deploy/demo/demo.sh` runs the demo (its `docs/demo.md` has the section "With another client's configuration").
  Clone it next to this repository, and keep it on its `main`, which takes this client's directory:

```sh
git clone https://github.com/vietwillnguyen/inbox-core.git ../inbox-core
```

Run the rest from this repository's root.
The commands name the checkout as `../inbox-core`; if you cloned it elsewhere, change that path in each.

Build the knowledge file, outside the repository:

```sh
inbox/ic python inbox/sync_knowledge.py --config inbox/client.toml --out /tmp/vh-knowledge.md
```

Start the demo pointed at this directory, with the OpenRouter key in that one command's environment:

```sh
(set -a && . ~/.config/inbox-core/dev.env && set +a && \
  DEMO_PROJECT=vietnam-hearts DEMO_CLIENT_DIR=inbox DEMO_KNOWLEDGE=/tmp/vh-knowledge.md \
  DEMO_MODEL=openrouter ../inbox-core/deploy/demo/demo.sh up)
```

Run `up` the same way every time, and again after rebuilding the knowledge file: without `DEMO_CLIENT_DIR` it brings up inbox-core's made-up bike shop instead.

Open http://demo.localhost:3930 and write in the chat bubble, in English or Vietnamese.
The dashboard is http://chat.demo.localhost:3930, with the sign-in in `deploy/demo/.local/people.env` in the inbox-core checkout.
`client.toml` keeps delivery in `draft` mode, so no model answer is sent to the visitor by itself: an answer waits in the draft tab, inside the conversation in the dashboard, for you to send or discard.
There are two exceptions. A quick reply, the welcome menu and the fixed answer a tap gets, is sent in draft mode too, within the send caps, since it is written text and no model is asked. And the holding message: a visitor whose message goes to a person gets it at once, in every mode except `off`, while a visitor whose answer is held as a draft gets nothing until you send it.
The first automatic reply of each stretch (a new conversation, after a person had it, or after 24 hours without one), the holding message included, opens with the line in `[delivery.disclosure]` saying the assistant is an AI; a draft you send never carries it.
The pin also brings inbox-core #48: the assistant steps back into a hand-off nobody answered after 12 hours (`delivery.reengage_after_hours`), sending inbox-core's built-in still-waiting note if it hands off again, and answers "are you a bot?" itself.
Conversations are deleted after a day.

Stop it and keep the conversations, or delete everything it made:

```sh
DEMO_PROJECT=vietnam-hearts ../inbox-core/deploy/demo/demo.sh down
DEMO_PROJECT=vietnam-hearts ../inbox-core/deploy/demo/demo.sh destroy   # asks first
```

One inbox-core checkout runs one demo at a time, on port 3930: `down` its bike-shop demo first if it is running.
To run this one beside a demo another checkout already serves on 3930, give it other ports, on every `demo.sh` command, and use that port in the addresses above, such as http://demo.localhost:3940:

```sh
DEMO_HTTP_BIND=127.0.0.1:3940 DEMO_HTTPS_BIND=127.0.0.1:3941
```

After `destroy`, delete `deploy/demo/.local/` in the inbox-core checkout too.

## Before the first release

What must be true before the first AWS release tag, and how to check each:

- [x] **inbox-core #27 is merged, and `requirements.txt` pins a commit on `main` that includes it.** `client.toml` needs its `triage.published_money_topics`. Repin whenever a later inbox-core fix the evals depend on merges, such as the judge fix for follow-up 13.
- [x] **`requirements.txt` pins a commit on inbox-core's `main` that includes whole-knowledge answering.** `client.toml` sets `knowledge.answering = "whole"`, which older commits reject; #33's merge commit is `4089c9b`, and the current pin, `fe5962a` (demo-v0.1.22, which also has quick replies), includes it.
- [x] **The evals meet their targets on that pin, on all three sets.** Met on `4089c9b` on 2026-12-09 in both runs of every set, with every miss explained (`EVAL_RESULTS.md`). On `3f1ca14` (demo-v0.1.5), the pin before `[delivery.disclosure]` was set, the `[voice]` section was groundedness-checked on `golden.toml` and `casual.toml` through Google's API on 2026-12-11 (`EVAL_RESULTS.md`); the rerun through OpenRouter is pending credit. Run [Running it](#running-it)'s two commands without `--minimal`, with `--min-answer-rate 0.95` and with `--records` on `golden.toml`, `casual.toml` and `real.toml`, each twice: executive recall 100% in every run, every `needs_admin` case handed to a person (`--cases-out`), an answer rate of at least 95% on the answerable cases (`--min-answer-rate 0.95`), and groundedness at least 90%. Read every miss and say why in `EVAL_RESULTS.md`, with the records under `eval-records/<date>/`. inbox-core's follow-up 13 there (the judge marking as unsupported the "a member of the team will follow up" sentence that partial answers carried before `298c37f`, which no longer adds it) and a reply that takes a detail from an entry it did not cite can each fail an answer that is right; read the judge's reasons before treating such a miss as a knowledge gap.
- [ ] **The owner has run the local demo and is happy with it.** Follow [Run it locally](#run-it-locally), ask the questions visitors actually ask, in English and Vietnamese, and read each held draft and holding message in the dashboard.
- [x] **The two open calls from the inbox scan are settled.** On 2026-12-06 the captain confirmed the Thursday 3:30 to 4:30pm class (now in `vh-class-times`) and that the holding reply links the Offer support form (now in `[delivery.holding]`).
- [ ] **The knowledge is current on release day.** Rebuild it with the sync and check the secret gate passed, that `vh-open-roles` still matches the Careers page, and that the class times still match what the team tells visitors.
- [ ] **What the visitor sees agrees with itself.** The chat widget's reply-time line should say what the holding message says, which promises no reply time; inbox-core's local demo shows Chatwoot's "Typically replies in a few minutes".
- [x] **The captain signs off on automatic sending per language (`delivery.auto_languages`).** English and Vietnamese were signed off on 2026-12-10; the client default stays `draft`, and only a host running in `auto` sends model answers (quick replies are sent in every mode but `off`).
