# Test Report — Smart Transit & QR Ticketing System

This report lists what was tested on this code and the results. Everything below was run on 2026-12-22, on Windows 10 with Docker Desktop and Minikube.

**Summary:** the application, the automated tests, Docker Compose, Docker Hub and the Kubernetes deployment all work. The Jenkins pipeline was run for real: success, failing-test block, and an automatic update (section 9).

---

## 1. Test environment

| Component | Version / detail |
|-----------|------------------|
| OS | Windows 10 Pro (10.0.19045) |
| Python (local tests) | 3.14.0 |
| Python (Docker images) | 3.12-slim |
| Docker | Docker Desktop (Engine + Compose v2) |
| Kubernetes | Minikube v1.39.0 (Docker driver, 3 GB RAM, 2 CPUs), Kubernetes v1.37.0 |
| kubectl | 1.34.1 |
| Database | PostgreSQL 16 (`postgres:16-alpine`) |
| Registry | Docker Hub (`mehdiaeb`) |

---

## 2. Automated tests (pytest)

Command: `python -m pytest -v`, run in each service folder.

The tests replace the database and the HTTP call between services with fakes, so they run without PostgreSQL.

### booking-service: 7/7 passed

| Test | Checks that... | Result |
|------|----------------|--------|
| `test_health` | `/health` returns 200 and `status: ok` | ✅ Pass |
| `test_create_booking_returns_unique_ticket` | two bookings get different ticket codes, start unused, and include a QR URL | ✅ Pass |
| `test_same_origin_and_destination_rejected` | origin = destination is refused (422), ignoring upper/lower case | ✅ Pass |
| `test_qr_is_png` | the QR endpoint returns a real PNG image | ✅ Pass |
| `test_internal_ticket_lookup` | a known code is found; a malformed or unknown code returns 404 | ✅ Pass |
| `test_unknown_booking_404` | an unknown booking ID returns 404 for the booking and its QR code | ✅ Pass |
| `test_health_reports_version` | `/health` returns the version from `APP_VERSION` | ✅ Pass |

### validation-service: 6/6 passed

| Test | Checks that... | Result |
|------|----------------|--------|
| `test_health` | `/health` returns `status: ok` | ✅ Pass |
| `test_first_scan_is_accepted` | the first scan of a valid ticket returns ACCEPTED with the passenger's details | ✅ Pass |
| `test_second_scan_is_rejected` | the second scan of the same ticket returns REJECTED | ✅ Pass |
| `test_unknown_ticket_returns_404_and_is_recorded` | an unknown code returns 404 and is saved as INVALID | ✅ Pass |
| `test_booking_service_down_returns_503` | if booking-service is unreachable, the response is 503 | ✅ Pass |
| `test_history_lists_attempts` | the history lists every attempt, newest first | ✅ Pass |

**Total: 13 passed, 0 failed.**

There was one warning, which does not affect the results. It is a Starlette deprecation notice about `httpx` in the test client.

---

## 3. Docker images

| Check | Result |
|-------|--------|
| `booking-service` image builds from its Dockerfile | ✅ |
| `validation-service` image builds from its Dockerfile | ✅ |
| Containers run as a non-root user (UID 10001) | ✅ (set in the Dockerfile) |
| Docker `HEALTHCHECK` on `/health` | ✅ Containers reported `health: starting`, then healthy |

---

## 4. Docker Compose (full stack)

Command: `docker compose up -d --build`

| Check | Result |
|-------|--------|
| All three containers start (postgres, booking-service, validation-service) | ✅ |
| PostgreSQL healthcheck passes before the services start (`depends_on: service_healthy`) | ✅ |
| Schema created automatically from `db/init.sql` | ✅ |
| Services reach each other by service name (`http://booking-service:8000`, `postgres`) | ✅ |
| Passwords come from `.env`, not from the code | ✅ |

### End-to-end scenario on Compose

| Step | Request | Expected | Actual |
|------|---------|----------|--------|
| 1 | `POST :8000/bookings` (Amina, Algiers → Boumerdes) | booking with a unique code, `used=false` | ✅ id=1, UUID code, `used=False` |
| 2 | `GET :8000/bookings/1/qr` | PNG image | ✅ `image/png`, 691 bytes |
| 3 | `POST :8001/validate` with the code | ACCEPTED | ✅ ACCEPTED, "Ticket valid, have a good trip" |
| 4 | Same request again | REJECTED | ✅ REJECTED, "Ticket already used" |
| 5 | `POST :8001/validate` with `"fake"` | 404 | ✅ HTTP 404 |
| 6 | `GET :8001/validations` | 3 attempts recorded | ✅ ACCEPTED, REJECTED, INVALID |
| 7 | `GET :8001/metrics/` | counters by result | ✅ `ticket_validations_total` = 1 each for ACCEPTED, REJECTED, INVALID |

### Persistence on Compose

| Step | Result |
|------|--------|
| `docker compose down`, then `docker compose up -d` (volume kept) | ✅ Booking id=1 still present and still `used=True` |

---

## 5. Container registry (Docker Hub)

| Check | Result |
|-------|--------|
| `docker login` to Docker Hub | ✅ Login succeeded (the first attempt failed on a temporary DNS error; the retry worked) |
| Push `mehdiaeb/transit-booking-service:v1.0` and `:latest` | ✅ digest `sha256:7e8d3d22…` |
| Push `mehdiaeb/transit-validation-service:v1.0` and `:latest` | ✅ digest `sha256:578afd4b…` |
| Images use a version tag, not only `latest` | ✅ `v1.0`. Jenkins will use the Git commit SHA. |

