---
name: local-services
description: Start, stop, and check local development services with intelligent minimum-set management. Trigger when services need to be running for functional verification or manual testing — starts the minimum required set (infrastructure + nova-api + nova-ai) by default, with optional extras auto-detected from git diff or specified manually. Includes status checking and graceful shutdown.
---

# local-services

## Purpose
Start, stop, and check local development services. Knows the minimum required set and can auto-detect additional services needed based on code changes.

## Trigger
- Before running functional verification (services must be running)
- When starting a development session
- When agent needs to test API changes at runtime

## Minimum Services
The core platform requires only 3 things to be functional:
1. **Infrastructure** — PostgreSQL, Redis, WuKongIM (`make infra-up`)
2. **nova-api** — Core API gateway (port 8000)
3. **nova-ai** — LLM / Agent runtime (port 8081)

All other services are optional and can be added based on what you're working on.

## Service Map

| Service | Make target | Port | When needed |
|---------|------------|------|-------------|
| Infrastructure | `make infra-up` | 5432/6379/5001 | Always |
| nova-api | `make dev-api` | 8000 | Always |
| nova-ai | `make dev-ai` | 8081 | Always |
| nova-rag | `make dev-rag` | 18082 | Knowledge base / RAG changes |
| nova-platform | `make dev-platform` | 8003 | Channel integration changes |
| nova-workflow | `make dev-workflow` | 8004 | Workflow engine changes |
| nova-plugin-runtime | `make dev-plugin` | 8090 | Plugin / MCP tool changes |
| nova-device-control | `make dev-device` | 8085 | Device management changes |
| nova-web | `make dev-web` | 5173 | Admin frontend changes |
| nova-widget-js | `make dev-widget` | 5174 | Visitor widget changes |
| RAG worker | `make dev-rag-worker` | — | Document processing tasks |
| Workflow worker | `make dev-wf-worker` | — | Workflow execution tasks |

## Usage
```bash
# Start minimum services (infra + api + ai)
bash .skills/local-services/scripts/start.sh

# Start minimum + specific extras
bash .skills/local-services/scripts/start.sh rag web

# Start minimum + auto-detect extras from git diff
bash .skills/local-services/scripts/start.sh --auto

# Start everything
bash .skills/local-services/scripts/start.sh --all

# Check what's running
bash .skills/local-services/scripts/status.sh

# Stop all services
bash .skills/local-services/scripts/stop.sh
```
