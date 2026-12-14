---
title: Enterprise IT and InfoSec handoff
description: Scannable IT action checklist for VM provisioning, internal vs. external access models, WAF rules, certificates, and platform references.
aliases:
  - it-handoff
tags:
  - deployment
  - enterprise
  - operations
  - security
---

# Enterprise IT and InfoSec handoff

**No custom application code.** This blueprint wires stock, digest-pinned open-source vendor images (`PostgreSQL`, `Metabase`, `marimohub`, `Windmill`, `SeaweedFS`) on one Linux VM (or Kubernetes) so GRC teams can run repeatable checks and dashboards.

- **Runtime:** Docker Compose v2, Podman, or Kubernetes *(Podman is optional, only used by the turnkey local starter)*
- **Single Dockerfile note:** [stack/hub.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/hub.Dockerfile) is a 4-line upstream CLI copy + 1-line WebSocket `Origin` workaround for single-host `marimohub`, not custom software
- **Modular footprint:** 7 base containers full stack, **6** without Caddy (use your own LB/WAF + corporate OIDC), or deploy only the services you need (e.g., `PostgreSQL` + `Metabase`)

## Core VM and operations baseline (every deployment)

- **Provision 1 dedicated Linux VM** *(do not share with a hypervisor or NAS app host)*
  - **Sizing:** `4 vCPU`, `16 GiB RAM`, `40+ GiB` dedicated data disk
  - **Container runtime:** Docker Compose v2 or Podman *(optional Podman starter targets RHEL/AlmaLinux/Rocky 10.2 or Fedora 44 with Podman 5.8+)*
- **Lock down internal ports and sockets**
  - **Never expose:** `5432` (PostgreSQL), `8333` (SeaweedFS), `28080-28084` (loopback app ports), container engine sockets
  - **Only expose:** HTTPS (`443/tcp`, or `8443/tcp` behind an LB/edge connector)
- **Wire image pulls and outbound egress**
  - **Registry mirror:** Point Docker or Podman at your internal mirror (Harbor, Artifactory, Nexus, ECR/ACR/GAR) or approved proxy
  - **Direct internet:** Not required once images and packages are mirrored internally
- **Attach standard Linux ops and backups**
  - **Patching & scanning:** Enroll in existing OS patching (Satellite, Ansible, Azure Arc, etc.), host vuln agent, and image digest scanning
  - **Backups:** Schedule coordinated PostgreSQL dumps + volume backups alongside VM snapshots
- **Pick an identity / SSO pattern *(optional)***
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
  - Route via private DNS + internal reverse proxy, mesh VPN HTTPS proxy, or optional on-VM Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml))

### Option B: External or cloud access
*Use if remote users without VPN, external auditors, cloud agents, or SaaS webhooks need access.*

- **Front the VM with a corporate edge** *(never expose the VM directly)*
  - **WAF / LB:** F5, NetScaler, AWS ALB + WAF, Azure App Gateway, GCP Cloud Armor
  - **Zero-trust / SSE:** Cloudflare Access, Microsoft Entra Private Access, Zscaler Private Access
  - **VM inbound:** Allow `443/tcp` (or `8443/tcp`) strictly from the LB or edge connector
- **Enforce auth at the edge**
  - **Human routes (`metabase`, `notebooks`, `windmill`):** Require corporate SSO + MFA
  - **Cloud agents / SaaS webhooks:** Separate scoped bearer tokens, mTLS, or IP allowlists
  - **Never expose:** Unauthenticated authoring routes or database ports
- **Apply the 4 proxy and WAF rules below**

## Edge, reverse-proxy, and WAF rules (every platform)

Applies to **Option B** and any **Option A** deployment fronted by a corporate LB, reverse proxy, or WAF:

1. **Preserve WebSockets (`>= 300s` idle timeout)**
   - Required for `marimohub` notebook kernels (`/proxy/*`) and Windmill live logs
2. **Raise request header ceiling to `>= 32 KiB`**
   - Prevents HTTP `431` from large IdP cookies and group claims (verified at `17 KiB`)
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
| **Zero-trust / SSE edge** | Cloudflare Access + WAF, Microsoft Entra Private Access, Zscaler Private Access | Publish HTTPS origins via outbound connector (zero inbound holes); enable WebSockets on the app/tunnel policy; enforce SSO/MFA (or service tokens for agents); trust internal PKI cert if re-encrypting TLS to the VM. |
| **On-VM reverse proxy** | NGINX, Traefik, NGINX Proxy Manager, or optional Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml)) | Keep app ports on `127.0.0.1:28080`, `28082`, `28084`; expose only HTTPS (`443` or `8443`); set `proxy_http_version 1.1`, `Upgrade`/`Connection`, `proxy_read_timeout 300s`, and `large_client_header_buffers 4 32k` (NGINX) or `max_header_bytes 32KB` (Caddy). |

