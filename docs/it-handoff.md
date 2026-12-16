---
title: Enterprise IT and InfoSec handoff
description: Streamlined IT checklists for deploying on a single Linux VM (Compose) or Kubernetes (plain YAML, zero Helm), plus access models, WAF rules, and platform references.
aliases:
  - it-handoff
tags:
  - deployment
  - enterprise
  - kubernetes
  - operations
  - security
---

# Enterprise IT and InfoSec handoff

**No custom application code.** This blueprint wires stock, digest-pinned open-source vendor images (`PostgreSQL`, `Metabase`, `Windmill`, `SeaweedFS`, plus optional `marimohub`) so GRC teams can run repeatable checks and dashboards instead of passing spreadsheets around.

- **Two supported deployment paths:** **Single Linux VM** (Docker Compose v2 or Podman) or **Kubernetes** (plain YAML + Kustomize, **zero Helm charts**)
- **Zero-Dockerfile Core option:** Deploying `PostgreSQL`, `Metabase`, `Windmill`, and `SeaweedFS` uses **100% untouched stock vendor images** (zero Dockerfiles, zero custom builds)
- **Optional interactive notebooks (`marimohub`):** Adds browser-hosted Python notebooks with a tiny 4-to-5 line upstream wrapper ([stack/hub.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/hub.Dockerfile) for single-host Compose, or [k8s/components/marimohub/hub-k8s.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/components/marimohub/hub-k8s.Dockerfile) for Kubernetes) — not custom application software
- **Modular & enterprise-friendly:** Skip Caddy when fronting with your existing LB/WAF/Ingress + corporate OIDC, or deploy only the services you need (for example, `PostgreSQL` + `Metabase`)

## Pick your deployment path

### Path 1: Single Linux VM (Docker Compose v2 or Podman)

- **Provision 1 dedicated Linux VM** *(do not share with a hypervisor or NAS app host)*
  - **Sizing:** `4 vCPU`, `16 GiB RAM`, `40+ GiB` dedicated data disk
  - **Runtime:** Docker Compose v2 or Podman *(optional turnkey Podman starter targets RHEL/AlmaLinux/Rocky 10.2 or Fedora 44 with Podman 5.8+)*
- **Lock down internal ports and sockets**
  - **Never expose:** `5432` (PostgreSQL), `8333` (SeaweedFS), `28080-28084` (loopback app ports), container engine sockets
  - **Only expose:** HTTPS (`443/tcp`, or `8443/tcp` behind an LB/edge connector)
- **Wire image pulls and outbound egress**
  - **Registry mirror:** Point Docker or Podman at your internal mirror (GitLab Registry, Harbor, Artifactory, Nexus, ECR/ACR/GAR) or approved proxy
  - **Direct internet:** Not required once images and packages are mirrored internally
- **Attach standard Linux ops and backups**
  - **Patching & scanning:** Enroll in existing OS patching (Satellite, Ansible, Azure Arc, etc.), host vuln agent, and image digest scanning
  - **Backups:** Schedule coordinated PostgreSQL dumps + volume backups alongside VM snapshots

### Path 2: Kubernetes (Plain YAML + Kustomize, Zero Helm)

*Works on any CNCF cluster (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or bare-metal/vSphere K8s). See the full [Kubernetes deployment guide](/k8s/README.md).*

- **Start with Zero-Dockerfile Core (or add `marimohub` anytime)**
  - **Core ([k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise)):** 4 untouched stock images, 1 namespace (`grc-analytics`), 3 `ReadWriteOnce` (`volumeMode: Filesystem`) PVCs, zero RBAC, zero Dockerfiles
  - **Full ([k8s/overlays/enterprise-full](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise-full)):** Adds `grc-kernels` namespace, scoped pod/service/exec `Role`, and `NetworkPolicy` isolating notebook kernels to `postgres:5432` only
