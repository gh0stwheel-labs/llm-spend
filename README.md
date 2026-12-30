# Meterbook — LLM spend analytics

A platform team gets six AI bills. Finance wants to know what changed this week, which team owns the increase, and how much spend still lacks an owner. Meterbook answers those questions from batch exports without putting a proxy in the inference path.

**[Explore the live dashboard](https://gh0stwheel-labs.github.io/llm-spend/)** or open [index.html](index.html) locally after cloning. The checked-in report works offline. Filter by team, switch between channels and models, or click a row name to trace a charge back to its file and line.

![Dashboard showing weekly AI charges and the largest change](preview.png)

## Follow the increase

In this fictional scenario, weekly charges rose from **$498.25 to $683.80**. Bedrock accounts for **$145.10** of the **$185.55** increase. Select Search and open Bedrock to inspect each daily charge. Input token volume also rose. Establishing the cause would require additional evidence such as output usage, cache counters and applicable rates.

Select Unallocated to see **$49.30** in current-week charges for a shared resource. There is no verified owner or token feed for that resource. The money remains in the total and the token count is marked unknown.

## Rebuild from source

Requires Python 3.10+ with the standard library and Docker Compose v2 with support for --wait. Run from the repository root.

~~~sh
docker compose up -d --wait
python3 build.py
python3 -m unittest
docker compose stop
~~~

Refresh the page after rebuilding. The negative tests deliberately trigger a duplicate-key error and a billing mismatch in PostgreSQL. The test runner should finish with OK.

## Design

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

This is a runnable reporting slice for two fixed weeks. It uses local exports and a single writer. Live provider connectors, invoice reconciliation, historical ownership changes, workload quality comparisons and automated waste detection are outside this demo. A shared deployment would need controlled access to raw files and reports. The portable report contains all rows, including those hidden by filters.
