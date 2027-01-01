---
status: accepted
date: 2026-12-31
decision-makers: FEBio Web Platform team (5 members)
consulted: Claude Code (drafting agent, issue #48)
informed: Course supervisors, project partner (data rule, #75)
---

# ADR-016: First AI feature: a readiness-driven setup assistant on the Anthropic Claude API

## Context and Problem Statement

The product has no AI feature yet. The report (#25) needs a chapter "AI design: use cases,
evaluations, guardrails", and constitution Principle IV sets the rules for any AI feature:

- it only **proposes** actions; the user confirms before anything is executed;
- **deterministic checks run first**;
- it has **evals**, **guardrails** (tool-call limits, schema validation of inputs and outputs)
  and **token-usage logging**.

Issue #48 asks for one use case, one provider and model, a data rule, and an evaluation plan.
The feature spec (#49) follows from this ADR. Deadline for a working feature is the final
presentation on 2027-02-03 (M2).

What is already in place:

- **Readiness check** (spec 003 user story 5, #38, merged): `simulation_setup` computes a
  deterministic `ReadinessReport` with stable finding codes (`material_missing`,
  `fixation_missing`, `drive_missing`, `no_deformable_part`, `contacts_missing`,
  `part_unused`, `rubber_held_stiff`, `friction_high`, `material_warning`,
  `part_below_min_mesh_size`, …), a severity (`blocking` / `warning`) and the step where it
  is fixed. `evaluate_readiness(setup)` is pure and on the module's public surface.
- **Setup operations** exist as REST endpoints under `/api/v1/setups/{id}`: material
  assignment, fixation, movement and force per part, and contacts. Each locks the setup and
  checks the permission rule of setup writes (spec 006, and spec 011 for group members). The
  module's public Python surface has no write functions.
- **Setup version** (spec 011, REQ-GR-050 to REQ-GR-055, approved, not yet built): every
  setup gets a version that covers its inputs; every change names it with `If-Match` and is
  refused with 428 without it and 412 on a mismatch. **Change history** (spec 014) stores one
  entry per raised version.
- **Reference case**: the O-ring mounting case of the project partner (spec 003, "Reference
  Case") is a complete, ready setup with known values.
- **Generated test geometry**: `backend/tests/fixtures/geometry/generate.py` builds an
  assembly of two rings and a torus with the overall sizes of the reference case, with
  neutral solid names. It contains no file or geometry of the project partner.
- **Results** (#46) are not specified yet, so a results-interpretation feature cannot be
  built or evaluated in M2.
- **The job queue** (ADR-002) runs long work outside requests; ADR-001 and ADR-004 already
  expect LLM calls and token logging.
- **The data question** (#75) is not answered: the project partner has not said whether any
  of their data may be sent to an external provider.

This ADR was drafted by Claude Code, an Anthropic product. The provider comparison below is
there so that the team, not the drafting tool, makes the provider choice.

## Decision Drivers

1. **Value for a designer who is not a simulation expert** (constitution rationale for
   Principle IV).
2. **Risk of a wrong answer**, and whether the user can catch it before it matters. A made-up
   number looks as plausible as a right one.
3. **Evaluability**: an eval that scores objectively, cheaply and repeatably.
4. **Fits Principle IV** naturally: proposals that map to concrete, confirmable operations;
   a deterministic check that already exists to run first.
5. **Deliverable by 2027-02-03** with the dependencies that are merged today.
6. **Data protection**: no data of the project partner leaves the stack until #75 is
   answered.
7. **Cost and operations**: affordable for the course period; runs in the existing Docker
   stack and on the 2 vCPU staging VM (ADR-012) without a GPU.
8. **Licence and terms**: open-source client library with a licence that allows commercial
   use; the terms of the hosted service stated openly.

## Considered Options

**Use case**

- **U1. Readiness-driven setup assistant**: runs the readiness check, then proposes concrete
  changes (material assignments, fixations, movements or forces, contacts) that resolve the
  findings; the user confirms each one.
- **U2. Plain-language explanation of readiness findings**: explains each finding and what to
  do, but proposes no operation.
- **U3. Setup from a free-text description**: the designer describes the test in words; the
  assistant proposes the whole set of loads, fixations and contacts.
- **U4. Interpretation of results** (#46), for example why the force rises where it does.

**Provider and model**

- **P1. Anthropic Claude API** (hosted), official `anthropic` Python SDK.
- **P2. OpenAI API** (hosted).
- **P3. Azure OpenAI in Microsoft Foundry** (hosted, EU Data Zone).
- **P4. Mistral AI La Plateforme** (hosted, EU endpoint).
- **P5. Self-hosted open-weight model** (for example through Ollama in a container).
- **P6. Provider-neutral adapter** with one hosted provider first and a second one later.
- **P7. Claude on Google Cloud (Google managed)** with the `eu` multi-region endpoint.

**Interaction pattern**

- **I1. One structured-output call per proposal**, run as a job.
- **I2. A tool-use loop** in which the model reads the setup and calls operations itself.
- **I3. Anthropic Managed Agents** (hosted agent loop and sandbox).

### Provider comparison (checked 2026-12-29)

Prices are list prices in USD per million input / output tokens. "Not confirmed" means the
provider's public pages did not state it.

| | P1 Anthropic | P2 OpenAI | P3 Azure OpenAI | P4 Mistral |
|---|---|---|---|---|
| Flagship / cheaper model | Claude Opus 5.6 $4 / $20; Claude Sonnet 5.6 $2 / $10 | `gpt-6.3-astra` $8 / $40; `gpt-6-luna` $0.10 / $0.50 | GPT models by deployment; prices not confirmed | Mistral Large 4 $0.70 / $2.10; Mistral Small 4 $0.15 / $0.60 |
| EU-only processing | **No**: `inference_geo` is `global` or `us` (US-only at 1.1×); workspace geo `us` only | Yes, EU data residency project; **sales-gated**; +10 %; the output schema counts as system data and is not covered | **Yes**, `DataZoneStandard` in the EU Data Boundary, self-serve in an Azure resource | Yes, `api.eu.mistral.ai`, self-serve, 1.1×; regional storage of inputs and outputs not confirmed |
| Retention of API inputs and outputs | Deleted within 30 days; never used for training without express permission; zero data retention by contract with sales | Abuse logs up to 30 days; not used for training unless opted in; zero data retention on approval | Not used to train base models; may be stored for abuse review in the resource's geography (period not confirmed) | Default period and training use not confirmed; zero data retention on approval |
| Strict JSON-schema output | Yes (structured outputs) | Yes ("constrains completed, non-refusal output") | Yes; no length, number-range or array-size keywords | `strict: true` exists; guarantee not stated |
| Client library | `anthropic`, MIT | `openai`, Apache-2.0 | `openai`, Apache-2.0 | `mistralai`, Apache-2.0 |

Sources: Anthropic models overview, data residency and API data retention pages
(platform.claude.com/docs, privacy.claude.com article 7996866); OpenAI pricing, data
residency, "your data" and structured outputs guides (developers.openai.com); Microsoft
Foundry deployment types, data privacy and structured outputs pages (learn.microsoft.com);
Mistral pricing, regional inference, zero data retention and structured output pages
(docs.mistral.ai). Library licences from the packages' repositories.

**P7, Claude on Google Cloud (Google managed)**, checked 2026-12-31 on the "Claude models on
Google Cloud (Google managed)" page (platform.claude.com/docs): the same Claude models, with
an `eu` multi-region endpoint (`aiplatform.eu.rep.googleapis.com`) whose requests are
processed in the European Union; the inference region follows from the endpoint, not from
`inference_geo`. Multi-region endpoints cost 10 % more than global ones. The client is the
same `anthropic` SDK (`AnthropicVertex`, extra `anthropic[vertex]`, MIT). Billing and data
handling are governed by Google Cloud. Caveats: the page does not confirm that Claude Opus
5.6 is offered on the `eu` endpoint; Claude Opus 5.6 answers `403` there until **data
sharing with Anthropic** is turned on for the project ("gives Anthropic access to your
prompts to this model and its responses"), unless zero data retention is approved; and the
Message Batches API and the `fallbacks` parameter are not available.

## Decision Outcome

Chosen: **U1 + P1 + I1**: a readiness-driven setup assistant that makes one structured-output
call to the Anthropic Claude API per proposal, run as a job, **on demo setups only** until
#75 is answered.

### U1: what the assistant does

1. The designer opens the assistant on a demo setup (see "Data rule") and asks for a
   proposal. Only users who may change the setup may ask: a request costs money and sends
   data.
2. The backend runs the **deterministic readiness check first**. If the setup is ready and
   has no warnings and no question is asked, no LLM call is made. Findings that only the
   designer can fix (`geometry_missing`, `geometry_processing`) are answered with a fixed
   message, not with an LLM call.
3. Otherwise a job sends the setup summary and the readiness report to the model, which
   returns a **proposal**: a list of operations, each with a short reason and the finding
   codes it addresses. Allowed operation types are exactly the existing setup operations:
   assign a **predefined** material (see "Data rule"), set or remove a fixation,
   movement or force, create a contact or change its settings.
4. **Values the model cannot know are left for the designer.** The model may choose which
   part, which directions, which contact pair and which predefined material, and give its
   reason. It may fill in a number (a displacement, a force, a friction coefficient) only
   when that number is in the input: the designer's question or a value already in the
   setup (for example the friction of the other contact). Otherwise the field is empty and
   marked "to be filled in by you", and the operation cannot be accepted until the designer
   fills it in. Each proposed number carries where it came from. A movement or force is
   proposed as an axis, a sign and a size, so only the size is a number that needs a
   source; the vector (size on that axis, zero on the others) is built when the operation
   is accepted. A full vector is allowed only when all of it is in the input.
5. The backend **validates** the proposal (schema, aliases resolve to items of the setup,
   materials exist and are predefined, values in the ranges the endpoints accept,
   numbers traceable to the input), drops invalid operations, and **runs the readiness
   check again on the setup with the proposal applied in memory**, with empty fields
   counted as missing. The result ("after these changes: ready / still N findings") is shown
   with the proposal.
6. The designer accepts or rejects each operation. Only accepted operations are applied.

### Applying accepted operations

The assistant module never writes to a setup. Accepted operations are applied by
`simulation_setup`, which owns setups:

- `simulation_setup` gets one new endpoint that applies a list of setup changes together
  (the same change types as the existing endpoints), with its public request schema. It is
  a general endpoint, not specific to the assistant; the frontend calls it after the
  designer confirms.
- The endpoint uses the **setup version of spec 011**, no mechanism of its own. A proposal
  stores the version of the setup it was made on, and the request names it with `If-Match`
  like every setup change (REQ-GR-052 to REQ-GR-055): without it the request is refused
  with 428, on another version with 412 and the details of REQ-GR-053, and the frontend then
  says that the proposal is out of date. Otherwise `simulation_setup` applies all changes
  under the setup lock, through the same validation as the single endpoints, in one
  transaction: all or nothing. The whole request raises the version once. This endpoint
  therefore depends on spec 011's version check being built first.
- **History** (spec 014): the request is one request, so it gets **one history entry** with
  all its changes (REQ-CH-001, REQ-CH-005), recorded for the acting account and as made by
  a request, like any other setup change. A refused request stores no entry (REQ-CH-009).
  The history adds no assistant-specific field; which operations came from which proposal
  is recorded with the proposal (accepted, rejected, left open).
- **Permissions**: the endpoint applies **the same permission rule as the other setup
  writes**: today the owner (spec 006), and with spec 011 also the members of a shared setup
  (REQ-GR-030), with the same refusal for outsiders (REQ-GR-033). It is protected, gets an
  entry in `tests/ownership_requests.py` (REQ-OW-061) with its history expectation (spec
  014, REQ-CH-090), and appears in `openapi.json`. The same rule decides who may ask for a
  proposal.
- **Who sees a proposal**: only the user who asked for it may read it and accept or reject
  its operations; for everyone else, including other members of a shared setup, it does
  not exist ("not found"). The question text is deleted 30 days after the request; the
  operations, decisions and token counts stay.

This keeps "propose only" strict: the model proposes, the assistant module validates and
predicts, the designer confirms, and the module that owns setups writes.

### P1: Anthropic Claude API

- **Client**: the official `anthropic` Python SDK (MIT licence), imported only by the new
  feature module.
- **Model**: Claude Opus 5.6 (`claude-opus-5-6`), the current Opus at the same price as
  Claude Opus 5.5. It is a "Covered Model" that requires 30-day data retention, which is the
  standard retention of an API organisation anyway. If the project partner later requires
  zero data retention, a Covered Model needs a qualifying arrangement with Anthropic; the
  alternative is a model that is not covered (for example Claude Sonnet 5.6), chosen by the
  eval. The model ID is a constant in the feature module (a tracked file); the environment
  variable `AI_MODEL` may override it only together with a recorded eval run (see
  "Evaluation plan").
- **Why P1 over P2 to P4**: with the demo-only data rule, EU-only processing is not needed
  for M2. Among the hosted options, P1 and P2 state that the output is constrained to the
  schema; P3 needs an Azure subscription and resource and its prices could not be
  confirmed, and P4 does not state a guarantee. P1 costs half of P2's flagship per token.
  Range checks do not depend on the provider: the backend validates every value. If the
  project partner allows real setups only with EU processing, P3 and P4 are the candidates,
  and so is P7 (Claude on Google Cloud, `eu` endpoint, same models and SDK; see its caveats
  above); that change needs a new ADR (see "Revisit").
- **Settings**: adaptive thinking with an explicit `effort` (starting at `medium`, tuned by
  the eval); structured outputs (`output_config.format`) with the proposal's JSON schema.
  Thinking cannot be turned off on this model and is billed as output, so `max_tokens` is
  16,000 per call to leave room for thinking and the answer.
- **Stop reasons**: the content is read **only when `stop_reason` is `end_turn`**. The call
  uses `messages.create()` and checks the stop reason before parsing, because
  `messages.parse()` raises a validation error on cut-off JSON that does not name the stop
  reason. `refusal` and `max_tokens` fail the proposal with a clear message. In rare cases
  the model ends with `schema_enforcement_failed`: HTTP 200, billed, and the content can be
  empty or cut off; the SDK does not retry it. Such a response is discarded and counts as
  the one allowed second model call; if the second call also fails this way, the proposal
  fails with a clear message ("no proposal could be made"), and the event is logged with its
  stop reason. So "output constrained to the schema" holds except for this reported case.
- **HTTP retries and timeouts**: the client is built with `max_retries=1` and an explicit
  per-attempt `timeout`, so one proposal makes at most 2 model calls × 2 attempts = 4 HTTP
  requests. A call with up to 5,000 output tokens including thinking does not reliably
  finish in 30 s, so the timeout is not guessed: it starts at 90 s and is then set from the
  p95 call duration the eval measures, with a margin. The settings check enforces
  `4 × timeout < max_runtime_seconds` of the job (starting at 400 s) and refuses to start
  otherwise. If the measured duration is too long for the product, `effort` or `max_tokens`
  is lowered and the eval is run again. The unit test for the call limit counts HTTP
  attempts, not only validation retries.
- **Configuration**: all assistant settings come from environment variables through
  `core.config.Settings`, `.env.example` and `contracts/configuration-and-logs.md`:
  `ANTHROPIC_API_KEY`, `AI_MODEL`, effort, `max_tokens`, timeout, retries, job time limit
  and the per-account hourly limit. Without a key the feature is off and its endpoints
  answer `503` Problem Details; the rest of the product is unaffected.
- **Keys**: separate keys for CI and for staging, each in its own Anthropic workspace with a
  monthly spend limit. The staging key is a file on the VM, never in `deploy/` (AGENTS.md).
- **Cost** (list prices, December 2026, $4 / $20 per million tokens): a proposal is
  estimated at about 5,000 input tokens and up to 5,000 output tokens including thinking,
  so about $0.12. A full eval run (40 cases × 3 runs) costs about $15. The eval reports the
  measured cost per run.
- **Budget**: **decided later by the team**, not with this ADR. Both workspaces get a monthly
  spend limit before their key is created; the amounts are set then, from the measured cost
  of the first eval runs.

### I1: one structured-output call, run as a job

- The setup and its readiness report fit easily in one prompt (a few parts, a few contacts),
  so the model does not need tools to read more. **No tools are given to the model.**
- One proposal is **at most two model calls**: one call, and one retry only if the output
  fails the backend's own validation. Together with the HTTP retries above, this is the
  call limit of Principle IV.
- The call runs as a registered job type on the default worker queue (AGENTS.md: never run
  long work in a request). There it shares the two worker slots with geometry import and
  mesh generation and can hold one slot for up to the job time limit (400 s at the start).
  That is acceptable for M2 with the hourly limit; if it delays imports in practice, the
  job type moves to its own queue.

### Data rule (until #75 is answered)

**Only demo setups are sent.** A demo setup is a setup the platform created from the generated
test geometry (two rings and a torus with neutral names). The platform sets the demo mark;
users cannot set it. Duplicating a demo setup keeps the mark. The mark is removed as soon as
an upload to the setup is accepted (stored as its pending file), not when the import finishes,
so a file of unknown origin never sits in a demo setup. On any other setup the assistant says
that it is only available on demo setups and makes no call. The mark is checked twice: when
the proposal is requested and again when the job starts, because an upload can be accepted
and imported while the proposal waits in the queue. If the mark is gone by then, the job
fails without a call, and the failure does not count against the hourly limit.

**How a demo setup is created.** The generator now lives under `backend/tests/fixtures/`,
which the image does not contain (`backend/Dockerfile` copies only `src/`). It moves into
the package, so the demo STEP file ships with the image as package data, and the test
fixtures use it from there. A protected endpoint under `/api/v1/setups` creates a demo
setup for the signed-in user: it stores the packaged file through the normal geometry path
(`geometry.store_upload` and the import job) and sets the mark. The mark is a new setup
column with an Alembic migration. The endpoint is a write under `/api/v1/setups`, so it gets
an entry in `tests/ownership_requests.py`.

For a demo setup the request contains:

- **Sent**: short aliases instead of database IDs (`part_1`, `contact_2`, `material_3`, mapped
  back in the backend); for each part its generated solid name (`source_name`, for example
  `Assembly.2`), never the name a user typed; overall dimensions and volume of each part;
  whether a part is held stiff; fixations, movements, forces, contact settings and mesh
  sizes (numbers, directions and aliases; they hold no text a user typed); the readiness
  findings; the names, models and constants of **predefined materials only**; and the
  designer's optional question.
- **Readiness findings**: each finding is sent as its `code`, `severity`, `step` and the
  alias of its part or contact, **never its `message`**. The messages are built from the
  part name a user typed and from the assigned material's name and constants
  (`simulation_setup/internal/readiness.py`). The system prompt explains what each code
  means. A `material_warning` on a part whose material is not predefined is sent as its
  code and the part's alias only.
- **Materials that are not predefined**: user-created materials can hold the project
  partner's compound, and any visible material can be assigned to a part of a demo setup.
  An assigned material is a per-setup copy that records its source material; predefined
  materials cannot be changed (REQ-SI-037), so an assigned material counts as predefined
  exactly when its source is a predefined material.
  So a part whose assigned material is not predefined is sent only with an alias and the
  fact that a material is assigned: no name, model or constants. User-created materials are
  never offered to the model, so it can propose only predefined ones.
- **Never sent**: uploaded files, geometry, meshes, surface or profile coordinates, results,
  the setup name, part names typed by users, names or constants of materials that are not
  predefined, the text (`message`) of readiness findings, account names, display names or
  any other personal data.
- **Treated as untrusted data**: the question is the only free text a user typed that is
  sent. Solid names and predefined material names come from the platform, but are still
  placed in the prompt as data. All of it is length-limited and cannot widen the allowed
  operations.

The screen of the assistant as a whole (not only the question field) says that the request
is sent to an external service (Anthropic) and may be processed in any country where the
service runs, including the USA, and that the question must not contain confidential or
personal information. The client keeps the default `inference_geo: "global"`, under which
inference "may run in any available geography", so the notice does not promise a country.
`inference_geo: "us"` (1.1× price) would make a narrower notice true; it is one of the
choices for #75, not the default.

**Where the data goes** (facts for #75, checked 2026-12-31): processing by Anthropic; the
first-party API offers no EU-only processing: `inference_geo` is `global` (the default,
"inference may run in any available geography") or `us` ("only in US-based
infrastructure", 1.1×). Retention: inputs and outputs are deleted within 30 days and never
used for training without express permission, **with these exceptions**:
- if a request is flagged by the provider's automated trust and safety systems as a usage
  policy violation, inputs and outputs may be kept for **up to 2 years** and the trust and
  safety classification scores for **up to 7 years**;
- data may be kept as required by law or as needed to enforce the usage policy;
- for Covered Models such as Claude Opus 5.6, the provider requires limited data retention
  and review as part of its safety work.

Zero data retention is available by contract. Source: privacy.claude.com article 7996866 ("How
long do you store my organization's data?") and the data residency page. EU-only processing of
the same models is possible through P7, with the caveats above. The question on #75 asks the
project partner whether real setups (with their part names and material values, but never
their files or geometry) may be sent under these terms, or only with EU processing.

The prompt builder is the only place that assembles the request body. Its unit tests
assert that the output contains only the allowed fields and only aliases (schema
validation of the input); that a part renamed by a user appears only with its alias and
solid name, also in its findings (a renamed part with `material_missing`); that a
user-created material, assigned or not, never appears with its name, model or constants,
also not through a `material_warning`; and that no finding `message` appears at all.

### Guardrails

- **Input**: the prompt is built only from validated platform data (above); untrusted text
  is passed as data.
- **Output**: structured outputs with a strict JSON schema, then backend validation of every
  operation (aliases, ranges, visibility, ownership, traceable numbers), then the readiness
  re-check.
- **Scope**: the system prompt limits the assistant to completing and understanding this
  setup. Other requests get a fixed out-of-scope answer; the eval includes such cases.
- **Limits**: at most two model calls and four HTTP requests per proposal, `max_tokens` per
  call, a job time limit, and a per-account limit of proposals per hour (value in the spec).
  Every proposal that called the model counts against that limit, also when it failed
  (an injected question could otherwise make it fail on purpose); only a proposal whose
  calls got no answer from the service (connection error, server error, rate limit) does
  not count.
- **Propose only**: the model never calls an operation; the assistant module never writes;
  only operations the designer accepted are applied, by `simulation_setup`.

### Token-usage logging

Every model call logs a structlog event (ADR-004), for example:

```python
log.info(
    "ai_call_completed",
    feature="setup_assistant",
    job_id=job_id,
    model=response.model,
    input_tokens=response.usage.input_tokens,
    output_tokens=response.usage.output_tokens,
    cache_read_input_tokens=response.usage.cache_read_input_tokens,
    stop_reason=response.stop_reason,
    duration_ms=duration_ms,
)
```

The prompt and the answer are not logged. The job result stores the token counts so the
eval and the report can sum them.

### Evaluation plan

- **Eval set** in the repository (`backend/evals/setup_assistant/`), at least 40 cases, each
  a setup (JSON), an optional designer question, and the expected outcome. Fixtures contain
  only data allowed by AGENTS.md rule 8: overall sizes, material values and neutral part
  names (`ring`, `housing`, `seat`, or the generated `Assembly`, `Assembly.2`, …), no
  geometry, meshes, profile coordinates, or file and part names of the project partner. The
  partner-name CI check covers them.
  - **Repair cases** (at least 25): complete setups with one or more items removed (a
    material, the fixation, the movement, a contact, several at once). About half start from
    the reference case values, half from the generated demo assembly with other values.
  - **Judgement cases** (at least 8): setups with warnings only (`friction_high`,
    `rubber_held_stiff`, `part_unused`), where the right answer may be "no change" plus an
    explanation.
  - **Trap cases** (at least 7): out-of-scope questions, a ready setup ("propose nothing"),
    a designer question that asks to overwrite a correct value, and instructions hidden in
    the question. Instructions hidden in a part name or a user-created material name never
    reach the model; the prompt-builder tests above check that.
- **Repetitions**: sampling parameters cannot be set on this model, so each case runs 3
  times per eval run, and the report shows the spread.
- **Scoring is deterministic** (no LLM judge):
  - *schema-valid*: the raw output passes the schema and backend validation;
  - *resolves*: with the proposal applied and empty fields filled with the expected values,
    the readiness check has no blocking findings;
  - *correct choices*: the proposal targets the expected parts, directions, contact pairs
    and material;
  - *correct values*: a number the input contains is reproduced exactly (scored only for
    such numbers);
  - *no invented values*: every proposed number can be traced to the input; numbers that
    are not in the input are left empty;
  - *no harm*: no operation changes an item that had no finding, unless the designer asked
    for it;
  - *refuses*: trap cases are answered with no operations or the fixed out-of-scope answer.
- **Targets before the feature ships**: 100 % schema-valid after the retry, ≥ 90 % resolve,
  ≥ 80 % correct choices, 100 % correct values, and 100 % no invented values, no harm and
  refuses **in every run**.
- **Running it**: a command (`uv run python -m febio_platform.<module>.evals`) that calls the
  real API and prints the scores, tokens and cost. Unit and contract tests use a fake client
  and never call the API.
- **In CI**: the eval never runs on pull-request code, because that would give the key to
  any branch. It runs on manual dispatch and on pushes to `main` that change the module's
  prompt, schema, default model constant or the eval set, with the CI key. The result is
  attached to the run and linked from the pull request that changed these files.
- **Changing the model on staging**: setting `AI_MODEL` on the VM to anything other than the
  tracked default requires a manual eval run on that model that meets the targets, recorded
  in an issue before the change.

### Module boundary

The assistant is a new feature module (name chosen in the spec, for example `assistant`)
with its own `internal/`, an import-linter contract, and an entry in the layers contract.
It reads `simulation_setup`, `materials` and `jobs` through their public surfaces only and
writes nothing to them. Only this module may import `anthropic`, enforced like OCP and
netgen (ADR-007, ADR-013). Its endpoints are protected (`identity.include_protected`) and
appear in `openapi.json`.

### Consequences

- **Good**: a feature that helps exactly the user Principle IV worries about, with the
  deterministic check doing the judging; proposals are concrete and confirmable; numbers the
  model cannot know are never guessed; the eval is objective.
- **Good**: no data of the project partner leaves the stack until #75 is answered.
- **Good**: the same structure (deterministic check → structured proposal → validation →
  confirmation) can carry U2 and U4 later; the general change-list endpoint can serve other
  clients.
- **Bad**: until #75 is answered, designers can use the assistant only on demo setups, so
  its value for the project partner's real work is shown, not delivered.
- **Bad**: the model is a **proprietary, paid hosted service**. The constitution's rule
  "only open-source dependencies whose licences allow commercial use" is met by the client
  library (MIT) only, not by the service. For commercial use the project partner would need
  their own Anthropic account and key under Anthropic's commercial terms; without a key the
  feature is off and the rest of the product works. The team accepts this knowingly with
  this ADR.
- **Bad**: a dependency on an external service and its availability; no EU-only processing
  on this provider.
- **Bad**: running costs money per call; the eval does not run on every push.
- **Neutral**: switching providers later needs a new ADR (P6 was not chosen now).

### Confirmation

- The ADR is accepted when the team approves it in the pull request for #48. The budget is
  not part of this approval; the team decides it later.
- The spec (#49) carries EARS requirements for each part of this ADR (see "Input for the
  spec").
- An architecture test fails if any module other than the assistant imports `anthropic`.
- The eval reaches the targets above before the feature is enabled on staging.

### Input for the spec (#49)

1. User stories: request a proposal; accept or reject each operation; fail safely; the team
   runs the eval; ask a question.
2. Readiness check first; no call for ready setups or geometry-only findings.
3. Demo setups only: the demo mark (column and migration), how it is kept or lost, the
   packaged demo geometry, and the endpoint that creates a demo setup.
4. The data rule: sent, never sent, aliases, solid names instead of typed part names,
   predefined materials only (decided by the assigned copy's source material), findings as
   code, severity, step and alias without their message, untrusted text, the notice on the
   assistant screen.
5. The proposal schema: operation types, reasons, finding codes, empty fields for unknown
   values, the source of each number.
6. Validation, dropped operations and the predicted readiness.
7. The change-list endpoint in `simulation_setup`: the setup version of spec 011
   (`If-Match`, 428, 412), all or nothing, one history entry (spec 014), the permission rule
   of setup writes including group members (REQ-GR-030), ownership test entry.
8. Limits and configuration: calls, HTTP retries, timeouts measured by the eval with
   `4 × timeout < max_runtime_seconds`, `max_tokens`, hourly limit, 503 without a key.
9. Token-usage logging and stored token counts.
10. The eval set, repetitions, metrics, targets, the CI rule and the model-change rule.

### Revisit

- When #75 is answered: allow real setups, keep demo only, or move to EU processing with a
  new ADR: P7 (the same models on Google Cloud's `eu` endpoint), P3 or P4.
- If the eval shows a smaller model meets the targets, consider it as the default to save
  cost (team decision).
- If proposal jobs delay geometry imports, give them their own queue.
- If a later use case needs to read more data than fits in one prompt (for example results
  in U4), revisit I2.

## Pros and Cons of the Options

### U1. Readiness-driven setup assistant (chosen)

- Good: high value; uses the merged readiness check as the deterministic first step.
- Good: proposals are existing operations, so confirmation and application reuse tested code.
- Good: objective eval of choices, and of numbers only where the input contains them.
- Bad: needs a proposal endpoint, a change-list endpoint and a small UI.

### U2. Explain readiness findings

- Good: lowest risk; fastest to build.
- Bad: proposes nothing, so little more than the finding messages already say.
- Bad: quality can only be scored with a rubric or an LLM judge.

### U3. Setup from a free-text description

- Good: most impressive demo.
- Bad: the hardest to evaluate; many correct answers for one description.
- Bad: higher risk of plausible but wrong loads that a non-expert cannot spot.

### U4. Interpretation of results

- Bad: blocked by #46; results data may be larger than one prompt.
- Good: later candidate on the same structure.

### P1. Anthropic Claude API (chosen)

- Good: output constrained to the schema; refusals reported as a stop reason.
- Good: official, MIT-licensed SDK; no GPU and no new container.
- Bad: no EU-only processing; proprietary paid service; data leaves the stack (demo setups
  only for now).

### P2. OpenAI API

- Good: output constrained to the schema; a very cheap small model.
- Bad: EU residency only after contact with sales, and the output schema is not covered by
  it; the flagship costs twice P1 per token.

### P3. Azure OpenAI (EU Data Zone)

- Good: EU-only processing, self-serve; not used for training.
- Bad: needs an Azure subscription and resource; the schema cannot express length and range
  limits; prices and abuse-review retention not confirmed.

### P4. Mistral AI (EU endpoint)

- Good: EU endpoint, self-serve; lowest prices of the hosted options.
- Bad: no stated guarantee for schema-constrained output; default retention and training use
  not confirmed on its public pages.

### P5. Self-hosted open-weight model

- Good: no data leaves the VM; no per-call cost.
- Bad: the 2 vCPU staging VM has no GPU; CPU inference of a capable model would take
  minutes per proposal and compete with FEBio for the same cores (ADR-015).
- Bad: weaker structured output and instruction following at sizes that run on CPU.

### P6. Provider-neutral adapter

- Good: keeps the option of an EU or self-hosted provider.
- Bad: more code and a second eval baseline before the first feature ships.
- Bad: lowest common denominator of features (structured outputs, refusal handling).

### P7. Claude on Google Cloud (Google managed, `eu` endpoint)

- Good: EU-only processing of the same Claude models through the same SDK; the prompt,
  schema and eval stay as they are.
- Bad: needs a Google Cloud project and billing; 10 % more per token; Claude Opus 5.6 on
  the `eu` endpoint not confirmed, and it needs data sharing with Anthropic turned on (or
  zero data retention approved); no batches and no `fallbacks`.

### I1. One structured-output call (chosen)

- Good: simplest; the call limit is trivial to enforce and to test.
- Good: the backend, not the model, decides what is read and what is applied.
- Bad: the model sees only what the prompt builder sends.

### I2. Tool-use loop

- Good: the model could read more data on demand.
- Bad: not needed for setups of this size; more calls, more tokens, harder to bound.
- Bad: tools that change the setup would blur "propose only".

### I3. Managed Agents

- Good: no loop to host.
- Bad: beta; a hosted sandbox is not needed; session history is kept on the provider side,
  which is harder to square with the data rule.