- **5 concrete IT actions**
  1. **Mirror 4 stock images** into your internal registry (worked GitLab CI `skopeo` example in [gitlab-ci.mirror.example.yml](https://github.com/cybersader/grc-analytics-workspace/blob/main/k8s/overlays/enterprise/gitlab-ci.mirror.example.yml)) and pin destination digests
  2. **Set 3 overlay values:** `ReadWriteOnce` `Filesystem` `StorageClass`, internal DNS hostnames/Ingress class (worked Traefik example included; swap annotations for NGINX/Gateway API), and app URLs
  3. **Create Secrets out-of-band:** `registry-pull-secret` (in `grc-analytics`, plus `grc-kernels` for Full), `grc-workspace-tls`, `grc-secrets` (and `grc-hub-secrets` for Full)
  4. **Apply or flatten:** Run `kubectl apply -k k8s/overlays/enterprise`, or flatten to one plain YAML file with `kubectl kustomize k8s/overlays/enterprise > grc-core-flat.yaml`
  5. **Security & CNI baseline:** Both namespaces enforce **Kubernetes Restricted Pod Security Standards** (`runAsNonRoot: true`, `capabilities.drop: [ALL]`, `seccompProfile: RuntimeDefault`) and standard `networking.k8s.io/v1` `NetworkPolicy` (Calico, Cilium, etc.)

### Identity / SSO *(optional, both paths)*

- **Private local start:** Built-in app logins on a private network
- **Edge SSO:** Auth proxy or zero-trust edge (Entra App Proxy, Cloudflare Access, `oauth2-proxy`, etc.)
- **Native app SSO:** OIDC or proxy-header auth (`marimohub`, Windmill) and LDAPS or commercial SAML/OIDC (Metabase) — see [identity and offboarding](/docs/identity.md)

## Choose your access model

### Option A: Internal-only (LAN, private subnet, or VPN)
*Best for internal GRC teams when no outside access is needed.*

- **Zero public exposure**
  - No public IP, public DNS, internet-facing firewall holes, or external WAF
- **Allow internal HTTPS (`443/tcp`) only**
  - Restrict source IPs to authorized corporate subnets, VLANs, or VPN
  - Route via private DNS + internal reverse proxy / Kubernetes Ingress, mesh VPN HTTPS proxy, or optional on-VM Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml))

### Option B: External or cloud access
*Use if remote users without VPN, external auditors, cloud agents, or SaaS webhooks need access.*

- **Front the VM or cluster with a corporate edge** *(never expose directly)*
  - **WAF / LB:** F5, NetScaler, AWS ALB + WAF, Azure App Gateway, GCP Cloud Armor
  - **Zero-trust / SSE:** Cloudflare Access, Microsoft Entra Private Access, Zscaler Private Access
  - **Inbound:** Allow `443/tcp` (or `8443/tcp`) strictly from the LB or edge connector
- **Enforce auth at the edge**
  - **Human routes (`metabase`, `notebooks`, `windmill`):** Require corporate SSO + MFA
  - **Cloud agents / SaaS webhooks:** Separate scoped bearer tokens, mTLS, or IP allowlists
  - **Never expose:** Unauthenticated authoring routes or database ports
- **Apply the 4 proxy and WAF rules below**

## Edge, reverse-proxy, and WAF rules (every platform)

Applies to **Option B** and any **Option A** deployment fronted by a corporate LB, Kubernetes Ingress, reverse proxy, or WAF:

1. **Preserve WebSockets (`>= 300s` idle timeout)**
   - Required for `marimohub` notebook kernels (`/proxy/*`) and Windmill live logs
2. **Raise request header ceiling to `>= 32 KiB`**
   - Prevents HTTP `431` from large IdP cookies and group claims (the Kubernetes manifests pre-configure `64 KiB` on Metabase, `marimohub`, and Caddy)
3. **Strip client-supplied identity headers at the edge**
   - Remove or overwrite `X-Forwarded-Email`, `X-Forwarded-User`, `Remote-User`, and `Remote-Groups`
4. **Scope WAF SQLi / code-injection exclusions to authenticated authoring paths** *(do not disable WAF globally)*
   - **Metabase:** `POST /api/dataset`
   - **`marimohub`:** `POST /api/v1/projects/*/notebooks*`
   - **Windmill:** `POST /api/w/*/scripts/*`

<details>
<summary>Platform-specific LB, WAF, and zero-trust settings (F5, NetScaler, AWS, Azure, GCP, Cloudflare, Zscaler, NGINX/Traefik/Caddy)</summary>

