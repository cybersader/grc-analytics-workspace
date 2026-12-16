---
title: Kubernetes deployment (plain YAML, zero Helm)
description: Plain Kubernetes YAML and Kustomize overlays with copy-pasteable commands for deploying the Zero-Dockerfile Core or full stack with optional marimohub notebooks.
tags:
  - deployment
  - enterprise
  - kubernetes
  - operations
---

# Kubernetes deployment (plain YAML, zero Helm)

Deploy on **any standard Kubernetes cluster** (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or on-prem vSphere/bare-metal) using plain, readable YAML files — **no Helm charts, no custom operators, and no container-engine sockets.**

## Plain-English overview (what IT is actually deploying)

- **Standard containers, no custom app code:** The Core setup runs 4 widely used open-source tools (`PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill`) straight from their official vendor images.
- **Standard disks and firewall rules:** Each stateful app requests a normal persistent disk (`ReadWriteOnce` `volumeMode: Filesystem` PVC — no shared NFS needed), and standard `NetworkPolicy` rules isolate the database and object store.
- **Strict non-root security out of the box:** Every container runs non-root with all Linux capabilities dropped (both namespaces enforce Kubernetes **Restricted Pod Security Standards**).

## Pick your scope

| Scope | Services deployed | Custom builds / Dockerfiles | Cluster footprint |
|---|---|---|---|
| **Zero-Dockerfile Core** ([k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)) | `PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill` | **Zero** (4 untouched stock vendor images) | **1 namespace (`grc-analytics`)**, 5 workloads, 3 persistent disks (`ReadWriteOnce` PVCs), zero RBAC |
| **Full stack (+ notebooks)** ([k8s/overlays/enterprise-full](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise-full)) | Core + `marimohub` + Caddy sign-in sidecar + per-session kernel Pods | **1 small upstream wrapper** ([hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/components/marimohub/hub-k8s.Dockerfile)) adding `@kubernetes/client-node` | **2 namespaces**, 6 workloads (7 steady containers), 4 PVCs, scoped pod/service/exec `Role`, plus dynamic kernel Pods in `grc-kernels` (egress limited to cluster DNS + `postgres:5432`) |

## 5-step IT deployment checklist

### 1. Mirror images into your internal registry

Mirror the pinned images into your registry (GitLab Registry, Harbor, Artifactory, Nexus, ECR, ACR, or GAR). Core needs only 4 stock images (`postgres`, `metabase`, `seaweedfs`, `windmill`); Full also mirrors `caddy` and `marimo-sandbox` plus builds `marimohub-k8s` (see worked CI example [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml)).

In [overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml), point `images:` at your registry and replace `newTag` with your mirrored destination digest:

```yaml
images:
  - name: docker.io/library/postgres
    newName: registry.internal.example/grc-analytics/postgres
    digest: sha256:REPLACE_WITH_MIRRORED_DIGEST
```

*(If deploying Full, also update `caddy` and `marimohub-k8s` in [overlays/enterprise/marimohub/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/marimohub/kustomization.yaml) and `MARIMOHUB_COMPUTE_IMAGE` in [overlays/enterprise/marimohub/patch-pull-secrets.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/marimohub/patch-pull-secrets.yaml).)*

### 2. Set your StorageClass, hostnames, and app URLs

- **StorageClass:** Replace `REPLACE_WITH_STORAGE_CLASS` in [patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-storage.yaml) (and [marimohub/patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/marimohub/patch-storage.yaml) for Full) with a `ReadWriteOnce` `volumeMode: Filesystem` class.
- **Ingress & TLS:** Update hostnames and `secretName` in [patch-ingress-tls.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-ingress-tls.yaml) (and [marimohub/patch-ingress-tls.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/marimohub/patch-ingress-tls.yaml) for Full). Ships with worked Traefik v2.10+/v3 rules; swap `ingressClassName`/annotations for NGINX Ingress, or replace the `Ingress` resource with `HTTPRoute` if using Gateway API.
- **App URLs:** Match `METABASE_SITE_URL` and `WINDMILL_BASE_URL` in [overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml) (and `MARIMOHUB_APP_BASE_URL`, `HUB_ADMIN_USER`, `HUB_EMAIL_DOMAIN` in [overlays/enterprise/marimohub/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/marimohub/kustomization.yaml) for Full).

### 3. Create namespaces and Secrets

