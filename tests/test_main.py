import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def analyze(text):
    response = client.post("/analyze", json={"text": text})
    assert response.status_code == 200
    return response.json()


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_rules_are_listed():
    names = [rule["nom"] for rule in client.get("/rules").json()]
    assert names == ["urgence", "argent", "lien", "secret", "gain"]


def test_fake_parcel_is_very_suspicious():
    result = analyze("Votre colis est bloqué. Payez 1,99 € sous 24h : http://colis-suivi.xyz")
    assert result["score"] == 85
    assert result["verdict"] == "très suspect"
    assert len(result["raisons"]) == 3


def test_score_never_exceeds_100():
    result = analyze("URGENT félicitations ! Payez et donnez votre mot de passe sur bit.ly/abc")
    assert result["score"] == 100


@pytest.mark.parametrize("text", [
    "On se voit demain à 14h ?",
    "J'ai acheté des fraises au marché",
    "Le cours commence à 9h en salle B12",
])
def test_normal_messages_score_zero(text):
    assert analyze(text)["score"] == 0


@pytest.mark.parametrize("body", [{"text": ""}, {}, {"text": "a" * 5001}])
def test_invalid_input_is_rejected(body):
    assert client.post("/analyze", json=body).status_code == 422
