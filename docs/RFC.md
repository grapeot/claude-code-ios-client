# Claude Code iOS Client RFC

## 概述

本文档分析将 opencode_ios_client 平行迁移到 Claude Code native iOS client 的技术可行性、挑战和实施方案。

**核心问题**：能否使用 Claude Agent SDK（Python）构建一个 Claude Code 的 iOS 客户端？

**简短答案**：技术上可行，但需要架构调整。Claude Agent SDK 无法直接在 iOS 上运行，需要一个中间代理层。

---

## 1. 现有架构分析

### 1.1 opencode_ios_client 架构

```
┌─────────────────────┐
│   iOS App (Swift)   │
│  SwiftUI + MVVM     │
└──────────┬──────────┘
           │ HTTP REST + SSE
           ▼
┌─────────────────────┐
│  OpenCode Server    │
│  (Mac/Linux host)   │
│  Go/Python backend  │
└──────────┬──────────┘
           │ subprocess
           ▼
┌─────────────────────┐
│   OpenCode CLI      │
│   (Local agent)     │
└─────────────────────┘
```

**核心功能清单**：

| 功能 | 实现方式 | 复杂度 |
|------|----------|--------|
| Session 管理 | REST API (`/session`) | 低 |
| 消息流式显示 | SSE (`/global/event`) + Polling | 中 |
| 权限交互 (Permission) | SSE `permission.asked` + REST approve | 中 |
| 文件浏览 | REST API (`/file`, `/file/content`) | 低 |
| Diff 查看 | REST API (`/session/:id/diff`) | 低 |
| Todo 列表 | SSE `todo.updated` + REST API | 低 |
| 语音输入 | AI Builder API (Whisper) | 中 |
| 多模型切换 | 固定 presets + per-session 存储 | 低 |
| Context Usage 显示 | Provider config + token tracking | 中 |

### 1.2 Claude Agent SDK 架构

```
┌─────────────────────────────────────────┐
│         Python Application              │
│  ┌─────────────────────────────────┐    │
│  │      ClaudeSDKClient            │    │
│  │  - query() / receive_messages() │    │
│  │  - interrupt()                  │    │
│  │  - set_permission_mode()        │    │
│  └──────────────┬──────────────────┘    │
│                 │ stdin/stdout JSON     │
│  ┌──────────────▼──────────────────┐    │
│  │  SubprocessCLITransport         │    │
│  │  (anyio subprocess)             │    │
│  └──────────────┬──────────────────┘    │
└─────────────────│───────────────────────┘
                  │
                  ▼
         ┌────────────────┐
         │ Claude Code CLI│
         │ (claude binary)│
         └────────────────┘
```

**关键 API**：

```python
# ClaudeSDKClient 核心方法
async def connect(self, prompt) -> None
async def query(self, prompt, session_id) -> None
async def receive_messages() -> AsyncIterator[Message]
async def interrupt() -> None
async def set_permission_mode(self, mode: str) -> None
async def set_model(self, model: str) -> None
async def disconnect() -> None
```

**消息类型**：
- `UserMessage` - 用户输入
- `AssistantMessage` - Claude 回复（含 TextBlock/ToolUseBlock/ThinkingBlock）
- `SystemMessage` - 系统消息
- `ResultMessage` - 完成信号（含 cost、usage）
- `StreamEvent` - 流式更新

---

## 2. 技术挑战与 Blocking Issues

### 2.1 **核心 Blocking Issue：iOS 无法运行 Claude Agent SDK**

| 问题 | 原因 | 影响 |
|------|------|------|
| SDK 是 Python | iOS 不支持 CPython 运行时 | 无法直接使用 SDK |
| SDK 依赖 subprocess | iOS 沙盒禁止 fork/exec | 无法启动 Claude CLI |
| Claude CLI 是 x86/ARM 二进制 | iOS 不允许执行外部二进制 | 无法运行 agent |

**结论**：Claude Agent SDK 必须运行在服务器端，iOS 客户端只能作为远程控制终端。

### 2.2 需要的架构变更

```
┌─────────────────────┐
│   iOS App (Swift)   │  ◄── 几乎可以复用 opencode_ios_client
│  SwiftUI + MVVM     │
└──────────┬──────────┘
           │ HTTP REST + SSE / WebSocket
           ▼
┌─────────────────────────────────────────────┐
│        Claude Code Proxy Server (NEW)       │
│  ┌───────────────────────────────────────┐  │
│  │  FastAPI / Express / Go HTTP Server   │  │
│  │  - REST API (session, message, etc.)  │  │
│  │  - SSE / WebSocket for streaming      │  │
│  └───────────────────┬───────────────────┘  │
│                      │ Claude Agent SDK     │
│  ┌───────────────────▼───────────────────┐  │
│  │        ClaudeSDKClient Pool           │  │
│  │  - Session → Client mapping           │  │
│  │  - Connection lifecycle management    │  │
│  └───────────────────────────────────────┘  │
└─────────────────────────────────────────────┘
```

