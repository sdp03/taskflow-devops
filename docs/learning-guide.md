# Learning guide

This guide walks through the project in the order the code travels: from your editor to a
running pod. For each part it explains **what** it is, **why** it's done that way, and gives you
an **exercise**. Do the exercises yourself; changing things and watching the pipeline react is
how this becomes your project and not just a repo you can point at.

---

## 1. The application (`app/`)

A Flask REST API that stores tasks in a database. The DevOps-relevant parts:

- **Configuration from environment variables** (`config.py`). The same image runs everywhere;
  only `DATABASE_URL`, `APP_ENV` and `LOG_LEVEL` change. This is the
  [12-factor app](https://12factor.net/config) idea.
- **Health endpoints** (`routes.py`). `/healthz` answers "is the process alive?" and
  `/readyz` answers "can it do useful work (reach the database)?". Kubernetes uses them
  differently (section 5).
- **Metrics** (`metrics.py`). Counts requests and measures latency per endpoint, in the format
  Prometheus reads. Gunicorn runs several worker processes, so `gunicorn.conf.py` sets up
  *multiprocess mode* — otherwise each scrape would only see one worker's numbers.
- **Retry on startup** (`db.py`). Containers start in any order; the app waits up to 60s for
  the database instead of crashing.

**Exercise:** add a `GET /api/stats` endpoint that returns how many tasks are done vs. open.
Write a test for it first, watch it fail, then make it pass.

## 2. Tests and linting (`tests/`, `pyproject.toml`)

`pytest` runs 20 tests, each with a fresh throwaway database. `--cov-fail-under=85` makes
the build fail if coverage drops. `ruff` checks style and some security rules (the `S` rules
come from Bandit).

**Exercise:** delete one test and run `make test`. Does coverage still pass? Put it back.

## 3. The Docker image (`Dockerfile`)

- **Multi-stage build.** Stage 1 installs dependencies; stage 2 copies only the finished
  virtual environment. Build tools never reach the final image, so it is smaller and has
  less to attack.
- **Non-root user** (UID 10001). If someone breaks into the app, they are not root in the container.
- **`apt-get upgrade`** picks up OS security fixes released after the base image was built.
- **`HEALTHCHECK`** lets Docker (and Compose) know whether the container actually works.
- **`.dockerignore`** keeps tests, docs and `.git` out of the build context.
- **Layer order.** `requirements.txt` is copied and installed *before* the app code, so
  changing code doesn't reinstall every dependency.

**Exercise:** run `docker build -t taskflow:local .` twice; the second build is almost
instant. Now change a line in `routes.py` and rebuild — which steps are cached? Run
`docker history taskflow:local` and `docker image ls` to see the layers and size.

## 4. Docker Compose and monitoring (`docker-compose.yml`, `monitoring/`)

Four containers on one network. They find each other by service name (`db`, `app`,
`prometheus`). `depends_on: condition: service_healthy` waits for Postgres to be ready.

Prometheus **scrapes** `app:8000/metrics` every 15s and evaluates `alerts.yml`. Grafana is
**provisioned** from files, so the data source and dashboard exist on first start with no clicking.

**Exercise:** run `make up && make load`, open Grafana and watch the graphs. Then run
`docker compose stop app`. After about a minute, Prometheus → Alerts shows `TaskFlowDown`
firing. Start it again and watch it resolve.

## 5. Kubernetes and Helm (`helm/taskflow/`)

Helm is a template engine and package manager for Kubernetes YAML. `values.yaml` holds the
settings; `values-dev.yaml` and `values-prod.yaml` override them per environment.

| Object | Why it's there |
|---|---|
| Deployment | Runs N copies of the app; replaces them gradually on upgrade (`maxUnavailable: 0` means zero downtime) |
| Service | One stable address in front of the changing set of pods |
| Probes | **startup**: give the app time to boot. **liveness**: restart if stuck. **readiness**: stop sending traffic while it can't reach the DB |
| HorizontalPodAutoscaler | Adds pods when CPU goes above 70%, removes them when it drops |
| PodDisruptionBudget | During node maintenance, at least 1 pod stays up |
| securityContext | Non-root, read-only root filesystem, all Linux capabilities dropped |
| Secret | Database password, generated on install and kept across upgrades (`lookup`) |
| StatefulSet (Postgres) | A pod with a stable name and its own persistent disk |
| Ingress | Routes `taskflow.example.com` to the Service (prod) |
| `helm test` | A pod that calls the API after install to prove it works |

**Exercises:**
1. `make kind-up && make kind-deploy`, then `kubectl -n taskflow delete pod -l app.kubernetes.io/component=api`. Watch with `kubectl get pods -w` as Kubernetes recreates it.
2. Delete the Postgres pod. What happens to `/readyz` on the app pods, and do they restart? Why not?
3. Run `helm template taskflow helm/taskflow -f helm/taskflow/values-prod.yaml` and read what Helm generates.
4. Change `replicaCount` to 3 in `values-dev.yaml`, run `helm upgrade`, then `helm rollback taskflow 1 -n taskflow`.

## 6. CI/CD (`.github/workflows/`)

Read `ci.yml` top to bottom; each job has a name that says what it does. Ideas worth understanding:

- **Fail fast.** Cheap checks (lint, tests) run first; expensive ones (Kubernetes) only if those pass.
- **Build once, promote.** The image tested in kind is built from the same commit that gets
  pushed to GHCR. Its tag is the commit SHA, never only `latest`.
- **Shift-left security.** Trivy scans the image on every pull request, not after release.
- **Real deployment test.** The `e2e` job creates a Kubernetes cluster inside the GitHub
  runner and runs the same Helm chart you use in production.
- **Least privilege.** The workflow token is read-only by default; only the jobs that push an
  image or a commit ask for `packages: write` / `contents: write`.
- **Concurrency.** A new push cancels the older run on the same branch.

**Exercises:**
1. Open a pull request that breaks a test. Watch the pipeline stop at the first job.
2. Change `ignore-unfixed: true` to `false` in the Trivy step. How many more findings appear? Why might a team choose to ignore unfixed ones?
3. Add a job that only runs on tags (`v*`) and pushes the image as `:v1.0.0` — a release pipeline.

## 7. Terraform (`terraform/`)

Infrastructure described as code, reviewed in pull requests like any other code. It uses the
community modules for [VPC](https://registry.terraform.io/modules/terraform-aws-modules/vpc/aws)
and [EKS](https://registry.terraform.io/modules/terraform-aws-modules/eks/aws) rather than
hundreds of raw resources.

Key ideas: **state** (Terraform's record of what exists — keep it in S3 for a team),
**plan before apply**, **modules**, **variables with validation**, **outputs**, and
**default tags** so every resource shows its project in the AWS bill.

**Exercise:** without an AWS account you can still run `terraform init -backend=false` and
`terraform validate`. Add a variable for the number of availability zones and use it in `local.azs`.

## 8. GitOps with Argo CD (`argocd/`)

In push-based CD, the pipeline runs `kubectl apply` against the cluster, so the pipeline needs
cluster credentials. In GitOps, **Git is the source of truth**: the pipeline only commits a new
image tag, and Argo CD (running inside the cluster) pulls the change and applies it.
`selfHeal: true` means a manual `kubectl edit` gets reverted to what Git says.

---

## Questions you should be able to answer about this project

1. Walk me through what happens from `git push` to the new version running.
2. Why two stages in the Dockerfile? Why a non-root user?
3. What's the difference between liveness and readiness probes? What would go wrong if `/healthz` checked the database?
4. How does a rolling update avoid downtime? What does the PodDisruptionBudget add?
5. Where is the database password, and how does it reach the app?
6. Why tag images with the commit SHA instead of `latest`?
7. What does Trivy check, and what do you do when it fails the build?
8. What's Terraform state, and why keep it remotely with locking?
9. Push-based deploys vs. GitOps — trade-offs?
10. Which metrics would you alert on for a web service, and why these three?

## Ideas to extend it

- Add **Amazon RDS** to the Terraform and point `values-prod.yaml` at it via External Secrets Operator
- Add **cert-manager** + Let's Encrypt for HTTPS on the Ingress
- **Sign images** with cosign and generate an SBOM in CI
- Add a **staging** environment with manual approval before prod (GitHub Environments)
- Ship logs to **Loki** and add a logs panel to the Grafana dashboard
- Load-test with **k6** and watch the HPA scale out
