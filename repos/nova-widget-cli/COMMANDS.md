# nova-widget CLI Commands

## Global Options

```
-s, --server <url>     API server URL
-k, --api-key <key>    Platform API Key
-o, --output <format>  Output format: json (default) | table | compact
-v, --verbose          Verbose output
```

## Commands

### init

Register as a visitor and save configuration.

```bash
nova-widget init --api-key <key> --server <url> [--name <n>] [--email <e>] [--phone <p>]
```

### chat send

Send a message and get AI response (SSE streaming by default).

```bash
nova-widget chat send --message "Hello"
nova-widget chat send --message "Hello" --no-stream    # JSON response
```

### chat send-ws

Send a message via WuKongIM WebSocket (raw IM, no AI reply).

```bash
nova-widget chat send-ws --message "Hello"
```

### chat listen

Listen for incoming messages via WuKongIM WebSocket (JSONL output).

```bash
nova-widget chat listen
nova-widget chat listen --events    # Include custom events
```

### chat history

Get message history.

```bash
nova-widget chat history
nova-widget chat history --limit 50 --start-seq 100
```

### chat upload

Upload a file to the chat.

```bash
nova-widget chat upload /path/to/file.pdf
```

### platform info

Get platform information.

```bash
nova-widget platform info
```

### channel info

Get channel information.

```bash
nova-widget channel info
nova-widget channel info --channel-id <id> --channel-type 251
```

### activity record

Record a visitor activity.

```bash
nova-widget activity record --type page_view --title "Visited pricing page"
nova-widget activity record --type custom_event --title "Clicked CTA" --description "Hero section"
```

### whoami

Show current visitor configuration.

```bash
nova-widget whoami
```

### reset

Clear saved configuration.

```bash
nova-widget reset
```

### mcp serve

Start MCP Server (stdio transport).

```bash
nova-widget mcp serve
```

## MCP Tools

| Tool | Description |
|------|-------------|
| `nova_widget_init` | Register as visitor |
| `nova_widget_chat_send` | Send message + get AI response |
| `nova_widget_chat_send_ws` | Send via WebSocket (raw IM) |
| `nova_widget_chat_history` | Get message history |
| `nova_widget_chat_upload` | Upload a file |
| `nova_widget_platform_info` | Get platform info |
| `nova_widget_channel_info` | Get channel info |
| `nova_widget_activity_record` | Record visitor activity |
| `nova_widget_whoami` | Show current config |
| `nova_widget_reset` | Clear config |

## Environment Variables

| Variable | Description |
|----------|-------------|
| `NOVA_WIDGET_SERVER` | API server URL |
| `NOVA_WIDGET_API_KEY` | Platform API Key |
| `NOVA_WIDGET_OUTPUT` | Default output format |
| `NOVA_DEBUG` | Enable debug logging |

## Configuration

Config is stored at `~/.nova-widget/config.json` after running `init`:

```json
{
  "server": "http://localhost:8000/api",
  "api_key": "pk_...",
  "visitor_id": "...",
  "platform_open_id": "...",
  "channel_id": "...",
  "channel_type": 251,
  "im_token": "...",
  "platform_id": "..."
}
```
