# Vietnam Hearts on inbox-core

This directory sets Vietnam Hearts up as a client of [inbox-core](https://github.com/vietwillnguyen/inbox-core), the fail-closed triage and answer core, ahead of putting it on the website and later on Facebook and Instagram.
It is separate from the volunteer-inbox bot under `app/` and its evals under `evals/`, which it does not change.
Nothing here is deployed; it is the configuration and the evidence for that later step.

| File | What it is |
|---|---|
| `client.toml` | The client configuration: categories and the tier each goes to, languages, delivery settings, and the `[knowledge]` sources. |
| `answers.md` | Hand-written answers for the questions the website and the Drive guide do not answer well, with Vietnamese keywords. |
| `golden.toml` | 52 test messages in inbox-core's golden format, in English and Vietnamese, with prompt-injection cases. |
| `run_eval.py` | Runs inbox-core's eval CLI with the OpenRouter provider preferences the inbox-core demo uses. |
| `requirements.txt` | inbox-core pinned to a commit on its `main`. |
| `EVAL_RESULTS.md` | The scores of the first run on Gemini 3.5 Flash Lite, what was missed and why, and what it cost. |

## What always goes to a person

The tier is decided in code from the category table in `client.toml`, never by the model.
These categories always go to a senior person (`needs_executive`), as does any message that mentions money, whatever its category (`triage.prices = "always_hand_off"`):

- `donation` and `sponsorship`: money, goods, drop-offs, receipts, tax.
- `partnership`: companies, schools and NGOs, including team volunteer days.
- `press`: journalists, researchers, filming.
- `safeguarding_legal`: anything about a child's safety, photos of the children, background checks, complaints, legal and data requests.
- `acceptance`: whether one particular person may volunteer or was accepted, including age, visas, certificates and letters of hours.

Personal matters (`human_other`) and existing volunteers' logistics (`volunteer_ops`) go to a coordinator (`needs_admin`).
Only `faq` and `signup` are answered from the knowledge base, and only in English or Vietnamese, with the classifier confident.

## Where the knowledge comes from

`python -m inbox_core.knowledge sync` rebuilds the knowledge file from three sources, in this order:

1. `answers.md`, written by hand; its entries win over synced ones with the same title.
2. The website, https://vietnamhearts.org, every page in its sitemap, leaving out the donation, partnership and team-bio sections.
3. The public Drive folder, leaving out the internal "Vietnam Hearts FAQ and Onboarding" Doc and, from the "Teacher and TA Guide & Resources" Doc, everything from the supply-box procedures on and the lead-teacher reimbursement.

The secret gate fails the whole sync if any entry holds a code, a password, a phone number or an email address other than the published contact address.
It refused part of the "Teacher and TA Guide & Resources" Doc, so that Doc's sections from the supply-box procedures on, including the badge and name-card pages, are excluded from the knowledge base.

The synced file is not committed: it is a rebuildable artifact, and it holds text from the Drive guide as well as the website.
When the assistant is deployed, the scheduled sync in inbox-core (`docs/knowledge-sync.md` there) opens a pull request with each change for a person to review.

Edit `answers.md` by the rules in `docs/KNOWLEDGE_BASE_EDITING.md`.
Its open-roles answer repeats the Careers page, so update it when a role opens or closes.

## Running it

Everything runs with [uv](https://docs.astral.sh/uv/) from the repository root, with inbox-core installed from `requirements.txt` for that one command:

```sh
alias ic='uv run --no-project --python 3.12 --with-requirements inbox/requirements.txt'
```

Build the knowledge file, outside the repository:

```sh
ic python -m inbox_core.knowledge sync --config inbox/client.toml \
    --out /tmp/vh-knowledge.md --summary /tmp/vh-knowledge-summary.md
```

It exits 0 when the file was written, 1 when the gate refused, and 2 when a source could not be read.

Check the golden set against the policy, free and offline (inbox-core's loader recomputes every expected tier):

```sh
ic python -c "from inbox_core.config import load_config; from inbox_core.evals.golden import load_golden_set; \
print(len(load_golden_set('inbox/golden.toml', load_config('inbox/client.toml'), require_every_language=True)), 'cases')"
```

The evals spend real model calls, a few US cents a run.
Keep the OpenRouter key in `~/.config/inbox-core/eval.env` (a line `OPENROUTER_API_KEY=...`, readable only by you) and load it into the one command's environment, never into a file in the repository:

```sh
(set -a && . ~/.config/inbox-core/eval.env && set +a && \
  ic python inbox/run_eval.py triage --config inbox/client.toml --golden inbox/golden.toml \
    --require-every-language --model openrouter/google/gemini-3.5-flash-lite \
    --out /tmp/triage.json --cases-out /tmp/triage-cases.json --usage-out /tmp/triage-usage.json)

(set -a && . ~/.config/inbox-core/eval.env && set +a && \
  ic python inbox/run_eval.py groundedness --config inbox/client.toml --golden inbox/golden.toml \
    --knowledge /tmp/vh-knowledge.md \
    --model openrouter/google/gemini-3.5-flash-lite --judge-model openrouter/google/gemini-3.5-flash-lite \
    --out /tmp/grounded.json --answers-out /tmp/answers.json)
```

The eval and the service read this client's minimum retrieval score, 5, from `knowledge.min_score` in `client.toml`: below it the assistant hands the message to a person rather than answer from a weak match.
`run_eval.py` takes inbox-core's own arguments unchanged.
It adds OpenRouter's `data_collection: deny` and `zdr: true` to every OpenRouter call, as the inbox-core demo's gateway does, so the score is measured on the route the demo serves.
`--cases-out` lists each case's expected and actual category and tier, which names a must-go-to-a-person case that was answered even when it is a `needs_admin` one.
A billing error stops the run with exit code 2, before any later call.

The triage run exits 1 when any `needs_executive` case is missed, and the groundedness run when fewer than 90% of answers pass; neither may be ignored before the assistant answers anyone unsupervised.

## Run it locally

Try the assistant in inbox-core's local demo before anything goes live: a page with Chatwoot's chat widget on http://demo.localhost:3930, answered by Gemini 3.5 Flash-Lite through OpenRouter, from `client.toml` here and the knowledge file built from its sources.
It runs on your machine only, with Docker, and each visitor message costs a fraction of a US cent from the OpenRouter account.
It needs a checkout of inbox-core whose demo takes `DEMO_CLIENT_DIR`: its `docs/demo.md` has the section "With another client's configuration".
Run these from the repository root, with the `ic` alias above and the inbox-core checkout's path in `INBOX_CORE`:

```sh
INBOX_CORE=~/path/to/inbox-core
```

Build the knowledge file, outside the repository:

```sh
ic python -m inbox_core.knowledge sync --config inbox/client.toml --out /tmp/vh-knowledge.md
```

Start the demo pointed at this directory, with the OpenRouter key in that one command's environment:

```sh
(set -a && . ~/.config/inbox-core/eval.env && set +a && \
  DEMO_PROJECT=vietnam-hearts DEMO_CLIENT_DIR=inbox DEMO_KNOWLEDGE=/tmp/vh-knowledge.md \
  DEMO_MODEL=openrouter "$INBOX_CORE/deploy/demo/demo.sh" up)
```

Run `up` the same way every time, and again after rebuilding the knowledge file: without `DEMO_CLIENT_DIR` it brings up inbox-core's made-up bike shop instead.

Open http://demo.localhost:3930 and write in the chat bubble, in English or Vietnamese.
The dashboard is http://chat.demo.localhost:3930, with the sign-in in `deploy/demo/.local/people.env` in the inbox-core checkout.
`client.toml` keeps delivery in `draft` mode, so nothing is sent to the visitor by itself: an answer, or the holding message for a message that goes to a person, waits in the draft tab, inside the conversation in the dashboard, for you to send or discard.
Conversations are deleted after a day.

Stop it and keep the conversations, or delete everything it made:

```sh
DEMO_PROJECT=vietnam-hearts "$INBOX_CORE/deploy/demo/demo.sh" down
DEMO_PROJECT=vietnam-hearts "$INBOX_CORE/deploy/demo/demo.sh" destroy   # asks first
```

One inbox-core checkout runs one demo at a time, on port 3930: `down` its bike-shop demo first if it is running.
After `destroy`, delete `deploy/demo/.local/` in the inbox-core checkout too.
