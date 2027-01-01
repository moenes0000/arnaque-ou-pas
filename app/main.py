"""Arnaque ou pas ? : une API qui donne un score de suspicion à un message."""
import re
import unicodedata

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app import observability

app = FastAPI(title="Arnaque ou pas ?")
observability.setup(app)

# Chaque règle : (nom, mots recherchés sans accents, points, explication)
RULES = [
    ("urgence", r"\b(sous \d+ ?h|urgent|urgence|bloquee?|suspendue?|immediatement|dernier rappel)\b",
     25, "Crée un sentiment d'urgence"),
    ("argent", r"\b(payez|payer|paiement|virement|frais|reglez|carte bancaire)\b",
     30, "Demande de l'argent"),
    ("lien", r"\.(xyz|top|click|icu)\b|\b(bit\.ly|tinyurl\.com|cutt\.ly)/",
     30, "Contient un lien suspect"),
    ("secret", r"\b(mot de passe|code (recu|secret|de verification)|identifiants?|numero de carte)\b",
     40, "Demande une information secrète"),
    ("gain", r"\b(vous avez gagne|felicitations|cadeau|gagnant|heritage)\b",
     25, "Promet un gain"),
]


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


def normalize(text: str) -> str:
    """Minuscules et sans accents : « Bloqué » devient « bloque »."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def get_verdict(score: int) -> str:
    if score >= 60:
        return "très suspect"
    if score >= 30:
        return "suspect"
    return "peu d'indices"


def analyze_text(text: str) -> dict:
    clean = normalize(text)
    found = [rule for rule in RULES if re.search(rule[1], clean)]
    score = min(sum(rule[2] for rule in found), 100)
    return {
        "score": score,
        "verdict": get_verdict(score),
        "raisons": [rule[3] for rule in found],
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/rules")
def rules():
    return [{"nom": r[0], "points": r[2], "explication": r[3]} for r in RULES]


@app.post("/analyze")
def analyze(message: Message):
    with observability.tracer.start_as_current_span("appliquer les règles") as span:
        result = analyze_text(message.text)
        span.set_attribute("score", result["score"])
    observability.VERDICTS.labels(result["verdict"]).inc()
    return result
