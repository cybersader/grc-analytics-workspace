---
title: Kubernetes deployment (plain YAML, zero Helm)
description: Plain Kubernetes YAML and Kustomize environment overlay (patch folder) with preflight checks, copy-pasteable commands, OIDC cutover, and Day-2 ops for the full GRC Analytics Workspace stack.
tags:
  - deployment
  - enterprise
  - kubernetes
  - operations
---

# Kubernetes deployment (plain YAML, zero Helm)

Deploy the full workspace (Metabase, `marimohub` + Caddy sign-in, PostgreSQL, SeaweedFS, and Windmill) on any standard Kubernetes cluster using plain YAML — no Helm charts, no custom operators, and no container-engine sockets.

## Overview

- **Workloads:** 6 steady workloads (7 containers) from stock upstream images plus one thin wrapper ([k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile)) adding `@kubernetes/client-node` so `marimohub` spawns native notebook Pods.
- **Isolation:** `k8s/base/` is 100% standard core Kubernetes YAML (no vendor CRDs, no default Ingress). Workloads run in `grc-analytics` (Restricted PSS, 4 RWO `Filesystem` PVCs); ephemeral kernels run in `grc-kernels` (Restricted PSS, scoped `Role`, `grc-kernels-quota`, egress limited to DNS + `postgres:5432`).
- **Sizing baseline:** `~1.3 CPU` / `2.1 GiB RAM` requests (`~10.5 CPU` / `7.5 GiB` limits), `55 GiB` across 4 RWO `Filesystem` PVCs, plus `1 CPU` / `1 GiB` per active kernel (capped at 2/user and `grc-kernels-quota`).

> Review the 60-second trust boundary and secret buckets in [security status](/docs/security-status.md) before sharing access. Any service can be omitted from the plain YAML if not needed.

## IT deployment checklist (preflight and 5 steps)

### 0. Cluster preflight (5-minute go/no-go)

Run these read-only checks before mirroring images:

```sh
kubectl get ingressclass
kubectl get crd | grep -i traefik
kubectl get sc,csidriver -o yaml
```

- **Storage go/no-go:** Test one throwaway `ReadWriteOnce` `volumeMode: Filesystem` PVC mounted by a non-root Pod (`runAsUser: 1000`, `fsGroup: 1000`) that writes a file and survives moving to a second node. A `Block`-only class or `fsGroupPolicy: None` driver stalls all 4 stateful PVCs.
- **Ingress and WebSockets:** Confirm your Ingress controller (and any upstream LB/WAF) allows WebSocket idle/read timeouts `>= 300s`, request headers `>= 32 KiB`, and verify Traefik's `websecure` entrypoint name if using `ingress-traefik.yaml`.

<details>
<summary>If your cluster enforces global default-deny NetworkPolicy or NodeLocal DNSCache</summary>

Ensure cluster-wide rules allow these four paths:

- **Ingress controller -> web Pods:** `3000` (Metabase), `28082`/`28083` (`marimohub`), `8000` (Windmill)
- **`marimohub` -> cluster and kernels:** Kubernetes API + `grc-kernels:2718`
- **`windmill-worker` -> data plane and packages:** `windmill-server:8000`, `postgres:5432`, `seaweedfs:8333`, approved PyPI/proxy
- **`grc-kernels` -> DNS and reporting DB:** cluster DNS + `postgres:5432`

</details>

### 1. Mirror images into your internal registry

- **Mirror 7 upstream images and build `marimohub-k8s`:** Mirror the pinned images into your registry (GitLab Registry, Harbor, Artifactory, Nexus, ECR, ACR, GAR) and build `marimohub-k8s` from [k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile).
- **Pin static digests:** In [k8s/overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml), replace `registry.internal.example/grc-analytics` and every `REPLACE_WITH_MIRRORED_DIGEST`:

```yaml
images:
  - name: docker.io/library/postgres
    newName: registry.internal.example/grc-analytics/postgres
    digest: sha256:REPLACE_WITH_MIRRORED_DIGEST
```