</details>

## Expandable reference sections

Click only the sections relevant to your team:

<details>
<summary>Declarative Compose files and optional Day-0 starter artifacts</summary>

| Artifact | Scope | Purpose |
|---|---|---|
| [stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml) | **Core blueprint** | Declarative Compose stack (7 digest-pinned base containers + dynamic per-session notebook kernels; starts empty). |
| [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) | **Enterprise template** | Commented Compose override for corporate CA truststores, LDAPS 636, direct OIDC, and `HTTPS_PROXY`/`NO_PROXY`. |
| [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) and [stack/Caddyfile.ingress](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/Caddyfile.ingress) | **Optional on-VM TLS** | Optional Caddy HTTPS ingress when not terminating TLS at an existing LB/WAF. |
| [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml), [scripts/doctor](https://github.com/cybersader/grc-analytics-workspace/blob/main/scripts/doctor), and [stack/systemd/grc-analytics.service](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/systemd/grc-analytics.service) | **Optional Podman starter** | Turnkey guest bootstrap, preflight check, and reboot recovery unit for the rootless Podman starter path (Docker/Kubernetes teams use existing host automation). |

</details>

<details>
<summary>Certificate handling: 3 realistic paths (LB/WAF, internal ACME, or manual ADCS .pfx conversion)</summary>

- **Path 1: Terminate TLS at your LB, WAF, or zero-trust edge *(lowest toil, most common)***
  - Let F5, NetScaler, ALB, App Gateway, Cloudflare, or Zscaler manage issuance and renewal
  - Forward over a private VLAN or edge connector so the VM tracks zero cert expirations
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

- **Outbound Root CA / SSL inspection:** Wire your internal Root CA into host and container truststores if LDAPS/IdP or an outbound TLS proxy uses internal PKI ([custom CA trust matrix](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies))

</details>

<details>
<summary>Hypervisor and cloud VM notes (VMware, Hyper-V, Proxmox, Nutanix, AWS, Azure, GCP)</summary>

All platforms run one standard Linux VM ([deployment targets and VM sizing](/docs/deployment-targets.md)):

- **VMware vSphere / vCenter**
  - Standard enterprise Linux VM with `open-vm-tools` and dedicated `>= 40 GiB` ext4/xfs data VMDK
  - Use vSphere HA + `systemd`/Compose restart policy; pair Veeam/VM backups with PostgreSQL + object dumps
- **Microsoft Hyper-V / Azure Local**
  - Gen 2 Linux VM (`Secure Boot` with Microsoft UEFI CA template), `hyperv-daemons`, dedicated `>= 40 GiB` VHDX
  - Patch Linux via Azure Arc or Ansible (not endpoint MDM)
- **Proxmox VE / Nutanix AHV**
  - Full QEMU/KVM Linux VM (avoid unprivileged Proxmox LXC for nested containers) with `qemu-guest-agent` and `>= 40 GiB` virtio-scsi disk
- **Public cloud (AWS EC2, Azure VM, GCP Compute Engine)**
  - Private-subnet `4 vCPU, 16 GiB RAM` instance (`m7i.xlarge`, `Standard_D4s_v5`, `n2-standard-4`) + separate encrypted `>= 50 GiB` volume
  - Front with cloud LB/WAF or zero-trust connector; pull images from private mirror (ECR/ACR/GAR/Harbor)

</details>

<details>
<summary>Identity, corporate CA, proxy, registry mirror, and endpoint MDM notes</summary>

- **Directory & IdP *(flexible options, not one rigid recipe)***
  - Mix and match edge SSO / auth proxies, direct OIDC (`marimohub`, Windmill), LDAPS (Metabase OSS), commercial SAML/OIDC (Metabase Pro/Enterprise), or a broker like Keycloak (`syncMode: FORCE`)
  - See [identity and offboarding](/docs/identity.md) for tested protocol notes and one worked example
- **Corporate PKI, forward proxy, and registry mirror**
  - Wire CA trust and `HTTP_PROXY`/`NO_PROXY` via [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml)
  - Point Docker (`/etc/docker/daemon.json`) or Podman (`registries.conf`) at your internal mirror (Harbor, Artifactory, Nexus, ECR/ACR/GAR) — see [enterprise patching and container security](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)
- **Endpoint MDM (Intune, Jamf, etc.)**
  - Does not manage the Linux VM itself
  - Useful on analyst workstations for pushing your internal Root CA, managed browser bookmarks, and Conditional Access device posture to your IdP

</details>
