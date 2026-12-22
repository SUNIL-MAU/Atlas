import pytest


@pytest.mark.api
def test_health_endpoint_returns_200(client):
    response = client.get("/health")

    assert response.status_code == 200


@pytest.mark.api
def test_health_endpoint_returns_expected_response(client):
    response = client.get("/health")

    assert response.json() == {
        "status": "healthy",
        "service": "atlas-api",
        "version": "0.1.0",
    }