### 2.3 次要挑战

| 挑战 | 难度 | 解决方案 |
|------|------|----------|
| Session 持久化 | 中 | Redis / SQLite / 内存 + 定期 snapshot |
| 多用户隔离 | 中 | Per-user client pool + tenant ID |
| 断线重连 | 中 | Session ID 持久化 + resume 机制 |
| 权限交互实时性 | 中 | WebSocket 推送 + 队列 |
| 并发 client 管理 | 高 | 需要 session → client 映射 + 超时清理 |

---

## 3. 功能映射分析

### 3.1 功能对照表

| opencode_ios_client 功能 | Claude Agent SDK 对应 | 迁移难度 | 备注 |
|--------------------------|------------------------|----------|------|
| Session CRUD | `resume` + `fork_session` 选项 | **中** | SDK 无显式 session list API，需自行管理 |
| 发送消息 | `client.query()` | **低** | 直接映射 |
| 流式接收 | `receive_messages()` | **低** | 直接映射 |
| 打断 | `client.interrupt()` | **低** | 直接映射 |
| 权限请求 | `can_use_tool` callback / hooks | **高** | 需要双向通信机制 |
| 文件浏览 | SDK 无内置 | **高** | 需要自己实现 file server |
| Diff 查看 | SDK 无内置 | **高** | 需要自己实现 diff 追踪 |
| Todo 列表 | SDK 无内置 | **高** | 需要解析消息或使用 hooks |
| 语音输入 | 无关 | **低** | 可复用现有 AI Builder 方案 |
| 模型切换 | `set_model()` | **低** | 直接映射 |

### 3.2 功能 Gap 分析

**Claude Agent SDK 缺失但 opencode_ios_client 需要的功能**：

1. **Session 列表管理**
   - SDK 只有 `resume` 和 `fork_session`，没有 session list
   - 需要自己维护 session 元数据存储

2. **文件系统操作**
   - SDK 没有 `/file`、`/file/content` API
   - 需要自己实现文件浏览服务（可基于 `cwd` 目录）

3. **Diff 追踪**
   - SDK 没有 diff API
   - 可通过 `PostToolUse` hook 捕获 Edit/Write 操作来追踪

4. **Todo 追踪**
   - 可通过解析 `AssistantMessage` 中的 `ToolUseBlock`（`todowrite` 工具）来提取
   - 或使用 hooks 来捕获

5. **Permission 交互**
   - SDK 支持 `can_use_tool` callback，但是是同步/本地回调
   - 需要设计远程 permission 请求/响应机制

---

## 4. 推荐架构方案

### 4.1 整体架构

```
┌──────────────────────────────────────────────────────────────────┐
│                           iOS Client                              │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌────────────┐     │
│  │ ChatView   │ │ FilesView  │ │ DiffView   │ │ Settings   │     │
│  └─────┬──────┘ └─────┬──────┘ └─────┬──────┘ └─────┬──────┘     │
│        └──────────────┴──────────────┴──────────────┘            │
│                              │                                    │
│                    ┌─────────▼─────────┐                         │
│                    │    APIClient      │                         │
│                    │  (REST + SSE)     │                         │
│                    └─────────┬─────────┘                         │
└──────────────────────────────│───────────────────────────────────┘
                               │ HTTPS
┌──────────────────────────────│───────────────────────────────────┐
│                     ▼                                            │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │              Claude Code Proxy Server                     │    │
│  │  ┌────────────────────────────────────────────────────┐  │    │
│  │  │                    REST API                        │  │    │
│  │  │  POST /session         → create session            │  │    │
│  │  │  GET  /session         → list sessions             │  │    │
│  │  │  GET  /session/:id     → get session               │  │    │
│  │  │  POST /session/:id/msg → send message              │  │    │
│  │  │  POST /session/:id/abort → interrupt               │  │    │
│  │  │  GET  /session/:id/diff → get diffs                │  │    │
│  │  │  GET  /file            → list files                │  │    │
│  │  │  GET  /file/content    → get file content          │  │    │
│  │  │  POST /permission/:id  → approve permission        │  │    │
│  │  └────────────────────────────────────────────────────┘  │    │
│  │                          │                                │    │
│  │  ┌───────────────────────▼───────────────────────────┐   │    │
│  │  │              SSE / WebSocket                       │   │    │
│  │  │  /events → message.updated, permission.asked,     │   │    │
│  │  │            todo.updated, file.changed             │   │    │
│  │  └───────────────────────────────────────────────────┘   │    │
│  │                          │                                │    │
│  │  ┌───────────────────────▼───────────────────────────┐   │    │
│  │  │            Session Manager                         │   │    │
│  │  │  - ClaudeSDKClient pool                           │   │    │
│  │  │  - Session metadata storage (SQLite/Redis)        │   │    │
│  │  │  - File change tracker (via hooks)                │   │    │
│  │  │  - Permission queue (async waiting)               │   │    │
│  │  └───────────────────────────────────────────────────┘   │    │
│  │                          │                                │    │
│  │  ┌───────────────────────▼───────────────────────────┐   │    │
│  │  │            Claude Agent SDK                        │   │    │
│  │  │  ClaudeSDKClient per active session               │   │    │
│  │  └───────────────────────────────────────────────────┘   │    │
│  └──────────────────────────────────────────────────────────┘    │
│                              │                                    │
│              ┌───────────────▼───────────────┐                    │
│              │      Claude Code CLI          │                    │
│              │    (bundled with SDK)         │                    │
│              └───────────────────────────────┘                    │
└──────────────────────────────────────────────────────────────────┘
```