- **Pin the dynamic kernel image:** Update `MARIMOHUB_COMPUTE_IMAGE` in [patch-pull-secrets.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-pull-secrets.yaml) to your mirrored `marimo-sandbox@sha256:...` digest.

<details>
<summary>If you mirror images with GitLab CI (skopeo + buildah, no Docker-in-Docker)</summary>

Copy [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml) as `.gitlab-ci.yml` (or set it as a custom CI/CD configuration path) in a GitLab project containing `k8s/`.

- Supports `REGISTRY_CERT_DIR` for internal registry CA trust, `NPM_CONFIG_REGISTRY` + read-only `NPM_CA_FILE` mounts during `buildah bud` (never baked into layers), and `STORAGE_DRIVER: vfs` on unprivileged Kubernetes runners without `/dev/fuse`.
- Copy the emitted destination digests from `image-digests.txt` and `hub-digests.txt` into `kustomization.yaml` and `patch-pull-secrets.yaml`.

</details>

### 2. Set your StorageClass, app URLs, and TLS Ingress

> All cluster-specific edits live in one Kustomize environment overlay ([k8s/overlays/enterprise/](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)) — a small patch folder layered onto `k8s/base/` so you never duplicate the base YAML.

- **StorageClass:** Replace `REPLACE_WITH_STORAGE_CLASS` in [patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-storage.yaml) with your RWO `Filesystem` class.
- **App URLs:** Set `METABASE_SITE_URL`, `MARIMOHUB_APP_BASE_URL`, `WINDMILL_BASE_URL`, `HUB_ADMIN_USER`, and `HUB_EMAIL_DOMAIN` in [kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml).
- **Standalone TLS Ingress (applied last in Step 4c):** Replace `REPLACE_WITH_INGRESS_CLASS`, the 3 hostnames (**must match `grc-urls`** or `marimohub` WebSocket Origin checks fail), and `secretName` in [ingress-traefik.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/ingress-traefik.yaml).

> If routes return `404` while Pods stay `Ready`, check that `ingressClassName` and the `traefik.io/v1alpha1` Middleware CRD match your cluster. For NGINX Ingress or Gateway API, replace `ingress-traefik.yaml` with your native Ingress or `HTTPRoute`.

### 3. Create namespaces and Secrets

Create namespaces first, then supply Secrets via External Secrets, Sealed Secrets, Vault, or `kubectl`:

```sh
# 1. Create namespaces and kernel ResourceQuota first (enforces Restricted PSS)
kubectl apply -f k8s/base/namespaces.yaml

# 2. Registry pull credentials (use a read_registry deploy token, not a personal token)
for ns in grc-analytics grc-kernels; do
  kubectl -n "$ns" create secret docker-registry registry-pull-secret \
    --docker-server=registry.internal.example \
    --docker-username=<deploy-token-user> --docker-password=<deploy-token>
done

# 3. TLS certificate covering all 3 hostnames as SANs (include full intermediate chain in server.crt)
kubectl -n grc-analytics create secret tls grc-workspace-tls --cert=server.crt --key=server.key

# 4. Generate Caddy bcrypt hash interactively (no plaintext password in shell history;
#    no local caddy? Use: podman run --rm -it <mirrored-caddy> caddy hash-password)
HUB_ADMIN_HASH="$(caddy hash-password)"
test -n "${HUB_ADMIN_HASH}"

# 5. Workspace Secrets (hex for DB/S3 passwords; MB_ENCRYPTION_SECRET_KEY = 64-hex;
#    MARIMOHUB_SECRETS_KEK = 32-byte base64)
kubectl -n grc-analytics create secret generic grc-secrets \
  --from-literal=POSTGRES_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=MB_DB_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=MB_ENCRYPTION_SECRET_KEY="$(openssl rand -hex 32)" \
  --from-literal=READER_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=SANDBOX_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=PUBLISHER_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=WINDMILL_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=LAKE_PASSWORD="$(openssl rand -hex 24)" \
  --from-literal=S3_ACCESS_KEY="$(openssl rand -hex 24)" \
  --from-literal=S3_SECRET_KEY="$(openssl rand -hex 24)" \
  --from-literal=MARIMOHUB_SECRETS_KEK="$(openssl rand -base64 32)" \
  --from-literal=MARIMOHUB_AUTH_SESSION_SECRET="$(openssl rand -hex 32)" \
  --from-literal=HUB_ADMIN_HASH="${HUB_ADMIN_HASH}"
unset HUB_ADMIN_HASH
```

