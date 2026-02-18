# Working Notes

记录开发过程中的行为变更、修复和 lessons learned。按时间倒序排列。

---

## 2026-02-17

### 行为变更

#### 1. loadMessages decode failed：服务端返回 camelCase

**问题**：iOS 客户端 `loadMessages` 报错 "The data couldn't be read because it isn't in the correct format"。服务端 `GET /session/{id}/message` 返回 snake_case（`session_id`, `message_id`），而 iOS 的 `Message`、`Part` 模型期望 camelCase（`sessionID`, `messageID`）。此外 `model`（字符串）和 `error`（字符串）格式与 iOS 期望的对象格式不一致。

**变更**：
- 新增 `MessageInfoResponse`、`PartResponse`、`MessageWithPartsResponse`，输出 camelCase JSON
- `model` 转为 `{ providerID, modelID }`，`error` 转为 `{ name, data: { message } }`
- `GET /session/{id}/message` 使用 `MessageWithPartsResponse` 序列化
- iOS `loadMessages` 增加 `formatDecodingError`，decode 失败时输出 `keyNotFound`/`typeMismatch` 的 `codingPath` 便于排查

#### 2. Server URL 畸形输入自动修正

**问题**：用户输入 `localhost://localhost:4096` 时，会生成无效 URL `http://localhost://localhost:4096/global/health`，导致连接失败。

**变更**：在 `AppState.serverURLInfo()` 中增加 sanitization，自动修正：
- `localhost://localhost:4096` → `localhost:4096`
- `http://localhost://localhost:4096` → `http://localhost:4096`

#### 3. FastAPI 路由顺序：`/session/status` 被 `/session/{session_id}` 误匹配

**问题**：`/session/status` 返回 404，因为 FastAPI 先匹配到 `/session/{session_id}`，把 `status` 当作 `session_id`。

**变更**：将 `/session/status` 定义在 `/session/{session_id}` 之前。

#### 4. 新增缺失的 OpenCode 兼容端点

**问题**：iOS 客户端会请求 `/config/providers` 和 `/file/status`，服务端未实现，返回 404。

**变更**：新增端点：
- `GET /config/providers` → `{"providers": [], "default": null}`
- `GET /file/status` → `[]`

#### 5. Test Connection 错误提示改进

**问题**：JSON 解码失败时只显示 "Data cannot be read because it is missing"，无法定位问题。

**变更**：
- 对 `DecodingError` 单独处理，显示具体缺失的 key 或类型错误
- 对 `APIError.httpError(404)` 提示检查 URL 是否包含端口

#### 6. README 补充端口说明

**变更**：在「构建 iOS 客户端」步骤中注明：服务器地址**必须包含端口**（如 `192.168.x.x:4097` 或 `localhost:4096`）。

#### 7. 创建 Session 无反应（未连接时静默失败）

**问题**：点击「创建 Session」时无反应，后端无请求。原因是 `createSession()` 在 `guard isConnected else { return }` 时静默返回，未给用户任何反馈。

**变更**：
- `AppState.createSession()`：未连接时设置 `connectionError` 提示
- `SessionListView`、`ChatTabView`：在「创建」按钮处先检查 `isConnected`，未连接时弹出 Alert 提示「请先在 Settings 中连接服务器」

#### 8. Server Session 与 iOS Session 模型字段不匹配

**问题**：服务端返回的 Session 只有 `id, title, directory, status, time`，而 iOS 客户端期望 `slug, projectID, version, share, summary` 等 OpenCode 兼容字段，解码会失败。

**变更**：在 `server/app/models/schemas.py` 的 Session 中补充 `slug`、`projectID`、`parentID`、`version`、`share`、`summary` 等字段及默认值。

---

### Lessons Learned

1. **FastAPI 路由匹配顺序**：静态路径（如 `/session/status`）必须定义在动态路径（如 `/session/{id}`）之前，否则会被后者抢先匹配。

2. **iOS 客户端与 OpenCode 的兼容性**：从 opencode_ios_client 复制的代码会请求 `/config/providers`、`/file/status` 等端点，即使 Claude Code 项目暂不需要，服务端也应返回空结构以避免 404。

3. **Swift JSON 解码错误**：`error.localizedDescription` 信息模糊，应针对 `DecodingError` 做分支处理，用 `keyNotFound`、`typeMismatch` 等获取具体原因。

4. **服务器地址格式**：用户容易漏写端口，导致请求发往 80 端口，返回非预期响应（如 HTML），进而触发 JSON 解码失败。应在文档和错误提示中强调端口。

5. **guard 静默返回**：`guard condition else { return }` 在 UI 操作中若不给用户反馈，会让人误以为按钮无效。应在入口处检查并弹 Alert，或在 guard 时设置可被展示的 error 状态。

6. **REST API 与 iOS Codable 的 key 约定**：服务端 Pydantic 默认输出 snake_case，而 Swift Codable 默认期望属性名与 JSON key 完全一致。iOS 客户端从 OpenCode 沿用 camelCase，服务端需显式输出 camelCase（如 `MessageWithPartsResponse` + `model_dump(by_alias=True)`）或 iOS 需 `CodingKeys` 映射。

---

## Security Audit (2026-02-17)

- `.env` 已加入 .gitignore，未出现在 git 历史中
- 无硬编码 API key、token、password；均从环境变量或 Keychain 读取
- 无敏感信息日志泄露
- CORS `allow_origins=["*"]`：适用于本地/LAN 代理；若公网部署需收紧
