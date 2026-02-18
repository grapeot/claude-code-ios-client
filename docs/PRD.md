# Claude Code iOS Client - Product Requirements Document

## 文档信息

| 项目 | 内容 |
|------|------|
| 产品名称 | Claude Code iOS Client |
| 版本 | 1.0.0 |
| 状态 | Draft |
| 作者 | grapeot |
| 日期 | 2025-02-12 |

---

## 1. 产品概述

### 1.1 背景

Claude Code 是 Anthropic 官方的 AI 编程助手 CLI 工具，提供强大的代码生成、编辑、调试能力。然而 Claude Code 仅支持命令行界面，无法在移动设备上使用。

本项目旨在构建一个 Claude Code 的 iOS 原生客户端，让用户能够在 iPhone/iPad 上随时随地使用 Claude Code 的完整功能。

### 1.2 产品定位

**Claude Code iOS Client** 是 Claude Code 的官方 iOS 客户端（非官方项目），通过 Claude Agent SDK 与 Claude Code CLI 通信，提供与桌面版 Claude Code 对等的移动端体验。

### 1.3 目标用户

- 软件工程师：需要在移动设备上远程调试、审查代码
- 独立开发者：随时处理紧急 bug 或快速迭代
- 技术管理者：在通勤途中审阅代码变更
- AI 爱好者：探索 AI 辅助编程的边界

---

## 2. 功能需求

### 2.1 P0 - 核心功能（MVP）

| 功能 | 描述 | 验收标准 |
|------|------|----------|
| **Session 管理** | 创建、切换、重命名、删除会话 | 用户可以管理多个独立的工作会话 |
| **消息发送** | 向 Claude 发送文本消息 | 消息能够被 Claude 接收并处理 |
| **流式响应** | 实时显示 Claude 的回复 | 响应以打字机效果逐字显示 |
| **权限交互** | 对 Claude 的工具调用进行审批 | 用户可以批准或拒绝 Bash/Edit 等操作 |
| **打断功能** | 中断正在进行的操作 | 用户可以随时停止 Claude 的执行 |

### 2.2 P1 - 重要功能

| 功能 | 描述 | 验收标准 |
|------|------|----------|
| **文件浏览** | 浏览工作目录的文件树 | 用户可以查看项目文件结构 |
| **文件内容查看** | 查看任意文件内容 | 支持语法高亮显示代码 |
| **Diff 查看** | 查看 Claude 对文件的修改 | 显示 additions/deletions 差异 |
| **Todo 列表** | 显示 Claude 的任务列表 | 实时更新任务状态 |
| **模型切换** | 在不同 Claude 模型间切换 | 支持 Sonnet/Opus/Haiku |
| **Session 历史** | 浏览和恢复历史会话 | 可以 resume 之前的会话 |

### 2.3 P2 - 增强功能

| 功能 | 描述 | 验收标准 |
|------|------|----------|
| **语音输入** | 通过语音输入消息 | 集成语音识别 API |
| **Context Usage** | 显示 token 使用情况 | 环形图显示 context 占比 |
| **Session Compact** | 压缩会话历史 | 减少 token 消耗 |
| **深色模式** | 支持深色/浅色主题 | 自动跟随系统设置 |
| **iPad 适配** | 优化 iPad 分栏布局 | 充分利用大屏幕空间 |

---

## 3. 技术架构

### 3.1 整体架构

```
┌─────────────────────┐
│   iOS App (Swift)   │
│  SwiftUI + MVVM     │
└──────────┬──────────┘
           │ HTTPS + SSE
           ▼
┌─────────────────────┐
│   Proxy Server      │
│   (FastAPI/Python)  │
└──────────┬──────────┘
           │ Claude Agent SDK
           ▼
┌─────────────────────┐
│   Claude Code CLI   │
└─────────────────────┘
```

### 3.2 为什么需要 Proxy Server

1. **iOS 沙盒限制**：iOS 无法运行 Python 或启动子进程
2. **Claude Agent SDK**：SDK 是 Python 库，必须在服务器端运行
3. **会话管理**：需要持久化 session 状态，支持断线重连

### 3.3 技术栈

| 组件 | 技术选型 |
|------|----------|
| iOS Client | Swift 5.9, SwiftUI, iOS 17+ |
| Proxy Server | Python 3.11+, FastAPI, Uvicorn |
| Agent SDK | claude-agent-sdk (Python) |
| 实时通信 | SSE (Server-Sent Events) |
| 部署 | Docker / Koyeb / Railway |

---

## 4. API 设计

### 4.1 REST API

