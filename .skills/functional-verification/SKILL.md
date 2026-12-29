---
name: functional-verification
description: Use nova-cli (staff) and nova-widget-cli (visitor) to verify API and service changes at runtime, beyond static lint/build checks. Trigger after modifying backend API endpoints, service logic, chat flow, agent config, knowledge/RAG, workflow, or platform integration — requires local services to be running. Auto-detects changed services from git diff and runs the corresponding CLI smoke tests (system info, CRUD listing, chat e2e).
---

# functional-verification

## Purpose
Use nova-cli (staff) and nova-widget-cli (visitor) to verify API/service changes at runtime — beyond static lint/build checks.

## Trigger
After modifying backend API endpoints, service logic, chat flow, agent config, knowledge/RAG, workflow, or platform integration — when local services are running.

## Prerequisites
- Local services must be running (`make dev-all` or individual `make dev-*`)
- nova-cli configured (`~/.nova/config.json` with server + token, via `nova auth login`)
- nova-widget-cli configured (`~/.nova-widget/config.json`, via `nova-widget init`)

## What it does
1. Checks CLI build status and config availability
2. Verifies server reachability
3. Based on `git diff`, maps changed services to verification commands:

| Changed Service | Verification |
|----------------|-------------|
| nova-api | `nova system info`, `nova auth whoami`, `nova conversation list --limit 1` |
| nova-ai | `nova chat team --message "ping"`, `nova agent list --limit 1` |
| nova-rag | `nova knowledge list --limit 1` |
| nova-workflow | `nova workflow list --limit 1` |
| nova-platform | `nova platform list` |
| nova-api + visitor flow | `nova-widget platform info`, `nova-widget chat send --message "ping" --no-stream` |

4. Outputs pass/fail per check

## Usage
```bash
# Auto-detect from git diff
bash .skills/functional-verification/scripts/verify.sh

# Target specific service
bash .skills/functional-verification/scripts/verify.sh nova-api

# Full smoke test (all checks)
bash .skills/functional-verification/scripts/verify.sh --all
```

## Manual verification commands

### Staff-side (nova-cli)
```bash
NOVA_CLI="node repos/nova-cli/dist/index.js"

# System health
$NOVA_CLI system info
$NOVA_CLI auth whoami

# Chat e2e (sends to AI, gets response)
$NOVA_CLI chat team --message "say ok"

# CRUD verification
$NOVA_CLI agent list
$NOVA_CLI provider list
$NOVA_CLI knowledge list
$NOVA_CLI workflow list
$NOVA_CLI conversation list --limit 1
$NOVA_CLI visitor list --limit 1
$NOVA_CLI platform list
$NOVA_CLI staff list
```

### Visitor-side (nova-widget-cli)
```bash
WIDGET_CLI="node repos/nova-widget-cli/dist/index.js"

# Platform & channel
$WIDGET_CLI platform info
$WIDGET_CLI channel info

# Chat e2e (visitor sends, AI responds via SSE)
$WIDGET_CLI chat send --message "say ok" --no-stream

# History
$WIDGET_CLI chat history --limit 3
```
