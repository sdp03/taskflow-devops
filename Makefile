# Shortcuts for everyday tasks. Run `make help` to see them all.

IMAGE ?= taskflow:local
CLUSTER ?= taskflow
NAMESPACE ?= taskflow

.DEFAULT_GOAL := help

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

venv: ## Create a virtualenv and install dev dependencies
	python3 -m venv .venv && . .venv/bin/activate && pip install -r app/requirements-dev.txt

lint: ## Lint and format-check the Python code
	ruff check . && ruff format --check .

fmt: ## Auto-format Python and Terraform
	ruff format . && ruff check --fix .
	terraform -chdir=terraform fmt -recursive

test: ## Run unit tests with coverage
	pytest

run: ## Run the app locally on http://localhost:8000 (SQLite)
	cd app && flask --app wsgi run --port 8000 --debug

build: ## Build the Docker image
	docker build -t $(IMAGE) --build-arg GIT_SHA=$$(git rev-parse --short HEAD 2>/dev/null || echo local) .

up: ## Start app + Postgres + Prometheus + Grafana with Docker Compose
	docker compose up -d --build
	@echo "App: http://localhost:8000  Prometheus: http://localhost:9090  Grafana: http://localhost:3000 (admin/admin)"

down: ## Stop the Docker Compose stack
	docker compose down

load: ## Send some traffic so the Grafana dashboard has data
	@for i in $$(seq 1 50); do \
		curl -s -o /dev/null -X POST -H 'Content-Type: application/json' -d "{\"title\":\"task $$i\"}" localhost:8000/api/tasks; \
		curl -s -o /dev/null localhost:8000/api/tasks; \
	done; echo "sent 100 requests"

kind-up: ## Create a local Kubernetes cluster with kind
	kind create cluster --name $(CLUSTER) --config k8s/kind-config.yaml

kind-deploy: build ## Build the image, load it into kind and install the Helm chart
	kind load docker-image $(IMAGE) --name $(CLUSTER)
	helm upgrade --install taskflow helm/taskflow -f helm/taskflow/values-dev.yaml \
		--set image.repository=$(word 1,$(subst :, ,$(IMAGE))) \
		--set image.tag=$(word 2,$(subst :, ,$(IMAGE))) \
		--set image.pullPolicy=Never \
		-n $(NAMESPACE) --create-namespace --wait
	helm test taskflow -n $(NAMESPACE)
	@echo "Run: kubectl -n $(NAMESPACE) port-forward svc/taskflow 8080:80"

kind-down: ## Delete the kind cluster
	kind delete cluster --name $(CLUSTER)

tf-plan: ## Terraform plan for the AWS EKS infrastructure
	terraform -chdir=terraform init && terraform -chdir=terraform plan

tf-destroy: ## Destroy the AWS infrastructure (stops the billing!)
	terraform -chdir=terraform destroy

.PHONY: help venv lint fmt test run build up down load kind-up kind-deploy kind-down tf-plan tf-destroy
