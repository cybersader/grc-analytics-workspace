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

Deploy on **any CNCF-conformant Kubernetes cluster** (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or on-prem vSphere/bare-metal K8s) using plain, auditable Kubernetes YAML + built-in Kustomize (`kubectl apply -k`) — **no Helm charts, no custom operators, and zero container-engine sockets.**

## Pick your scope

| Scope | Services deployed | Custom builds / Dockerfiles | Cluster footprint |
|---|---|---|---|
| **Zero-Dockerfile Core** ([k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)) | `PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill` | **Zero** (4 untouched stock vendor images) | **1 namespace (`grc-analytics`)**, 5 static workloads, 3 `ReadWriteOnce` PVCs, zero RBAC |
| **Full stack (+ notebooks)** ([k8s/overlays/enterprise-full](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise-full)) | Core + `marimohub` + dynamic kernel pods | **1 five-line wrapper** ([hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/components/marimohub/hub-k8s.Dockerfile)) adding upstream `@kubernetes/client-node` | Adds `grc-kernels` namespace, scoped pod/service/exec `Role`, and kernel egress `NetworkPolicy` |

Both namespaces enforce **Kubernetes Restricted Pod Security Standards** (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`), and all storage uses standard **`ReadWriteOnce` (`volumeMode: Filesystem`)** PVCs (no RWX/NFS required).

## 5-step IT deployment checklist

1. **Mirror images to your internal registry** *(GitLab Registry, Harbor, Artifactory, Nexus, ECR, ACR, or GAR)*
   - Core needs only 4 stock digest-pinned images (`postgres`, `metabase`, `seaweedfs`, `windmill`)
   - See worked zero-DinD CI example: [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml) (uses `skopeo` for stock images and optional `buildah` only if enabling `marimohub`)
   - Update `images:` in [overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml) with your registry URL and destination digests (`digest: sha256:...`)
2. **Set your 3 environment values in the overlay**
   - **StorageClass:** Replace `REPLACE_WITH_STORAGE_CLASS` in [patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-storage.yaml) with a `ReadWriteOnce` `volumeMode: Filesystem` class
   - **Ingress & hostnames:** Update DNS hosts and TLS Secret in [patch-ingress-tls.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-ingress-tls.yaml) (ships with worked Traefik v2.10+/v3 annotations; swap `ingressClassName`/annotations if using NGINX Ingress or Gateway API)
   - **App URLs:** Match `METABASE_SITE_URL` and `WINDMILL_BASE_URL` in `kustomization.yaml` (and `MARIMOHUB_APP_BASE_URL` if deploying Full)
3. **Provision cluster Secrets out-of-band** *(External Secrets, Sealed Secrets, Vault, or `kubectl create secret`)*
   - `registry-pull-secret` (`kubernetes.io/dockerconfigjson`) in `grc-analytics` — and in `grc-kernels` as well if deploying Full
   - `grc-workspace-tls` (`kubernetes.io/tls`) in `grc-analytics` covering your internal DNS hostnames
   - `grc-secrets` (`Opaque`) in `grc-analytics`: `POSTGRES_PASSWORD`, `MB_DB_PASSWORD`, `MB_ENCRYPTION_SECRET_KEY`, `READER_PASSWORD`, `SANDBOX_PASSWORD`, `PUBLISHER_PASSWORD`, `WINDMILL_PASSWORD` *(use URL-safe alphanumeric/hex characters)*, `LAKE_PASSWORD`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`
   - `grc-hub-secrets` (`Opaque`) in `grc-analytics` *(Full only)*: `MARIMOHUB_SECRETS_KEK`, `MARIMOHUB_AUTH_SESSION_SECRET`, `HUB_ADMIN_HASH`
4. **Apply declaratively (or flatten to a single plain YAML file)**

```sh
# Option 1: Apply directly with built-in Kustomize (Core)
kubectl apply -k k8s/overlays/enterprise

# Option 2: Flatten into one plain YAML file for review / GitOps / kubectl apply -f
kubectl kustomize k8s/overlays/enterprise > grc-core-flat.yaml
kubectl apply -f grc-core-flat.yaml

# Optional: Deploy Full stack (Core + marimohub notebooks)
kubectl apply -k k8s/overlays/enterprise-full
```

5. **Verify Day-1 cluster prerequisites**
   - **CNI:** Confirm your CNI (Calico, Cilium, etc.) enforces `networking.k8s.io/v1` `NetworkPolicy`
   - **Storage:** Confirm your StorageClass supports `volumeMode: Filesystem`, `fsGroup` ownership, and pod rescheduling detach/reattach
   - **Offline Python/DuckDB jobs:** If Windmill workers have no outbound PyPI/DuckDB extension egress, pre-seed the `/tmp/windmill/cache` PVC or point at your internal PyPI/extension mirror

## Local validation evidence

Verified locally on a clean-install `k3s` + **Calico `v3.30.0`** + **Traefik `3.6.13` TLS** + custom-CA authenticated private registry lab (`72/72` passing checks): Restricted PSS enforced across both namespaces, all 7 containers non-root with `CapBnd=0` and exact mirrored SHA-256 digests, HTTP `401` rejection without `imagePullSecrets`, `24 KiB` Cookie headers over HTTPS TLS without HTTP `431`, full Windmill -> DuckLake -> SeaweedFS Parquet -> PostgreSQL -> Metabase query flow, live `marimohub` kernel Pod + Calico isolation + SQL privilege matrix + `wss://`, and sequential pod-replacement durability across all 6 workloads. Actual cluster admission, CSI cross-node detach/reattach, and CRI-O/SELinux behavior remain Day-1 checks on your target cluster.
