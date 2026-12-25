# Autonomous Release Orchestration Platform

An automated pipeline that takes code from GitHub to Kubernetes, verifies each
release with real metrics, and rolls back automatically when it is unhealthy.

## Architecture

flowchart LR
  Dev[Developer push] --> GH[GitHub app repo]
  GH --> CI[GitHub Actions<br/>test, build, Trivy scan]
  CI --> REG[GHCR image registry]
  CI --> GO[GitOps repo<br/>Kustomize overlays]
  GO --> ARGO[ArgoCD]
  ARGO --> DEV[dev namespace<br/>canary rollout]
  DEV --> PROM[Prometheus<br/>error rate check]
  PROM -->|fail| RB[Automatic rollback]
  PROM -->|pass| APPR[Manual approval]
  APPR --> GO
  ARGO --> PROD[prod namespace<br/>canary rollout]
  CI --> SL[Slack]
  ARGO --> SL
## Flow

1. Push to `main` triggers GitHub Actions.
2. CI runs pytest, builds the image, scans it with Trivy, and pushes it to GHCR
   tagged with the commit SHA. A vulnerable image is never pushed.
3. CI commits the new tag to the GitOps repo (`overlays/dev`).
4. ArgoCD syncs the change and Argo Rollouts runs a canary: 10%, analysis,
   50%, analysis, 100%.
5. An AnalysisTemplate queries Prometheus for the canary's 5xx ratio. Above 5%
   fails the analysis and aborts the rollout.
6. Promotion to production needs a manual approval (GitHub `production`
   environment). CI then commits the tag to `overlays/prod`.
7. Slack is notified by GitHub Actions and ArgoCD Notifications.

## Tech stack

| Area | Tools |
|---|---|
| App | Python, FastAPI, prometheus-client |
| Container | Docker (multi-stage, non-root) |
| CI | GitHub Actions, Trivy |
| Registry | GitHub Container Registry |
| GitOps | ArgoCD, Kustomize |
| Progressive delivery | Argo Rollouts, ingress-nginx |
| Monitoring | Prometheus, Grafana |
| Notifications | Slack incoming webhook |
| Cluster | kind (3 nodes) |

## Repositories

- `release-demo-app`: application code, Dockerfile, CI workflow
- `release-demo-gitops`: `base/`, `overlays/dev`, `overlays/prod`, `argocd/`, `monitoring/`

## Key feature: automatic rollback

The app has fault injection (`ERROR_RATE` env var). Shipping `ERROR_RATE=0.3`
makes 30% of `/api/` requests fail while `/health` stays green. The canary
analysis measured 11% to 15% errors, failed twice, and aborted the rollout in
about 50 seconds. Only about 10% of traffic reached the bad version.


## Run it locally

1. Install Docker Desktop and kind, then create a cluster with ports 8080/8443 mapped.
2. Install ingress-nginx, ArgoCD, and Argo Rollouts.
3. Apply `monitoring/` and the two Applications in `argocd/`.
4. Add the GitHub secrets: `GITOPS_TOKEN`, `SLACK_WEBHOOK_URL`.
5. Create a `production` environment with a required reviewer.

## Limitations and next steps

- Local kind cluster; dev and prod are namespaces.
- In-memory data (a real system would use a database).
- Secrets are in Kubernetes/GitHub Secrets (Vault or Sealed Secrets in production).
- An analysis with no traffic passes on an empty result; a minimum-request check would fix this.
- Blue-green deployment is not implemented.
