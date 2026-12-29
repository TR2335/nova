# nova-cli Command Reference

> **IMPORTANT**: This document must stay in sync with the source code.
> When adding, removing, or modifying any CLI command or MCP tool,
> update the corresponding section below.

## Global Options

| Flag | Description |
|------|-------------|
| `-s, --server <url>` | API server URL |
| `-t, --token <token>` | Auth token |
| `-o, --output <format>` | Output format: `json` (default), `table`, `compact` |
| `-v, --verbose` | Verbose output |

---

## CLI Commands

### auth

Source: `src/commands/auth.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova auth login` | Login and save token | `-u, --user <username>` (required), `-p, --pass <password>` (required) |
| `nova auth logout` | Clear saved token | — |
| `nova auth whoami` | Show current login info | — |

### conversation (alias: `conv`)

Source: `src/commands/conversation.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova conversation list` | List conversations | `--scope <mine\|waiting\|all>` (default: mine), `--limit <n>`, `--offset <n>`, `--msg-count <n>` |
| `nova conversation accept <visitor-id>` | Accept a visitor from waiting queue | `visitor-id` (required) |
| `nova conversation transfer <visitor-id>` | Transfer visitor to another staff | `visitor-id` (required), `--to <staff-id>` (required), `--reason <text>` |
| `nova conversation close <visitor-id>` | Close a visitor session | `visitor-id` (required) |
| `nova conversation waiting-count` | Get waiting queue count | — |

### chat

Source: `src/commands/chat.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova chat send` | Send message via WuKongIM WebSocket | `--channel <id>` (required), `--type <n>` (required), `--message <text>` (required) |
| `nova chat agent` | Chat with AI agent | `--message <text>` (required), `--agent <id>` (required) |
| `nova chat clear-memory` | Clear AI memory for a channel | `--channel <id>` (required), `--type <n>` (required) |
| `nova chat listen` | Listen for incoming messages (JSONL) | `--channel <id>`, `--events` |

### visitor

Source: `src/commands/visitor.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova visitor list` | List visitors | `--online`, `--search <q>`, `--tag <id>` (repeatable), `--platform <id>`, `--limit <n>`, `--offset <n>` |
| `nova visitor get <id>` | Get visitor details | `id` (required) |
| `nova visitor update <id>` | Update visitor attributes | `id` (required), `--name`, `--email`, `--phone`, `--company`, `--note` |
| `nova visitor enable-ai <id>` | Enable AI for visitor | `id` (required) |
| `nova visitor disable-ai <id>` | Disable AI for visitor | `id` (required) |

### agent

Source: `src/commands/agent.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova agent list` | List AI agents | `--limit <n>`, `--offset <n>` |
| `nova agent get <id>` | Get agent details | `id` (required) |
| `nova agent create` | Create a new AI agent | `--name <n>` (required), `--model <m>` (required), `--instructions <text>`, `--provider-id <id>` |
| `nova agent update <id>` | Update an AI agent | `id` (required), `--name`, `--model`, `--instructions` |
| `nova agent delete <id>` | Delete an AI agent | `id` (required) |

### provider

Source: `src/commands/provider.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova provider list` | List AI providers | — |
| `nova provider create` | Create a new AI provider | `--name <n>` (required), `--provider <type>` (required), `--api-key <key>` (required), `--api-base <url>` |
| `nova provider test <id>` | Test provider connection | `id` (required) |
| `nova provider enable <id>` | Enable a provider | `id` (required) |
| `nova provider disable <id>` | Disable a provider | `id` (required) |

### knowledge (alias: `kb`)

Source: `src/commands/knowledge.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova knowledge list` | List knowledge collections | `--limit <n>`, `--offset <n>` |
| `nova knowledge get <id>` | Get collection details | `id` (required) |
| `nova knowledge create` | Create a collection | `--name <n>` (required), `--description <d>` |
| `nova knowledge search <collection-id>` | Search documents | `collection-id` (required), `--query <text>` (required), `--limit <n>` |
| `nova knowledge upload <collection-id> <file>` | Upload a file | `collection-id` (required), `file` (required) |
| `nova knowledge delete <id>` | Delete a collection | `id` (required) |

### workflow (alias: `wf`)

Source: `src/commands/workflow.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova workflow list` | List workflows | `--limit <n>`, `--offset <n>` |
| `nova workflow get <id>` | Get workflow details | `id` (required) |
| `nova workflow execute <id>` | Execute a workflow | `id` (required), `--input <json>` |
| `nova workflow validate <id>` | Validate a workflow | `id` (required) |

### staff

Source: `src/commands/staff.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova staff list` | List staff members | `--role <r>`, `--status <s>`, `--limit <n>`, `--offset <n>` |
| `nova staff get <id>` | Get staff details | `id` (required) |
| `nova staff pause [id]` | Pause service (self if no ID) | `id` (optional) |
| `nova staff resume [id]` | Resume service (self if no ID) | `id` (optional) |

### platform

Source: `src/commands/platform.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova platform list` | List platforms | — |
| `nova platform get <id>` | Get platform details | `id` (required) |