> [!WARNING]
> **Back up `grc-secrets` in your enterprise vault before continuing.** Losing or casually rotating `MB_ENCRYPTION_SECRET_KEY` or `MARIMOHUB_SECRETS_KEK` makes stored Metabase and `marimohub` integrations permanently unrecoverable.

### 4. Deploy private workloads, lock down admins, then publish Ingress

#### 4a. Render and apply private workloads (no Ingress)

```sh
kubectl kustomize k8s/overlays/enterprise > grc-analytics-flat.yaml

# Mandatory gate: must return NO matches before applying
! grep -nE 'REPLACE_|registry\.internal\.example|grc\.internal\.example' \
  grc-analytics-flat.yaml k8s/overlays/enterprise/ingress-traefik.yaml

kubectl apply -f grc-analytics-flat.yaml
kubectl -n grc-analytics get pods,pvc
```

> Because `k8s/base/` includes no Ingress, the stack stays unreachable from corporate subnets until Step 4c.

#### 4b. Claim both initial admin accounts over `kubectl port-forward`

> [!CAUTION]
> **Claim both initial admin accounts before publishing Ingress.** Metabase opens a first-run setup wizard and Windmill ships with `admin@windmill.dev` / `changeme` (`WINDMILL_PASSWORD` in `grc-secrets` is the PostgreSQL password, not the UI login).

- **Metabase:** Run `kubectl -n grc-analytics port-forward svc/metabase 3000:3000` and finish setup at `http://127.0.0.1:3000`.
- **Windmill:** Run `kubectl -n grc-analytics port-forward svc/windmill-server 8000:8000`, sign in as `admin@windmill.dev` / `changeme` at `http://127.0.0.1:8000`, and rotate the UI password immediately.

#### 4c. Publish TLS Ingress

```sh
kubectl apply -f k8s/overlays/enterprise/ingress-traefik.yaml
kubectl -n grc-analytics get ingress
```

### 5. First-use wiring

All 6 workloads start with zero internet access. Complete these checks before onboarding analysts:

- **Metabase reporting DB:** Connect to `postgres:5432`, database `reporting`, user `casebook_reader` (`READER_PASSWORD`).
- **Windmill lake resources (administrators only):** Add S3 (`http://seaweedfs:8333`, bucket `lake`, `S3_ACCESS_KEY`/`S3_SECRET_KEY`) and PostgreSQL (`lake_writer` for `lake_index`; `casebook_publisher` for `reporting`) as Windmill secret resources.
- **Notebooks (`marimohub`) DB host:** Point `GRC_REPORTING_PG` at **`postgres.grc-analytics.svc.cluster.local:5432`** (not short `postgres`) using `casebook_reader` or `analyst_sandbox_writer`. Never inject `grc-secrets` into kernels; `pip install` inside `grc-kernels` is egress-blocked by design.
- **Cold-cache Windmill check:** Run one real Python job on the empty `/tmp/windmill/cache` PVC to confirm package/proxy reachability before handing off to authors.

<details>
<summary>If Windmill Python jobs cannot reach PyPI or DuckDB extensions</summary>

- **Symptom:** The first Python job importing extra libraries (`duckdb`, `pandas`) fails during lock/run with a timeout or TLS error reaching `pypi.org` or `extensions.duckdb.org`.
- **Fix:** Point `PIP_INDEX_URL` / `UV_INDEX_URL` at your internal PyPI mirror (GitLab PyPI, Artifactory, Nexus) or egress proxy, and stage DuckDB extensions separately (see [enterprise operations](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)).

