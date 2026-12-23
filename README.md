# Smart Transit & QR Ticketing System

A simplified public-transport ticketing system, deployed with a complete DevOps workflow:
**Code → GitHub → Jenkins → Automated Tests → Docker Images → Docker Hub → Kubernetes → Monitoring**

DevOps & Cloud Computing final project, Project 2.

## Team

University of Boumerdes, Computer Science Department, 5th-year Software Engineering. Team of four students; each has a primary role and their own GitHub account.

| Student | Number | Account | Role | Main contributions | Branches / PRs |
|---------|--------|---------|------|--------------------|----------------|
| AOUNE EL BABDA Mehdi | 31243808 | [Mehdy-AB](https://github.com/Mehdy-AB) | 1. Application/API developer | booking-service, validation-service, communication between them, docs | `feature/booking-service` (#1), `feature/validation-service` (#2), `docs/readme` |
| CHEIKHAOUI Ahmed Mahdi | 39147106 | [cheihkaouimahdii-hub](https://github.com/cheihkaouimahdii-hub) | 2. Database and storage engineer | PostgreSQL schema (`db/init.sql`), `.env.example`, Postgres Deployment, PVC, init ConfigMap | `feature/database` (#3) |
| BOULDJA Thiziri | 31081008 | [ingthiziri-gl](https://github.com/ingthiziri-gl) | 3. Containerization engineer | Dockerfiles, `.dockerignore`, `docker-compose.yml`, networking and volume | `feature/docker` (#4) |
| HAMOUCHE Nabil | 31243809 | [mangougang-byte](https://github.com/mangougang-byte) | 4. CI/CD and Kubernetes engineer | pytest tests, GitHub Actions CI, `Jenkinsfile`, `k8s/` manifests, `deploy.ps1`, scaling, recovery, monitoring | `feature/tests-ci` (#5), `demo/failing-test` (#6), `feature/k8s` (#7), `feature/jenkins` (#8), `fix/version-test` (#9) |

### Git workflow

- `main`: stable, release only. Jenkins deploys from it.
- `dev`: integration branch. Every feature branch is merged into `dev` through a Pull Request.
- Each PR is reviewed and merged by **another** account, and GitHub Actions CI must be green first.
- `dev` is merged into `main` with a release PR.

---

## 1. What the application does

1. **Create a booking:** a passenger gives a name, origin, destination and travel date.
2. **Generate a QR ticket:** every booking gets a unique ticket code (UUID), shown as a QR code PNG.
3. **Validate a ticket:** the QR code content is sent to the validation service.
4. **Block reuse:** the first scan is **ACCEPTED**. Every later scan of the same ticket is **REJECTED**. An unknown code returns **404**.
5. **Store everything:** bookings and every validation attempt are saved in PostgreSQL.

Payment is simulated (not implemented), as the assignment allows.

## 2. Technologies

| Area | Technology |
|------|------------|
| Services | Python 3.12, FastAPI, Uvicorn, `qrcode`, `httpx`, `psycopg` 3 |
| Database | PostgreSQL 16 (official `postgres:16-alpine` image) |
| Tests | pytest with FastAPI `TestClient` (the database and HTTP calls are replaced by fakes) |
| Containers | Docker, Docker Compose |
| CI/CD | Jenkins (declarative `Jenkinsfile`) for build, push and deploy; GitHub Actions for checks on every PR |
| Registry | Docker Hub |
| Orchestration | Kubernetes on Minikube |
| Monitoring | `kubectl logs/top/describe`, plus Prometheus metrics at `/metrics/` |

## 3. Architecture

```mermaid
flowchart LR
    user([Passenger / Swagger UI]) -->|POST /bookings<br/>GET /bookings/id/qr| B
    scanner([Scanner / Swagger UI]) -->|POST /validate| V
    V -->|GET /internal/tickets/code<br/>HTTP, service name| B
    B[booking-service<br/>FastAPI :8000] -->|SQL| DB[(PostgreSQL<br/>volume / PVC)]
    V[validation-service<br/>FastAPI :8001] -->|atomic UPDATE + INSERT| DB
```

```mermaid
flowchart LR
    dev[Developer] -->|git push / merge PR| gh[GitHub main]
    gh -->|webhook or poll| j[Jenkins]
    j --> t[Build + pytest]
    t -->|tests pass| img[docker build<br/>tag :git-sha]
    t -.->|tests fail| stop[[Pipeline stops<br/>no deployment]]
    img --> hub[Docker Hub]
    hub --> k8s[Minikube<br/>namespace transit]
```

**Deployment environment (Kubernetes, Minikube on Windows / Docker driver):**

```mermaid
flowchart TB
    client([Browser / curl]) -->|NodePort 30080<br/>or port-forward| BS
    client -->|NodePort 30081<br/>or port-forward| VS
    jenkins[Jenkins on the host<br/>kubectl + kubeconfig credential] -.->|kubectl apply<br/>rollout status| ns
    subgraph ns[namespace: transit]
        BS[Service booking-service<br/>NodePort] --> BP[Deployment booking-service<br/>1 pod, image :git-sha]
        VS[Service validation-service<br/>NodePort] --> VP[Deployment validation-service<br/>1-2 pods, image :git-sha]
        VP -->|http://booking-service:8000| BS
        BP --> PS[Service postgres<br/>ClusterIP :5432]
        VP --> PS
        PS --> PG[Deployment postgres<br/>postgres:16-alpine]
        PG --- PVC[(PVC postgres-data 1Gi)]
        CM[ConfigMap transit-config<br/>ConfigMap postgres-init] -.-> BP & VP & PG
        SEC[Secret db-secret] -.-> BP & VP & PG
    end
```

With Docker Compose the layout is the same, but on one bridge network (`transit-net`), with ports 8000/8001 published on the host and the `pgdata` named volume instead of the PVC.

**How the services communicate:** validation-service calls booking-service at `http://booking-service:8000`. This uses the Compose service name, or the Kubernetes Service DNS name. It checks that the ticket exists, then marks it as used with a single SQL statement:

```sql
UPDATE bookings SET used = TRUE, used_at = now()
WHERE ticket_code = $1 AND used = FALSE RETURNING id;
```

If no row is returned, the ticket was already used. Because this is one atomic statement, two scans arriving at the same time can't both be accepted.

### API endpoints

| Service | Method and path | Purpose |
|---------|-----------------|---------|
| booking | `POST /bookings` | Create a booking and return its `ticket_code` and `qr_url` |
| booking | `GET /bookings`, `GET /bookings/{id}` | List or read bookings |
| booking | `GET /bookings/{id}/qr` | QR code PNG |
| booking | `GET /internal/tickets/{code}` | Ticket lookup used by validation-service |
| validation | `POST /validate` `{"ticket_code": "..."}` | Returns ACCEPTED or REJECTED (404 if unknown, 503 if booking-service is down) |
| validation | `GET /validations` | Validation history |
| both | `GET /health`, `GET /metrics/` | Health check and Prometheus metrics |

Swagger UI is at `/docs` on each service.

## 4. Repository layout

```
booking-service/      FastAPI app, tests, Dockerfile
validation-service/   FastAPI app, tests, Dockerfile
db/init.sql           database schema (Compose)
docker-compose.yml    local deployment
Jenkinsfile           CI/CD pipeline
.github/workflows/    GitHub Actions CI (tests + docker build on PRs)
k8s/                  Kubernetes manifests (k8s/examples/ is never applied)
scripts/deploy.ps1    Kubernetes deployment script (used by Jenkins)
```

---

## 5. Run the tests locally

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r booking-service\requirements-dev.txt -r validation-service\requirements-dev.txt
cd booking-service;    ..\.venv\Scripts\python -m pytest -v; cd ..
cd validation-service; ..\.venv\Scripts\python -m pytest -v; cd ..
```

## 6. Run with Docker Compose

```powershell
copy .env.example .env          # then set your own POSTGRES_PASSWORD in .env
docker compose up -d --build
docker compose ps
```

- Booking Swagger UI: http://localhost:8000/docs
- Validation Swagger UI: http://localhost:8001/docs

Quick test in PowerShell:

```powershell
$b = Invoke-RestMethod -Method Post http://localhost:8000/bookings -ContentType 'application/json' `
     -Body '{"passenger_name":"Amina","origin":"Algiers","destination":"Boumerdes","travel_date":"2026-12-30"}'
start "http://localhost:8000$($b.qr_url)"                      # opens the QR code
$body = @{ ticket_code = $b.ticket_code } | ConvertTo-Json
Invoke-RestMethod -Method Post http://localhost:8001/validate -ContentType 'application/json' -Body $body  # ACCEPTED
Invoke-RestMethod -Method Post http://localhost:8001/validate -ContentType 'application/json' -Body $body  # REJECTED
```

- Logs: `docker compose logs -f validation-service`
- Persistence: run `docker compose down` and then `docker compose up -d`. The bookings are still there, because they are stored in the `pgdata` volume. Running `down -v` deletes the volume.

---

## 7. Kubernetes (Minikube)

```powershell
minikube start --driver=docker --memory=3000 --cpus=2
minikube addons enable metrics-server

kubectl apply -f k8s/00-namespace.yaml
# Secret created by command: the password is never stored in Git
kubectl -n transit create secret generic db-secret `
  --from-literal=POSTGRES_DB=transit `
  --from-literal=POSTGRES_USER=transit `
  --from-literal=POSTGRES_PASSWORD=<choose-a-password>

# Deploy a version that is already pushed to Docker Hub (Jenkins does exactly this)
.\scripts\deploy.ps1 -DockerUser <dockerhub-user> -Tag <git-sha>

kubectl -n transit get pods,svc,pvc,configmap,secret
minikube service booking-service -n transit --url
minikube service validation-service -n transit --url
```

On Windows with the Docker driver, `minikube service` keeps the terminal open while the tunnel runs. Another option is port-forward, in two terminals:

```powershell
kubectl -n transit port-forward svc/booking-service 18000:8000      # http://localhost:18000/docs
kubectl -n transit port-forward svc/validation-service 18001:8001   # http://localhost:18001/docs
```

To test on Minikube without Docker Hub, load the images built by Compose directly:

```powershell
docker compose build
minikube image load local/transit-booking-service:dev
minikube image load local/transit-validation-service:dev
.\scripts\deploy.ps1 -DockerUser local -Tag dev
```

| Kubernetes object | Purpose |
|-------------------|---------|
| `Deployment` booking-service, validation-service, postgres | One for each service |
| `Service` booking-service and validation-service (NodePort 30080 and 30081), postgres (ClusterIP) | Internal DNS and external access |
| `ConfigMap` transit-config | DB host and port, booking-service URL, log level |
| `ConfigMap` postgres-init | Database schema |
| `Secret` db-secret | DB name, user and password |
| `PersistentVolumeClaim` postgres-data (1Gi) | Keeps the data when the pod restarts |

Probes on `/health` (readiness and liveness) and CPU and memory requests and limits are set on every container.

### Demo commands

```powershell
# Scaling a stateless service
kubectl -n transit scale deployment validation-service --replicas=2
kubectl -n transit get pods -l app=validation-service -o wide

# Self-healing: delete a pod and watch Kubernetes recreate it
kubectl -n transit delete pod -l app=booking-service
kubectl -n transit get pods -w

# Data survives a database pod restart (PVC)
kubectl -n transit delete pod -l app=postgres

# Monitoring
kubectl -n transit logs deploy/validation-service --tail=20
kubectl -n transit describe deployment booking-service
kubectl -n transit top pods
kubectl -n transit rollout history deployment/booking-service
```

---

## 8. Jenkins CI/CD pipeline

| # | Stage | What it does |
|---|-------|--------------|
| 1 | Checkout | `checkout scm` and stores the short commit SHA in `GIT_SHORT` |
| 2 | Build | Creates a virtualenv and installs the dependencies of both services |
| 3 | Test | `pytest` for each service, with JUnit reports. **If a test fails, the pipeline stops and nothing is deployed.** |
| 4 | Build Docker Images | `docker build -t <user>/transit-<service>:<git-sha>` |
| 5 | Tag Images | Adds the `latest` and `build-<number>` tags. The version tag is the Git SHA. |
| 6 | Push Images | `docker login` with Jenkins credentials, then `docker push --all-tags` |
| 7 | Deploy | `scripts/deploy.ps1` applies the manifests with the new image tag and waits for `kubectl rollout status` |

**Trigger:** `pollSCM('H/2 * * * *')` checks GitHub every 2 minutes and runs on every new commit to `main`. To start builds instantly instead, expose Jenkins with `ngrok http 8080`, then add a GitHub webhook pointing to `https://<ngrok-url>/github-webhook/` and tick *GitHub hook trigger* in the job.

### Jenkins setup (Windows)

1. Install Jenkins LTS, with Java 17 or 21. Run the Jenkins service as **your own Windows user**, so it can use Docker Desktop, Python and the Minikube certificates.
2. Install the plugins: *Pipeline, Git, GitHub, Credentials Binding, JUnit, Timestamper*.
3. Add these credentials:
   - `dockerhub-creds`: *Username with password*, using your Docker Hub user and an **access token**
   - `kubeconfig`: *Secret file*, uploading `%USERPROFILE%\.kube\config` (Minikube must be running)
4. Create a new **Pipeline** job. Choose *Pipeline script from SCM*, then Git, then the repo URL, branch `*/main`, and script path `Jenkinsfile`.

### Required pipeline demos

| Demo | How |
|------|-----|
| ✅ Successful run | Push to `main`. All 7 stages turn green, and the pods run the new `<git-sha>` image. |
| ❌ Failing test blocks deployment | On a branch, change an assertion in `validation-service/tests/test_validation.py`, for example expect `"ACCEPTED"` on the second scan. Merge it. The pipeline stops at **Test** and the Docker, Push and Deploy stages are skipped. Then revert. |
| 🔄 Application update | Change `APP_VERSION` in `booking-service/app/main.py` to `"1.1"` and push. Once Jenkins has deployed it, `/health` returns `"version": "1.1"`. |

Images on Docker Hub: `https://hub.docker.com/r/<dockerhub-user>/transit-booking-service` and `https://hub.docker.com/r/<dockerhub-user>/transit-validation-service`

### Evidence: Jenkins runs (2026-12-22)

Jenkins 2.580.3 on Windows, polling `main`. Images: [mehdiaeb/transit-booking-service](https://hub.docker.com/r/mehdiaeb/transit-booking-service/tags), [mehdiaeb/transit-validation-service](https://hub.docker.com/r/mehdiaeb/transit-validation-service/tags).

| Build | Trigger | Commit | Result |
|-------|---------|--------|--------|
| #1 | manual (first run) | `ae9fc7b` release v1.0 | ✅ all 7 stages, 13 tests, images `:ae9fc7b` + `:build-1` pushed and deployed |
| #2 | SCM change (PR #12, intentionally failing test) | `e4a4d44` | ❌ stopped at **Test**; Build/Tag/Push/Deploy **skipped**; pods kept `:ae9fc7b` |
| #3 | SCM change (PR #13, revert) | `165f120` | ✅ deployed `:165f120` |
| #4 | SCM change (PR #14, `APP_VERSION` 1.0 → 1.1) | `f04adc4` | ✅ deployed `:f04adc4`; Swagger shows 1.1 |

| Successful run (#1) | Tests (#1) |
|---|---|
| ![](docs/screenshots/01-jenkins-build1-success.png) | ![](docs/screenshots/02-jenkins-build1-tests.png) |
| **Failing test stops the pipeline (#2)** | **Failed test detail (#2)** |
| ![](docs/screenshots/03-jenkins-build2-test-failed.png) | ![](docs/screenshots/04-jenkins-build2-failing-test.png) |
| **Before update: v1.0 on Kubernetes** | **After update: v1.1 on Kubernetes** |
| ![](docs/screenshots/05-k8s-booking-before-update-v1.0.png) | ![](docs/screenshots/07-k8s-booking-after-update-v1.1.png) |
| **Update deployed by Jenkins (#4)** | **Build history** |
| ![](docs/screenshots/06-jenkins-build4-update-deployed.png) | ![](docs/screenshots/08-jenkins-build-history.png) |

Docker Hub tags (git SHA + build number): ![](docs/screenshots/09-dockerhub-tags.png)

---

### GitHub Actions (PR checks)

`.github/workflows/ci.yml` runs on every Pull Request and push to `dev` and `main`:

1. `pytest` for each service (two parallel jobs)
2. `docker build` of both images, **only if the tests pass**
3. `docker compose config` to check the Compose file

PR #6 (`demo/failing-test`) shows a failing test: the test job went red, the Docker build job was skipped, the reviewer requested changes, and the PR was only merged after the fix turned CI green.

Actions does not push images or deploy. That is Jenkins' job, because it needs access to the local Minikube cluster.

---

## 9. Security notes

- No passwords in Git. The real values are in `.env` (ignored by Git), the Kubernetes `Secret` (created by command) and Jenkins credentials.
- Containers run as a non-root user (UID 10001) on slim base images.
- CPU and memory limits are set on every Kubernetes container.

---

## 10. Monitoring

| What | How |
|------|-----|
| Container logs | `docker compose logs -f validation-service`, `kubectl -n transit logs deploy/validation-service` |
| Pod and deployment status | `kubectl -n transit get pods`, `kubectl -n transit describe deployment booking-service`, `kubectl -n transit rollout history deployment/booking-service` |
| Health | `/health` on each service, used by the Docker `HEALTHCHECK` and the Kubernetes readiness/liveness probes |
| **Number of ticket validations** (Project 2 requirement) | Prometheus counter `ticket_validations_total{result="ACCEPTED|REJECTED|INVALID"}` at `GET /metrics/` on validation-service, plus `bookings_created_total` on booking-service |

```bash
curl -s localhost:8001/metrics/ | grep ^ticket_validations_total
```

A Prometheus/Grafana server (optional bonus) is not deployed. The services already expose the metrics, so it can be added later.

## 11. Evidence (screenshots)

All screenshots are in [docs/screenshots/](docs/screenshots/). The Jenkins ones are in section 8. Terminal output was captured from real runs on 2026-12-22 and shown as a page so it could be screenshotted.

| Docker Compose: stack running | Docker Compose: end-to-end test |
|---|---|
| ![](docs/screenshots/10-compose-up.png) | ![](docs/screenshots/11-compose-e2e.png) |
| **Kubernetes: pods, services, PVC, ConfigMaps, Secret** | **Kubernetes: using the app + QR + validation counter** |
| ![](docs/screenshots/12-k8s-objects.png) | ![](docs/screenshots/13-k8s-app-usage.png) |
| **Kubernetes: logs (service-to-service call)** | **Kubernetes: scaling to 2 replicas** |
| ![](docs/screenshots/14-k8s-logs.png) | ![](docs/screenshots/15-k8s-scaling.png) |
| **Kubernetes: pod recovery + PVC persistence** | **GitHub: pull requests** |
| ![](docs/screenshots/16-k8s-recovery-pvc.png) | ![](docs/screenshots/17-github-pull-requests.png) |
| **GitHub: PR review with failing CI (#6)** | **GitHub: commits by each account** |
| ![](docs/screenshots/18-github-pr6-review-ci.png) | ![](docs/screenshots/19-github-commits.png) |
| **GitHub: contributions of the four accounts** | |
| ![](docs/screenshots/20-github-contributors.png) | |

Registry links: [transit-booking-service](https://hub.docker.com/r/mehdiaeb/transit-booking-service/tags), [transit-validation-service](https://hub.docker.com/r/mehdiaeb/transit-validation-service/tags).

## 12. Technical report

The final technical report (PDF) is [docs/report/Smart-Transit-Technical-Report.pdf](docs/report/Smart-Transit-Technical-Report.pdf).

## 13. Acknowledgements

As section 10 of the assignment allows, this project used outside help, acknowledged here:

- **AI assistant:** Claude (Anthropic) was used to help write the code, configuration and documentation, and to script the GitHub workflow and the Jenkins demonstrations. The team is responsible for all of it, and each student must be able to explain every part during the defense.
- **Official documentation:** FastAPI, Docker, Docker Compose, Jenkins Pipeline, Kubernetes and Minikube.
- **Open-source libraries:** FastAPI, Uvicorn, psycopg, qrcode, httpx, prometheus-client, pytest.
