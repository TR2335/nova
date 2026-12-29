# nova-cli

NOVA 客服系统的命令行工具，提供 **CLI** 和 **MCP Server** 双模式，让 AI Agent 能通过命令行或 MCP 协议执行与人类客服相同的操作。

## 快速开始

### 安装

```bash
cd repos/nova-cli
npm install
npm run build
```

或通过根目录 Makefile：

```bash
make install-cli
make build-cli
```

### 登录

```bash
# 登录并保存 token 到 ~/.nova/config.json
nova auth login -s http://localhost:8000/api -u admin@example.com -p yourpassword

# 验证登录
nova auth whoami
```

登录成功后，server 和 token 会自动保存，后续命令无需重复指定。

### 基本用法

```bash
# 查看等待队列
nova conversation list --scope waiting

# 接待访客
nova conversation accept <visitor-id>

# 发送消息
nova chat send --channel <channel-id> --type 251 --message "您好，有什么可以帮您？"

# 查看访客列表
nova visitor list --online --limit 10

# 关闭会话
nova conversation close <visitor-id>
```

## 全局选项

```
-s, --server <url>     API 服务器地址（优先级：CLI 参数 > NOVA_SERVER 环境变量 > 配置文件）
-t, --token <token>    认证 token（优先级：CLI 参数 > NOVA_TOKEN 环境变量 > 配置文件）
-o, --output <format>  输出格式：json（默认）| table | compact
-v, --verbose          详细输出
```

## 命令参考

### auth - 认证

```bash
nova auth login -s <url> -u <user> -p <pass>   # 登录
nova auth logout                                 # 登出
nova auth whoami                                 # 当前用户信息
```

### conversation - 会话管理

```bash
nova conversation list [--scope mine|waiting|all] [--limit N] [--offset N]
nova conversation accept <visitor-id>
nova conversation transfer <visitor-id> --to <staff-id> [--reason <text>]
nova conversation close <visitor-id>
nova conversation waiting-count
```

别名：`nova conv`

### chat - 消息

```bash
nova chat send --channel <id> --type <N> --message <text>
nova chat agent --message <text> --agent <id>
nova chat clear-memory --channel <id> --type <N>
```

### visitor - 访客管理

```bash
nova visitor list [--online] [--search <q>] [--tag <id>] [--platform <id>] [--limit N]
nova visitor get <id>
nova visitor update <id> [--name <n>] [--email <e>] [--phone <p>] [--company <c>] [--note <text>]
nova visitor enable-ai <id>
nova visitor disable-ai <id>
```

### agent - AI Agent

```bash
nova agent list [--limit N] [--offset N]
nova agent get <id>
nova agent create --name <n> --model <m> [--instructions <text>] [--provider-id <id>]
nova agent update <id> [--name <n>] [--model <m>] [--instructions <text>]
nova agent delete <id>
```

### provider - AI 模型供应商

```bash
nova provider list
nova provider create --name <n> --provider <type> --api-key <key> [--api-base <url>]
nova provider test <id>
nova provider enable <id>
nova provider disable <id>
```

### knowledge - 知识库

```bash
nova knowledge list [--limit N] [--offset N]
nova knowledge get <id>
nova knowledge create --name <n> [--description <d>]
nova knowledge search <collection-id> --query <text> [--limit N]
nova knowledge upload <collection-id> <file-path>
nova knowledge delete <id>
```

别名：`nova kb`

### workflow - 工作流

```bash
nova workflow list [--limit N]
nova workflow get <id>
nova workflow execute <id> [--input <json>]
nova workflow validate <id>
```

别名：`nova wf`

### staff - 客服人员

```bash
nova staff list [--role <r>] [--status <s>] [--limit N]
nova staff get <id>
nova staff pause [<id>]       # 无 id 时暂停自己
nova staff resume [<id>]      # 无 id 时恢复自己
```

### platform / tag / system

```bash
nova platform list
nova platform get <id>

nova tag list [--category <cat>]
nova tag create --name <n> [--category <cat>] [--color <hex>]
nova tag delete <id>

nova system info
```

## 输出格式

```bash
# JSON（默认，AI Agent 友好）
nova visitor list -o json

# 表格（人类调试用）
nova staff list -o table

# 紧凑单行（快速浏览）
nova conversation list --scope waiting -o compact
```

## 环境变量

| 变量 | 说明 |
|------|------|
| `NOVA_SERVER` | API 服务器地址 |
| `NOVA_TOKEN` | 认证 token |
| `NOVA_OUTPUT` | 默认输出格式 |

配置优先级：CLI 参数 > 环境变量 > `~/.nova/config.json`

## MCP Server 模式

nova-cli 内置 MCP Server，可让 Claude Code、Cursor 等 AI 工具直接调用客服系统 API。

### 启动

```bash
nova mcp serve
```

### Claude Code 配置

在项目的 `.mcp.json` 中添加：

