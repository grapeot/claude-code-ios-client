# Claude Code iOS Client

Claude Code 的 iOS 原生客户端，通过 Proxy Server 与 Claude Code CLI 通信。

## 项目结构

```
claude_code_ios_client/
├── .env.example             # 环境变量模板（复制为 .env）
├── docs/                    # 文档
│   ├── PRD.md              # 产品需求文档
│   ├── RFC.md              # 技术设计文档
│   └── DECISIONS.md        # 设计决策记录
├── server/                  # FastAPI Proxy Server
│   ├── app/
│   │   ├── api/            # REST API 路由
│   │   ├── core/           # 配置
│   │   ├── models/         # 数据模型
│   │   ├── services/       # 业务逻辑
│   │   └── main.py         # 入口
│   ├── pyproject.toml
│   └── README.md
└── ios/                     # iOS 客户端
    └── ClaudeCodeClient/
        ├── ClaudeCodeClient.xcodeproj
        └── ClaudeCodeClient/  # Swift 源码
```

## 快速开始

### 1. 配置环境变量

复制 `.env.example` 为 `.env`，填入 Anthropic API 相关配置：

```bash
cp .env.example .env
# 编辑 .env，设置 ANTHROPIC_API_KEY 或 ANTHROPIC_AUTH_TOKEN
```

| 变量 | 说明 |
|------|------|
| `ANTHROPIC_API_KEY` | 官方 API Key（与 ANTHROPIC_AUTH_TOKEN 二选一） |
| `ANTHROPIC_AUTH_TOKEN` | 代理服务 Token（如 z.ai） |
| `ANTHROPIC_BASE_URL` | 自定义 API 端点（可选） |
| `API_TIMEOUT_MS` | 超时毫秒数（可选） |

### 2. 启动 Server

```bash
cd server

# 创建虚拟环境
uv venv
source .venv/bin/activate

# 安装依赖（二选一）
uv pip install -e ".[dev]"
# 或
pip install -r requirements.txt

# 启动服务器
uvicorn app.main:app --reload --host 0.0.0.0 --port 4096
```

### 3. 构建 iOS 客户端

1. 打开 `ios/ClaudeCodeClient/ClaudeCodeClient.xcodeproj`
2. 在 Settings 中配置服务器地址（**必须包含端口**，如 `192.168.x.x:4096` 或 `localhost:4096`）
3. 构建并运行

## API 端点

| 端点 | 方法 | 描述 |
|------|------|------|
| `/session` | GET/POST | 列出/创建会话 |
| `/session/{id}/message` | GET | 获取消息 |
| `/session/{id}/prompt_async` | POST | 发送消息 |
| `/session/{id}/abort` | POST | 中断操作 |
| `/permissions/{id}` | POST | 响应权限请求 |
| `/file` | GET | 浏览文件 |
| `/global/event` | GET | SSE 事件流 |

## 当前状态

**Phase 1 MVP**：Server 提供模拟响应，iOS 客户端可连接

**待完成**：
- [ ] 集成 Claude Agent SDK
- [ ] 实现真实的流式响应
- [ ] Diff 追踪
- [ ] Todo 解析

## 相关文档

- [PRD.md](docs/PRD.md) - 产品需求
- [RFC.md](docs/RFC.md) - 技术设计
- [DECISIONS.md](docs/DECISIONS.md) - 设计决策
- [working.md](docs/working.md) - 行为变更与 lessons learned
