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

Deploy the full workspace (**Metabase**, **marimohub** + Caddy sign-in, **PostgreSQL**, **SeaweedFS**, and **Windmill**) on **any standard Kubernetes cluster** (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or on-prem vSphere/bare-metal) using plain, readable YAML files — **no Helm charts, no custom operators, and no container-engine sockets.**

## Plain-English overview (what IT is actually deploying)

- **6 steady workloads (7 containers) + ephemeral notebook Pods:** Runs stock upstream vendor images (`PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill`, `Caddy`, `marimo-sandbox`) plus one small upstream wrapper ([k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile)) that adds `@kubernetes/client-node` to `marimohub` so it can launch notebook Pods natively via the Kubernetes API.
- **2 isolated namespaces (100% standard core YAML in `k8s/base/`):** `grc-analytics` holds the 6 steady workloads and 4 standard persistent disks (`ReadWriteOnce` `volumeMode: Filesystem` PVCs — no shared NFS needed); `grc-kernels` holds ephemeral per-session notebook Pods with a scoped `Role` (pods, services, `pods/exec` only), a `ResourceQuota` cap (`grc-kernels-quota`), and `NetworkPolicy` limiting egress to cluster DNS + `postgres:5432`.
- **Safe-by-construction first boot:** `k8s/base/` contains **no Ingress** and **no vendor CRDs**. You deploy workloads first, lock down Metabase and Windmill over `kubectl port-forward`, and publish [ingress-traefik.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/ingress-traefik.yaml) (or your NGINX/Gateway API equivalent) as an explicit final step.
- **Cluster sizing baseline:** ~`1.3 CPU` / `2.1 GiB RAM` requests (`~10.5 CPU` / `7.5 GiB` limits across steady workloads), `55 GiB` across 4 RWO `Filesystem` PVCs, plus `1 CPU` / `1 GiB` per active notebook kernel (capped at 2 kernels/user and `grc-kernels-quota`).

*(Review the 60-second trust boundary and secret buckets in [security status](/docs/security-status.md) before sharing access.)*

## IT deployment checklist (preflight and 5 steps)

### 0. Cluster preflight (5-minute go/no-go before mirroring)

Verify these four cluster facts first so you do not spend Day 1 debugging silent 404s or stuck PVCs:

```sh
# 1. Confirm your real IngressClass name (e.g. traefik, kommander-traefik, nginx)
#    and verify Traefik CRDs (group traefik.io/v1alpha1) if using ingress-traefik.yaml
kubectl get ingressclass
kubectl get crd | grep -i traefik

# 2. Inspect StorageClasses and CSI drivers (must support ReadWriteOnce + volumeMode: Filesystem + fsGroup)
kubectl get sc,csidriver -o yaml
```

- **Storage test (hard go/no-go):** Before deploying the stack, create one throwaway `ReadWriteOnce` `volumeMode: Filesystem` PVC on your target `StorageClass` and mount it in a non-root Pod (`runAsUser: 1000`, `fsGroup: 1000`) that writes a file and survives rescheduling to a second node. A raw `Block`-only class or `fsGroupPolicy: None` driver will block all 4 stateful PVCs.
- **Ingress and WebSocket timeouts:** Confirm your Ingress controller (and any upstream F5/LB/WAF) allows WebSocket idle/read timeouts of `>= 300s` and request headers `>= 32 KiB`, and confirm whether Traefik's `websecure` entrypoint name matches your cluster.
- **Global Calico / DNS policies:** If your cluster enforces a global default-deny `NetworkPolicy` or uses NodeLocal DNSCache, make sure rules allow: Ingress controller -> web Pods (`3000`, `28082`/`28083`, `8000`), `marimohub` -> Kubernetes API + `grc-kernels:2718`, `windmill-worker` -> `windmill-server:8000` + `postgres:5432` + `seaweedfs:8333` + approved PyPI/proxy, and `grc-kernels` -> cluster DNS + `postgres:5432`.

### 1. Mirror images into your internal registry

Mirror the 7 pinned upstream images into your registry (GitLab Registry, Harbor, Artifactory, Nexus, ECR, ACR, or GAR) and build `marimohub-k8s` from [k8s/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/hub-k8s.Dockerfile).