```json
{
  "mcpServers": {
    "nova": {
      "command": "node",
      "args": ["/path/to/repos/nova-cli/bin/nova.js", "mcp", "serve"]
    }
  }
}
```

### 可用 Tools（40+）

| Tool | 说明 |
|------|------|
| `nova_auth_login` | 登录 |
| `nova_auth_whoami` | 当前用户 |
| `nova_conversation_list` | 会话列表 |
| `nova_conversation_accept` | 接待访客 |
| `nova_conversation_transfer` | 转接 |
| `nova_conversation_close` | 关闭会话 |
| `nova_conversation_waiting_count` | 等待数量 |
| `nova_chat_send` | 发送消息 |
| `nova_chat_agent` | 与 AI Agent 对话 |
| `nova_chat_clear_memory` | 清除 AI 记忆 |
| `nova_visitor_list` | 访客列表 |
| `nova_visitor_get` | 访客详情 |
| `nova_visitor_update` | 更新访客 |
| `nova_visitor_enable_ai` | 开启 AI |
| `nova_visitor_disable_ai` | 关闭 AI |
| `nova_agent_list` | Agent 列表 |
| `nova_agent_get` | Agent 详情 |
| `nova_agent_create` | 创建 Agent |
| `nova_agent_update` | 更新 Agent |
| `nova_agent_delete` | 删除 Agent |
| `nova_provider_list` | 供应商列表 |
| `nova_provider_create` | 创建供应商 |
| `nova_provider_test` | 测试连接 |
| `nova_provider_enable` | 启用供应商 |
| `nova_provider_disable` | 禁用供应商 |
| `nova_knowledge_list` | 知识库列表 |
| `nova_knowledge_get` | 知识库详情 |
| `nova_knowledge_create` | 创建知识库 |
| `nova_knowledge_search` | 知识库搜索 |
| `nova_knowledge_delete` | 删除知识库 |
| `nova_workflow_list` | 工作流列表 |
| `nova_workflow_get` | 工作流详情 |
| `nova_workflow_execute` | 执行工作流 |
| `nova_workflow_validate` | 验证工作流 |
| `nova_staff_list` | 人员列表 |
| `nova_staff_get` | 人员详情 |
| `nova_staff_pause` | 暂停接待 |
| `nova_staff_resume` | 恢复接待 |
| `nova_platform_list` | 平台列表 |
| `nova_platform_get` | 平台详情 |
| `nova_tag_list` | 标签列表 |
| `nova_tag_create` | 创建标签 |
| `nova_tag_delete` | 删除标签 |
| `nova_system_info` | 系统信息 |

## 典型工作流示例

### AI Agent 自动接待

```bash
# 1. 检查等待队列
nova conv waiting-count

# 2. 查看等待中的访客
nova conv list --scope waiting

# 3. 接待第一个访客
nova conv accept <visitor-id>

# 4. 查看访客信息
nova visitor get <visitor-id>

# 5. 发送欢迎消息
nova chat send --channel <channel-id> --type 251 --message "您好！请问有什么可以帮您？"

# 6. 需要时转接人工
nova conv transfer <visitor-id> --to <staff-id> --reason "客户要求人工服务"
```

### 管理 AI Agent 配置

```bash
# 查看所有 Agent
nova agent list

# 创建新 Agent
nova agent create --name "售后客服" --model "openai:gpt-4" \
  --instructions "你是一个专业的售后客服，负责处理退换货和投诉问题"

# 更新 Agent 指令
nova agent update <id> --instructions "新的指令内容"
```

### 知识库管理

```bash
# 创建知识库
nova kb create --name "产品文档" --description "所有产品的使用手册"

# 上传文档
nova kb upload <collection-id> ./docs/user-guide.pdf

# 搜索知识库
nova kb search <collection-id> --query "如何退货"
```

## 开发

```bash
# 安装依赖
npm install

# 开发模式（监听文件变化自动重新构建）
npm run dev

# 构建
npm run build

# 直接运行（开发时）
node bin/nova.js --help
```

## 项目结构

```
src/
├── index.ts            # CLI 入口（Commander）
├── client.ts           # HTTP API 客户端（fetch + auth + SSE）
├── config.ts           # 配置管理（~/.nova/config.json）
├── output.ts           # 输出格式化（json/table/compact）
├── commands/
│   ├── auth.ts         # 认证
│   ├── conversation.ts # 会话
│   ├── chat.ts         # 消息
│   ├── visitor.ts      # 访客
│   ├── agent.ts        # AI Agent
│   ├── provider.ts     # AI 供应商
│   ├── knowledge.ts    # 知识库
│   ├── workflow.ts     # 工作流
│   ├── staff.ts        # 客服人员
│   ├── platform.ts     # 平台
│   ├── tag.ts          # 标签
│   └── system.ts       # 系统
└── mcp/
    └── server.ts       # MCP Server（stdio）
```
