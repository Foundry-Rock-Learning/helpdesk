"""API tests: send real HTTP-shaped requests to the app and check the responses."""


def test_health_reports_the_environment(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "env": "test",
        "llm_provider": "fake",
        "triage_model": "fake-keyword-rules",
    }


def test_a_new_database_starts_with_the_sample_tickets(client):
    assert len(client.get("/api/tickets").json()) == 5
    assert client.get("/api/summary").json() == {"open": 4, "closed": 1, "overdue": 2}


def test_tickets_can_be_filtered_by_status(client):
    closed = client.get("/api/tickets", params={"status": "closed"}).json()
    assert [ticket["title"] for ticket in closed] == ["Password reset for the payroll system"]


def test_opening_a_ticket_returns_201_and_the_stored_ticket(client):
    response = client.post("/api/tickets", json={"title": "Mouse is broken", "requester": "Rui"})
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 6
    assert body["priority"] == "medium"  # the default when none is sent
    assert body["status"] == "open"


def test_a_new_ticket_comes_back_with_an_ai_suggestion(client):
    data = {
        "title": "Cannot log in",
        "requester": "Rui",
        "description": "Locked out after my password expired",
    }
    body = client.post("/api/tickets", json=data).json()
    assert body["suggestion"]["category"] == "access"
    assert body["suggestion"]["priority"] == "high"
    assert body["suggested_by"] == "fake-keyword-rules"
    assert body["priority"] == "medium"  # the requester's choice is kept; the model only suggests


def test_a_ticket_is_still_opened_when_the_model_fails(client):
    for failure in ("[fake:nonsense]", "[fake:timeout]", "[fake:rate-limit]"):
        data = {"title": "Mouse is broken", "requester": "Rui", "description": failure}
        response = client.post("/api/tickets", json=data)
        assert response.status_code == 201
        assert response.json()["suggestion"] is None


def test_asking_again_for_a_suggestion(client):
    assert client.get("/api/tickets").json()[0]["suggestion"] is None  # sample tickets start without one
    body = client.post("/api/tickets/1/triage").json()
    assert body["suggestion"]["category"] == "network"
    assert client.post("/api/tickets/999/triage").status_code == 404


def test_a_failed_model_call_is_a_502_with_the_reason(client):
    data = {"title": "Mouse is broken", "requester": "Rui", "description": "[fake:nonsense]"}
    ticket_id = client.post("/api/tickets", json=data).json()["id"]
    response = client.post(f"/api/tickets/{ticket_id}/triage")
    assert response.status_code == 502
    assert "not valid JSON" in response.json()["detail"]


def test_a_ticket_with_a_too_short_title_is_rejected(client):
    response = client.post("/api/tickets", json={"title": "x", "requester": "Rui"})
    assert response.status_code == 422


def test_closing_a_ticket_twice_returns_409(client):
    assert client.post("/api/tickets/1/close").status_code == 200
    assert client.post("/api/tickets/1/close").status_code == 409


def test_closing_a_missing_ticket_returns_404(client):
    assert client.post("/api/tickets/999/close").status_code == 404


def test_reseed_needs_the_admin_key(client):
    assert client.post("/api/admin/reseed").status_code == 401
    assert client.post("/api/admin/reseed", headers={"X-API-Key": "wrong"}).status_code == 401

    response = client.post("/api/admin/reseed", headers={"X-API-Key": "test-key"})
    assert response.status_code == 200
    assert response.json() == {"loaded": 5}


def test_only_the_configured_frontend_may_call_the_api(client):
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"

    stranger = client.get("/health", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in stranger.headers
