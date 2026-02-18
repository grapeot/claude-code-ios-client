# Claude Code Proxy Server

FastAPI-based proxy server that bridges iOS clients with Claude Code via Claude Agent SDK.

## Quick Start

```bash
# Create virtual environment
uv venv
source .venv/bin/activate

# Install dependencies
uv pip install -e ".[dev]"

# Set environment variables
export ANTHROPIC_API_KEY=your-api-key

# Run server
uvicorn app.main:app --reload --host 0.0.0.0 --port 4096
```

## API Endpoints

### Session Management
- `GET /session` - List all sessions
- `POST /session` - Create new session
- `GET /session/{id}` - Get session details
- `PATCH /session/{id}` - Update session (rename)
- `DELETE /session/{id}` - Delete session

### Messaging
- `POST /session/{id}/message` - Send message to session
- `POST /session/{id}/abort` - Interrupt current operation

### Files
- `GET /file` - Browse file tree
- `GET /file/content` - Get file content
- `GET /session/{id}/diff` - Get file changes

### Permissions
- `POST /permission/{id}` - Approve/deny permission request

### Events (SSE)
- `GET /events` - Server-Sent Events stream

## Architecture

```
iOS Client
    │ HTTPS + SSE
    ▼
FastAPI Server
    │ Claude Agent SDK
    ▼
Claude Code CLI
```
