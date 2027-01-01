# Synthetic Video Job Studio — DevSecOps assessment

The assignment was supplied by Conversely HR but its PDF is branded EDXSO. This implementation uses only fictional test data, no real AI generation or paid credits.

## Run locally (Python 3.12)
```bash
python -m venv .venv
# activate the virtual environment
pip install -r requirements.txt
# set the same DB_PATH in both terminals, or leave the shared default
# set OPS_TOKEN to a locally generated random secret (not committed)
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# in a second terminal:
python -m app.worker
# optional third terminal with same OPS_TOKEN:
python -m app.monitor
```
Open http://127.0.0.1:8000, create a synthetic account and generate a job. The /ops dashboard requires the ops secret. Default worker simulation is 30–90 seconds. The worker polls a durable atomic SQLite queue; enqueue returns HTTP 202. Failed jobs retry at most three times. Reservations reduce available credits, but only success deducts the balance; failures release. Replayed idempotency keys return the same job, mismatched payloads fail. Expired leases requeue or release after max retries; completion with a stale lease is rejected. No external calls.

## Reproducible container configuration
Copy .env.example to .env, generate a random OPS_TOKEN, then `docker compose up --build`. Browse edge at http://127.0.0.1:8080, operator dashboard directly via loopback port 8000. API/worker share a private persistent volume, no database port. Docker Compose includes API, worker, local edge and independent alert monitor. Use a production ingress with HTTPS, deployed image tags, external monitoring, backups and secret manager; development config intentionally listens only on loopback. Rollback: stop new writes, preserve DB and audit evidence, restore known-good image and config, verify synthetic end-to-end flow, resume traffic. Do not delete the data volume. Compose, Nginx and CI scans could not be executed in this environment because those binaries/network were unavailable.

## Testing
```bash
python -m unittest discover -s tests -p 'test_*.py'
python tests/live_evidence.py
# Optional official load tool (install Locust):
locust -f tests/locustfile.py --headless -u 50 -r 50 -t 10s --host http://127.0.0.1:8000
```
The evidence script runs local API, separate worker and synthetic synchronous baseline on loopback, 50 concurrent requests, accelerated 0.2s work, records measured output and captures dashboard evidence. It requires Playwright and Chromium. The baseline is a simplified synchronous latency model, not a historical production benchmark. Compare acceptance latency, not time to completed video. Use a production-equivalent environment for real capacity claims. Actual evidence is in evidence/; the Locust script is supplied, but the restricted environment used a Python HTTPX 50-user driver instead.

## Security and operations
- [System diagram](docs/system-architecture.png) and [trust boundary diagram](docs/security-architecture.png) (editable DOT included).
- [Findings, retests and runbook](docs/security.md)
- [Fictional incident postmortem](docs/postmortem.md)
- Monitoring snapshot includes request rate, errors, p95, queue length, worker heartbeat, failed job ratio and six alerts. The independently runnable monitor polls every 15s. Local frontend bad-config test demonstrates detection; production synthetic tests should inspect the actual deployed browser journey.
- Security CI configuration runs unit tests, dependency scan, secret scan and critical/high container scan. Actual CI / Docker execution not verified here. Release should block on failing tests, secrets, high/critical exploitable vulnerabilities and broken smoke tests; medium findings get tracked with explicit owner.
- Limitations: single SQLite writer constrains scale; per-process in-memory rate counters/metrics reset on restart and are not distributed, no TLS or real authorization provider in local demo; SQLite is not Postgres RLS; Nginx config is not managed WAF/bot detection. No uploads, external APIs or real video assets. Test credentials generated in process. No real customer data.

## AI assistance disclosure
ChatGPT assisted in designing and implementing the prototype, tests, diagrams and documentation and executing local evidence scripts. Test results come from the actual local execution, not from generated guesses. Candidate should independently rerun tests, inspect the code, and be ready to explain transactional queue, threat model, evidence and limitations. No claim of independently performed candidate work or externally deployed security scans is made.

### Measured load and remediation results
Actual 50 concurrent synthetic POSTs, Python 3.12, one local FastAPI API process, SQLite WAL, 0.2-second simulated worker delay, HTTPX on loopback (no external load). The one-worker run accepted 50/50 (p95 448.47 ms) and drained the remaining jobs in 9.90 s. The simplified async-blocking baseline returned 50/50 at p95 332.58 ms. This accelerated comparison is **not** evidence that the queue is inherently faster; SQLite writes and authentication add overhead, but requests do not wait for long work and the queue provides durability and controlled retries. A second worker was run against the same test: 50/50 completed, p95 acceptance 505.97 ms, drain 4.67 s (52.8% lower post-burst drain). Queue length was the bottleneck; the second worker improved completion capacity but not request latency. See `evidence/load-one-worker.json`, `evidence/two-worker/load-results.json`, and `evidence/measured-operations-report.png`. The local browser binary was missing, so the screenshot requirement remains incomplete; the PNG is clearly labeled as a data-derived visual report, not a live screenshot. Actual frontend-config and authorization alerts are recorded as JSON. Run the evidence script on a machine with Playwright Chromium installed, or open /ops and capture screenshots manually.


## Hosted CI verification (1 January 2027)
The first workflow run failed during setup because the Trivy action reference could not resolve. The action was corrected and pinned to the published v0.36.0 release commit. The second run completed unit tests, Python dependency audit, secret scan and Docker image build successfully. The HIGH/CRITICAL container scan **failed and blocked release**: 54 high-severity package findings, 0 critical, in the Debian-based image. These are package findings, not necessarily 54 distinct CVEs or confirmed exploitable application vulnerabilities. See [CI evidence and remediation plan](docs/ci-results.md). The project is a local assessment prototype, not approved for production. Docker Compose and browser screenshot capture still have not been independently exercised.
