---
title: Enterprise IT and InfoSec handoff
description: Runtime-neutral Day-0 ticket intake, phased rollout options, and collapsible platform, WAF, certificate, and starter-file references.
aliases:
  - it-handoff
tags:
  - deployment
  - enterprise
  - operations
  - security
---

# Enterprise IT and InfoSec handoff

**What this is (and isn't):** There is **no custom application code** to maintain. This blueprint declaratively wires stock, digest-pinned open-source vendor images (`PostgreSQL`, `Metabase`, `marimohub`, `Windmill`, `SeaweedFS`) on **one standard Linux VM** (or Kubernetes) so GRC analysts can run repeatable Python/SQL evidence checks and dashboards instead of passing spreadsheets around.

**Keep Day-1 simple:**
- **Bring your existing container runtime:** Runs on **Docker Compose, Podman, or Kubernetes**. Podman is **not required** (it is only the default used by our optional turnkey local starter for strict `internal: true` notebook isolation; Docker shops use standard Docker Compose + host firewall egress rules, and Kubernetes shops use native pods).
- **Start with 2 containers if preferred:** You do not have to deploy all 7 base containers on Day 1. **Phase 1 can be just `PostgreSQL` + `Metabase` (2 containers)** under normal IT change control; add Python notebooks (`marimohub`) or scheduled pipelines (`Windmill` + `SeaweedFS`) later only if needed.
- **No Caddy required in enterprise setups:** Skip Caddy completely when you front the VM with your existing LB/WAF and wire `marimohub` to corporate OIDC (Entra ID, Okta, or Keycloak) — leaving **6 base containers** for the full stack.

## One-page universal intake

| Team | What to request | Minimum baseline |
|---|---|---|
| **Compute / Virtualization** | 1 dedicated Linux VM (never a shared hypervisor/NAS app host) | **4 vCPU, 16 GiB RAM, 40+ GiB free guest-local data disk** mounted for app volumes; any supported enterprise Linux with **Docker Compose v2 or Podman** (if using the optional turnkey Podman starter specifically, use RHEL/AlmaLinux/Rocky 10.2 or Fedora 44 with Podman 5.8+). |
| **DNS & PKI** | Up to 3 internal HTTPS hostnames + TLS cert | `metabase.<zone>` (plus `notebooks.<zone>` and `windmill.<zone>` if deploying the full stack) pointed at your LB/WAF or VM ingress; internal Root CA chain if outbound SSL inspection or LDAPS is used. |
| **Firewall / Network** | Inbound HTTPS only; scoped outbound egress | **Inbound:** `443/tcp` (or `8443/tcp` behind an external LB/WAF) from user subnets/VPN; never expose `5432`, `8333`, `28080-28084`, or container engine sockets. **Outbound:** internal registry mirror (or upstream registries), optional `636/tcp` LDAPS, `443/tcp` OIDC, and scoped PyPI/DuckDB egress if running jobs/notebooks. |
| **IAM / Identity** | Optional enterprise SSO + directory governance | **1 read-only LDAPS bind account** (port 636) for Metabase OSS; **4 flat directory groups** (`grc-analytics-viewer`, `grc-analytics-editor`, `grc-analytics-admin`, `grc-windmill-author`); **1-2 confidential OIDC app registrations** (`marimohub`, `Windmill CE`) direct to your IdP. |
| **Security & Backup** | Host patching, image scanning, and app-consistent backups | Standard Linux OS patching (Satellite, Ansible, Azure Arc, etc.) + host vulnerability agent; scan pinned image digests in your internal registry; schedule coordinated PostgreSQL dumps + object/volume backups alongside any VM snapshots. |

## Edge, reverse-proxy, and WAF rules (every platform)

Use whichever load balancer, reverse proxy, or WAF your organization already operates (F5, NetScaler, ALB, Application Gateway, Cloudflare, Zscaler, NGINX, Traefik, or optional Caddy). The only non-default settings to check are **WebSockets enabled (`>= 5 min` idle timeout)**, **request header limit `>= 32 KiB`**, **identity header stripping**, and **scoped WAF exclusions** on authenticated SQL/Python save routes.

<details>
<summary>Detailed reverse-proxy / WAF rules and platform quick cards (F5, NetScaler, AWS, Azure, GCP, Cloudflare, Zscaler, on-VM)</summary>

1. **Preserve WebSockets with long idle timeouts (`>= 5 min`):** Required for `marimohub` notebook kernels (`/proxy/*`) and Windmill live logs.
2. **Allow request headers `>= 32 KiB`:** Enterprise IdP cookies and group claims can exceed default 16 KiB limits (lab-verified HTTP `431` at 17 KB).
3. **Strip client-supplied identity headers:** Remove or overwrite `X-Forwarded-Email`, `X-Forwarded-User`, `Remote-User`, and `Remote-Groups` at the edge so clients cannot forge identity.
4. **Scope WAF SQLi / code-injection exclusions to authenticated authoring routes:** Managed WAF rulesets routinely false-positive block legitimate Python and SQL saved by analysts on Metabase (`POST /api/dataset`), `marimohub` (`POST /api/v1/projects/*/notebooks*`), and Windmill (`POST /api/w/*/scripts/*`). Keep those paths behind corporate SSO/VPN and apply targeted rule exclusions rather than disabling WAF inspection globally.

| Platform category | Examples | Key settings for this workspace |
|---|---|---|
| **On-prem ADC / WAF** | F5 BIG-IP / AWAF, Citrix NetScaler, HAProxy Enterprise, FortiWeb, Palo Alto | Enable WebSocket profile on `notebooks` and `windmill` virtual servers (idle timeout `>= 300s`); raise HTTP header buffer to `>= 32 KiB`; strip `X-Forwarded-*`/`Remote-*` headers in an iRule/Rewrite policy; add scoped AWAF/AppFW exclusions for authenticated SQL/Python save paths. |
| **Cloud WAF & LB** | AWS ALB + AWS WAF, Azure Application Gateway + WAF, GCP HTTPS LB + Cloud Armor | Keep WebSockets enabled with backend idle timeout `>= 300s`; verify header size ceilings; attach scoped WAF rule exclusions (CRS SQLi/RCE body rules) strictly to the authenticated authoring endpoints above. |
| **Zero-trust / SSE edge** | Cloudflare Access + WAF, Microsoft Entra Private Access, Zscaler Private Access | Publish the internal HTTPS origins through an outbound connector (zero inbound firewall holes); enable WebSockets on the tunnel/app policy; confirm the connector trusts your internal PKI cert if re-encrypting TLS to the VM. |
| **On-VM reverse proxy** | NGINX, Traefik, NGINX Proxy Manager, or optional Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml)) | Keep app ports on loopback (`127.0.0.1:28080`, `28082`, `28084`) and expose only HTTPS (`443` or `8443`); set `proxy_http_version 1.1`, `Upgrade`, `Connection "upgrade"`, `proxy_read_timeout 300s`, and `large_client_header_buffers 4 32k` (NGINX) or `max_header_bytes 32KB` (Caddy). |