| Platform category | Examples | Key actions |
|---|---|---|
| **On-prem ADC / WAF** | F5 BIG-IP / AWAF, Citrix NetScaler, HAProxy Enterprise, FortiWeb, Palo Alto | Enable WebSocket profile (`>= 300s` idle) on `notebooks` and `windmill`; raise HTTP header buffer to `>= 32 KiB`; strip `X-Forwarded-*`/`Remote-*` via iRule/Rewrite; scope AWAF/AppFW exclusions to the 3 authoring paths above. |
| **Cloud WAF & LB** | AWS ALB + AWS WAF, Azure Application Gateway + WAF, GCP HTTPS LB + Cloud Armor | Enable WebSockets (`>= 300s` backend timeout); verify header ceilings; scope CRS SQLi/RCE body exclusions strictly to the 3 authenticated authoring paths. |
| **Zero-trust / SSE edge** | Cloudflare Access + WAF, Microsoft Entra Private Access, Zscaler Private Access | Publish HTTPS origins via outbound connector (zero inbound holes); enable WebSockets on the app/tunnel policy; enforce SSO/MFA (or service tokens for agents); trust internal PKI cert if re-encrypting TLS to the VM/cluster. |
| **On-VM / Ingress proxy** | Traefik, NGINX Ingress, NGINX, NGINX Proxy Manager, or optional Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml)) | Expose only HTTPS (`443` or `8443`); preserve WebSockets (`>= 300s` timeout); set `large_client_header_buffers 4 32k` (NGINX) or `max_header_size 64KB` (Caddy); strip forged identity headers via Middleware or proxy rules. |

</details>

## Expandable reference sections

Click only the sections relevant to your team:

<details>
<summary>Declarative Compose, Kubernetes, and optional Day-0 starter artifacts</summary>

