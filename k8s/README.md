---
title: Kubernetes deployment (plain YAML, zero Helm)
description: Plain Kubernetes YAML and Kustomize overlays for deploying the Zero-Dockerfile Core or full stack with optional marimohub notebooks on any CNCF cluster.
tags:
  - deployment
  - enterprise
  - kubernetes
  - operations
---

# Kubernetes deployment (plain YAML, zero Helm)

Deploy on **any standard Kubernetes cluster** (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or on-prem vSphere/bare-metal) using plain, readable YAML files — **no Helm charts, no custom operators, and no container-engine sockets.**

## Plain-English overview (what IT is actually deploying)

- **Just standard containers, no custom code:** The Core setup runs 4 widely used open-source tools (`PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill`) straight from their official vendor images.
- **Standard storage and networking:** Each stateful app asks for a normal persistent disk (`ReadWriteOnce` `volumeMode: Filesystem` PVC — no shared NFS needed), and internal firewall rules (`NetworkPolicy`) keep the database and object store isolated.
- **Strict non-root security out of the box:** Every container runs as a non-root user with all Linux privileges dropped (passes Kubernetes **Restricted Pod Security Standards**).

## Pick your scope

| Scope | Services deployed | Custom builds / Dockerfiles | Cluster footprint |
|---|---|---|---|
| **Zero-Dockerfile Core** ([k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)) | `PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill` | **Zero** (4 untouched stock vendor images) | **1 namespace (`grc-analytics`)**, 5 static workloads, 3 persistent disks (`ReadWriteOnce` PVCs), zero RBAC |
| **Full stack (+ notebooks)** ([k8s/overlays/enterprise-full](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise-full)) | Core + `marimohub` + per-session notebook pods | **1 five-line wrapper** ([hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/components/marimohub/hub-k8s.Dockerfile)) adding upstream `@kubernetes/client-node` | Adds `grc-kernels` namespace, scoped pod/service/exec `Role`, and kernel firewall policy |

## 5-step IT deployment checklist

1. **Copy the container images into your internal registry** *(GitLab Registry, Harbor, Artifactory, Nexus, ECR, ACR, or GAR)*
   - Core needs only 4 stock digest-pinned images (`postgres`, `metabase`, `seaweedfs`, `windmill`)
   - See worked CI mirror example: [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml) (uses `skopeo` for stock images and optional `buildah` only if enabling `marimohub`)
   - Update `images:` in [overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml) with your registry URL and mirrored digests (`digest: sha256:...`)
2. **Fill in your 3 environment values in the overlay**
   - **Persistent disk class (`StorageClass`):** Replace `REPLACE_WITH_STORAGE_CLASS` in [patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-storage.yaml) with a standard filesystem block class (`ReadWriteOnce`, `volumeMode: Filesystem`)
   - **Web addresses & HTTPS (`Ingress`):** Update your internal hostnames and TLS certificate Secret in [patch-ingress-tls.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-ingress-tls.yaml) (ships with worked Traefik v2.10+/v3 rules; swap `ingressClassName`/annotations if using NGINX Ingress or Gateway API)
   - **App URLs:** Match `METABASE_SITE_URL` and `WINDMILL_BASE_URL` in `kustomization.yaml` (and `MARIMOHUB_APP_BASE_URL` if deploying Full)
3. **Create cluster Secrets using your normal secrets tool** *(External Secrets, Sealed Secrets, Vault, or `kubectl create secret`)*
   - `registry-pull-secret` (`kubernetes.io/dockerconfigjson`) in `grc-analytics` — and in `grc-kernels` as well if deploying Full
   - `grc-workspace-tls` (`kubernetes.io/tls`) in `grc-analytics` covering your internal DNS hostnames
   - `grc-secrets` (`Opaque`) in `grc-analytics`: `POSTGRES_PASSWORD`, `MB_DB_PASSWORD`, `MB_ENCRYPTION_SECRET_KEY`, `READER_PASSWORD`, `SANDBOX_PASSWORD`, `PUBLISHER_PASSWORD`, `WINDMILL_PASSWORD` *(letters/numbers only so it stays URL-safe)*, `LAKE_PASSWORD`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`
   - `grc-hub-secrets` (`Opaque`) in `grc-analytics` *(Full only)*: `MARIMOHUB_SECRETS_KEK`, `MARIMOHUB_AUTH_SESSION_SECRET`, `HUB_ADMIN_HASH`
4. **Apply declaratively (or render one flat plain YAML file)**

```sh
# Option 1: Apply directly with built-in Kustomize (Core)
kubectl apply -k k8s/overlays/enterprise

# Option 2: Render one flat plain YAML file for review / GitOps / kubectl apply -f
kubectl kustomize k8s/overlays/enterprise > grc-core-flat.yaml
kubectl apply -f grc-core-flat.yaml

# Optional: Deploy Full stack (Core + marimohub notebooks)
kubectl apply -k k8s/overlays/enterprise-full
```

5. **Verify Day-1 cluster behavior (and how you'll know if Python package downloads are blocked)**
   - **Network firewall rules (`NetworkPolicy`):** Confirm your cluster's network plugin (Calico, Cilium, etc.) enforces standard Kubernetes `NetworkPolicy`
   - **Persistent disks:** Confirm your `StorageClass` mounts writable directories (`volumeMode: Filesystem`, `fsGroup` ownership) and reattaches cleanly when a pod moves nodes
   - **Python packages (PyPI) & DuckDB add-ons in Windmill:** The core apps (`Metabase`, `Windmill`, `PostgreSQL`, `SeaweedFS`) all start and run fine with **zero internet access**. Python package downloads only come up later when someone saves or runs a Python job in Windmill that imports extra libraries (like `duckdb` or `pandas`).
     - *How you'll know if it's blocked:* The first Python job in Windmill will immediately fail during its dependency-lock or run step with a clear connection/TLS timeout reaching `pypi.org` or `extensions.duckdb.org`.
     - *How to fix it:* Allow outbound HTTPS via your corporate proxy, point Windmill (`PIP_INDEX_URL` / `UV_INDEX_URL`) at your internal Python package mirror (GitLab PyPI, Artifactory, Nexus), or pre-populate the `/tmp/windmill/cache` volume once.

## Local validation evidence

Verified locally on a clean-install `k3s` + **Calico `v3.30.0`** + **Traefik `3.6.13` TLS** + custom-CA authenticated private registry lab (`72/72` passing checks): Restricted PSS enforced across both namespaces, all 7 containers non-root with `CapBnd=0` and exact mirrored SHA-256 digests, HTTP `401` rejection without `imagePullSecrets`, `24 KiB` Cookie headers over HTTPS TLS without HTTP `431`, full Windmill -> DuckLake -> SeaweedFS Parquet -> PostgreSQL -> Metabase query flow, live `marimohub` kernel Pod + Calico isolation + SQL privilege matrix + `wss://`, and sequential pod-replacement durability across all 6 workloads. Actual cluster admission, CSI cross-node detach/reattach, and CRI-O/SELinux behavior remain Day-1 checks on your target cluster.
