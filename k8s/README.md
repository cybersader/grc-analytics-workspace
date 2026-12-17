---
title: Kubernetes deployment (plain YAML, zero Helm)
description: Plain Kubernetes YAML and Kustomize environment overlay (patch folder) with copy-pasteable commands for deploying the full GRC Analytics Workspace stack.
tags:
  - deployment
  - enterprise
  - kubernetes
  - operations
---

# Kubernetes deployment (plain YAML, zero Helm)

Deploy the full workspace (**Metabase**, **marimohub** + Caddy sign-in, **PostgreSQL**, **SeaweedFS**, and **Windmill**) on **any standard Kubernetes cluster** (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or on-prem vSphere/bare-metal) using plain, readable YAML files — **no Helm charts, no custom operators, and no container-engine sockets.**

## Plain-English overview (what IT is actually deploying)

- **6 steady workloads (7 containers) + ephemeral notebook Pods:** Runs stock upstream vendor images (`PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill`, `Caddy`, `marimo-sandbox`) plus one small upstream wrapper ([k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile)) that adds `@kubernetes/client-node` to `marimohub` so it can launch notebook Pods natively via the Kubernetes API.
- **2 isolated namespaces:** `grc-analytics` holds the 6 steady workloads and 4 standard persistent disks (`ReadWriteOnce` `volumeMode: Filesystem` PVCs — no shared NFS needed); `grc-kernels` holds ephemeral per-session notebook Pods with a scoped `Role` (pods, services, `pods/exec` only) and `NetworkPolicy` limiting egress to cluster DNS + `postgres:5432`.
- **Strict non-root security out of the box:** Both namespaces enforce Kubernetes **Restricted Pod Security Standards** (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`).

*(Everything is standard YAML, so any team can omit individual services if needed — the manifests below deploy the complete stack.)*

## 5-step IT deployment checklist

### 1. Mirror images into your internal registry

Mirror the 7 pinned upstream images into your registry (GitLab Registry, Harbor, Artifactory, Nexus, ECR, ACR, or GAR) and build `marimohub-k8s` from [k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile) (see worked GitLab CI example [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml) using `skopeo` + `buildah`, no Docker-in-Docker).

In [k8s/overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml), point `images:` at your registry and replace `newTag` with your mirrored destination digest (and update `MARIMOHUB_COMPUTE_IMAGE` in [patch-pull-secrets.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-pull-secrets.yaml)):

```yaml
images:
  - name: docker.io/library/postgres
    newName: registry.internal.example/grc-analytics/postgres
    digest: sha256:REPLACE_WITH_MIRRORED_DIGEST
```

### 2. Set your StorageClass, hostnames, and app URLs

All cluster-specific settings live in one **Kustomize environment overlay** ([k8s/overlays/enterprise/](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)) — a small patch folder layered onto `k8s/base/` so you only edit your cluster's values without duplicating the base YAML:

- **StorageClass:** Replace `REPLACE_WITH_STORAGE_CLASS` in [patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-storage.yaml) with a `ReadWriteOnce` `volumeMode: Filesystem` class.
- **Ingress & TLS:** Update the 3 hostnames and `secretName` in [patch-ingress-tls.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-ingress-tls.yaml). Ships with worked Traefik v2.10+/v3 rules; swap `ingressClassName`/annotations for NGINX Ingress, or replace `Ingress` with `HTTPRoute` if using Gateway API.
- **App URLs & sign-in domain:** Match `METABASE_SITE_URL`, `MARIMOHUB_APP_BASE_URL`, `WINDMILL_BASE_URL`, `HUB_ADMIN_USER`, and `HUB_EMAIL_DOMAIN` in [kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml).

### 3. Create namespaces and Secrets

Create the namespaces first, then supply Secrets using your normal tool (External Secrets, Sealed Secrets, Vault) or `kubectl`:

```sh
# 1. Create namespaces first (enforces Restricted Pod Security Standards)
kubectl apply -f k8s/base/namespaces.yaml

# 2. Registry pull credentials (both namespaces) & TLS certificate
for ns in grc-analytics grc-kernels; do
  kubectl -n "$ns" create secret docker-registry registry-pull-secret \
    --docker-server=registry.internal.example --docker-username=... --docker-password=...
done
kubectl -n grc-analytics create secret tls grc-workspace-tls --cert=server.crt --key=server.key

# 3. Workspace Secrets (use URL-safe alphanumeric/hex for WINDMILL_PASSWORD;
#    MB_ENCRYPTION_SECRET_KEY = 32-byte base64; hub secrets = 64-hex + Caddy bcrypt hash)
kubectl -n grc-analytics create secret generic grc-secrets \
  --from-literal=POSTGRES_PASSWORD=... \
  --from-literal=MB_DB_PASSWORD=... \
  --from-literal=MB_ENCRYPTION_SECRET_KEY="$(openssl rand -base64 32)" \
  --from-literal=READER_PASSWORD=... \
  --from-literal=SANDBOX_PASSWORD=... \
  --from-literal=PUBLISHER_PASSWORD=... \
  --from-literal=WINDMILL_PASSWORD=... \
  --from-literal=LAKE_PASSWORD=... \
  --from-literal=S3_ACCESS_KEY=... \
  --from-literal=S3_SECRET_KEY=... \
  --from-literal=MARIMOHUB_SECRETS_KEK="$(openssl rand -hex 32)" \
  --from-literal=MARIMOHUB_AUTH_SESSION_SECRET="$(openssl rand -hex 32)" \
  --from-literal=HUB_ADMIN_HASH="$(caddy hash-password --plaintext '...')"
```

### 4. Apply declaratively (or flatten to one plain YAML file)

```sh
# Option 1: Apply directly with built-in Kustomize
kubectl apply -k k8s/overlays/enterprise

# Option 2: Render one flat plain YAML file for review / GitOps / kubectl apply -f
kubectl kustomize k8s/overlays/enterprise > grc-analytics-flat.yaml
kubectl apply -f grc-analytics-flat.yaml
```

### 5. Verify startup, lock down first-run logins, and check offline Python jobs

```sh
kubectl -n grc-analytics get pods,pvc,ingress
```

- **First-run login lock-down (do this before sharing URLs):** Complete Metabase's first-run admin setup screen, and sign in to Windmill (`admin@windmill.dev` / `changeme`) to rotate the initial UI administrator password (`WINDMILL_PASSWORD` in `grc-secrets` is the PostgreSQL password, not the UI login).
- **Network firewall rules & persistent disks:** Confirm your CNI (Calico, Cilium, etc.) enforces standard `NetworkPolicy` and that your `StorageClass` supports `volumeMode: Filesystem`, `fsGroup` ownership, and cross-node pod rescheduling.
- **Python packages (PyPI) & DuckDB add-ons in Windmill:** All apps start and run cleanly with **zero internet access**. External package downloads only come up later when someone runs a Python script in Windmill that imports extra libraries (like `duckdb` or `pandas`).
  - *How you'll know if it's blocked:* The first Python job in Windmill fails right away during dependency locking or execution with a timeout/TLS error reaching `pypi.org` or `extensions.duckdb.org`.
  - *How to fix it:* Point Python package installs (`PIP_INDEX_URL` / `UV_INDEX_URL`) at your internal PyPI mirror (GitLab PyPI, Artifactory, Nexus) or allow proxy egress, and configure proxy/offline staging separately for DuckDB extensions (`extensions.duckdb.org` — see [enterprise operations](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)).

## Local lab scope (not a target-cluster guarantee)

The manifests above were exercised locally on a **single-node `k3s` (`containerd`) + Calico `v3.30.0` + Traefik `3.6.13` TLS + custom-CA private registry lab** covering: Restricted PSS admission, non-root containers (`CapBnd=0`) pulling strictly via `registry-pull-secret`, `24 KiB` headers over HTTPS, Windmill -> SeaweedFS -> DuckLake -> PostgreSQL -> Metabase execution, live kernel Pod + SQL privilege checks + `wss://`, and single-node pod restarts.

**What a local lab does not prove (validate on your real cluster):** multi-node scheduling, real CSI storage driver (`volumeMode: Filesystem`, `fsGroup`, SELinux relabeling, cross-node PVC detach/reattach), CRI-O runtime policies, corporate IdP/SSO wiring, real GitLab CI/registry token scopes, and interactive browser UX across your corporate proxy/WAF.
