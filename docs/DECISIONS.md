# Design Decisions

本文档记录项目实现过程中的关键决策点及其理由。

---

## 1. 架构决策

### 1.1 为什么需要 Proxy Server？

**决策**：采用 iOS Client → FastAPI Server → Claude Code CLI 的三层架构

**理由**：
- iOS 沙盒禁止运行 Python 解释器和启动子进程
- Claude Agent SDK 是 Python 库，必须在服务器端运行
- Claude Code CLI 需要在有文件系统访问权限的环境中运行

**替代方案**：
- ❌ 直接在 iOS 上运行 SDK - 技术上不可行
- ❌ 使用 Claude API 直接构建 - 失去 agent 能力（文件操作、Bash 执行等）
- ❌ 使用 Node.js 服务器 - 需要跨进程调用 Python SDK，增加复杂度

---

## 2. Server 实现决策

### 2.1 MVP 阶段不集成 Claude Agent SDK

**决策**：Phase 1 的 FastAPI server 暂时不调用真实的 Claude Agent SDK，而是提供模拟响应

**理由**：
- 需要先验证 API 设计和 iOS 客户端是否正常工作
- 集成 Claude Agent SDK 需要 ANTHROPIC_API_KEY 和完整的 Claude Code CLI 环境
- 可以独立测试各个组件

**后续步骤**：
- Phase 2：添加 `ClaudeSDKClient` 集成
- 需要实现 `can_use_tool` callback 的远程化
- 需要实现 hooks 来追踪文件变更

### 2.2 Session 存储策略

**决策**：使用内存存储 + 可选 SQLite 持久化

**理由**：
- MVP 阶段单用户场景，内存足够
- SQLite 提供简单的持久化选项
- 避免引入 Redis 等外部依赖

**假设**：
- 单用户使用场景
- 服务器重启后 session 丢失可接受

### 2.3 Permission 交互机制

**决策**：使用 asyncio.Future + SSE 推送

**理由**：
- `can_use_tool` callback 是同步/本地调用
- 需要等待远程 iOS 客户端响应
- SSE 用于推送权限请求到客户端

**超时策略**：
- 默认 300 秒超时
- 超时后默认拒绝

---

## 3. iOS Client 决策

### 3.1 代码复用策略

**决策**：直接复制 opencode_ios_client 代码并修改

**修改点**：
1. App 名称：OpenCodeClient → ClaudeCodeClient
2. 默认服务器地址
3. Permission API 路径
4. 移除 Provider config 相关（Claude Code 自行管理模型）

**保留**：
- 所有 UI 组件
- SSE 客户端
- 消息模型
- 文件浏览功能

### 3.2 模型选择

**决策**：保留固定的模型 presets 列表

**理由**：
- Claude Code CLI 自行管理模型配置
- iOS 客户端只需要传递用户选择的模型偏好
- 避免从 server 获取 providers 配置的复杂性

**默认模型**：
- Claude Sonnet 4.5（推荐）
- Claude Opus 4
- Claude Haiku（快速）

---

## 4. 待定决策

以下决策需要在后续阶段确定：

| 决策 | 状态 | 影响 |
|------|------|------|
| 是否支持多用户？ | 待定 | 需要添加认证和 session 隔离 |
| 是否支持本地模式？ | 待定 | 需要研究 Python on iOS 的可行性 |
| 是否开源？ | 待定 | 影响代码结构和文档 |
| 部署方式？ | 待定 | Docker / Koyeb / 自托管 |

---

## 5. 已知限制

1. **Claude Agent SDK 集成**：当前未实现，需要后续添加
2. **流式响应**：当前是模拟的，需要真实 SDK 集成
3. **Diff 追踪**：需要通过 hooks 实现
4. **Todo 解析**：需要解析 Claude 消息中的工具调用