### 4.2 Proxy Server 核心组件

#### 4.2.1 Session Manager

```python
class SessionManager:
    def __init__(self):
        self.clients: dict[str, ClaudeSDKClient] = {}
        self.sessions: dict[str, SessionMeta] = {}
        self.permission_queue: dict[str, asyncio.Queue] = {}
        self.file_tracker = FileChangeTracker()
    
    async def create_session(self, cwd: str) -> Session:
        session_id = str(uuid.uuid4())
        client = ClaudeSDKClient(options=ClaudeAgentOptions(
            cwd=cwd,
            can_use_tool=self._permission_callback,
            hooks={
                "PostToolUse": [HookMatcher(matcher="Edit|Write", hooks=[self._track_files])]
            }
        ))
        await client.connect()
        self.clients[session_id] = client
        return Session(id=session_id, cwd=cwd)
    
    async def send_message(self, session_id: str, message: str):
        client = self.clients[session_id]
        await client.query(message)
        # Forward messages via SSE
        async for msg in client.receive_messages():
            await self.sse_broadcast(session_id, msg)
    
    async def _permission_callback(self, tool_name, tool_input, context):
        # 将权限请求放入队列，等待 iOS 响应
        perm_id = str(uuid.uuid4())
        await self.sse_broadcast("permission.asked", {
            "permissionID": perm_id,
            "toolName": tool_name,
            "toolInput": tool_input
        })
        # 等待 iOS 通过 REST API 响应
        result = await self.permission_queue[perm_id].get()
        return result
```

#### 4.2.2 REST API 设计

```python
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()

@app.post("/session")
async def create_session(cwd: str):
    return await session_manager.create_session(cwd)

@app.get("/session")
async def list_sessions():
    return await session_manager.list_sessions()

@app.post("/session/{session_id}/message")
async def send_message(session_id: str, message: str):
    await session_manager.send_message(session_id, message)
    return {"status": "sent"}

@app.get("/events")
async def sse_events():
    async def event_generator():
        async for event in event_stream:
            yield f"data: {event.json()}\n\n"
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/permission/{permission_id}")
async def approve_permission(permission_id: str):
    result = PermissionResultAllow(behavior="allow")
    await session_manager.resolve_permission(permission_id, result)
    return {"status": "approved"}
```

### 4.3 iOS Client 修改点

**可以高度复用 opencode_ios_client 的代码**，主要修改：

1. **APIClient** - 修改 endpoint 路径以匹配新的 REST API
2. **SSEClient** - 适配新的事件格式
3. **Message Models** - 适配 Claude Agent SDK 的消息格式
4. **移除** - Provider config 相关（Claude Code 自行管理模型）

---

## 5. 实施计划

### Phase 0: 准备阶段（1-2 天）

- [x] 调研 Claude Agent SDK API
- [x] 分析 opencode_ios_client 架构
- [x] 撰写 RFC 文档

### Phase 1: Proxy Server MVP（1-2 周）

**目标**：实现最小可用版本，支持基本对话

| 任务 | 预估时间 |
|------|----------|
| FastAPI 项目搭建 | 2h |
| Session Manager 实现 | 4h |
| REST API: session CRUD | 3h |
| REST API: send message | 2h |
| SSE: message streaming | 4h |
| Permission 交互机制 | 6h |
| 测试与调试 | 4h |

**里程碑**：能在终端通过 curl 与 Claude Code 对话

### Phase 2: iOS Client 适配（1-2 周）

**目标**：iOS 客户端能通过 Proxy Server 与 Claude Code 对话

| 任务 | 预估时间 |
|------|----------|
| 修改 APIClient endpoints | 2h |
| 适配新的消息格式 | 4h |
| Permission UI 适配 | 3h |
| 测试与调试 | 4h |

**里程碑**：iOS 客户端基本可用

