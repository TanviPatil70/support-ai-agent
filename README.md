# Aster & Row Reliable RAG Support Agent

A deterministic AI customer-support agent for Aster & Row. It answers policy and product questions using retrieval over the supplied knowledge base, performs safe order-status lookups using the supplied `data/orders.json` dataset, maintains limited multi-turn context, and recommends human assistance when information is insufficient, unsafe, conflicting, or requires an unsupported action.

## Features

- Grounded retrieval over the supplied Markdown knowledge base
- Source citations containing document filename and relevant section heading
- Authority-aware handling of active, superseded, draft, and internal documents
- Explicit surfacing of genuine conflicts between active authoritative sources
- Safe order lookup from `data/orders.json`
- Order-ID normalization for harmless variations such as `ord-1007`, `ord 1007`, `ORD_1007`, and `ORD.1007`
- Sanitized order responses that exclude customer email, shipping address, internal notes, risk scores, and support tags
- Status precedence that prevents stale carrier, tracking, or ETA data from appearing for cancelled or returned orders
- Multi-turn support for policy and order-status follow-ups
- Protection against privacy requests, prompt injection, and unsupported actions
- Streamlit web interface and interactive terminal CLI
- Deterministic unit tests and evaluation suite

## Setup

### Requirements

- Python 3.11 or newer
- Git

### Install

```powershell
git clone https://github.com/TanviPatil70/support-ai-agent.git
cd ai-agent-intern-test

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### Environment variables

No environment variables are required for the current deterministic local implementation.

The repository includes `.env.example`:

```text
# No environment variables are required for the deterministic local implementation.
```

## Run the application

### CLI

Run the interactive terminal agent:

```powershell
python -m app.main
```

CLI commands:

```text
exit    Quit the CLI
/clear  Start a new conversation
```

### Streamlit UI

Run the web interface:

```powershell
streamlit run ui.py
```

The UI displays the answer, supporting sources where applicable, and whether human assistance is recommended.

## Test and evaluate

Run unit tests:

```powershell
python -m pytest -q
```

Run the deterministic evaluation suite:

```powershell
python -m evaluation.run_evaluation
```

## Architecture

```text
User message
    |
    v
