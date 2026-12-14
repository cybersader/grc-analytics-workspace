---
title: Enterprise IT and InfoSec handoff
description: Runtime-neutral VM requirements, private LAN/VPN vs. external/cloud access models, and collapsible platform, WAF, certificate, and starter-file references.
aliases:
  - it-handoff
tags:
  - deployment
  - enterprise
  - operations
  - security
---

# Enterprise IT and InfoSec handoff

**What this is (and isn't):** There is **no custom application code** to maintain. This blueprint declaratively wires stock, digest-pinned open-source vendor images (`PostgreSQL`, `Metabase`, `marimohub`, `Windmill`, `SeaweedFS`) on **one standard Linux VM** (or Kubernetes) so GRC analysts can run repeatable Python/SQL evidence checks and dashboards instead of passing spreadsheets around. The only Dockerfile in the repo ([stack/hub.Dockerfile](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/hub.Dockerfile)) is a 4-line upstream recipe that copies the official `docker` CLI binary into stock `marimohub:0.7.3` (plus a 1-line WebSocket `Origin` workaround for `0.7.3`) — not custom software, and only used when running `marimohub` on a single host.

**Keep setup simple:**
- **Bring your existing container runtime:** Runs on **Docker Compose, Podman, or Kubernetes**. Podman is **not required** (it is only the default used by our optional turnkey local starter for strict `internal: true` notebook isolation; Docker shops use standard Docker Compose + host firewall egress rules, and Kubernetes shops use native pods).
- **Modular by design:** Every component is standard Compose — you can run the full 7-container stack or only the services you need (for example, just `PostgreSQL` + `Metabase` for dashboards).
- **No Caddy required in enterprise setups:** Skip Caddy completely when you front the VM with your existing LB/WAF and wire `marimohub` to corporate OIDC (Entra ID, Okta, or Keycloak) — leaving **6 base containers** for the full stack.

## Core VM and operations baseline (every deployment)

- **Compute:** 1 dedicated Linux VM (**4 vCPU, 16 GiB RAM, 40+ GiB data disk**; never a shared hypervisor or NAS app host) running **Docker Compose v2 or Podman** (optional turnkey Podman starter uses RHEL/AlmaLinux/Rocky 10.2 or Fedora 44 with Podman 5.8+).
- **Internal isolation:** Keep `5432` (PostgreSQL), `8333` (SeaweedFS), `28080-28084` (loopback app ports), and container engine sockets unexposed.
- **Outbound egress:** Point container pulls at your internal registry mirror (or approved proxy); zero direct internet egress is required when images and packages are mirrored internally.
- **Patching & backups:** Apply your standard Linux patching (Satellite, Ansible, Azure Arc, etc.), host vulnerability agent, image digest scanning, and coordinated PostgreSQL dumps + volume backups alongside VM snapshots.
- **SSO / Identity *(optional)*:** Flexible to your IAM team's existing pattern — start with local app logins on a private network, put SSO at an auth proxy / zero-trust edge (Entra App Proxy, Cloudflare Access, oauth2-proxy, etc.), or wire native app SSO (for example, LDAPS or commercial SAML/OIDC for Metabase, and OIDC or proxy-header auth for `marimohub` and Windmill). See [identity and offboarding](/docs/identity.md) for one worked example.

## Choose your access model

Pick the network model that matches who (or what) needs to reach the workspace:

### Option A: Internal-only (LAN, private subnet, or VPN)
*Best for internal GRC teams when no outside access is needed.*
- **Zero public exposure:** No public IP, no public DNS, no internet-facing firewall holes, and no external WAF needed.
- **How analysts connect:** Restrict inbound HTTPS (`443/tcp`) to your authorized corporate subnet, VLAN, or VPN — via private DNS + an internal reverse proxy, your mesh VPN's HTTPS proxy, or the optional on-VM Caddy override ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml)).

### Option B: External or cloud access (remote users without VPN, cloud agents, or SaaS webhooks)
*Use this if remote users, external auditors, cloud AI/automation agents, or SaaS webhooks need to reach the workspace.*
- **Never expose the VM directly to the internet:** Front the VM with your corporate **WAF / load balancer** (F5, NetScaler, AWS ALB + WAF, Azure App Gateway, GCP Cloud Armor) or **zero-trust / SSE edge** (Cloudflare Access, Microsoft Entra Private Access, Zscaler Private Access) so only `443/tcp` (or `8443/tcp` from the edge connector) is reachable.
- **Enforce auth at the edge:** Require corporate SSO/MFA for human routes (`metabase`, `notebooks`, `windmill`) and separate scoped bearer tokens / mTLS / IP allowlists for any cloud-agent or SaaS webhook endpoints (never expose unauthenticated authoring or database ports).
- **Apply the 4 proxy/WAF rules below** so WebSockets, large SSO headers, and analyst SQL/Python saves work cleanly.

## Edge, reverse-proxy, and WAF rules (every platform)

Applies to **Option B (external/cloud exposure)** and any **Option A** setup that puts a corporate LB, reverse proxy, or WAF in front of the VM:

1. **Preserve WebSockets (`>= 5 min` idle timeout):** Required for `marimohub` notebook kernels (`/proxy/*`) and Windmill live logs.
2. **Allow request headers `>= 32 KiB`:** Enterprise IdP cookies and group claims can exceed default 16 KiB limits (lab-verified HTTP `431` at 17 KB).
3. **Strip client-supplied identity headers:** Remove or overwrite `X-Forwarded-Email`, `X-Forwarded-User`, `Remote-User`, and `Remote-Groups` at the edge so clients cannot forge identity.
4. **Scope WAF SQLi / code-injection exclusions to authenticated authoring routes:** Managed WAF rulesets routinely false-positive block legitimate SQL and Python saved on Metabase (`POST /api/dataset`), `marimohub` (`POST /api/v1/projects/*/notebooks*`), and Windmill (`POST /api/w/*/scripts/*`). Keep those paths behind auth and apply targeted exclusions instead of disabling WAF inspection globally.

<details>
<summary>Platform-specific LB, WAF, and zero-trust settings (F5, NetScaler, AWS, Azure, GCP, Cloudflare, Zscaler, NGINX/Traefik/Caddy)</summary>

| Platform category | Examples | Key settings for this workspace |
|---|---|---|
| **On-prem ADC / WAF** | F5 BIG-IP / AWAF, Citrix NetScaler, HAProxy Enterprise, FortiWeb, Palo Alto | Enable WebSocket profile on `notebooks` and `windmill` virtual servers (idle timeout `>= 300s`); raise HTTP header buffer to `>= 32 KiB`; strip `X-Forwarded-*`/`Remote-*` headers in an iRule/Rewrite policy; add scoped AWAF/AppFW exclusions for authenticated SQL/Python save paths. |
| **Cloud WAF & LB** | AWS ALB + AWS WAF, Azure Application Gateway + WAF, GCP HTTPS LB + Cloud Armor | Keep WebSockets enabled with backend idle timeout `>= 300s`; verify header size ceilings; attach scoped WAF rule exclusions (CRS SQLi/RCE body rules) strictly to the authenticated authoring endpoints above. |
| **Zero-trust / SSE edge** | Cloudflare Access + WAF, Microsoft Entra Private Access, Zscaler Private Access | Publish the HTTPS origins through an outbound connector (zero inbound firewall holes); enable WebSockets on the tunnel/app policy; enforce SSO/MFA (or service tokens for cloud agents); confirm the connector trusts your internal PKI cert if re-encrypting TLS to the VM. |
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

- **Directory & IdP (examples, not rigid requirements):** Teams commonly combine edge SSO / auth proxies, direct OIDC (`marimohub`, `Windmill`), LDAPS (`Metabase OSS`), commercial SAML/OIDC (`Metabase Pro/Enterprise`), or a broker such as Keycloak (`syncMode: FORCE`) using their existing directory group conventions. See [identity and offboarding](/docs/identity.md) for tested protocol notes and one worked example.
- **Corporate PKI, forward proxy, and registry mirror:** Configure per-runtime CA trust and `HTTP_PROXY`/`NO_PROXY` via [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml), and point your container engine (Docker `/etc/docker/daemon.json` registry mirrors or Podman `registries.conf`) at your internal mirror (Harbor, Artifactory, Nexus, ECR/ACR/GAR). See [enterprise patching and container security](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies).
- **Endpoint MDM (Intune, Jamf, etc.):** MDM does not manage the Linux server VM, but helps analyst rollout by pushing your internal Root CA cert, managed browser bookmarks for the workspace URLs, and Conditional Access device posture to your OIDC IdP.

</details>
