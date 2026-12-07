from fastapi.testclient import TestClient


def test_health(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_me_requires_token(client: TestClient) -> None:
    assert client.get("/api/v1/platform/me").status_code == 401
