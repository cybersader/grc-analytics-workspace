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

This blueprint wires stock, digest-pinned open-source vendor images (`PostgreSQL`, `Metabase`, `marimohub`, `Windmill`, `SeaweedFS`) so GRC teams run repeatable checks, Python notebooks, and dashboards with zero custom application code.

> Two supported deployment paths: Single Linux VM (Compose) or Kubernetes (plain YAML + Kustomize, zero Helm). Skip Caddy when fronting with your existing LB/WAF/Ingress + corporate OIDC (on Kubernetes, follow the atomic [OIDC cutover steps](/k8s/README.md#switching-marimohub-to-corporate-oidc)).

> [!CAUTION]
> **Expose only HTTPS (`443/tcp` or `8443/tcp`).** Never expose PostgreSQL (`5432`), SeaweedFS (`8333`), loopback app ports (`28080-28084`), or container-engine sockets directly.

## Pick your deployment path

### Path 1: Single Linux VM (Compose)

- **Provision 1 dedicated Linux VM** *(do not share with a hypervisor or NAS app host)*
  - **Sizing:** `4 vCPU`, `16 GiB RAM`, `40+ GiB` dedicated data disk
  - **Runtime:** Rootless Podman 5.8+ (RHEL/AlmaLinux/Rocky 10.2 or Fedora 44) for the turnkey full-stack single-VM starter with `marimohub` (or Docker Compose v2 if omitting `marimohub` on a single host)
- **Wire image pulls and outbound egress**
  - **Registry mirror:** Point Docker or Podman at your internal mirror (GitLab Registry, Harbor, Artifactory, Nexus, ECR/ACR/GAR) or approved proxy
  - **Direct internet:** Not required once images and packages are mirrored internally
- **Attach standard Linux ops and backups**
  - **Patching and scanning:** Enroll in existing OS patching (Satellite, Ansible, Azure Arc, etc.), host vuln agent, and image digest scanning
  - **Backups:** Schedule coordinated PostgreSQL dumps + volume backups alongside VM snapshots

### Path 2: Kubernetes (Plain YAML + Kustomize, Zero Helm)

> Works on any standard Kubernetes cluster (EKS, AKS, GKE, Nutanix NKP/NKE, Rancher, OpenShift, or bare-metal/vSphere K8s).

- **Start with the 5-minute preflight and deployment checklist:** [k8s/README.md](/k8s/README.md#it-deployment-checklist-preflight-and-5-steps) (covers `IngressClass` + `StorageClass` validation, image-digest pinning, `kubectl` Secrets, private workload apply + `port-forward` admin lock-down, and explicit TLS Ingress publication)
- **Cluster footprint and overlay** ([k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise))
  - **Manifests:** Pure core Kubernetes `k8s/base/` (zero vendor CRDs, zero default Ingress) + 6 steady workloads (7 containers) + 4 `ReadWriteOnce` `volumeMode: Filesystem` PVCs (`55 GiB` total)
  - **Sizing:** `~1.3 CPU` / `2.1 GiB RAM` requests (`~10.5 CPU` / `7.5 GiB` limits) + `1 CPU` / `1 GiB` per active kernel
  - **Isolation:** 2 Restricted-PSS namespaces (`grc-analytics`, `grc-kernels` with `ResourceQuota`), scoped pod/service/exec `Role`, and `NetworkPolicy` limiting kernels to DNS + `postgres:5432` (confirm your CNI enforces `NetworkPolicy` and wire internal CA trust for LDAPS/IdP/proxy endpoints)

### Identity and SSO (both paths)

- **Private evaluation:** Operator-only access (`127.0.0.1` or `kubectl port-forward`); never share the single starter login across a team
- **Internal team sharing:** Require HTTPS plus individual named identities (native OIDC, LDAPS, or per-user auth behind your internal proxy)
- **External access:** Require corporate edge SSO + MFA (Entra App Proxy, Cloudflare Access, `oauth2-proxy`, etc.) — see [identity and offboarding](/docs/identity.md) and the 60-second trust boundary in [security status](/docs/security-status.md)

## Choose your access model

### Option A: Internal-only (LAN, private subnet, or VPN)

> Best for internal GRC teams when no outside access is needed.

- **Zero public exposure:** No public IP, public DNS, internet-facing firewall holes, or external WAF
- **Internal HTTPS only:** Restrict source IPs to authorized corporate subnets, VLANs, or VPN; route via private DNS + internal reverse proxy / Kubernetes Ingress, mesh VPN HTTPS proxy, or optional on-VM Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml))

### Option B: External or cloud access

> Use if remote users without VPN, external auditors, cloud agents, or SaaS webhooks need access.

- **Front with a corporate edge** *(never expose directly)*
  - **WAF / LB:** F5, NetScaler, AWS ALB + WAF, Azure App Gateway, GCP Cloud Armor
  - **Zero-trust / SSE:** Cloudflare Access, Microsoft Entra Private Access, Zscaler Private Access
  - **Inbound:** Allow `443/tcp` (or `8443/tcp`) strictly from the LB or edge connector
- **Enforce auth at the edge**
  - **Human routes (`metabase`, `notebooks`, `windmill`):** Require corporate SSO + MFA
  - **Cloud agents / SaaS webhooks:** Separate scoped bearer tokens, mTLS, or IP allowlists
  - **Apply the 4 proxy and WAF rules below**

## Edge, reverse-proxy, and WAF rules (every platform)

Applies to Option B and any Option A deployment fronted by a corporate LB, Kubernetes Ingress, reverse proxy, or WAF:

1. **Preserve WebSockets (`>= 300s` idle timeout):** Required for `marimohub` notebook kernels (`/proxy/*`) and Windmill live logs
2. **Raise request header ceiling to `>= 32 KiB`:** Prevents HTTP `431` from large IdP cookies and group claims (Kubernetes manifests pre-configure `64 KiB` on Metabase, `marimohub`, and Caddy)
3. **Strip client-supplied identity headers at the edge:** Remove or overwrite `X-Forwarded-Email`, `X-Forwarded-User`, `Remote-User`, and `Remote-Groups`
4. **Scope WAF SQLi / code-injection exclusions to authenticated authoring paths** *(do not disable WAF globally)*:
   - **Metabase:** `POST /api/dataset`
   - **`marimohub`:** `POST /api/v1/projects/*/notebooks*`
   - **Windmill:** `POST /api/w/*/scripts/*`

<details>
<summary>Platform-specific LB, WAF, and zero-trust settings</summary>

| Platform category | Examples | Key actions |
|---|---|---|
| **On-prem ADC / WAF** | F5 BIG-IP / AWAF, Citrix NetScaler, HAProxy Enterprise, FortiWeb, Palo Alto | Enable WebSocket profile (`>= 300s` idle) on `notebooks` and `windmill`; raise HTTP header buffer to `>= 32 KiB`; strip `X-Forwarded-*`/`Remote-*` via iRule/Rewrite; scope AWAF/AppFW exclusions to the 3 authoring paths above. |
| **Cloud WAF & LB** | AWS ALB + AWS WAF, Azure Application Gateway + WAF, GCP HTTPS LB + Cloud Armor | Enable WebSockets (`>= 300s` backend timeout); verify header ceilings; scope CRS SQLi/RCE body exclusions strictly to the 3 authenticated authoring paths. |
| **Zero-trust / SSE edge** | Cloudflare Access + WAF, Microsoft Entra Private Access, Zscaler Private Access | Publish HTTPS origins via outbound connector (zero inbound holes); enable WebSockets on the app/tunnel policy; enforce SSO/MFA (or service tokens for agents); trust internal PKI cert if re-encrypting TLS to the VM/cluster. |
| **On-VM / Ingress proxy** | Traefik, NGINX Ingress, NGINX, NGINX Proxy Manager, or optional Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml)) | Expose only HTTPS (`443` or `8443`); preserve WebSockets (`>= 300s` timeout); set `large_client_header_buffers 4 32k` (NGINX) or `max_header_size 64KB` (Caddy); strip forged identity headers via Middleware or proxy rules. |

