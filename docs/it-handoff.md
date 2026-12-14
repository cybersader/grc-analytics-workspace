---
title: Enterprise IT and InfoSec handoff
description: Platform-neutral Day-0 ticket intake checklist, portable Linux starter files, and hypervisor, cloud, and WAF handoff cards.
aliases:
  - it-handoff
tags:
  - deployment
  - enterprise
  - operations
  - security
---

# Enterprise IT and InfoSec handoff

**Hand this page to Infrastructure, Networking/WAF, and IAM teams to open every Day-0 ticket at once.** Regardless of hypervisor, cloud provider, or edge WAF, the workspace is a **standard 7-container OCI Compose stack** ([stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml), plus 1 ephemeral container per active Python notebook) running on **one standard Linux VM**. The turnkey starter defaults to rootless Podman 5.8+ under a dedicated non-root user (`grcstack`) so notebook kernels get a no-egress `internal: true` network out of the box; Docker-only and Kubernetes shops can run the same images on their existing container standard ([runtime choices](/stack/README.md#container-runtime-choices-docker-podman-or-kubernetes)).

## One-page universal intake

| Team | What to request | Minimum baseline |
|---|---|---|
| **Compute / Virtualization** | 1 dedicated Linux VM (never a shared hypervisor/NAS app host) | **4 vCPU, 16 GiB RAM, 40+ GiB free guest-local data disk** mounted at `/home/grcstack`; `grcstack` service account with `systemd` reboot unit. For the turnkey Podman starter: **RHEL 10.2 / AlmaLinux 10.2 / Rocky Linux 10.2** or **Fedora 44** (Podman 5.8+); for Docker shops, any supported enterprise Linux with Docker Compose v2 and host egress firewall rules. |
| **DNS & PKI** | 3 internal HTTPS hostnames + 1 SAN TLS cert + corporate Root CA bundle | `metabase.<zone>`, `notebooks.<zone>`, `windmill.<zone>` pointing at your WAF/LB or the VM's HTTPS ingress; PEM cert/key plus internal Root CA chain for container truststores. |
| **Firewall / Network** | Inbound HTTPS only; scoped outbound egress | **Inbound:** `443/tcp` (or `8443/tcp` behind an external WAF/LB) from user subnets/VPN; never expose `5432`, `8333`, `28080-28084`, or the Podman socket. **Outbound:** internal registry mirror (or upstream Docker Hub/GHCR/Quay), PyPI/DuckDB extensions (direct or via corporate forward proxy), optional `636/tcp` LDAPS to directory, and `443/tcp` OIDC to IdP. |
| **IAM / Identity** | Optional enterprise SSO + directory governance | **1 read-only LDAPS bind account** (port 636, no password-read or write rights) for Metabase OSS; **4 flat directory groups** (`grc-analytics-viewer`, `grc-analytics-editor`, `grc-analytics-admin`, `grc-windmill-author`); **2 confidential OIDC app registrations** (`marimohub` and `Windmill CE`) direct to your OIDC IdP or brokered via Keycloak with `syncMode: FORCE`. |
| **Security & Backup** | Host patching, registry scanning, and app-consistent backups | Standard OS patching (Satellite, Ansible, Azure Arc, etc.) + host vulnerability agent on the VM; scan pinned digests in your internal registry mirror; coordinate PostgreSQL (`4 DBs + roles`), SeaweedFS, hub project volume, and `.env`/KEK backups instead of relying on live VM snapshots alone. |

## Portable Day-0 starter kit

These standard Linux/Podman files work identically across VMware, Hyper-V, Proxmox, Nutanix, and public cloud VMs:

| Starter artifact | Purpose |
|---|---|
| [stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml) | Declarative base Compose stack (7 always-on digest-pinned containers + dynamic per-session notebook kernels). |
| [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml) | Guest bootstrap creating `grcstack`, Podman 5.8+, `pasta`, `containers.conf`, `linger`, `podman.socket`, and unprivileged port `443`. |
| [scripts/doctor](https://github.com/cybersader/grc-analytics-workspace/blob/main/scripts/doctor) | Read-only preflight check validating Podman 5.8+, cgroup v2, `pasta`, Compose v2, `podman.socket`, SELinux, disk space, and reboot unit. |
| [stack/systemd/grc-analytics.service](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/systemd/grc-analytics.service) | Rootless user `systemd` unit so Patch Tuesday reboots and hypervisor HA restarts bring all containers back cleanly. |
| [stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml) and [stack/Caddyfile.ingress](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/Caddyfile.ingress) | Optional on-VM Caddy 2.11.9 HTTPS ingress (32 KiB header limit, header stripping, WebSockets) for your internal PKI cert/key. |
| [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) | Commented override template for corporate CA truststores, LDAPS 636, direct enterprise OIDC, and `HTTPS_PROXY`/`NO_PROXY`. |

## Certificate handling (three realistic paths)

Certificate management is one of the most common Day-2 failure points for internal Linux VMs. Pick the pattern that matches how your organization already runs certs:

1. **Terminate TLS at your existing LB, WAF, or zero-trust edge (lowest toil, most common):** Let F5, NetScaler, ALB, Application Gateway, Cloudflare, or Zscaler own certificate issuance and renewal. Forward over a private VLAN or outbound tunnel to the VM so the Linux host never tracks manual server-cert expirations (if policy requires LB-to-VM re-encryption, use a long-lived internal cert or automated ACME on the VM).
2. **Automated on-VM TLS (internal ACME or DNS-01):** If the VM terminates TLS directly via Caddy, point Caddy's native ACME client at an internal ACME CA (Step-CA, Vault PKI, ADCS ACME) or Let's Encrypt DNS-01 on internal split-horizon DNS so renewals happen automatically without calendar reminders.
3. **Manual corporate PKI cert drop (`compose.ingress.yaml`):** If your PKI team issues `.pfx`/`.p12` bundles (typical with Windows ADCS), convert to PEM and **include the full intermediate chain** in `server.crt` (missing intermediates break Linux clients even when Windows browsers cache them), keep `server.key` restricted, and reload Caddy after every renewal without restarting the data stack:

```sh
# Convert an ADCS/corporate PKI .pfx bundle into PEM key + cert/chain
openssl pkcs12 -in bundle.pfx -nocerts -nodes -out server.key
openssl pkcs12 -in bundle.pfx -clcerts -nokeys -out leaf.crt
openssl pkcs12 -in bundle.pfx -cacerts -nokeys -out chain.crt
cat leaf.crt chain.crt > server.crt && chmod 600 server.key && chmod 644 server.crt

# Reload on-VM Caddy ingress cleanly after swapping certs
docker compose --env-file stack/.env -f stack/compose.yaml -f stack/compose.ingress.yaml \
  exec ingress caddy reload --config /etc/caddy/Caddyfile
```

**Outbound Root CA and SSL inspection:** Remember server certs are only half the story. If your network uses an internal Root CA for LDAPS/IdP endpoints or an outbound TLS-inspecting proxy, also wire your corporate Root CA into the host and container runtimes ([custom CA trust matrix](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies)).

## Edge, reverse-proxy, and WAF rules (every platform)

**Do we need Caddy in an enterprise environment? No.** Caddy is a small, memory-safe Go reverse proxy included in two optional roles only: (1) as the optional on-VM TLS proxy (`compose.ingress.yaml`) if you do not already front the VM with an enterprise LB/WAF, and (2) as the `signin` local-auth shim in `stack/compose.yaml` because `marimohub` has no built-in local password login. When your team uses an existing corporate LB/WAF **and** wires `marimohub` to native OIDC (Entra ID, Okta, or Keycloak), neither Caddy container is required (6 base containers total).

Whichever load balancer, reverse proxy, or WAF fronts this VM, configure these four rules on the three application routes:

1. **Preserve WebSockets with long idle timeouts (`>= 5 min`):** Required for `marimohub` notebook kernels (`/proxy/*`) and Windmill live logs.
2. **Allow request headers `>= 32 KiB`:** Enterprise IdP cookies and group claims can exceed default 16 KiB limits (lab-verified HTTP `431` on Caddy 2.11.9 at 17 KB).
3. **Strip client-supplied identity headers:** Remove or overwrite `X-Forwarded-Email`, `X-Forwarded-User`, `Remote-User`, and `Remote-Groups` at the edge so clients cannot forge identity.
4. **Scope WAF SQLi / code-injection exclusions to authenticated authoring routes:** Managed WAF rulesets routinely false-positive block legitimate Python and SQL payloads saved by analysts on Metabase (`POST /api/dataset`), `marimohub` (`POST /api/v1/projects/*/notebooks*`), and Windmill (`POST /api/w/*/scripts/*`). Keep those paths behind corporate SSO/VPN and apply targeted rule exclusions rather than disabling WAF inspection globally.

<details>
<summary>WAF and edge platform quick cards (F5, NetScaler, Cloudflare, AWS, Azure, GCP, Zscaler, on-VM)</summary>

| Platform category | Examples | Key settings for this workspace |
|---|---|---|
| **On-prem ADC / WAF** | F5 BIG-IP / AWAF, Citrix NetScaler, HAProxy Enterprise, FortiWeb, Palo Alto | Enable WebSocket profile on the `notebooks` and `windmill` virtual servers (idle timeout `>= 300s`); raise HTTP header buffer to `>= 32 KiB`; strip `X-Forwarded-*`/`Remote-*` headers in an iRule/Rewrite policy; add scoped AWAF/AppFW exclusions for authenticated SQL/Python save paths. |
| **Cloud WAF & LB** | AWS ALB + AWS WAF, Azure Application Gateway + WAF, GCP HTTPS LB + Cloud Armor | Keep WebSockets enabled (default on ALB/AppGW/GCP LB) with backend idle timeout `>= 300s`; verify header size ceilings; attach scoped WAF rule exclusions (CRS SQLi/RCE body rules) strictly to the authenticated authoring endpoints above. |
| **Zero-trust / SSE edge** | Cloudflare Access + WAF, Microsoft Entra Private Access, Zscaler Private Access | Publish the three internal HTTPS origins through an outbound connector (zero inbound firewall holes); enable WebSockets on the tunnel/app policy; confirm the connector trusts your internal PKI cert if re-encrypting TLS to the VM. |
| **On-VM reverse proxy** | Caddy ([stack/compose.ingress.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.ingress.yaml)), NGINX, NGINX Proxy Manager, Traefik | Bind app ports to loopback (`127.0.0.1:28080`, `28082`, `28084`) and expose only HTTPS (`443` or `8443`); set `proxy_http_version 1.1`, `Upgrade`, `Connection "upgrade"`, `proxy_read_timeout 300s`, and `large_client_header_buffers 4 32k` (NGINX) or `max_header_bytes 32KB` (Caddy). |

</details>

## Compute platform quick cards

All hypervisors and clouds run the same guest OS contract ([deployment targets and VM sizing](/docs/deployment-targets.md)); only provisioning and guest agents differ:

<details>
<summary>VMware vSphere / vCenter</summary>

- **Provisioning:** Clone an AlmaLinux 10.2, Rocky Linux 10.2, or RHEL 10.2 template with `open-vm-tools` and `cloud-init` (VMware GuestInfo or vSphere Guest Customization — use one mechanism, not both) using [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml).
- **Storage & HA:** Attach a separate VMDK (`>= 40 GiB`) formatted ext4/xfs mounted at `/home/grcstack` before first boot; keep Podman's default store there. Rely on vSphere HA + [grc-analytics.service](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/systemd/grc-analytics.service) for restart recovery, and pair Veeam/backup jobs with coordinated DB/object dumps rather than live VM snapshots alone.

</details>

<details>
<summary>Microsoft Hyper-V and Azure Local</summary>

- **Provisioning:** Generation 2 Linux VM (`Secure Boot` with Microsoft UEFI Certificate Authority template) running RHEL/AlmaLinux/Rocky 10.2 with `hyperv-daemons` and cloud-init (`NoCloud` ISO or SCVMM/Azure Local guest provisioning) using [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml).
- **Storage & ops:** Attach a dedicated VHDX (`>= 40 GiB`, local guest ext4/xfs) at `/home/grcstack`; manage Linux OS patching via Azure Arc / Ansible rather than endpoint MDM tools.

</details>

<details>
<summary>Proxmox VE and Nutanix AHV</summary>

- **Provisioning:** Full QEMU/KVM Linux VM (**never Proxmox LXC**, which complicates rootless Podman cgroup/user namespaces) with `qemu-guest-agent` and `cloud-init` snippet from [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml).
- **Storage & HA:** Dedicated virtio-scsi data disk (`>= 40 GiB`) mounted at `/home/grcstack`; enable guest-agent quiescing only alongside coordinated PostgreSQL + SeaweedFS backups.

</details>

<details>
<summary>Public cloud single-VM (AWS EC2, Azure VM, GCP Compute Engine)</summary>

- **Provisioning:** Launch one private-subnet RHEL/AlmaLinux/Rocky 10.2 instance (for example, `m7i.xlarge` / `Standard_D4s_v5` / `n2-standard-4`, 4 vCPU, 16 GiB RAM) with a separate encrypted data volume (`>= 50 GiB` EBS gp3 / Azure Managed Disk / Persistent Disk) mounted at `/home/grcstack` and pass [stack/bootstrap/cloud-init.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/bootstrap/cloud-init.yaml) as `user-data`.
- **Network & access:** Place the instance in a private subnet behind your cloud LB/WAF or VPN/zero-trust connector; restrict the security group / NSG / firewall rule to `443` or `8443` from the LB/WAF only; pull images via a private registry mirror (ECR/ACR/GAR/Harbor) if internet egress is restricted.

</details>

## Identity, PKI, proxy, and endpoint tooling notes

- **Directory & IdP:** Wire Metabase OSS to your enterprise LDAPS directory (such as Active Directory or Red Hat IdM / FreeIPA) and wire `marimohub` and `Windmill CE` directly to your enterprise OIDC provider (such as Microsoft Entra ID, Okta, Ping Identity, or Auth0), or broker through Keycloak with `syncMode: FORCE`. See [identity and offboarding](/docs/identity.md).
- **Corporate PKI, forward proxy, and registry mirror:** Configure per-runtime CA trust and `HTTP_PROXY`/`NO_PROXY` via [stack/compose.enterprise.example.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.enterprise.example.yaml) and mirror Docker Hub, GHCR, and Quay in `~/.config/containers/registries.conf` (Harbor, Artifactory, Nexus, or cloud registry). See [enterprise patching and container security](/docs/operations.md#enterprise-ca-trust-and-corporate-egress-proxies).
- **Endpoint MDM (for example, Microsoft Intune or Jamf):** Endpoint MDM tools do not deploy or patch the Linux server VM, but they streamline rollout to analysts by pushing your internal Root CA certificate to user devices, deploying managed browser bookmarks for the three apps, and supplying device-compliance posture if your OIDC IdP enforces Conditional Access.