- **GitLab CI example:** Copy [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml) as `.gitlab-ci.yml` (or set it as a custom CI/CD configuration path) in a GitLab project containing `k8s/`. It uses `skopeo` + `buildah` (no Docker-in-Docker), supports `REGISTRY_CERT_DIR`, `NPM_CONFIG_REGISTRY`, `NPM_CA_FILE` (read-only mount during build, never baked into layers), and `STORAGE_DRIVER: vfs` on unprivileged Kubernetes runners without `/dev/fuse`.
- **Pin destination digests:** In [k8s/overlays/enterprise/kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml), replace `registry.internal.example/grc-analytics` and every `REPLACE_WITH_MIRRORED_DIGEST` with your mirrored digests from `image-digests.txt` / `hub-digests.txt` — and also update `MARIMOHUB_COMPUTE_IMAGE` in [patch-pull-secrets.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-pull-secrets.yaml):

```yaml
images:
  - name: docker.io/library/postgres
    newName: registry.internal.example/grc-analytics/postgres
    digest: sha256:REPLACE_WITH_MIRRORED_DIGEST
```

### 2. Set your StorageClass, app URLs, and TLS Ingress

All cluster-specific settings live in one **Kustomize environment overlay** ([k8s/overlays/enterprise/](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)) — a small patch folder layered onto `k8s/base/` so you only edit your cluster's values without duplicating the base YAML:

- **StorageClass:** Replace `REPLACE_WITH_STORAGE_CLASS` in [patch-storage.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/patch-storage.yaml) with your `ReadWriteOnce` `volumeMode: Filesystem` class.
- **App URLs & sign-in domain:** Set `METABASE_SITE_URL`, `MARIMOHUB_APP_BASE_URL`, `WINDMILL_BASE_URL`, `HUB_ADMIN_USER`, and `HUB_EMAIL_DOMAIN` in [kustomization.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/kustomization.yaml).
- **Standalone TLS Ingress (applied last in Step 4c):** Replace `REPLACE_WITH_INGRESS_CLASS`, the 3 hostnames (must match `grc-urls` above or `marimohub` WebSocket Origin checks will fail), and `secretName` in [ingress-traefik.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/ingress-traefik.yaml). *(If `ingressClassName` or the `traefik.io/v1alpha1` Middleware CRD is wrong, Traefik silently drops the router and returns `404` while pods stay Ready. For NGINX Ingress or Gateway API, replace this single file with your native Ingress or `HTTPRoute`.)*

### 3. Create namespaces and Secrets

Create the namespaces first, then supply Secrets using your normal tool (External Secrets, Sealed Secrets, Vault) or `kubectl`:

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

# 4. Generate Caddy bcrypt hash interactively (keeps password out of shell history;
#    no local `caddy`? Use: podman run --rm -it <mirrored-caddy> caddy hash-password)
HUB_ADMIN_HASH="$(caddy hash-password)"
test -n "${HUB_ADMIN_HASH}"

# 5. Workspace Secrets (hex for DB/S3 passwords; MB_ENCRYPTION_SECRET_KEY = 64-hex;
#    MARIMOHUB_SECRETS_KEK = 32-byte base64 — see docs/security-status.md for the 3 secret buckets)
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