| Artifact | Scope | Purpose |
|---|---|---|
| [stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml) | **Single-VM Compose** | Declarative Compose stack (7 digest-pinned base containers + dynamic per-session notebook kernels; starts empty). |
| [k8s/README.md](/k8s/README.md) and [k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise) | **Kubernetes (zero Helm)** | Plain Kubernetes YAML + Kustomize: Zero-Dockerfile Core (4 stock images) plus optional `marimohub` component ([k8s/overlays/enterprise-full](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise-full)) and GitLab CI mirror template. |
| [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) | **Compose enterprise template** | Commented Compose override for corporate CA truststores, LDAPS 636, direct OIDC, and `HTTPS_PROXY`/`NO_PROXY`. |
| [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) and [stack/Caddyfile.ingress](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/Caddyfile.ingress) | **Optional on-VM TLS** | Optional Caddy HTTPS ingress when not terminating TLS at an existing LB/WAF. |
| [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml), [scripts/doctor](https://github.com/cybersader/grc-analytics-workspace/blob/main/scripts/doctor), and [stack/systemd/grc-analytics.service](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/systemd/grc-analytics.service) | **Optional Podman starter** | Turnkey guest bootstrap, preflight check, and reboot recovery unit for the rootless Podman starter path (Docker/Kubernetes teams use existing host automation). |

</details>

<details>
<summary>Certificate handling: 3 realistic paths (LB/WAF/Ingress, internal ACME, or manual ADCS .pfx conversion)</summary>

- **Path 1: Terminate TLS at your LB, WAF, Kubernetes Ingress, or zero-trust edge *(lowest toil, most common)***
  - Let F5, NetScaler, ALB, App Gateway, Traefik/NGINX Ingress (`kubernetes.io/tls` Secret / cert-manager), Cloudflare, or Zscaler manage issuance and renewal
  - Forward over a private VLAN, cluster network, or edge connector so application containers track zero cert expirations
- **Path 2: Automated on-VM TLS (internal ACME or DNS-01)**
  - Point your on-VM proxy (Caddy/Traefik/Certbot) at internal ACME (Step-CA, Vault PKI, ADCS ACME) or DNS-01
- **Path 3: Manual corporate PKI `.pfx`/`.p12` drop (typical with Windows ADCS)**
  - Convert to PEM and **include the full intermediate chain** in `server.crt` (missing intermediates break Linux clients), then reload without restarting data services:

```sh
# Convert an ADCS/corporate PKI .pfx bundle into PEM key + cert/chain
openssl pkcs12 -in bundle.pfx -nocerts -nodes -out server.key
openssl pkcs12 -in bundle.pfx -clcerts -nokeys -out leaf.crt
openssl pkcs12 -in bundle.pfx -cacerts -nokeys -out chain.crt
cat leaf.crt chain.crt > server.crt && chmod 600 server.key && chmod 644 server.crt

# Example reload if using the optional on-VM Caddy ingress
docker compose --env-file stack/.env -f stack/compose.yaml -f stack/compose.ingress.yaml \
  exec ingress caddy reload --config /etc/caddy/Caddyfile
```

- **Outbound Root CA / SSL inspection:** Wire your internal Root CA into host/node and container truststores if LDAPS/IdP, internal container registries, or an outbound TLS proxy use internal PKI ([custom CA trust matrix](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies))

</details>

<details>
<summary>Hypervisor, Kubernetes, and cloud platform notes (VMware, Hyper-V, Proxmox, Nutanix, AWS, Azure, GCP)</summary>

- **VMware vSphere / vCenter (VM)**
  - Standard enterprise Linux VM with `open-vm-tools` and dedicated `>= 40 GiB` ext4/xfs data VMDK
  - Use vSphere HA + `systemd`/Compose restart policy; pair Veeam/VM backups with PostgreSQL + object dumps
- **Microsoft Hyper-V / Azure Local (VM)**
  - Gen 2 Linux VM (`Secure Boot` with Microsoft UEFI CA template), `hyperv-daemons`, dedicated `>= 40 GiB` VHDX
  - Patch Linux via Azure Arc or Ansible (not endpoint MDM)
- **Proxmox VE / Nutanix AHV (VM)**
  - Full QEMU/KVM Linux VM (avoid unprivileged Proxmox LXC for nested containers) with `qemu-guest-agent` and `>= 40 GiB` virtio-scsi disk
- **Kubernetes (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, vSphere K8s)**
  - Use the plain YAML + Kustomize manifests in [k8s/README.md](/k8s/README.md) (zero Helm); confirm your `StorageClass` supports `ReadWriteOnce` `volumeMode: Filesystem` PVCs and `fsGroup` ownership, and that your CNI enforces `NetworkPolicy`
- **Public cloud VMs (AWS EC2, Azure VM, GCP Compute Engine)**
  - Private-subnet `4 vCPU, 16 GiB RAM` instance (`m7i.xlarge`, `Standard_D4s_v5`, `n2-standard-4`) + separate encrypted `>= 50 GiB` volume
  - Front with cloud LB/WAF or zero-trust connector; pull images from private mirror (ECR/ACR/GAR/Harbor)

</details>

<details>
<summary>Identity, corporate CA, proxy, registry mirror, and endpoint MDM notes</summary>

- **Directory & IdP *(flexible options, not one rigid recipe)***
  - Mix and match edge SSO / auth proxies, direct OIDC (`marimohub`, Windmill), LDAPS (Metabase OSS), commercial SAML/OIDC (Metabase Pro/Enterprise), or a broker like Keycloak (`syncMode: FORCE`)
  - See [identity and offboarding](/docs/identity.md) for tested protocol notes and one worked example
- **Corporate PKI, forward proxy, and registry mirror**
  - Wire CA trust and `HTTP_PROXY`/`NO_PROXY` via [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) (Compose) or cluster node CA trust + `imagePullSecrets` (Kubernetes)
  - Point Docker (`/etc/docker/daemon.json`), Podman (`registries.conf`), or Kubernetes CRI (`containerd`/`CRI-O`) at your internal mirror (GitLab Registry, Harbor, Artifactory, Nexus, ECR/ACR/GAR) — see [enterprise patching and container security](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)
- **Endpoint MDM (Intune, Jamf, etc.)**
  - Does not manage Linux server VMs or Kubernetes nodes
  - Useful on analyst workstations for pushing your internal Root CA, managed browser bookmarks, and Conditional Access device posture to your IdP

</details>
