# TaskFlow — End-to-End DevOps Project

[![CI/CD](https://github.com/sdp03/taskflow-devops/actions/workflows/ci.yml/badge.svg)](https://github.com/sdp03/taskflow-devops/actions/workflows/ci.yml)
[![Terraform](https://github.com/sdp03/taskflow-devops/actions/workflows/terraform.yml/badge.svg)](https://github.com/sdp03/taskflow-devops/actions/workflows/terraform.yml)

A small Python web app (a task tracker) taken all the way from code to a production-style
Kubernetes deployment. The app is deliberately simple. The point of this repo is everything
**around** it: testing, containers, CI/CD, security scanning, Kubernetes, infrastructure as
code, GitOps and monitoring.

## What this project shows

| Area | What's here | Tools |
|---|---|---|
| Application | REST API + web UI, health checks, Prometheus metrics, structured logs | Python, Flask, SQLAlchemy, Gunicorn |
| Testing | 20 unit tests, ~97% coverage, CI fails below 85% | pytest, ruff |
| Containers | Multi-stage, non-root, health-checked image | Docker |
| Local environment | App + PostgreSQL + Prometheus + Grafana in one command | Docker Compose |
| CI/CD | Lint → test → build → smoke test → vulnerability scan → deploy to a real Kubernetes cluster → push image → GitOps update | GitHub Actions, Trivy, kind |
| Kubernetes | Helm chart with probes, autoscaling, disruption budget, security context, ingress, rolling updates | Helm, Kubernetes |
| Infrastructure as Code | VPC + EKS cluster on AWS | Terraform |
| GitOps | Cluster keeps itself in sync with Git | Argo CD |
| Monitoring | Dashboard and alert rules (down, error rate, latency) | Prometheus, Grafana |
| Supply chain | Automatic dependency updates, pre-commit hooks | Dependabot, pre-commit |

## Architecture

```mermaid
flowchart LR
    dev([Developer]) -->|git push| gh[GitHub repo]
    gh --> ci

    subgraph ci [GitHub Actions]
        direction TB
        t[Lint & unit tests] --> b[Build Docker image]
        h[Helm lint + kubeconform] --> b
        b --> s[Smoke test + Trivy scan]
        s --> k[Deploy to kind cluster<br/>helm test]
        k --> p[Push image to GHCR]
        p --> g[Commit new image tag<br/>to values-dev.yaml]
    end

    p --> ghcr[(GHCR<br/>container registry)]
    g --> gh
    gh -.watches.-> argo[Argo CD]

    subgraph eks [AWS EKS - built with Terraform]
        argo --> app[TaskFlow pods<br/>HPA 2-6 replicas]
        app --> db[(PostgreSQL)]
        prom[Prometheus] -->|scrapes /metrics| app
        graf[Grafana] --> prom
    end

    ghcr -.pull.-> app
    user([User]) -->|Ingress| app
```

## Repository layout

```
.
├── app/                    # Flask application
│   ├── taskflow/           #   app code: routes, DB models, metrics
│   ├── gunicorn.conf.py    #   production web server settings
│   └── requirements*.txt   #   pinned dependencies
├── tests/                  # pytest unit tests
├── Dockerfile              # multi-stage, non-root image
├── docker-compose.yml      # app + Postgres + Prometheus + Grafana
├── monitoring/             # Prometheus config, alert rules, Grafana dashboard
├── helm/taskflow/          # Helm chart (values for dev and prod)
├── k8s/kind-config.yaml    # local multi-node Kubernetes cluster
├── terraform/              # AWS VPC + EKS
├── argocd/                 # Argo CD Application (GitOps)
├── .github/workflows/      # CI/CD and Terraform pipelines
├── docs/                   # learning guide and AWS setup
└── Makefile                # shortcuts: make help
```

## Quick start

You need: Git, Docker, and Python 3.12+. For the Kubernetes parts also
[kind](https://kind.sigs.k8s.io/), [kubectl](https://kubernetes.io/docs/tasks/tools/) and
[Helm](https://helm.sh/docs/intro/install/).

### 1. Run the tests

```bash
make venv && source .venv/bin/activate
make lint test
```

### 2. Run the full stack with Docker Compose

```bash
make up        # builds the image and starts 4 containers
make load      # sends 100 requests so the dashboard has data
```

| Service | URL |
|---|---|
| TaskFlow | http://localhost:8000 |
| Prometheus | http://localhost:9090 (try the *Alerts* tab) |
| Grafana | http://localhost:3000 — login `admin` / `admin`, dashboard *TaskFlow Overview* |

`make down` stops everything.

### 3. Deploy to Kubernetes on your laptop

```bash
make kind-up        # 3-node cluster (1 control plane, 2 workers)
make kind-deploy    # build image, load into kind, helm install, helm test
kubectl -n taskflow get pods
kubectl -n taskflow port-forward svc/taskflow 8080:80   # open http://localhost:8080
make kind-down
```

### 4. Deploy to AWS (optional, costs money)

See [docs/aws-setup.md](docs/aws-setup.md): Terraform creates the VPC and EKS cluster,
Argo CD deploys the app from this repo, and `make tf-destroy` removes everything.

## API

| Method | Path | Description |
|---|---|---|
| GET | `/` | Web UI |
| GET | `/api/tasks` | List tasks |
| POST | `/api/tasks` | Create a task: `{"title": "Learn Helm"}` |
| GET | `/api/tasks/{id}` | Get one task |
| PATCH | `/api/tasks/{id}` | Update: `{"done": true}` or `{"title": "..."}` |
| DELETE | `/api/tasks/{id}` | Delete a task |
| GET | `/healthz` | Liveness probe — is the process alive? |
| GET | `/readyz` | Readiness probe — can it reach the database? |
| GET | `/version` | Version, git SHA, hostname of the pod that answered |
| GET | `/metrics` | Prometheus metrics |

## The CI/CD pipeline

Every pull request and every push to `main` runs [.github/workflows/ci.yml](.github/workflows/ci.yml):

1. **Lint & unit tests** — ruff and pytest. Fails if coverage drops below 85%.
2. **Helm lint & validation** — renders the chart for dev and prod and validates every manifest against the Kubernetes API schema.
3. **Build & scan** — builds the image, starts it and hits the API (smoke test), then scans it with Trivy. HIGH or CRITICAL vulnerabilities that have a fix fail the build.
4. **End-to-end on Kubernetes** — creates a throwaway kind cluster inside the runner, installs the Helm chart with PostgreSQL and runs `helm test`.
5. **Publish** *(main only)* — pushes `ghcr.io/sdp03/taskflow-devops:sha-<commit>` and `:latest`.
6. **GitOps update** *(main only)* — commits the new tag to `helm/taskflow/values-dev.yaml`. Argo CD notices the commit and rolls it out.

Terraform changes run [.github/workflows/terraform.yml](.github/workflows/terraform.yml):
`fmt`, `validate` and a Trivy misconfiguration scan. `plan` runs once AWS access is configured.

## Design decisions

- **Non-root, read-only containers.** The image runs as UID 10001; in Kubernetes the root filesystem is read-only and all Linux capabilities are dropped.
- **Separate liveness and readiness.** If the database goes down, pods stop receiving traffic (`/readyz` fails) but are not restarted in a loop (`/healthz` still passes).
- **Zero-downtime deploys.** `maxUnavailable: 0` rolling updates plus a PodDisruptionBudget.
- **Built-in Postgres for dev, managed database for prod.** `values-prod.yaml` turns off the in-cluster database and reads the connection string from a Secret (for Amazon RDS).
- **Immutable image tags.** Deployments use `sha-<commit>`, so every running version traces back to an exact commit.
- **No long-lived cloud keys.** The Terraform pipeline uses GitHub OIDC to assume an AWS role.

## Learn more

[docs/learning-guide.md](docs/learning-guide.md) explains every part of this repo, gives exercises
to extend it, and lists questions you should be able to answer about it.

## License

[MIT](LICENSE)