*(Store a copy of `grc-secrets` in your enterprise vault before continuing — losing `MB_ENCRYPTION_SECRET_KEY` or `MARIMOHUB_SECRETS_KEK` makes stored app integrations unrecoverable. Note: the starter Caddy `signin` gate is a **single-operator login capped at 2 kernels** — add named users or complete the [OIDC cutover](#switching-marimohub-to-corporate-oidc) before onboarding a team.)*

### 4. Deploy private workloads, lock down first-run admins, then publish Ingress

Because `k8s/base/` contains **no Ingress**, Step 4a deploys the stack completely private so no unclaimed admin screen can ever leak onto corporate routing:

```sh
# 4a. Render workloads (no Ingress), verify zero placeholders, and apply
kubectl kustomize k8s/overlays/enterprise > grc-analytics-flat.yaml
! grep -nE 'REPLACE_|registry\.internal\.example|grc\.internal\.example' \
  grc-analytics-flat.yaml k8s/overlays/enterprise/ingress-traefik.yaml

kubectl apply -f grc-analytics-flat.yaml
kubectl -n grc-analytics get pods,pvc
```

**4b. Claim both initial admin accounts over `kubectl port-forward` before publishing Ingress:**

- **Metabase (`kubectl -n grc-analytics port-forward svc/metabase 3000:3000`):** Complete the first-run admin setup screen at `http://127.0.0.1:3000`.
- **Windmill (`kubectl -n grc-analytics port-forward svc/windmill-server 8000:8000`):** Sign in as `admin@windmill.dev` / `changeme` at `http://127.0.0.1:8000` and immediately rotate the UI administrator password (`WINDMILL_PASSWORD` in `grc-secrets` is the PostgreSQL password, not the UI login).

**4c. Publish TLS Ingress only after both admin accounts are claimed:**

```sh
kubectl apply -f k8s/overlays/enterprise/ingress-traefik.yaml
kubectl -n grc-analytics get ingress
```

### 5. First-use wiring and offline Python/notebook verification

All 6 workloads start cleanly with **zero internet access**. Complete these four quick checks before onboarding analysts:

- **Metabase reporting DB:** Add a PostgreSQL database connection to host `postgres`, port `5432`, database `reporting`, user `casebook_reader`, password `READER_PASSWORD` from `grc-secrets`.
- **Windmill lake resources (trusted operators only — job sandboxing is off):** Add S3 (`http://seaweedfs:8333`, bucket `lake`, `S3_ACCESS_KEY`/`S3_SECRET_KEY`) and PostgreSQL (`lake_writer` for database `lake_index`, and `casebook_publisher` for database `reporting`) as Windmill secret resources so scheduled ETL jobs can publish to `reporting.casebook`.
- **Notebooks (`marimohub`) cross-namespace DB host & offline packages:** Because notebook kernels run in `grc-kernels` (not `grc-analytics`), configure `GRC_REPORTING_PG` with the full service DNS name **`postgres.grc-analytics.svc.cluster.local:5432`** (not short `postgres`), using `casebook_reader` or `analyst_sandbox_writer` (never inject the whole `grc-secrets` Secret into kernels). Note also that `pip install` inside notebook kernels is **blocked by design** via `NetworkPolicy`; analysts use packages bundled in `marimo-sandbox` unless you explicitly allow an internal PyPI mirror.
- **Python packages (PyPI) & DuckDB add-ons in Windmill:** External package downloads only come up when someone runs a Python script in Windmill that imports extra libraries (like `duckdb` or `pandas`).
  - *How you'll know if it's blocked:* The first Python job in Windmill fails right away during dependency locking or execution with a timeout/TLS error reaching `pypi.org` or `extensions.duckdb.org`.
  - *How to fix it:* Point Python package installs (`PIP_INDEX_URL` / `UV_INDEX_URL`) at your internal PyPI mirror (GitLab PyPI, Artifactory, Nexus) or allow proxy egress, and configure proxy/offline staging separately for DuckDB extensions (`extensions.duckdb.org` — see [enterprise operations](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)). Note that the empty `worker-cache` PVC at `/tmp/windmill/cache` starts empty on first boot, so validate one real job with a cold cache.

## Switching `marimohub` to corporate OIDC

As shipped, the Caddy `signin` sidecar defines **one operator basic-auth login** (`HUB_ADMIN_USER`), and `MARIMOHUB_MAX_SESSIONS_PER_USER=2` caps that single account at 2 kernels total. Before onboarding a team, either add named users to [Caddyfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/base/config/Caddyfile) or switch `marimohub` to native corporate OIDC.

**Do not just delete the `signin` sidecar** — `Service/marimohub` targets Caddy on port `28082` while `marimohub` listens only on loopback (`127.0.0.1:28083`) in `proxy-header` mode. Apply this atomic 3-part patch in your Kustomize environment overlay:

1. **Switch auth backend, clear bootstrap admin, and bind `0.0.0.0` together:** In the same patch, change `MARIMOHUB_AUTH_BACKEND` from `proxy-header` to `oidc`, set `MARIMOHUB_BIND_HOST: "0.0.0.0"` (**never bind `0.0.0.0` while `MARIMOHUB_AUTH_BACKEND` is `proxy-header`**), clear `MARIMOHUB_SUPER_ADMINS: ""` (so the bootstrap `operator@<domain>` email loses super-admin), and add your OIDC client/group env vars (plus `NODE_EXTRA_CA_CERTS` if your IdP uses internal PKI).
2. **Retarget the Service and remove `signin`:** Patch `Service/marimohub` `targetPort` from `28082` to `28083` (keep `port: 28082` so Ingress stays unchanged, or update both to `28083`) and remove the `signin` container (plus unused `caddy-config`, `caddy-data`, `caddy-config-rw` volumes) from `Deployment/marimohub`.
3. **Verify closed against header spoofing and open for real users:** From a throwaway pod inside the cluster, confirm `curl -i -H 'X-Forwarded-Email: admin@your.domain' http://marimohub.grc-analytics.svc:28082/api/v1/projects` does **not** return `200`, confirm an excluded IdP user is denied, and confirm two authorized users can log in, log out, and keep a `> 5 min` live notebook WebSocket open.

## Day-2 operations: updates, secret rotation, and backups

- **ConfigMap updates roll automatically:** Kustomize content-hash suffixes are enabled on all generated ConfigMaps (`grc-urls`, `Caddyfile`, `kernel-pod.yaml`, `pg_hba.conf`, `seaweedfs-s3.json`), so re-applying updated configs rolls affected pods automatically.
- **Secret updates & DB password rotation:** External `grc-secrets` edits do **not** restart pods automatically — run `kubectl -n grc-analytics rollout restart deployment statefulset` after updating Secrets. Because `init.sql` only runs on an empty PostgreSQL volume, rotating any DB password (`MB_DB_PASSWORD`, `WINDMILL_PASSWORD`, `READER_PASSWORD`, `SANDBOX_PASSWORD`, `PUBLISHER_PASSWORD`, `LAKE_PASSWORD`) requires running `ALTER ROLE <role> PASSWORD '<new>';` inside PostgreSQL first, updating `grc-secrets`, and restarting the consuming workloads. **Never rotate `MB_ENCRYPTION_SECRET_KEY` or `MARIMOHUB_SECRETS_KEK` as routine password rotation** — doing so invalidates stored encrypted credentials.
- **Coordinated backups & restore:**
  1. **PostgreSQL:** Schedule logical `pg_dumpall` / `pg_dump` (disk snapshots alone are not a consistent PostgreSQL backup). Restore onto a fresh cluster using the original bootstrap `postgres` superuser (`psql -U postgres`).
  2. **Object & project state:** Back up the `objects-seaweedfs-0` and `marimohub-projects` PVCs (via Velero or storage snapshots) alongside PostgreSQL.
  3. **Secrets & KEKs:** Back up `grc-secrets` separately in your enterprise vault; restore `grc-secrets` before starting Metabase or `marimohub`.

## Local lab scope (not a target-cluster guarantee)

The manifests above were exercised locally on a **single-node `k3s` (`containerd`) + Calico `v3.30.0` + Traefik `3.6.13` TLS + custom-CA private registry lab** covering: Restricted PSS admission, non-root containers (`CapBnd=0`) pulling strictly via `registry-pull-secret`, `24 KiB` headers over HTTPS, Windmill -> SeaweedFS -> DuckLake -> PostgreSQL -> Metabase execution, live kernel Pod + SQL privilege checks + `wss://`, and single-node pod restarts.

**What a local lab does not prove (validate on your real cluster):** multi-node scheduling, real CSI storage driver (`volumeMode: Filesystem`, `fsGroup`, SELinux relabeling, cross-node PVC detach/reattach, and `weed mini -volume.max=4` capacity scaling), CRI-O runtime policies, corporate IdP/SSO wiring, real GitLab CI/registry token scopes, cold-cache corporate proxy/CA package pulls, and interactive browser UX across your corporate proxy/WAF.
