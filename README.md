# Meterbook — LLM spend analytics

A platform team gets six AI bills. Finance wants to know what changed this week, which team owns the increase, and how much spend still lacks an owner. Meterbook answers those questions from batch exports without putting a proxy in the inference path.

**[Explore the live dashboard](https://gh0stwheel-labs.github.io/llm-spend/)** or open [index.html](index.html) locally after cloning. The checked-in report works offline. Filter by team, switch between channels and models, or click a row name to trace a charge back to its file and line.

![Dashboard showing weekly AI charges and the largest change](preview.png)

**[Try managed keys and per-call tracking](https://gh0stwheel-labs.github.io/llm-spend/managed.html)** · [Operator guide](#local-operator-and-engineer-workflow)

## Follow the increase

In this fictional scenario, weekly charges rose from **$498.25 to $683.80**. Bedrock accounts for **$145.10** of the **$185.55** increase. Select Search and open Bedrock to inspect each daily charge. Input token volume also rose. Establishing the cause would require additional evidence such as output usage, cache counters and applicable rates.

Select Unallocated to see **$49.30** in current-week charges for a shared resource. There is no verified owner or token feed for that resource. The money remains in the total and the token count is marked unknown.

## Managed mode · Who used the service?

**[Try the gateway sandbox](https://gh0stwheel-labs.github.io/llm-spend/managed.html)** · [Run the local Python gateway](gateway.py)

The spend report reads provider exports. Teams that also want per-call attribution can route selected workloads through a gateway. The platform team holds the upstream credential and issues revocable internal keys. Engineers configure clients with an internal key and the gateway address. Direct traffic remains visible only to the extent covered by provider exports.

| Key owner | Team | Engineer | Project | Environment | What a call identifies |
| --- | --- | --- | --- | --- | --- |
| Shared team | Search | — | — | Development | Team only |
| Engineer | Search | Alex | RAG Assistant | Development | Assigned engineer and project |
| Workload | Search | — | RAG Assistant | Production | Project and environment |

1. Keep the defaults and click **Issue key**. Copy the issued value. Only the operator can assign ownership.
2. Click **Send request** for Document search. The mock records 1,200 input tokens, 80 output tokens and 14 cents. Switch to Summarize and send again. The ledger now shows 52 cents for Alex.
3. Clear Engineer, choose Production and issue a second key. Send a request, then filter the ledger by project, engineer, environment or key ID. Shared keys cannot establish who was at the keyboard.
4. Rotate the second key. Resubmit its old value to observe a rejection. Revoke the replacement to stop further use. Historical rows retain the original key ID.

![Managed gateway after a document search](managed-preview.png)

GitHub Pages runs a browser-only simulation. Reloading clears its fictional keys and calls. Use the local server for real bearer checks and persistent history. Both modes use fixed mock responses and charges. No provider account or external inference is involved.

### Local operator and engineer workflow

Run with Python 3.10+ on macOS or Linux. The gateway uses only the standard library.

~~~sh
python3 gateway.py
~~~

Open [the local console](http://127.0.0.1:8787/managed.html) and enter the operator token printed in the terminal. Issue an internal key and give the engineer only that value through a private channel. The console shows the value in the request field at issuance. The server stores its SHA-256 fingerprint. A lost key requires rotation.

An engineer can invoke the mock from another terminal using Bash and curl.

~~~bash
read -rs -p 'Internal key: ' MB_KEY
printf 'Authorization: Bearer %s\n' "$MB_KEY" | curl -sS -H @- \
  -H 'Content-Type: application/json' \
  -d '{"task":"search"}' http://127.0.0.1:8787/api/invoke
unset MB_KEY
~~~

Reload and unlock the console to see externally submitted calls. The returned invocation ID links the response to a ledger entry.

~~~mermaid
sequenceDiagram
    participant O as Operator
    participant E as Engineer
    participant G as Gateway
    participant D as SQLite registry and ledger
    participant V as Private credential file
    participant P as Mock provider
    O->>G: Issue scoped key
    G->>D: Save fingerprint and ownership
    G-->>O: Internal bearer
    O-->>E: Deliver internal bearer privately
    E->>G: Task and internal bearer
    G->>D: Resolve active key and record pending attempt
    G->>V: Read provider credential
    G->>P: Task and upstream credential
    P-->>G: Reply and metered usage
    G->>D: Record result against key ID
    G-->>E: Reply and invocation ID
~~~

- The loopback server keeps its SQLite ledger and separate operator and mock credentials under ~/.meterbook outside the repository. The directory uses mode 0700 and credential files use 0600. The HTTP server serves an explicit list of public assets.
- Operator-only POST endpoints are /api/issue, /api/rotate, /api/revoke and /api/state. The invocation endpoint accepts an active internal bearer and a task. The registry supplies attribution. Caller-provided ownership fields have no effect.
- Failed provider calls retain an unknown charge. A crash after dispatch can leave a pending row. The recorded total sums successful mock charges only. Mock charges stay separate from provider bills to avoid double counting.
- This single-operator demo assumes a trusted local OS account. A shared deployment would put provider credentials in a managed secret store accessible to the gateway service identity, authenticate operators through SSO and deliver individual keys over TLS. Scope labels describe attribution. Model restrictions and budgets would need explicit policy enforcement.

Run the gateway checks with `python3 -m unittest test_gateway`.

## Rebuild the passive report from source

Requires Python 3.10+ with the standard library and Docker Compose v2 with support for --wait. Run from the repository root.

~~~sh
docker compose up -d --wait
python3 build.py
python3 -m unittest
docker compose stop
~~~

Refresh the page after rebuilding. The negative tests deliberately trigger a duplicate-key error and a billing mismatch in PostgreSQL. The test runner should finish with OK.

## Passive report design

~~~mermaid
flowchart LR
  A[Cloud CSV] --> P[Python adapters]
  B[Direct JSONL] --> P
  C[Usage CSV and owners] --> P
  P --> D[PostgreSQL validation and joins]
  E[Weekly controls] --> D
  D --> S[Versioned snapshots]
  D --> F[Static report]
  F --> G[Browser dashboard]
~~~

- [fixtures.py](fixtures.py) authors the fictional source files. The [weekly controls](exports/controls.json) are fixed regression expectations for this scenario. All amounts and token counts are authored examples. Channel names identify products. The file formats are custom demo contracts.
- [build.py](build.py) normalizes both billing formats, keeps file and line references, and sends a full snapshot to a local database over Docker exec. The database has no external network access.
- [report.sql](report.sql) requires one charge per channel per day for September 1–14, 2025. It checks weekly amounts in integer USD cents, rejects duplicates and orphan usage, and joins nullable usage and ownership. Resource IDs are unique across channels in this fixture and ownership is fixed for the period.
- Each validated input is stored once by content hash. Replaying it produces the same report. Corrections create another snapshot. A failed validation leaves the previous report in place.
- [dashboard.js](dashboard.js) groups the published rows in the browser. Each charge contributes once per breakdown. The local demo uses positive charges and integer totals within JavaScript's safe range.

## Scope

The passive dashboard is a runnable reporting slice for two fixed weeks. It uses local exports and a single writer. Live provider connectors, invoice reconciliation, historical ownership changes, workload quality comparisons and automated waste detection are outside this demo. A shared deployment would need controlled access to raw files and reports. The portable report contains all rows, including those hidden by filters.
