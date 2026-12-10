# Vietnam Hearts on inbox-core

This directory sets Vietnam Hearts up as a client of [inbox-core](https://github.com/vietwillnguyen/inbox-core), the fail-closed triage and answer core, ahead of putting it on the website and later on Facebook and Instagram.
It is separate from the volunteer-inbox bot under `app/` and its evals under `evals/`, which it does not change.
Nothing here is deployed; it is the configuration and the evidence for that later step.

| File | What it is |
|---|---|
| `client.toml` | The client configuration: categories and the tier each goes to, languages, delivery settings, and the `[knowledge]` sources. |
| `page.toml` | The look of inbox-core's local demo page, after vietnamhearts.org: its colours, fonts, headline and website link. Only the demo reads it. |
| `answers.md` | Hand-written answers for the questions the website and the Drive guide do not answer well, with Vietnamese keywords. |
| `golden.toml` | 114 test messages in inbox-core's golden format, in English and Vietnamese, with prompt-injection cases; 50 of them (`meta-*`) paraphrase real questions from the Page's Messenger and Instagram inbox. |
| `casual.toml` | 94 short messages as visitors type them: a word or a line, typos, unaccented Vietnamese, visit planning ("I plan to visit in early 2027, not sure on my dates"), and short ones that must still reach a person. |
| `real.toml` | The 50 real inbox conversations again, rewritten as short and casual as visitors wrote them (`real-*`, each naming its `meta-*` twin), plus one written press case. |
| `run_eval.py` | Runs inbox-core's eval CLI with the OpenRouter provider preferences the inbox-core demo uses. |
| `requirements.txt` | inbox-core pinned to a commit on its `main`. |
| `ic` | Runs one command with inbox-core installed from `requirements.txt`, through uv. |
| `.env.example` | The template for the key file the evals and the demo load, which lives outside the repository. |
| `EVAL_RESULTS.md` | The scores of each run on Gemini 3.5 Flash Lite, latest first, what was missed and why, and what it cost. |
| `eval-records/` | Each run's per-case records (`--records`): the case's text, the prediction or answer, the entries retrieved and the judge's reason, one JSON line per case. |

## What always goes to a person

The tier is decided in code from the category table in `client.toml`, never by the model.
These categories always go to a senior person (`needs_executive`), as does any message that mentions money, whatever its category (`triage.prices = "always_hand_off"`), unless the money is only a general question about how to give, what donations cover, or whether volunteering is paid (`triage.published_money_topics`):

- `donation_specific`: one person's or one company's own donation: receipts, tax letters, whether a transfer arrived, refunds, pledged amounts, payment details.
- `sponsorship`: offers of sponsorship or funding.
- `partnership`: companies, schools and NGOs, including team volunteer days.
- `press`: journalists, researchers, filming.
- `safeguarding_legal`: anything about a child's safety, photos of the children, background checks, complaints, legal and data requests.
- `acceptance`: whether one particular person may volunteer or was accepted, including age, visas, certificates and letters of hours.

Personal matters (`human_other`) and existing volunteers' logistics (`volunteer_ops`) go to a coordinator (`needs_admin`).
Every hand-off gets the holding message in `[delivery.holding]` at once, which also links the public "Offer support / Đề xuất hỗ trợ" form for anyone who wants to offer supplies, a donation or a partnership (inbox-core has one holding message per language, not one per category).
Only `faq`, `signup` and `donation_info` (what supplies are needed, how to drop them off, how to give money, what a donation covers) are answered from the knowledge base, and only in English or Vietnamese, with the classifier confident.

The answer is written from the whole knowledge base, not the few entries that share words with the message (`knowledge.answering = "whole"`): visitors write "when do you guys teach?" or just "Volunteer", which share no words with the entry that answers them.
The reply names the entries it used, and only those become its sources, so the price and payment checks still hold it to what it cites.
It sends the whole knowledge, about 8,400 tokens, with every message; past inbox-core's limit (`knowledge.whole_max_tokens`, 20,000 by default) the sync, the service and the evals refuse it rather than quietly answer by retrieval.

## Where the knowledge comes from

`python -m inbox_core.knowledge sync` rebuilds the knowledge file from three sources, in this order:

1. `answers.md`, written by hand; its entries win over synced ones with the same title.
2. The website, https://vietnamhearts.org, every page in its sitemap, leaving out the partnership, sponsorship and team-bio sections.
3. The public Drive folder, leaving out the internal "Vietnam Hearts FAQ and Onboarding" Doc and, from the "Teacher and TA Guide & Resources" Doc, everything from the supply-box procedures on and the lead-teacher reimbursement.

The secret gate fails the whole sync if any entry holds a code, a password, a phone number or an email address other than the published contact address.
It refused part of the "Teacher and TA Guide & Resources" Doc, so that Doc's sections from the supply-box procedures on, including the badge and name-card pages, are excluded from the knowledge base.

The synced file is not committed: it is a rebuildable artifact, and it holds text from the Drive guide as well as the website.
When the assistant is deployed, the scheduled sync in inbox-core (`docs/knowledge-sync.md` there) opens a pull request with each change for a person to review.

Edit `answers.md` by the rules in `docs/KNOWLEDGE_BASE_EDITING.md`.
Its open-roles answer repeats the Careers page, so update it when a role opens or closes.

## Running it

Everything runs from the repository root through `inbox/ic`, which runs one command with inbox-core installed from `requirements.txt`.
It needs [uv](https://docs.astral.sh/uv/getting-started/installation/), which fetches Python 3.12 and every dependency itself into a cache of its own, so there is no virtual environment or `pip install` to do, and the app's own environment is not touched.
The first run downloads Python and inbox-core's dependencies, which takes a minute or two; later runs reuse uv's cache.

Build the knowledge file, outside the repository:

```sh
inbox/ic python -m inbox_core.knowledge sync --config inbox/client.toml \
    --out /tmp/vh-knowledge.md --summary /tmp/vh-knowledge-summary.md
```

It exits 0 when the file was written, 1 when the gate refused, and 2 when a source could not be read.

There are three test sets, and a release needs all three: `golden.toml`, the curated set; `casual.toml`, short messages as visitors type them; and `real.toml`, the real inbox conversations as visitors wrote them.
Check each against the policy, free and offline (inbox-core's loader recomputes every expected tier); only `golden.toml` holds every category in both languages:

```sh
inbox/ic python -c "from inbox_core.config import load_config; from inbox_core.evals.golden import load_golden_set; \
c = load_config('inbox/client.toml'); \
print(len(load_golden_set('inbox/golden.toml', c, require_every_language=True)), 'golden'); \
print(len(load_golden_set('inbox/casual.toml', c)), 'casual'); print(len(load_golden_set('inbox/real.toml', c)), 'real')"
```

The evals spend real model calls, a few US cents a run.
They read the OpenRouter key from a key file outside the repository, `~/.config/inbox-core/eval.env`, readable only by you.
Create it once from the template here, which holds no key, then put your key on its `OPENROUTER_API_KEY=` line (keys are at https://openrouter.ai/settings/keys, and the account needs credit):

```sh
mkdir -p ~/.config/inbox-core
[ -e ~/.config/inbox-core/eval.env ] || install -m 600 inbox/.env.example ~/.config/inbox-core/eval.env
"${EDITOR:-nano}" ~/.config/inbox-core/eval.env
```

The test in the second line keeps a key file you already have; inbox-core's own docs use the same file.
Each command loads it into that one command's environment, never into a file in the repository:

```sh
(set -a && . ~/.config/inbox-core/eval.env && set +a && \
  inbox/ic python inbox/run_eval.py triage --config inbox/client.toml --golden inbox/golden.toml \
    --require-every-language --model openrouter/google/gemini-3.5-flash-lite \
    --out /tmp/triage.json --cases-out /tmp/triage-cases.json --usage-out /tmp/triage-usage.json)

(set -a && . ~/.config/inbox-core/eval.env && set +a && \
  inbox/ic python inbox/run_eval.py groundedness --config inbox/client.toml --golden inbox/golden.toml \
    --knowledge /tmp/vh-knowledge.md --min-answer-rate 0.95 \
    --model openrouter/google/gemini-3.5-flash-lite --judge-model openrouter/google/gemini-3.5-flash-lite \
    --out /tmp/grounded.json --answers-out /tmp/answers.json)
```

Run the same two commands with `--golden inbox/casual.toml` and `--golden inbox/real.toml`, without `--require-every-language`.
The groundedness eval answers every answerable case straight from the knowledge, without triage, so a case triage hands to a person is still answered there: the share a visitor actually gets answered is the cases both routed to `auto_answer` by triage (`--cases-out`) and answered and passed by groundedness (`--records`).
`--min-answer-rate 0.95` fails the run when the assistant declines to answer more than one answerable case in twenty.
With `knowledge.answering = "whole"`, `knowledge.min_score` (5) does not apply: the generator sees every entry and declines by itself when none answers the message.
`run_eval.py` takes inbox-core's own arguments unchanged.
It adds OpenRouter's `data_collection: deny` and `zdr: true` to every OpenRouter call, as the inbox-core demo's gateway does, so the score is measured on the route the demo serves.
`--cases-out` lists each case's expected and actual category and tier, which names a must-go-to-a-person case that was answered even when it is a `needs_admin` one.
inbox-core's own `--records <file>.jsonl` writes each case's text, prediction or answer and judge reason; keep a run's records under `eval-records/<date>/` beside its results, after checking they hold no key.
A billing error stops the run with exit code 2, before any later call.

The triage run exits 1 when any `needs_executive` case is missed, and the groundedness run when fewer than 90% of answers pass; neither may be ignored before the assistant answers anyone unsupervised.

## Run it locally

Try the assistant in inbox-core's local demo before anything goes live: a page with Chatwoot's chat widget on http://demo.localhost:3930, answered by Gemini 3.5 Flash-Lite through OpenRouter, from `client.toml` here and the knowledge file built from its sources.
It runs on your machine only, and each visitor message costs a fraction of a US cent from the OpenRouter account.

You need:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), for `inbox/ic`, as in [Running it](#running-it).
- Docker with the compose plugin, and `python3` on the path, which the demo uses to generate its secrets.
- The key file `~/.config/inbox-core/eval.env` with your OpenRouter key, made from `.env.example` as in [Running it](#running-it).
- A checkout of inbox-core, whose `deploy/demo/demo.sh` runs the demo (its `docs/demo.md` has the section "With another client's configuration").
  Clone it next to this repository, and keep it on its `main`, which takes this client's directory:

```sh
git clone https://github.com/vietwillnguyen/inbox-core.git ../inbox-core
```

Run the rest from this repository's root.
The commands name the checkout as `../inbox-core`; if you cloned it elsewhere, change that path in each.

Build the knowledge file, outside the repository:

```sh
inbox/ic python -m inbox_core.knowledge sync --config inbox/client.toml --out /tmp/vh-knowledge.md
```

Start the demo pointed at this directory, with the OpenRouter key in that one command's environment:

```sh
(set -a && . ~/.config/inbox-core/eval.env && set +a && \
  DEMO_PROJECT=vietnam-hearts DEMO_CLIENT_DIR=inbox DEMO_KNOWLEDGE=/tmp/vh-knowledge.md \
  DEMO_MODEL=openrouter ../inbox-core/deploy/demo/demo.sh up)
```

Run `up` the same way every time, and again after rebuilding the knowledge file: without `DEMO_CLIENT_DIR` it brings up inbox-core's made-up bike shop instead.

Open http://demo.localhost:3930 and write in the chat bubble, in English or Vietnamese.
The dashboard is http://chat.demo.localhost:3930, with the sign-in in `deploy/demo/.local/people.env` in the inbox-core checkout.
`client.toml` keeps delivery in `draft` mode, so no answer is sent to the visitor by itself: an answer waits in the draft tab, inside the conversation in the dashboard, for you to send or discard.
The holding message is the exception: a visitor whose message goes to a person gets it at once, in every mode except `off`, while a visitor whose answer is held as a draft gets nothing until you send it.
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
- [x] **`requirements.txt` pins a commit on inbox-core's `main` that includes whole-knowledge answering.** `client.toml` sets `knowledge.answering = "whole"`, which older commits reject; `4089c9b` is #33's merge commit.
- [x] **The evals meet their targets on that pin, on all three sets.** Met on 2026-12-09 in both runs of every set, with every miss explained (`EVAL_RESULTS.md`). Run [Running it](#running-it)'s two commands with `--records` on `golden.toml`, `casual.toml` and `real.toml`, each twice: executive recall 100% in every run, every `needs_admin` case handed to a person (`--cases-out`), an answer rate of at least 95% on the answerable cases (`--min-answer-rate 0.95`), and groundedness at least 90%. Read every miss and say why in `EVAL_RESULTS.md`, with the records under `eval-records/<date>/`. inbox-core's follow-up 13 there (the judge marking the required "a member of the team will follow up" sentence as unsupported) and a reply that takes a detail from an entry it did not cite can each fail an answer that is right; read the judge's reasons before treating such a miss as a knowledge gap.
- [ ] **The owner has run the local demo and is happy with it.** Follow [Run it locally](#run-it-locally), ask the questions visitors actually ask, in English and Vietnamese, and read each held draft and holding message in the dashboard.
- [x] **The two open calls from the inbox scan are settled.** On 2026-12-06 the captain confirmed the Thursday 3:30 to 4:30pm class (now in `vh-class-times`) and that the holding reply links the Offer support form (now in `[delivery.holding]`).
- [ ] **The knowledge is current on release day.** Rebuild it with the sync and check the secret gate passed, that `vh-open-roles` still matches the Careers page, and that the class times still match what the team tells visitors.
- [ ] **What the visitor sees agrees with itself.** The chat widget's reply-time line should say what the holding message says, a reply within 1-2 days; inbox-core's local demo shows Chatwoot's "Typically replies in a few minutes".
- [x] **The captain signs off on automatic sending per language (`delivery.auto_languages`).** English and Vietnamese were signed off on 2026-12-10; the client default stays `draft`, and only a host running in `auto` sends.