---

## 6. Kubernetes (Minikube)

Deployment command: `.\scripts\deploy.ps1 -DockerUser mehdiaeb -Tag v1.0`

### Deployment

| Check | Result |
|-------|--------|
| Namespace `transit` created | ✅ |
| Secret `db-secret` created by command (not stored in Git) | ✅ |
| ConfigMaps `transit-config` and `postgres-init` applied | ✅ |
| PVC `postgres-data` (1Gi) | ✅ Bound |
| Deployments `postgres`, `booking-service` and `validation-service` roll out | ✅ All "successfully rolled out" |
| Services: booking NodePort 30080, validation NodePort 30081, postgres ClusterIP | ✅ |
| Images pulled from Docker Hub (`mehdiaeb/...:v1.0`) | ✅ All deployments ready with the Docker Hub images |
| Readiness and liveness probes on `/health` | ✅ Pods became Ready; probe calls visible in the logs |

### Required Kubernetes demonstrations

| Demonstration | What was done | Result |
|---------------|---------------|--------|
| Use the deployed app | Booking created through port-forward (Yacine, Oran → Algiers) | ✅ id=1, UUID code |
| Communication between services | Validated that ticket on Kubernetes | ✅ First scan ACCEPTED, second REJECTED |
| Scale to 2 replicas | `kubectl scale deployment validation-service --replicas=2` | ✅ 2 pods Running |
| Pod recovery | Deleted the booking-service pod | ✅ New pod created right away, Running in about 18 s |
| Data survives a restart (PVC) | Deleted the postgres pod | ✅ After restart, booking id=1 still present with `used=True` |
| Monitoring with logs and status | `kubectl logs`, `kubectl get pods` | ✅ Logs show requests and health checks |

---

## 7. Bug found and fixed during testing

| Problem | Cause | Fix |
|---------|-------|-----|
| `deploy.ps1` failed at the very end, after a successful deploy | PowerShell turned `pods,svc,pvc` into a list, so kubectl looked for pods named "svc" and "pvc" | Quoted the argument: `get "pods,svc,pvc"`. Re-ran it, and it completed successfully. |

---

## 8. GitHub workflow and GitHub Actions

Repository: https://github.com/Mehdy-AB/smart-transit-qr

| Check | Result |
|-------|--------|
| Four accounts, each with its own branches and commits | ✅ Mehdy-AB, cheihkaouimahdii-hub, ingthiziri-gl, mangougang-byte |
| PRs into `dev`, each reviewed and merged by a different account | ✅ PRs #1 to #9 |
| Actions CI on every PR: pytest, then docker build, then compose check | ✅ Green on #5, #7, #8, #9 |
| Failing test blocks the build (PR #6) | ✅ Booking tests failed, docker build job **skipped**, changes requested; green after the fix commit |
| No secrets committed (`.env` ignored, Secret created by command) | ✅ |

---

## 9. Jenkins pipeline (run on 2026-12-22)

Jenkins 2.580.3 (`java -jar jenkins.war`, JDK 21, running as the Windows user), job `smart-transit`, *Pipeline script from SCM* on `main`, credentials `dockerhub-creds` and `kubeconfig`.

| Demo | Build | Result |
|------|-------|--------|
| Successful run | #1 (manual) | ✅ 7/7 stages, 13 tests, pushed `:ae9fc7b` and `:build-1`, rolled out on Minikube |
| Automatic trigger (`pollSCM`) | #2, #3, #4 | ✅ "Started by an SCM change", about 40 s after each merge into `main` |
| Failing test blocks deployment | #2 (PR #12) | ✅ `test_second_scan_is_rejected` failed; Build/Tag/Push/Deploy skipped; pods stayed on `:ae9fc7b` |
| Back to green | #3 (PR #13, revert) | ✅ deployed `:165f120` |
| Application update | #4 (PR #14, version 1.1) | ✅ deployed `:f04adc4`; `/docs` shows 1.1 (before: 1.0) |

Screenshots: [docs/screenshots/](docs/screenshots/).

Note: `docker push --all-tags` also re-pushes any other local tag of the image (here the old `v1.0`, same digest). Harmless, but worth knowing.

## 10. Not tested yet

| Item | Status | What's needed |
|------|--------|---------------|
| `kubectl top pods` | ⏳ | `minikube addons enable metrics-server` |
| Prometheus / Grafana server (optional bonus) | ⏳ | The services already expose `/metrics/`; no Prometheus server is deployed |

---

## 11. How to repeat these tests

```powershell
# Unit tests
python -m venv .venv
.\.venv\Scripts\pip install -r booking-service\requirements-dev.txt -r validation-service\requirements-dev.txt
cd booking-service;    ..\.venv\Scripts\python -m pytest -v; cd ..
cd validation-service; ..\.venv\Scripts\python -m pytest -v; cd ..

# Docker Compose
copy .env.example .env      # set POSTGRES_PASSWORD
docker compose up -d --build

# Kubernetes
minikube start --driver=docker --memory=3000 --cpus=2
kubectl apply -f k8s/00-namespace.yaml
kubectl -n transit create secret generic db-secret --from-literal=POSTGRES_DB=transit --from-literal=POSTGRES_USER=transit --from-literal=POSTGRES_PASSWORD=<password>
.\scripts\deploy.ps1 -DockerUser mehdiaeb -Tag v1.0
```

The full end-to-end and demo commands are in [README.md](README.md), sections 6 and 7.
