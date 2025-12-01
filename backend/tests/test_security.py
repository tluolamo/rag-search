import pytest


@pytest.mark.usefixtures("mock_crawler_service")
def test_chat_rejects_unknown_llm_model(client, sample_agent_data):
    # Create agent
    resp = client.post("/api/v1/agents", json=sample_agent_data)
    agent_id = resp.json()["id"]

    bad = client.post(
        f"/api/v1/agents/{agent_id}/chat",
        json={"message": "hi", "llm_model": "unknown-model-xyz"},
    )
    assert bad.status_code == 422
    body = bad.json()
    # Check new error format: {"success": False, "error": {"details": [...]}}
    details = body.get("error", {}).get("details", [])
    assert any("llm_model" in str(e) for e in details)


def test_create_agent_rejects_config(client):
    # Attempt to pass disallowed 'config' field
    r = client.post(
        "/api/v1/agents",
        json={
            "name": "Blocked Agent",
            "source_url": "http://example.com",
            "config": {"top_k": 5},
        },
    )
    assert r.status_code == 422


@pytest.mark.usefixtures("mock_crawler_service")
def test_chat_rejects_top_k_above_cap(client, sample_agent_data):
    resp = client.post("/api/v1/agents", json=sample_agent_data)
    agent_id = resp.json()["id"]

    # Excessively large top_k should be rejected by validation
    r = client.post(
        f"/api/v1/agents/{agent_id}/chat",
        json={"message": "hi", "top_k": 10_000},
    )
    assert r.status_code == 422


@pytest.mark.usefixtures("mock_crawler_service")
def test_chat_rejects_overlong_message(client, sample_agent_data):
    resp = client.post("/api/v1/agents", json=sample_agent_data)
    agent_id = resp.json()["id"]

    too_long = "x" * 3000
    r = client.post(
        f"/api/v1/agents/{agent_id}/chat",
        json={"message": too_long},
    )
    assert r.status_code == 422


def test_create_agent_rejects_non_http_url(client):
    """Ensure backend rejects non-http(s) URLs just like crawler does."""
    r = client.post(
        "/api/v1/agents",
        json={
            "name": "Test Agent",
            "source_url": "file:///etc/passwd",
        },
    )
    assert r.status_code == 422
    body = r.json()
    # Check new error format: {"success": False, "error": {"details": [...]}}
    details = body.get("error", {}).get("details", [])
    assert "source_url" in str(details)
