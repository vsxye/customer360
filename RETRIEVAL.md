# How the assistant selects evidence

**Release 2026.12.24.2**

The service supports requests that can be answered with the authorised catalog. Its knowledge of a bank is limited to configured sources and reviewed definitions. It has no general SQL tool and no connection to ChatGPT or an external training corpus.

## From a question to an answer

1. The application keeps the original question for the requested identity, account, date, numbers, negative instructions and filters. A separate routing copy normalises Unicode, interprets bank shorthand, handles likely misspellings and splits joined words only when the shortest supported segmentation is unambiguous. Quoted values and email addresses are suppressed on that copy.
2. A display command, greeting or help request can finish without a data query. Report questions pass through desk ownership, context and explicit scope checks. A handoff does not grant access.
3. Five local ranking signals use word and word-pair evidence, character trigrams, catalog similarities, trained intent scores and trained scope scores. The application combines ranked lists by weighted reciprocal rank fusion. Confidence guards and supported dimensions limit model-only selection. Scores are ranking evidence, not probabilities that a report or a lending decision is correct.
4. When enabled, BGE-M3 embeds catalog entries and questions locally. PostgreSQL and pgvector supply cosine matches. Qwen can help select from an allowed shortlist. Explicit, unambiguous routes may finish before any generative inference. A scope reviewer checks selected tools and grants, and an evidence reviewer checks the available result. Read the turn evidence to see which steps actually ran.
5. SQL and deterministic calculations supply the figures. Changes to colors or chart types are applied to compatible results only. For decisions, examine source coverage, reporting date, assumptions and counter-evidence. A staff member must verify any recommended action.

## What was fitted

| Material in backend/training | Size | Use |
| --- | ---: | --- |
| banking-v3.jsonl.gz | 115,000 generated questions | Existing lexical model and additional classifier data |
| report-phrases.jsonl.gz | 840,000 generated questions | 105,000 per desk across 47 report placements, including one shared report |
| actions.jsonl.gz | 108,754 labelled commands across 17 actions | Parser verification, separate from classifier training |
| scope-catalog.json | 24 object names, 60 query definitions, 46 report mappings | Approved metadata for scope training. No customer rows. |

These are generated request variations. The 840,000 questions expand 4,564 desk-specific phrase cores, with shared wording, abbreviations and different framing. They do not represent 840,000 distinct synonyms. The combined training set has 955,000 source rows. A shared report produces additional desk labels, bringing the total to 957,500 weighted examples. Equivalent feature inputs collapse to 4,644 distinct labelled pairs across eight desks.

The eight multinomial logistic regression models use binary word, word-pair and character features. They were fitted with frequency weights, quantized and exported to **intent-models.json.gz**. The separately trained **scope-models.json.gz** stores eight classifiers with an out-of-desk class. Their training includes reordered tokens, dropped vowels, transpositions, joined words, approved schema metadata and examples from competing desks. A scope prediction cannot grant access or become an executable query.

Specialist versions include digests of the catalog and all three fitted artifacts. The running app requires only the packaged weights. Training libraries and question logs are unnecessary for serving. The Qwen profiles share base weights. No Qwen QLoRA adapter was fitted in this release.

## Evaluation

Before final fitting, a grouped probe achieved 438/438 on held-back phrases from its generator. A different generator produced 984/1,148 correct, including 25 abstentions counted as misses. The second result is a more useful warning about unfamiliar wording. Those groups later entered the final refit and cannot be considered future blind data. See **intents.stats.json** for method, environment, scores and source hashes.

For scope selection, **scope.stats.json** records the winning seed, settings, validation measurements, candidate fits and checksum. Selection uses held-back normalised groups with clean and noisy forms. Scores optimise the model and cannot estimate bank-wide accuracy. The [verification record](VERIFICATION.md) distinguishes first-pass prompts, corrected regression cases and HTTP execution.

A separate PostgreSQL 17 experiment compared [pg_trgm](https://www.postgresql.org/docs/17/pgtrgm.html) to the local specialist on 96 known requests and 96 typo variants. Trigram search alone led with the right report 183 times, the specialist 192 times and the combination 192 times. These prompts provided no reason to require another extension. [pgvector](https://github.com/pgvector/pgvector) remains part of model-assisted retrieval.

## Verify a clean copy

In a separate development directory with the pinned dependencies available, run the following from **backend** in PowerShell. No company access is needed.

~~~powershell
uv sync --locked
$env:AGENT_LLM_ENABLED="false"
$env:LLM_NARRATE_ENABLED="false"
$env:AUTH_ENABLED="true"
uv run python -m scripts.verify_language_release --details
uv run python -m scripts.verify_banking_language
uv run python -m scripts.verify_retrieval
uv run python -m pytest -q
~~~

For an independent check, use `uv run python -m scripts.verify_language_release --questions my-questions.json --details` with a JSON array of objects containing `desk`, `id` and `prompt`. Use only approved report IDs and de-identified wording. This command verifies routing. Sign in separately to check the resulting rows, permissions and audit records.

The language verifier reports first-rank retrieval, individual classifiers, validated assignment, exact plan, allowed supporting report, clarifications and matches against training text. Keep these published questions as regressions. Have the bank write a new withheld set per desk, including questions about unavailable measures, policy exceptions and ambiguous units, before a pilot.

## Rebuild in isolation

Use a clean source copy. The generators overwrite development files. For training, use a separate Python 3.12 environment with NumPy 2.3.5, SciPy 1.17.0 and scikit-learn 1.8.0. Prepare approved packages on a staging machine. Run the catalog export with the locked backend dependencies. A matching seed count and dependencies matter for reproducibility.

~~~powershell
uv run python -m scripts.export_scope
uv run python -m scripts.build_action_corpus --verify-all
python -m scripts.train_intents
$rounds = (Get-Content -Raw training/scope.stats.json | ConvertFrom-Json).rounds
python -m scripts.train_scope --out ../../scope-candidate --rounds $rounds
~~~

The scope trainer writes candidates to a separate directory. Check the metadata, compare the checksum, rerun validation and publish the model and its matching statistics together. Do not modify a running installation. Use the bank’s model approval process for any changed weights. The optional QLoRA experiment in scripts is separate from setup and requires its own approved hardware and model files.