| 端点 | 方法 | 描述 |
|------|------|------|
| `/session` | GET | 列出所有会话 |
| `/session` | POST | 创建新会话 |
| `/session/{id}` | GET | 获取会话详情 |
| `/session/{id}` | PATCH | 更新会话（重命名） |
| `/session/{id}` | DELETE | 删除会话 |
| `/session/{id}/message` | POST | 发送消息 |
| `/session/{id}/abort` | POST | 中断操作 |
| `/session/{id}/diff` | GET | 获取文件变更 |
| `/permission/{id}` | POST | 响应权限请求 |
| `/file` | GET | 浏览文件树 |
| `/file/content` | GET | 获取文件内容 |
| `/health` | GET | 健康检查 |

### 4.2 SSE Events

| 事件类型 | 描述 |
|----------|------|
| `message.updated` | 新消息或消息更新 |
| `message.part.updated` | 流式消息片段 |
| `permission.asked` | 权限请求 |
| `todo.updated` | Todo 列表更新 |
| `session.status` | 会话状态变更 |

---

## 5. 用户界面

### 5.1 信息架构

```
TabView (iPhone)
├── Chat Tab
│   ├── Session List (Sheet)
│   ├── Message List
│   ├── Permission Cards
│   └── Input Composer
├── Files Tab
│   ├── File Tree
│   ├── File Content View
│   └── Diff View
└── Settings Tab
    ├── Server Connection
    ├── Appearance
    └── About
```

### 5.2 iPad 布局

```
NavigationSplitView
├── Sidebar: Files Tree
├── Content: File Preview / Diff
└── Detail: Chat View
```

---

## 6. 非功能需求

### 6.1 性能

| 指标 | 要求 |
|------|------|
| 冷启动时间 | < 2 秒 |
| 消息延迟 | < 500ms (首字) |
| 内存占用 | < 200MB |
| 电池消耗 | 与典型 IM 应用相当 |

### 6.2 安全

| 要求 | 实现方式 |
|------|----------|
| 传输加密 | HTTPS (TLS 1.3) |
| 认证 | Basic Auth / Bearer Token |
| 凭证存储 | iOS Keychain |
| LAN HTTP | 仅允许私有 IP |

### 6.3 可用性

| 指标 | 要求 |
|------|------|
| 在线率 | 99% (依赖服务器) |
| 断线重连 | 自动重连，保持会话 |
| 离线支持 | 显示缓存消息，不可发送 |

---

## 7. 里程碑

### Phase 1: MVP (Week 1-2)

- [ ] Proxy Server 基础框架
- [ ] Session CRUD
- [ ] 消息发送与流式接收
- [ ] 权限交互
- [ ] iOS 客户端基础 UI

### Phase 2: 核心功能 (Week 3-4)

- [ ] 文件浏览
- [ ] Diff 查看
- [ ] Todo 列表
- [ ] 模型切换

### Phase 3: 增强功能 (Week 5-6)

- [ ] 语音输入
- [ ] Context Usage 显示
- [ ] iPad 优化
- [ ] 性能优化

### Phase 4: 发布 (Week 7-8)

- [ ] 测试覆盖
- [ ] 文档完善
- [ ] App Store 准备（可选）

---

## 8. 风险与依赖

### 8.1 技术风险

| 风险 | 影响 | 缓解措施 |
|------|------|----------|
| Claude Agent SDK API 变更 | 高 | 版本锁定，定期同步 |
| Permission 回调阻塞 | 中 | 超时机制 + 默认行为 |
| 服务器连接不稳定 | 中 | 自动重连 + 消息队列 |

### 8.2 外部依赖

| 依赖 | 提供方 | 影响 |
|------|--------|------|
| Claude Agent SDK | Anthropic | 核心依赖 |
| Claude Code CLI | Anthropic | 核心依赖 |
| Claude API | Anthropic | 后端服务 |

---

## 9. 成功指标

| 指标 | 目标 |
|------|------|
| 功能对等度 | 与 opencode_ios_client 100% 对等 |
| 用户满意度 | NPS > 8 |
| 崩溃率 | < 0.1% |
| 响应时间 | P95 < 1s |

---

## 10. 开放问题

| 问题 | 状态 | 决策 |
|------|------|------|
| 是否支持多用户？ | 待定 | MVP 阶段单用户，后续可扩展 |
| 是否支持本地模式？ | 待定 | 暂不支持，必须连接服务器 |
| 是否开源？ | 待定 | Server 部分开源，iOS 可开源 |

---

## 附录 A: 术语表

| 术语 | 定义 |
|------|------|
| Session | 一次 Claude Code 工作会话 |
| Permission | Claude 执行敏感操作前的审批请求 |
| Diff | 文件变更差异 |
| SSE | Server-Sent Events，服务器推送事件 |
| Proxy Server | 代理服务器，桥接 iOS 与 Claude Code |

## 附录 B: 参考资料

- [Claude Agent SDK 文档](https://platform.claude.com/docs/en/agent-sdk/overview)
- [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code)
- [opencode_ios_client](../opencode_ios_client/) - 参考实现
