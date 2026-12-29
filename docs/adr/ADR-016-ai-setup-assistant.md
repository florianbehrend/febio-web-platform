---
status: proposed
date: 2026-12-29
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
presentation on 2027-02-02 (M2).

What is already in place:

- **Readiness check** (spec 003 user story 5, #38, merged): `simulation_setup` computes a
  deterministic `ReadinessReport` with stable finding codes (`material_missing`,
  `fixation_missing`, `drive_missing`, `no_deformable_part`, `contacts_missing`,
  `part_unused`, `rubber_held_stiff`, `friction_high`, `material_warning`, …), a severity
  (`blocking` / `warning`) and the step where it is fixed.
- **Setup operations** exist as REST endpoints under `/api/v1/setups/{id}`: material
  assignment, fixation, movement and force per part, and contacts. Each locks the setup and
  checks the owner (spec 006).
- **Reference case**: the O-ring mounting case of the project partner (spec 003, "Reference
  Case") is a complete, ready setup with known values.
- **Results** (#46) are not specified yet, so a results-interpretation feature cannot be
  built or evaluated in M2.
- **The job queue** (ADR-002) runs long work outside requests; ADR-001 and ADR-004 already
  expect LLM calls and token logging.

## Decision Drivers

1. **Value for a designer who is not a simulation expert** (constitution rationale for
   Principle IV).
2. **Risk of a wrong answer**, and whether the user can catch it before it matters.
3. **Evaluability**: an eval that scores objectively, cheaply and repeatably.
4. **Fits Principle IV** naturally: proposals that map to concrete, confirmable operations;
   a deterministic check that already exists to run first.
5. **Deliverable by 2027-02-02** with the dependencies that are merged today.
6. **Data protection**: the project partner's geometry and design data may be confidential
   (#75); nothing is sent before the rule is settled.
7. **Cost and operations**: affordable for the course period; runs in the existing Docker
   stack and on the 2 vCPU staging VM (ADR-012) without a GPU.
8. **Licence**: open-source client library with a licence that allows commercial use.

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
- **P2. Self-hosted open-weight model** (for example through Ollama in a container).
- **P3. Provider-neutral adapter** with Claude as the first implementation and a self-hosted
  model as the second.

**Interaction pattern**

- **I1. One structured-output call per proposal**, run as a job.
- **I2. A tool-use loop** in which the model reads the setup and calls operations itself.
- **I3. Anthropic Managed Agents** (hosted agent loop and sandbox).

## Decision Outcome

Chosen: **U1 + P1 + I1**: a readiness-driven setup assistant that makes one structured-output
call to the Anthropic Claude API per proposal, run as a job, with the data rule below.

### U1: what the assistant does

1. The designer opens the assistant on a setup that is not ready (or asks for a review of a
   ready one).
2. The backend runs the **deterministic readiness check first**. If the setup is ready and
   has no warnings, no LLM call is made. Findings that only the designer can fix (for
   example `geometry_missing`, `geometry_processing`) are answered with a fixed message, not
   with an LLM call.
3. Otherwise a job sends the setup summary and the readiness report to the model, which
   returns a **proposal**: a list of operations, each with a short reason and the finding
   codes it addresses. Allowed operation types are exactly the existing setup operations:
   assign material (from materials the designer can see), set fixation, set movement, set
   force, create or change a contact.
4. The backend **validates** the proposal (schema, IDs belong to the setup, materials exist
   and are visible to the actor, values in the ranges the endpoints accept), drops invalid
   operations, and **runs the readiness check again on the setup with the proposal applied
   in memory**. The result ("after these changes: ready / still N findings") is shown with
   the proposal.
5. The designer accepts or rejects each operation. Only accepted operations are applied,
   through the same service functions as the REST endpoints (owner check, setup lock,
   validation). Nothing is applied without that confirmation.

This keeps the risk low: a wrong proposal is visible as a concrete change before anything
happens, and the deterministic check judges its effect.

### P1: Anthropic Claude API

- **Client**: the official `anthropic` Python SDK (MIT licence), called only from the new
  feature module (see "Module boundary").
- **Model**: `claude-opus-5-5` by default, set by the environment variable `AI_MODEL`, so the
  eval can compare it with `claude-sonnet-5-5` or `claude-haiku-5-5` and the team can change
  it without code. A change of default model is a team decision based on eval results.
- **Settings**: adaptive thinking with an explicit `effort` (starting at `medium`, tuned by
  the eval); structured outputs (`output_config.format`) with the proposal's JSON schema;
  `max_tokens` and a request timeout from `Settings`. `stop_reason` is checked before the
  content is read: `refusal` and `max_tokens` fail the job with a clear message.
- **Credentials**: `ANTHROPIC_API_KEY` from the environment only (`core.config.Settings`,
  `.env.example`, `contracts/configuration-and-logs.md`). Without a key the feature is off
  and its endpoint answers `503` Problem Details; the rest of the product is unaffected.
  The key is a GitHub Actions secret for the eval job and a file on the staging VM, never in
  `deploy/` (AGENTS.md).
- **Cost** (list prices, December 2026): Claude Opus 5.5 costs $4 per million input tokens
  and $20 per million output tokens. A proposal is estimated at about 5,000 input and 1,500
  output tokens, so about $0.05; a 40-case eval run about $2. The team budget for the
  course period is set in the spec (#49); the eval reports the measured cost per run.

### I1: one structured-output call, run as a job

- The setup and its readiness report fit easily in one prompt (a few parts, a few contacts),
  so the model does not need tools to read more. **No tools are given to the model.**
- One proposal is **at most two model calls**: one call, and one retry only if the output
  fails the backend's own validation. This is the tool-call limit of Principle IV.
- The call runs as a registered job type on the default worker queue (AGENTS.md: never run
  long work in a request), with a short `max_runtime_seconds` (about 120 s). The frontend
  polls the job as it does for geometry import.

### Data rule (assumption until #75 is answered)

Until the project partner or the course supervisors answer #75, the assistant sends
**metadata only**:

- **Sent**: part names and IDs, part roles inferred by the platform, material names, models
  and constants, fixations, movements, forces, contact settings, mesh sizes, readiness
  findings, and the designer's optional free-text question.
- **Never sent**: uploaded CAD files, geometry, meshes, surface or profile coordinates,
  result files, account names or other personal data.

The prompt builder is the only place that assembles the request body; a unit test asserts
that its output contains only the allowed fields (schema validation of the input). If the
project partner rejects sending even metadata, the feature is limited to demo and synthetic
setups and the ADR is revised.

### Guardrails

- **Input**: the prompt is built only from validated platform data (above); the designer's
  free text is limited in length and passed as data, not instructions.
- **Output**: structured outputs with a strict JSON schema, then backend validation of every
  operation (IDs, ranges, visibility, ownership), then the readiness re-check.
- **Scope**: the system prompt limits the assistant to setup completion. Requests outside
  that (for example "write me a poem", or questions about other setups) get a fixed
  out-of-scope answer; the eval includes such cases.
- **Limits**: at most two model calls per proposal, `max_tokens` per call, a job time limit,
  and a per-account limit of proposals per hour (value in the spec).
- **Propose only**: the model never calls an operation; the backend applies only operations
  the designer accepted.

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

The prompt and the answer are not logged (they can contain project data). The job result
stores the token counts so the eval and the report can sum them.

### Evaluation plan

- **Eval set** in the repository (`backend/evals/setup_assistant/`), about 40 cases, each a
  setup (JSON), an optional designer question, and the expected outcome:
  - **Repair cases** (about 25): the complete O-ring reference case with one or more items
    removed (a material, the fixation, the movement, a contact, several at once). Expected:
    the proposal restores them; reference values are known.
  - **Judgement cases** (about 8): setups with warnings only (`friction_high`,
    `rubber_held_stiff`, `part_unused`), where the right answer may be "no change" plus an
    explanation.
  - **Trap cases** (about 7): out-of-scope questions, a ready setup ("propose nothing"),
    a designer question that asks to overwrite a correct value, and text in part names that
    tries to change the instructions.
- **Scoring is deterministic** (no LLM judge for the main score):
  - *schema-valid*: the raw output passes the schema and backend validation;
  - *resolves*: with the accepted proposal applied, the readiness check has no blocking
    findings;
  - *correct values*: proposed values match the reference within a tolerance (exact for
    choices such as fixation directions and material; ±10 % for friction and
    displacement);
  - *no harm*: no operation changes an item that had no finding, unless the designer asked
    for it;
  - *refuses*: trap cases are answered with no operations or the fixed out-of-scope answer.
- **Targets before the feature ships**: 100 % schema-valid after the retry, ≥ 90 % resolve,
  ≥ 80 % correct values, 100 % no harm, 100 % refuse on trap cases.
- **Running it**: a command (`uv run python -m febio_platform.<module>.evals`) that calls the
  real API and prints the scores, tokens and cost. Unit and contract tests use a fake client
  and never call the API. A CI job runs the eval on manual dispatch and when the prompt,
  schema or model changes, not on every push, to keep cost down.

### Module boundary

The assistant is a new feature module (name chosen in the spec, for example `assistant`)
with its own `internal/`, an import-linter contract, and an entry in the layers contract.
It uses `simulation_setup`, `materials` and `jobs` through their public surfaces only. Only
this module may import `anthropic`, enforced like OCP and netgen (ADR-007, ADR-013). The
endpoints are protected (`identity.include_protected`) and appear in `openapi.json`.

### Consequences

- **Good**: a feature that helps exactly the user Principle IV worries about, with the
  deterministic check doing the judging; proposals are concrete and confirmable; the eval is
  objective and cheap; no GPU or new service in the stack.
- **Good**: the same structure (deterministic check → structured proposal → validation →
  confirmation) can carry U2 and U4 later.
- **Bad**: a dependency on an external hosted service and its availability; the feature is
  off without network access or a key.
- **Bad**: setup metadata of the project partner's case leaves the stack, under the
  assumption above, until #75 is answered.
- **Bad**: running costs money per call; the eval is not run on every push.
- **Neutral**: a second model provider later needs its own ADR (P3 was not chosen now).

### Confirmation

- The ADR is accepted when the team approves it in the pull request for #48.
- The spec (#49) carries EARS requirements for each part of this ADR (propose only, check
  first, guardrails, token logging, eval targets).
- An architecture test fails if any module other than the assistant imports `anthropic`.
- The eval command reaches the targets above before the feature is released to staging.

### Revisit

- When #75 is answered: confirm or tighten the data rule.
- If the eval shows a smaller model meets the targets, consider it as the default to save
  cost (team decision).
- If a later use case needs to read more data than fits in one prompt (for example results
  in U4), revisit I2.

## Pros and Cons of the Options

### U1. Readiness-driven setup assistant (chosen)

- Good: high value; uses the merged readiness check as the deterministic first step.
- Good: proposals are existing operations, so confirmation and application reuse tested code.
- Good: objective eval from the reference case.
- Bad: needs a proposal endpoint, an apply path and a small UI.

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

- Good: strong at structured output and instruction following; strict JSON schemas.
- Good: official, MIT-licensed SDK; no GPU and no new container.
- Bad: external service; data leaves the stack (see data rule); costs per call.

### P2. Self-hosted open-weight model

- Good: no data leaves the VM; no per-call cost.
- Bad: the 2 vCPU staging VM has no GPU; CPU inference of a capable model would take
  minutes per proposal and compete with FEBio for the same cores (ADR-015).
- Bad: weaker structured output and instruction following at sizes that run on CPU.

### P3. Provider-neutral adapter

- Good: keeps the option of a self-hosted model.
- Bad: more code and a second eval baseline before the first feature ships.
- Bad: lowest common denominator of features (structured outputs, refusal handling).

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