### tag

Source: `src/commands/tag.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova tag list` | List tags | `--category <cat>` |
| `nova tag create` | Create a tag | `--name <n>` (required), `--category <cat>`, `--color <hex>` |
| `nova tag delete <id>` | Delete a tag | `id` (required) |

### system

Source: `src/commands/system.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova system info` | Get system information | — |

### mcp

Source: `src/index.ts`, `src/mcp/server.ts`

| Command | Description | Options / Arguments |
|---------|-------------|---------------------|
| `nova mcp serve` | Start MCP Server (stdio) | — |

---

## MCP Tools

Source: `src/mcp/server.ts`

Each tool is named `nova_<resource>_<action>` and maps to the corresponding CLI command.

| MCP Tool | Description | Parameters |
|----------|-------------|------------|
| `nova_auth_login` | Login to NOVA and save token | `server` (string), `username` (string), `password` (string) |
| `nova_auth_logout` | Clear saved auth token | — |
| `nova_auth_whoami` | Get current logged-in user info | — |
| `nova_conversation_list` | List conversations | `scope` (mine/waiting/all), `limit`, `offset`, `msg_count` |
| `nova_conversation_accept` | Accept visitor from waiting queue | `visitor_id` (string) |
| `nova_conversation_transfer` | Transfer visitor to another staff | `visitor_id`, `target_staff_id`, `reason?` |
| `nova_conversation_close` | Close a visitor session | `visitor_id` (string) |
| `nova_conversation_waiting_count` | Get waiting queue count | — |
| `nova_chat_send` | Send message via WuKongIM WebSocket | `channel_id`, `channel_type` (number), `message` |
| `nova_chat_send_platform` | Send message via HTTP API (non-website) | `channel_id`, `channel_type` (number), `message` |
| `nova_chat_agent` | Chat with AI agent | `message`, `agent_id` |
| `nova_chat_clear_memory` | Clear AI memory for a channel | `channel_id`, `channel_type` (number) |
| `nova_visitor_list` | List visitors with filtering | `is_online?`, `search?`, `tag_ids?`, `platform_id?`, `limit`, `offset` |
| `nova_visitor_get` | Get visitor details | `id` (string) |
| `nova_visitor_update` | Update visitor attributes | `id`, `name?`, `email?`, `phone_number?`, `company?`, `note?` |
| `nova_visitor_enable_ai` | Enable AI for a visitor | `id` (string) |
| `nova_visitor_disable_ai` | Disable AI for a visitor | `id` (string) |
| `nova_agent_list` | List AI agents | `limit`, `offset` |
| `nova_agent_get` | Get AI agent details | `id` (string) |
| `nova_agent_create` | Create a new AI agent | `name`, `model`, `instruction?`, `ai_provider_id?` |
| `nova_agent_update` | Update an AI agent | `id`, `name?`, `model?`, `instruction?` |
| `nova_agent_delete` | Delete an AI agent | `id` (string) |
| `nova_provider_list` | List AI providers | — |
| `nova_provider_create` | Create a new AI provider | `name`, `provider_type`, `api_key`, `api_base?` |
| `nova_provider_test` | Test provider connection | `id` (string) |
| `nova_provider_enable` | Enable a provider | `id` (string) |
| `nova_provider_disable` | Disable a provider | `id` (string) |
| `nova_knowledge_list` | List knowledge collections | `limit`, `offset` |
| `nova_knowledge_get` | Get collection details | `id` (string) |
| `nova_knowledge_create` | Create a knowledge collection | `display_name`, `description?` |
| `nova_knowledge_search` | Search documents in collection | `collection_id`, `query`, `limit?` |
| `nova_knowledge_delete` | Delete a knowledge collection | `id` (string) |
| `nova_workflow_list` | List workflows | `limit`, `offset` |
| `nova_workflow_get` | Get workflow details | `id` (string) |
| `nova_workflow_execute` | Execute a workflow | `id`, `input?` (object) |
| `nova_workflow_validate` | Validate a workflow | `id` (string) |
| `nova_staff_list` | List staff members | `role?`, `status?`, `limit`, `offset` |
| `nova_staff_get` | Get staff member details | `id` (string) |
| `nova_staff_pause` | Pause service (self if no ID) | `id?` (string) |
| `nova_staff_resume` | Resume service (self if no ID) | `id?` (string) |
| `nova_platform_list` | List platforms | — |
| `nova_platform_get` | Get platform details | `id` (string) |
| `nova_tag_list` | List tags | `category?` |
| `nova_tag_create` | Create a tag | `name`, `category?`, `color?` |
| `nova_tag_delete` | Delete a tag | `id` (string) |
| `nova_system_info` | Get system information | — |

### CLI-only Commands (no MCP tool)

| Command | Reason |
|---------|--------|
| `nova chat listen` | Long-running process, not suitable for MCP request/response |
| `nova knowledge upload` | Requires local file path, not suitable for MCP |
| `nova mcp serve` | Starts the MCP server itself |
