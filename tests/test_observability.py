import json

from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app, raise_server_exceptions=False)


def test_metrics_count_requests_and_verdicts():
    client.post("/analyze", json={"text": "Payez sous 24h : http://colis.xyz"})
    metrics = client.get("/metrics/").text
    assert 'http_requests_total{method="POST",path="/analyze",status="200"}' in metrics
    assert 'verdicts_total{verdict="très suspect"}' in metrics


def test_log_is_json_without_the_message(caplog):
    client.post("/analyze", json={"text": "texte tres prive"})
    log = json.loads(caplog.records[-1].message)
    assert log["path"] == "/analyze" and log["status"] == 200
    assert len(log["trace_id"]) == 32
    assert "prive" not in caplog.text


def test_errors_are_logged(caplog, monkeypatch):
    def broken(text):
        raise ValueError("panne")
    monkeypatch.setattr(main, "analyze_text", broken)
    assert client.post("/analyze", json={"text": "bonjour"}).status_code == 500
    logs = [json.loads(r.message) for r in caplog.records if r.name == "arnaque"]
    assert logs[-1]["level"] == "ERROR" and logs[-1]["error"] == "ValueError"


def test_path_starting_with_metrics_is_logged(caplog):
    assert client.get("/metrics-secret").status_code == 404
    assert json.loads(caplog.records[-1].message)["path"] == "autre"


def test_invented_methods_are_grouped():
    client.request("ABC", "/inconnu")
    metrics = client.get("/metrics/").text
    assert 'method="AUTRE"' in metrics and 'method="ABC"' not in metrics


def test_security_headers():
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cross-Origin-Resource-Policy"] == "same-origin"
