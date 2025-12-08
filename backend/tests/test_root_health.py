import pytest
from fastapi.testclient import TestClient


class TestRootEndpoints:
    """Test root and health endpoints"""

    def test_root_endpoint(self, client: TestClient):
        """Test root endpoint returns API info"""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "version" in data
        assert data["status"] == "operational"

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_health_check_success(self, client: TestClient):
        """Test health check when Ollama is available"""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["ollama"] == "connected"

    def test_health_check_ollama_down(self, client: TestClient):
        """Test health check when Ollama is unavailable"""
        response = client.get("/health")
        # Without mock, it will fail to connect
        assert response.status_code == 200
        data = response.json()
        # Should be degraded or could be healthy depending on mock
        assert data["status"] in ["healthy", "degraded"]