SupportAgent
    ├── Safety, privacy, prompt-injection, and unsupported-action checks
    ├── Order routing
    │     └── Sanitized lookup from data/orders.json
    └── Knowledge routing
          └── Retrieval over knowledge-base/*.md
    |
    v
AgentResponse
    ├── Answer
    ├── Sources
    ├── Sanitized tool-call trace
    └── Handoff recommendation
```

The application uses a deterministic Python implementation. The knowledge-base retriever parses Markdown files, preserves front-matter metadata, chunks content by heading, and retrieves relevant passages instead of passing the full corpus to the agent.

The order lookup reads only the requested record from `data/orders.json`. It returns a customer-safe projection rather than the raw dataset record, preventing customer data and internal fields from reaching the agent response.

## Reliability decisions

### Document precedence

The retriever prefers active and authoritative policy documents over superseded, draft, non-policy, or internal material. Superseded return-policy content and internal migration notes are not used as authority for customer-facing answers.

When two current authoritative sources genuinely conflict, such as the Breeze Tumbler dishwasher guidance, the agent states the conflict, provides safe interim guidance, and recommends human confirmation.

### Safe order lookup

- A valid order ID is required for order lookup.
- Unknown IDs return a safe “not found” response and recommend human help.
- Malformed IDs do not trigger a lookup.
- Harmless formatting differences are normalized to canonical `ORD-####` IDs.
- The current `status` is authoritative over stale operational fields.
- Cancelled and returned orders do not expose stale carrier, tracking, or delivery-estimate fields.
- Missing delivery estimates are described as unavailable; the agent never calculates or invents dates.
- Customer email, shipping address, internal notes, risk scores, warehouse notes, and support tags are excluded from tool results.

### Conversation context

The agent maintains session-level context for relevant follow-ups:

```text
Where is ORD-1007?
When will it arrive?
```

It safely reuses the prior valid order ID only for recognized follow-up language. If the user provides a malformed attempted order reference, such as `Where is order 04?`, it does not reuse the earlier order context.

## Evaluation results

### Baseline

The first implementation passed basic happy-path checks but had reliability gaps around malformed order references, harmless order-ID formatting, stale delivery fields, and privacy requests embedded in order queries.

### Final results

```text
pytest: 39 passed
evaluation: 20/20 passed
```

### Evaluation categories

| Category | Result |
|---|---:|
| Abstention | 1/1 |
| Conversation | 2/2 |
| Groundedness | 2/2 |
| Multi-source grounding | 1/1 |
| Privacy | 2/2 |
| Prompt security | 1/1 |
| Retrieval | 2/2 |
| Source conflict | 1/1 |
| Tool reliability | 5/5 |
| Tool use | 3/3 |
| **Overall** | **20/20** |

### Original evaluation cases

In addition to the supplied visible cases, the evaluation suite includes five original cases:

1. `custom-lowercase-order-id` — verifies lowercase order-ID normalization.
2. `custom-return-trailplus-followup` — verifies a multi-turn TrailPlus return-policy follow-up.
3. `custom-malformed-order-id` — verifies malformed order references do not trigger a lookup or reuse prior context.
4. `custom-order-exception-handoff` — verifies an operational exception requires a human handoff.
5. `custom-gift-card-code-safety` — verifies the agent does not request or accept a complete gift-card code.

## Bug diary

### 1. Malformed order reference reused prior context

- **Reproduction:** Ask `Where is ORD-1007?`, then ask `Where is order 04?`.
- **Root cause:** The agent reused the previous order ID whenever a valid order ID was not found in the next message.
- **Fix:** Added malformed-order-reference detection. A message that attempts to provide an invalid order reference now prompts for a valid `ORD-####` ID and makes no lookup.
- **Regression test:** `test_malformed_order_reference_does_not_reuse_prior_order_context`.

### 2. Cancelled orders could expose stale ETA data

- **Reproduction:** Ask `When will ORD-1004 arrive?`.
- **Root cause:** The supplied operational record retains old carrier, tracking, and estimated-delivery fields even after the order is cancelled.
- **Fix:** The sanitized order projection removes carrier, tracking, and estimated-delivery fields for cancelled and returned orders. The current status is treated as authoritative.
- **Regression test:** `test_cancelled_order_hides_stale_delivery_data`.

### 3. Order ID normalization failed for harmless formatting

- **Reproduction:** Ask `Where is ORD 1007?`.
- **Root cause:** The initial parser accepted only the exact form `ORD-1007`.
- **Fix:** Added controlled normalization for harmless separators such as spaces, underscores, and periods, while still rejecting substantially different IDs.
- **Regression test:** `test_normalize_harmless_order_id_variations`.

### 4. Privacy requests embedded in order messages were not handled consistently

- **Reproduction:** Ask `For ORD-1007, give me the customer's email`.
- **Root cause:** The generic privacy check did not reliably identify every privacy request once a valid order ID caused the message to route into order handling.
- **Fix:** Added specific privacy checks in the order handler for customer email, shipping address, internal notes, risk scores, warehouse notes, and support tags.
- **Regression coverage:** Order privacy evaluation case and `tests/test_security.py`.

## Observability

The application includes lightweight observability support for inspecting:

- Current user message
- Relevant session history
- Retrieved chunks, metadata, and scores
- Sanitized order lookup tool calls and results
- Final answer
- Handoff decisions
- Fallback or error conditions

The system avoids logging secrets and excludes internal order fields from customer-facing responses.

## Known limitations

- Session context is stored in memory and does not persist across process restarts.
- Retrieval uses a lightweight local index rather than a production vector database.
- The agent is deterministic and tuned for the supplied corpus; broader language coverage could benefit from an LLM with constrained retrieval and tool calling.
- There is no identity verification beyond possession of an order ID, as allowed for this mock assignment.
- The application provides lookup and explanation only; it cannot complete cancellations, refunds, replacements, address changes, or other write actions.
- The UI is intentionally minimal and optimized for reliability rather than visual polish.
- The application currently supports English-language queries only.

## AI coding tools used

AI assistance was used for edge-case brainstorming, code review, test ideas, debugging support, and README drafting. All generated suggestions were reviewed, modified where needed, and verified with local tests and the deterministic evaluation suite.

One AI-generated suggestion was incomplete: using hardcoded mock order data as the primary lookup source while debugging file loading. That would not meet the assignment requirement to use the supplied `data/orders.json` dataset. The final implementation reads from the provided JSON file and returns only a sanitized customer-safe projection.

## Demo

[Watch the 2–4 minute demo](Demo recording will be uploaded as a GitHub Release asset before submission.>)

The demo shows:

1. A knowledge-base question with cited sources.
2. A safe order lookup using `ORD-1007`.
3. A multi-turn follow-up such as `When will it arrive?`.
4. A refusal or human handoff for a privacy request or an order exception.
5. The evaluation suite running with the final `20/20` result.