### Phase 3: 完整功能（2-3 周）

| 任务 | 预估时间 |
|------|----------|
| File browsing 实现 | 4h |
| Diff tracking (via hooks) | 6h |
| Todo 解析与显示 | 4h |
| Session 持久化 | 4h |
| 多用户支持（可选） | 6h |
| 完整测试 | 4h |

**里程碑**：功能对等 opencode_ios_client

### Phase 4: 优化与发布（1-2 周）

| 任务 | 预估时间 |
|------|----------|
| 性能优化 | 4h |
| 错误处理与重连 | 4h |
| 文档完善 | 2h |
| 部署配置 | 4h |

---

## 6. 风险与缓解

| 风险 | 影响 | 概率 | 缓解措施 |
|------|------|------|----------|
| Claude Agent SDK API 变更 | 高 | 中 | 版本锁定 + 定期同步更新 |
| Permission 回调阻塞 | 中 | 高 | 超时机制 + 默认行为 |
| Session 数量过多导致内存问题 | 中 | 中 | LRU 淘汰 + 持久化 |
| WebSocket/SSE 连接不稳定 | 中 | 中 | 自动重连 + 消息确认 |
| Claude Code CLI 版本兼容性 | 高 | 低 | 版本锁定 + 启动时检查 |

---

## 7. 技术选型建议

### 7.1 Proxy Server

| 选项 | 优点 | 缺点 | 推荐 |
|------|------|------|------|
| **FastAPI (Python)** | 与 SDK 同语言，集成简单 | 性能一般 | ✅ **推荐** |
| Express (Node.js) | 性能好 | 需要跨进程调用 SDK | 不推荐 |
| Go | 性能极佳 | 需要绑定 Python | 不推荐 |

### 7.2 部署方式

| 方式 | 优点 | 缺点 | 推荐 |
|------|------|------|------|
| 本地 Mac mini | 简单、延迟低 | 需要常开机器 | ✅ 个人使用推荐 |
| 云服务器 (EC2/DigitalOcean) | 稳定、可扩展 | 有成本、有延迟 | ✅ 生产环境推荐 |
| Tailscale + 家用 Mac | 免费内网穿透 | 依赖家庭网络 | 可选 |

---

## 8. 结论

### 8.1 可行性评估

| 维度 | 评估 |
|------|------|
| **技术可行性** | ✅ 完全可行，需要 Proxy Server |
| **代码复用率** | ✅ iOS 端 70-80% 可复用 |
| **开发成本** | 中等（4-8 周） |
| **维护成本** | 中等（需要维护 Proxy Server） |

### 8.2 关键决策点

1. **是否值得？**
   - 如果已有运行 OpenCode server 的基础设施 → 直接用 opencode_ios_client
   - 如果希望使用官方 Claude Code → 值得投入

2. **替代方案**
   - 继续使用 opencode_ios_client + OpenCode server
   - 等待 Anthropic 官方推出 Claude Code iOS 客户端（如果有的话）
   - 使用 Claude API 直接构建（无 agent 能力）

### 8.3 下一步

如果决定推进，建议的下一步：
1. 创建 Proxy Server 项目骨架
2. 实现 Phase 1 MVP
3. 用简单 HTTP 客户端测试
4. 开始 iOS 客户端适配

---

## 附录

### A. Claude Agent SDK 关键代码参考

```python
# 基本使用
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions

async def main():
    options = ClaudeAgentOptions(
        cwd="/path/to/project",
        permission_mode="default",
        can_use_tool=permission_callback,
    )
    
    async with ClaudeSDKClient(options=options) as client:
        await client.query("帮我分析这个项目")
        
        async for msg in client.receive_messages():
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        print(block.text)
            elif isinstance(msg, ResultMessage):
                print(f"Cost: ${msg.total_cost_usd:.4f}")
```

### B. 相关资源

- [Claude Agent SDK Documentation](https://platform.claude.com/docs/en/agent-sdk/overview)
- [Claude Agent SDK Python GitHub](https://github.com/anthropics/claude-agent-sdk-python)
- [Claude Code CLI Documentation](https://docs.anthropic.com/en/docs/claude-code)

### C. opencode_ios_client 功能清单（完整）

- [x] Session 管理（创建、切换、重命名、列表）
- [x] 消息发送与流式接收
- [x] 消息分组显示（user/assistant merge）
- [x] Permission 请求与响应
- [x] 文件浏览（树形 + 搜索）
- [x] 文件内容查看
- [x] Diff 显示（additions/deletions）
- [x] Todo 列表实时更新
- [x] Context usage 环形图
- [x] 多模型切换（per-session 记忆）
- [x] 语音输入（Whisper API）
- [x] 深色/浅色主题
- [x] iPad 分栏布局
- [x] Session compact（压缩历史）
- [x] Abort 功能