</details>

## Switching `marimohub` to corporate OIDC

> The starter Caddy `signin` sidecar defines one operator login (`HUB_ADMIN_USER`) capped at 2 kernels total. Add named users to [Caddyfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/base/config/Caddyfile) or switch to native corporate OIDC before onboarding a team.

> [!CAUTION]
> **Never bind `0.0.0.0` while `MARIMOHUB_AUTH_BACKEND=proxy-header`, and do not just delete Caddy.** `Service/marimohub` targets Caddy on `28082` while `marimohub` listens on loopback `127.0.0.1:28083`. Apply the steps below in one atomic overlay patch.

1. Switch `MARIMOHUB_AUTH_BACKEND` from `proxy-header` to `oidc`, set `MARIMOHUB_BIND_HOST: "0.0.0.0"`, clear `MARIMOHUB_SUPER_ADMINS: ""`, and add your OIDC client/group env vars (plus `NODE_EXTRA_CA_CERTS` if your IdP uses internal PKI).
2. Patch `Service/marimohub` `targetPort` from `28082` to `28083` (keep `port: 28082` so Ingress stays unchanged, or update both to `28083`) and remove the `signin` container plus unused Caddy volumes from `Deployment/marimohub`.
3. Verify from a throwaway pod inside the cluster that `curl -i -H 'X-Forwarded-Email: admin@your.domain' http://marimohub.grc-analytics.svc:28082/api/v1/projects` does **not** return `200`, confirm an excluded IdP user is denied, and confirm two authorized users can log in, log out, and hold a `> 5 min` notebook WebSocket open.

## Day-2 operations: updates, secret rotation, and backups

- **ConfigMap updates:** Kustomize content-hash suffixes roll affected pods automatically when you edit `grc-urls`, `Caddyfile`, `kernel-pod.yaml`, `pg_hba.conf`, or `seaweedfs-s3.json`.
- **Database password rotation:** Because `init.sql` runs only on an empty volume:
  1. Run `ALTER ROLE <role> PASSWORD '<new>';` inside PostgreSQL.
  2. Update the matching key in `grc-secrets` (**never rotate `MB_ENCRYPTION_SECRET_KEY` or `MARIMOHUB_SECRETS_KEK` casually**).
  3. Restart consumers: `kubectl -n grc-analytics rollout restart deployment statefulset`.
- **Coordinated backups and restore:**
  1. Schedule logical `pg_dumpall` / `pg_dump` (disk snapshots alone are not a consistent PostgreSQL backup) and restore using the original `postgres` superuser (`psql -U postgres`).
  2. Back up `objects-seaweedfs-0` and `marimohub-projects` PVCs alongside PostgreSQL.
  3. Restore `grc-secrets` from your vault before starting Metabase or `marimohub`.

## Local lab scope (not a target-cluster guarantee)

> Local single-node `k3s` testing confirms the manifests fit together; it does not prove target-cluster production readiness.

<details>
<summary>What the local single-node k3s lab covered</summary>

Exercised locally on single-node `k3s` (`containerd`) + Calico `v3.30.0` + Traefik `3.6.13` TLS + custom-CA private registry: Restricted PSS admission, non-root containers (`CapBnd=0`) pulling strictly via `registry-pull-secret`, `24 KiB` headers over HTTPS, Windmill -> SeaweedFS -> DuckLake -> PostgreSQL -> Metabase execution, live kernel Pod + SQL privilege checks + `wss://`, and single-node pod restarts.

</details>

**Validate on your real cluster:**

- Multi-node scheduling and real CSI storage (`volumeMode: Filesystem`, `fsGroup`, SELinux relabeling, cross-node PVC detach/reattach, and `weed mini -volume.max=4` capacity scaling)
- CRI-O runtime policies and corporate IdP/SSO wiring (including active WebSockets on user suspension)
- Real GitLab CI/registry token scopes, cold-cache corporate proxy/CA package pulls, and browser UX through your corporate proxy/WAF