</details>

## Expandable reference sections

Click only the sections relevant to your team:

<details>
<summary>Declarative Compose files and optional Day-0 starter artifacts</summary>

| Artifact | Scope | Purpose |
|---|---|---|
| [stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml) | **Core blueprint** | Declarative Compose stack (7 always-on digest-pinned OCI containers + dynamic per-session notebook kernels; starts completely empty). |
| [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) | **Enterprise template** | Commented Compose override for corporate CA truststores, LDAPS 636, direct enterprise OIDC, and `HTTPS_PROXY`/`NO_PROXY`. |
| [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) and [stack/Caddyfile.ingress](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/Caddyfile.ingress) | **Optional on-VM TLS** | Optional Caddy HTTPS ingress if you are not terminating TLS at an existing LB/WAF. |
| [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml), [scripts/doctor](https://github.com/cybersader/grc-analytics-workspace/blob/main/scripts/doctor), and [stack/systemd/grc-analytics.service](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/systemd/grc-analytics.service) | **Optional Podman starter helpers** | Turnkey guest bootstrap, read-only preflight check, and reboot recovery unit for teams adopting the rootless Podman starter path (Docker/Kubernetes teams use their standard host automation instead). |

</details>

<details>
<summary>Certificate handling: 3 realistic paths (LB/WAF, internal ACME, or manual ADCS .pfx conversion)</summary>

Pick the pattern that matches how your organization already runs certificates:

1. **Terminate TLS at your existing LB, WAF, or zero-trust edge (lowest toil, most common):** Let F5, NetScaler, ALB, Application Gateway, Cloudflare, or Zscaler own cert issuance and renewal, forwarding over a private VLAN or tunnel so the Linux VM never tracks manual expirations.
2. **Automated on-VM TLS (internal ACME or DNS-01):** If the VM terminates TLS directly, point your on-VM proxy (Caddy/Traefik/Certbot) at an internal ACME CA (Step-CA, Vault PKI, ADCS ACME) or DNS-01 so renewals stay automatic.
3. **Manual corporate PKI `.pfx`/`.p12` drop (typical with Windows ADCS):** Convert to PEM and **include the full intermediate chain** in `server.crt` (missing intermediates break Linux clients even when Windows browsers cache them), then reload the proxy without restarting the data stack:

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

**Outbound Root CA / SSL inspection:** If your network uses an internal Root CA for LDAPS/IdP or an outbound TLS-inspecting proxy, also wire your corporate Root CA into the host and container truststores ([custom CA trust matrix](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)).

</details>

<details>
<summary>Hypervisor and cloud VM notes (VMware, Hyper-V, Proxmox, Nutanix, AWS, Azure, GCP)</summary>

All platforms run one standard Linux VM ([deployment targets and VM sizing](/docs/deployment-targets.md)); only guest provisioning differs:

- **VMware vSphere / vCenter:** Deploy a standard enterprise Linux VM with `open-vm-tools` and a dedicated `>= 40 GiB` ext4/xfs data VMDK; rely on vSphere HA + `systemd`/Compose restart policy, and pair Veeam/VM backups with coordinated PostgreSQL + object dumps.
- **Microsoft Hyper-V / Azure Local:** Generation 2 Linux VM (`Secure Boot` with Microsoft UEFI CA template), `hyperv-daemons`, and a dedicated `>= 40 GiB` VHDX; patch Linux via Azure Arc or Ansible rather than endpoint MDM.
- **Proxmox VE / Nutanix AHV:** Full QEMU/KVM Linux VM (avoid unprivileged Proxmox LXC for nested container engines) with `qemu-guest-agent` and a dedicated `>= 40 GiB` virtio-scsi data disk.
- **Public cloud (AWS EC2, Azure VM, GCP Compute Engine):** Single private-subnet instance (`4 vCPU, 16 GiB RAM`, e.g., `m7i.xlarge` / `Standard_D4s_v5` / `n2-standard-4`) with a separate encrypted `>= 50 GiB` data volume behind your cloud LB/WAF or zero-trust connector, pulling images from your private registry mirror (ECR/ACR/GAR/Harbor).

</details>

<details>
<summary>Identity, corporate CA, proxy, registry mirror, and endpoint MDM notes</summary>

- **Directory & IdP:** Wire Metabase OSS to your enterprise LDAPS directory (Active Directory, Red Hat IdM/FreeIPA) and wire `marimohub` and `Windmill CE` directly to your enterprise OIDC provider (Microsoft Entra ID, Okta, Ping Identity, Auth0), or broker through Keycloak with `syncMode: FORCE`. See [identity and offboarding](/docs/identity.md).
- **Corporate PKI, forward proxy, and registry mirror:** Configure per-runtime CA trust and `HTTP_PROXY`/`NO_PROXY` via [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml), and point your container engine (Docker `/etc/docker/daemon.json` registry mirrors or Podman `registries.conf`) at your internal mirror (Harbor, Artifactory, Nexus, ECR/ACR/GAR). See [enterprise patching and container security](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies).
- **Endpoint MDM (Intune, Jamf, etc.):** MDM does not manage the Linux server VM, but helps analyst rollout by pushing your internal Root CA cert, managed browser bookmarks for the workspace URLs, and Conditional Access device posture to your OIDC IdP.

</details>
