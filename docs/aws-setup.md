# Deploying to AWS EKS

> **Cost warning.** An EKS cluster is billed by the hour even when idle: the control plane,
> the NAT gateway and the worker nodes (SPOT `t3.medium` by default). Expect roughly
> **US$5–6 per day**. Always run `make tf-destroy` when you finish a practice session, and set
> up an [AWS Budget alert](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-create.html) first.

## Prerequisites

- An AWS account and the [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), logged in (`aws sts get-caller-identity` works)
- [Terraform](https://developer.hashicorp.com/terraform/install) ≥ 1.5.7, kubectl, Helm

## 1. Create the infrastructure

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # adjust region etc.
terraform init
terraform plan          # read this! it lists every resource to be created
terraform apply         # ~15 minutes
$(terraform output -raw configure_kubectl)   # points kubectl at the new cluster
kubectl get nodes
```

What gets created: a VPC with 2 public and 2 private subnets across 2 availability zones,
one NAT gateway, an EKS cluster and a managed node group in the private subnets.

### Optional: remote state

Terraform state should not live on your laptop in a team. Create a bucket once:

```bash
aws s3api create-bucket --bucket taskflow-tfstate-<account-id> --region ap-south-1 \
  --create-bucket-configuration LocationConstraint=ap-south-1
aws s3api put-bucket-versioning --bucket taskflow-tfstate-<account-id> \
  --versioning-configuration Status=Enabled
```

Then uncomment the `backend "s3"` block in `terraform/versions.tf` and run `terraform init -migrate-state`.

## 2. Install Argo CD and deploy the app (GitOps)

```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl -n argocd rollout status deploy/argocd-server

kubectl apply -f argocd/application.yaml
```

Argo CD now deploys `helm/taskflow` with `values-dev.yaml`, and redeploys every time CI
commits a new image tag. Open the Argo CD UI:

```bash
kubectl -n argocd port-forward svc/argocd-server 8443:443
# user: admin, password:
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
```

> The GHCR package must be **public** (GitHub → your profile → Packages → taskflow-devops →
> Package settings → Change visibility), or add an `imagePullSecret`.

## 3. Monitoring on the cluster (optional)

```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace
```

Then set `serviceMonitor.enabled: true` in the values so Prometheus scrapes TaskFlow, and import
`monitoring/grafana/dashboards/taskflow.json` into Grafana.

## 4. Let GitHub Actions run `terraform plan` (optional)

The Terraform workflow runs `plan` once it can reach AWS. It uses OIDC, so no AWS keys are stored in GitHub:

1. In IAM, add an identity provider: `token.actions.githubusercontent.com`, audience `sts.amazonaws.com`.
2. Create a role that trusts it, restricted to this repo (`repo:sdp03/taskflow-devops:*`), with read access to the resources and the state bucket.
3. In the GitHub repo: Settings → Secrets and variables → Actions → **Variables**, add `AWS_ROLE_ARN` (and `AWS_REGION` if not `ap-south-1`).

## 5. Tear it all down

```bash
kubectl delete -f argocd/application.yaml   # removes the app and its load balancers first
make tf-destroy
```
