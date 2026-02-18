import pytest
from fastapi.testclient import TestClient
from app.main import app


def test_health():
    with TestClient(app) as client:
        response = client.get("/global/health")
        assert response.status_code == 200
        data = response.json()
        assert data["healthy"] is True


def test_create_session():
    with TestClient(app) as client:
        response = client.post("/session", json={"title": "Test Session"})
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["title"] == "Test Session"


def test_list_sessions():
    with TestClient(app) as client:
        client.post("/session", json={"title": "Session 1"})
        client.post("/session", json={"title": "Session 2"})
        
        response = client.get("/session")
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 2


def test_get_session():
    with TestClient(app) as client:
        create_response = client.post("/session", json={"title": "Test"})
        session_id = create_response.json()["id"]
        
        response = client.get(f"/session/{session_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == session_id


def test_update_session():
    with TestClient(app) as client:
        create_response = client.post("/session", json={"title": "Old Title"})
        session_id = create_response.json()["id"]
        
        response = client.patch(f"/session/{session_id}", json={"title": "New Title"})
        assert response.status_code == 200
        data = response.json()
        assert data["title"] == "New Title"


def test_delete_session():
    with TestClient(app) as client:
        create_response = client.post("/session", json={"title": "To Delete"})
        session_id = create_response.json()["id"]
        
        response = client.delete(f"/session/{session_id}")
        assert response.status_code == 200
        
        get_response = client.get(f"/session/{session_id}")
        assert get_response.status_code == 404


def test_send_message():
    with TestClient(app) as client:
        create_response = client.post("/session", json={"title": "Test"})
        session_id = create_response.json()["id"]
        
        response = client.post(
            f"/session/{session_id}/prompt_async",
            json={"text": "Hello Claude"}
        )
        assert response.status_code == 204

        # iOS client format: parts, agent, model
        response2 = client.post(
            f"/session/{session_id}/prompt_async",
            json={
                "parts": [{"type": "text", "text": "Hello from iOS"}],
                "agent": "build",
                "model": {"providerID": "anthropic", "modelID": "claude-sonnet-4-5"},
            },
        )
        assert response2.status_code == 204


def test_get_messages():
    """GET /session/{id}/message returns camelCase for iOS client compatibility."""
    with TestClient(app) as client:
        create_response = client.post("/session", json={"title": "Test"})
        session_id = create_response.json()["id"]

        client.post(f"/session/{session_id}/prompt_async", json={"text": "Hello"})

        response = client.get(f"/session/{session_id}/message")
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 1
        # Verify camelCase keys for iOS decode
        first = data[0]
        assert "info" in first and "parts" in first
        info = first["info"]
        assert "sessionID" in info
        assert "parentID" in info
        assert "time" in info and "created" in info["time"]
        if first["parts"]:
            part = first["parts"][0]
            assert "messageID" in part
            assert "sessionID" in part


def test_abort_session():
    with TestClient(app) as client:
        create_response = client.post("/session", json={"title": "Test"})
        session_id = create_response.json()["id"]
        
        response = client.post(f"/session/{session_id}/abort")
        assert response.status_code == 200


def test_file_list():
    with TestClient(app) as client:
        response = client.get("/file")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)


def test_session_status():
    """session/status must not be matched by session/{id} (would 404)."""
    with TestClient(app) as client:
        response = client.get("/session/status")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)


def test_config_providers():
    with TestClient(app) as client:
        response = client.get("/config/providers")
        assert response.status_code == 200
        data = response.json()
        assert "providers" in data
        assert isinstance(data["providers"], list)


def test_file_status():
    with TestClient(app) as client:
        response = client.get("/file/status")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
