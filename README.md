# Arnaque ou pas ?

A small REST API that tells you if an SMS or email looks like a scam. It gives a score from 0 to 100 and the reasons. DevOps class project.

## How it works

Five simple rules look for clues in the message. Each rule found adds points, and the total stops at 100.

| Rule | Example (French messages) | Points |
|---|---|---|
| Urgency | "sous 24h", "urgent" | 25 |
| Money | "payez", "virement" | 30 |
| Suspicious link | ".xyz", "bit.ly" | 30 |
| Secret information | "mot de passe" | 40 |
| Prize | "vous avez gagné" | 25 |

0-29: few clues. 30-59: suspicious. 60 and more: very suspicious.

## API

| Method | Path | Description |
|---|---|---|
| POST | `/analyze` | Analyze a message |
| GET | `/rules` | List the rules and their points |
| GET | `/health` | Health check |
| GET | `/metrics/` | Prometheus metrics |

Interactive docs: http://localhost:8000/docs

```bash
curl -X POST http://localhost:8000/analyze -H "Content-Type: application/json" -d '{"text": "Payez sous 24h : http://colis.xyz"}'
```

```json
{"score": 85, "verdict": "très suspect", "raisons": ["Crée un sentiment d'urgence", "Demande de l'argent", "Contient un lien suspect"]}
```

On Windows, the easiest way to try it is the `/docs` page.

## Run locally

Python 3.13 is needed.

```bash
git clone https://github.com/moenes0000/arnaque-ou-pas.git
cd arnaque-ou-pas
python -m venv .venv
```

Activate the environment: `.venv\Scripts\Activate.ps1` (PowerShell) or `source .venv/bin/activate` (Linux, macOS). Then:

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m uvicorn app.main:app --reload
```

## Docker

Only the API:

```bash
docker build -t arnaque-ou-pas .
docker run --rm -p 8000:8000 arnaque-ou-pas
```

The API with its monitoring tools:

```bash
docker compose up --build -d
docker compose down
```

| Service | Address |
|---|---|
| API | http://localhost:8000/docs |
| Grafana dashboard | http://localhost:3000/d/arnaque |
| Prometheus | http://localhost:9090 |
| Jaeger traces | http://localhost:16686 |

Published image: `moenesgasmi/arnaque-ou-pas` on Docker Hub.

## Observability

- **Metrics**: number of requests, response time and number of analyses by verdict.
- **Logs**: one JSON line per request, with its status, duration and trace ID. The text of the message is never logged.
- **Traces**: each request is sent to Jaeger, with a separate step for the rules.

## CI/CD and security

`.github/workflows/ci.yml` runs on GitHub Actions:

| Job | What it does | When |
|---|---|---|
| `test` | Runs pytest | Pull requests and `main` |
| `sast` | Scans the code with Bandit | Pull requests and `main` |
| `dast` | Scans the running API with OWASP ZAP | Pull requests and `main` |
| `publish` | Sends the image to Docker Hub | `main` only, if all checks pass |
| `deploy` | Deploys to a temporary kind cluster and checks the API | `main` only, after `publish` |

The scan reports can be downloaded from each run. The pipeline needs two repository secrets: `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`.

## Kubernetes

With [kind](https://kind.sigs.k8s.io/) and kubectl installed:

```bash
kind create cluster --name arnaque
kubectl apply -f k8s/
kubectl rollout status deployment/arnaque-ou-pas
kubectl port-forward service/arnaque-ou-pas 8080:80
```

Open http://localhost:8080/docs. Two copies of the API are running, and Kubernetes restarts a copy that stops answering on `/health`.

To remove everything: `kind delete cluster --name arnaque`

## Limits

- The rules look for words, they do not understand the message. A friend writing "les frais du resto" gets 30 points, and a scam written with other words can get 0.
- A low score does not mean that a message is safe.
- The rules only cover messages in French.