Create the namespaces first, then supply Secrets using your normal tool (External Secrets, Sealed Secrets, Vault) or `kubectl`:

```sh
# 1. Create namespaces first (enforces Restricted Pod Security Standards)
kubectl apply -f k8s/base/namespace.yaml
# Full only:
kubectl apply -f k8s/components/marimohub/namespace.yaml

# 2. Registry pull credentials & TLS certificate
kubectl -n grc-analytics create secret docker-registry registry-pull-secret \
  --docker-server=registry.internal.example --docker-username=... --docker-password=...
kubectl -n grc-analytics create secret tls grc-workspace-tls --cert=server.crt --key=server.key

# 3. Core app & database Secrets (use URL-safe alphanumeric/hex for WINDMILL_PASSWORD;
#    MB_ENCRYPTION_SECRET_KEY = 32-byte base64 key)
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
  --from-literal=S3_SECRET_KEY=...

# 4. Full only: pull secret in grc-kernels + marimohub Secrets (64-hex keys + Caddy bcrypt hash)
kubectl -n grc-kernels create secret docker-registry registry-pull-secret \
  --docker-server=registry.internal.example --docker-username=... --docker-password=...
kubectl -n grc-analytics create secret generic grc-hub-secrets \
  --from-literal=MARIMOHUB_SECRETS_KEK="$(openssl rand -hex 32)" \
  --from-literal=MARIMOHUB_AUTH_SESSION_SECRET="$(openssl rand -hex 32)" \
  --from-literal=HUB_ADMIN_HASH="$(caddy hash-password --plaintext '...')"
```

### 4. Apply declaratively (or flatten to one plain YAML file)

```sh
# Option 1: Apply directly with built-in Kustomize (Core)
kubectl apply -k k8s/overlays/enterprise

# Option 2: Render one flat plain YAML file for review / GitOps / kubectl apply -f
kubectl kustomize k8s/overlays/enterprise > grc-core-flat.yaml
kubectl apply -f grc-core-flat.yaml

# Optional: Deploy Full stack (Core + marimohub notebooks)
kubectl apply -k k8s/overlays/enterprise-full
```

### 5. Verify startup, lock down first-run logins, and check offline Python jobs

```sh
kubectl -n grc-analytics get pods,pvc,ingress
```

- **First-run login lock-down (do this before sharing URLs):** Complete Metabase's first-run admin setup screen, and sign in to Windmill (`admin@windmill.dev` / `changeme`) to rotate the initial UI administrator password (`WINDMILL_PASSWORD` in `grc-secrets` is the PostgreSQL password, not the UI login).
- **Network firewall rules & persistent disks:** Confirm your CNI (Calico, Cilium, etc.) enforces standard `NetworkPolicy` and that your `StorageClass` supports `volumeMode: Filesystem`, `fsGroup` ownership, and cross-node pod rescheduling.
- **Python packages (PyPI) & DuckDB add-ons in Windmill:** All core apps start and run cleanly with **zero internet access**. External package downloads only come up later when someone runs a Python script in Windmill that imports extra libraries (like `duckdb` or `pandas`).
  - *How you'll know if it's blocked:* The first Python job in Windmill fails right away during dependency locking or execution with a timeout/TLS error reaching `pypi.org` or `extensions.duckdb.org`.
  - *How to fix it:* Point Python package installs (`PIP_INDEX_URL` / `UV_INDEX_URL`) at your internal PyPI mirror (GitLab PyPI, Artifactory, Nexus) or allow proxy egress, and configure proxy/offline staging separately for DuckDB extensions (`extensions.duckdb.org` — see [enterprise operations](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)).

## Local validation evidence

Tested locally on a clean-install `k3s` + **Calico `v3.30.0`** + **Traefik `3.6.13` TLS** + custom-CA private registry lab (`72/72` checks passing): Restricted PSS enforced across both namespaces, all 7 containers non-root with `CapBnd=0` and exact mirrored digests, HTTP `401` pull rejection without `registry-pull-secret`, `24 KiB` Cookie headers over HTTPS without HTTP `431`, full Windmill -> SeaweedFS -> DuckLake -> PostgreSQL -> Metabase pipeline, live kernel Pod + SQL privilege matrix + `wss://`, and sequential pod-replacement durability across all 6 workloads.

**Still required on your target cluster:** real cluster admission/quotas, CSI `fsGroup` ownership and cross-node PVC detach/reattach, and CRI-O/SELinux runtime behavior.