</details>

## Reference

<details>
<summary>Declarative Compose, Kubernetes, and Day-0 starter artifacts</summary>

| Artifact | Scope | Purpose |
|---|---|---|
| [stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml) | **Single-VM Compose** | Declarative Compose stack (7 digest-pinned base containers + dynamic per-session notebook kernels; starts empty). |
| [k8s/README.md](/k8s/README.md) and [k8s/overlays/enterprise](https://github.com/cybersader/grc-analytics-workspace/tree/main/k8s/overlays/enterprise) | **Kubernetes (zero Helm)** | Plain Kubernetes YAML + Kustomize for the full stack (6 steady workloads + dynamic kernel Pods) and GitLab CI mirror template. |
| [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) | **Compose enterprise template** | Commented Compose override for corporate CA truststores, LDAPS 636, direct OIDC, and `HTTPS_PROXY`/`NO_PROXY`. |
| [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) and [stack/Caddyfile.ingress](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/Caddyfile.ingress) | **Optional on-VM TLS** | Optional Caddy HTTPS ingress when not terminating TLS at an existing LB/WAF. |
| [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml), [scripts/doctor](https://github.com/cybersader/grc-analytics-workspace/blob/main/scripts/doctor), and [stack/systemd/grc-analytics.service](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/systemd/grc-analytics.service) | **Optional Podman starter** | Turnkey guest bootstrap, preflight check, and reboot recovery unit for the rootless Podman starter path (Docker/Kubernetes teams use existing host automation). |

</details>

<details>
<summary>Certificate handling (LB/Ingress, internal ACME, or ADCS .pfx conversion)</summary>

- **Path 1: Terminate TLS at your LB, WAF, Kubernetes Ingress, or zero-trust edge *(lowest toil, most common)***
  - Let F5, NetScaler, ALB, App Gateway, Traefik/NGINX Ingress (`kubernetes.io/tls` Secret / cert-manager), Cloudflare, or Zscaler manage issuance and renewal
  - Forward over a private VLAN, cluster network, or edge connector so application containers track zero cert expirations
- **Path 2: Automated on-VM TLS (internal ACME or DNS-01)**
  - Point your on-VM proxy (Caddy/Traefik/Certbot) at internal ACME (Step-CA, Vault PKI, ADCS ACME) or DNS-01
- **Path 3: Manual corporate PKI `.pfx`/`.p12` drop (typical with Windows ADCS)**
  - Convert to PEM and **include the full intermediate chain** in `server.crt` (missing intermediates break Linux clients), copy into `INGRESS_CERTS_DIR`, and restart only the ingress container (no database restart needed; `Caddyfile.ingress` keeps `admin off` so `caddy reload` is disabled):

```sh
# Convert an ADCS/corporate PKI .pfx bundle into PEM key + cert/chain
openssl pkcs12 -in bundle.pfx -nocerts -nodes -out server.key
openssl pkcs12 -in bundle.pfx -clcerts -nokeys -out leaf.crt
openssl pkcs12 -in bundle.pfx -cacerts -nokeys -out chain.crt
cat leaf.crt chain.crt > server.crt && chmod 600 server.key && chmod 644 server.crt

# Copy into INGRESS_CERTS_DIR and restart only the optional on-VM Caddy ingress
cp server.key server.crt "${INGRESS_CERTS_DIR}/"
docker compose --env-file stack/.env -f stack/compose.yaml -f stack/compose.ingress.yaml \
  restart ingress
```

- **Outbound Root CA / SSL inspection:** Wire your internal Root CA into host/node and container truststores if LDAPS/IdP, internal container registries, or an outbound TLS proxy use internal PKI ([custom CA trust matrix](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies))

</details>

<details>
<summary>Hypervisor, Kubernetes, and cloud platform notes</summary>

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

- **Directory and IdP *(flexible options, not one rigid recipe)***
  - Mix and match edge SSO / auth proxies, direct OIDC (`marimohub`, Windmill), LDAPS (Metabase OSS), commercial SAML/OIDC (Metabase Pro/Enterprise), or a broker like Keycloak (`syncMode: FORCE`)
  - See [identity and offboarding](/docs/identity.md) for tested protocol notes and one worked example
- **Corporate PKI, forward proxy, and registry mirror**
  - Wire CA trust and `HTTP_PROXY`/`NO_PROXY` via [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) (Compose) or cluster node CA trust + `imagePullSecrets` (Kubernetes)
  - Point Docker (`/etc/docker/daemon.json`), Podman (`registries.conf`), or Kubernetes CRI (`containerd`/`CRI-O`) at your internal mirror (GitLab Registry, Harbor, Artifactory, Nexus, ECR/ACR/GAR) — see [enterprise patching and container security](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)
- **Endpoint MDM (Intune, Jamf, etc.)**
  - Does not manage Linux server VMs or Kubernetes nodes
  - Useful on analyst workstations for pushing your internal Root CA, managed browser bookmarks, and Conditional Access device posture to your IdP

</details>
