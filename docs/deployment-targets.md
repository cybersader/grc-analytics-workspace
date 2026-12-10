---
title: Deployment targets and VM sizing
description: Running the stack on one dedicated Linux VM across VMware vSphere, Proxmox VE, Nutanix AHV and TrueNAS, plus Linux distribution floors and Kubernetes deferral.
tags:
  - deployment
  - infrastructure
---

# Deployment targets and VM sizing

Research checked **2026-12-09**. **Recommendation: keep the stack inside one dedicated Linux VM, regardless of hypervisor.** This preserves the same rootless engine, Compose file and recovery procedure without turning the storage appliance or hypervisor into an application host. Hypervisor HA can restart that VM; it does not make the applications continuously available.

**Evidence:** **[D]** upstream documentation/package evidence; **[L]** existing configuration/reference evidence; **[I]** recommendation or inference, not tested. These are deployment candidates, **not certified platform support**. No hypervisor VMs were launched for this comparison. The existing kernel PID-cap/no-new-privileges production gate remains; see [security status](/docs/security-status.md).

| Platform | Recommended deployment unit [I] | Provisioning supported upstream [D] | Resilience boundary |
|---|---|---|---|
| VMware vCenter / vSphere | One Linux VM on ESXi, dedicated rootless Podman account | Guest template plus VMware Tools and cloud-init, using GuestInfo or guest customization | vSphere HA restarts the VM on an eligible host; compatible networking, accessible disks and spare capacity required. [V1-V3] |
| Proxmox VE | One QEMU/KVM Linux VM, **not LXC** | Import cloud image, attach cloud-init drive, convert to template, clone with SSH key/network settings | Proxmox HA needs quorum, fencing, accessible storage and recovery capacity. A standalone Proxmox host has no second host to fail over to. [P1-P3] |
| Nutanix AHV | One Linux VM, dedicated rootless Podman account | Image Service/reference image or VM template, cloud-init customization through Prism/API | AHV HA restarts guests. Default best effort depends on spare resources; reservation mode protects failover capacity. [N1-N3] |
| TrueNAS SCALE / Community Edition, **25.10 baseline** | One Linux VM through **Virtual Machines** | ISO install or supported disk-image import, zvol storage, Start on Boot | A single NAS remains one failure domain. ZFS snapshots and VM autostart are not cross-host application HA. [T1-T3] |
| Kubernetes, later | Separate workloads and managed state, **not this Compose recipe unchanged** | Upstream Helm for Windmill, marimohub and SeaweedFS; PostgreSQL operator; independently chosen Metabase deployment | Requires HA ingress, storage, database and control-plane operations. Useful for multi-host kernels or stronger availability requirements, not merely an enterprise label. [K1-K2, I] |

## Common VM contract

- **Capacity [L/I]:** start planning at **4 vCPU, 16 GiB RAM and 40 GiB free disk inside the guest**, beyond OS needs. This is an estimate for small examples and one or two notebooks, not a benchmark or production minimum. Allow extra image/cache space, lake growth and backup staging; notebook concurrency adds CPU/RAM demand.
- **Disks [I]:** a small OS virtual disk plus an expandable data virtual disk with a guest-local Linux filesystem. Mount the data filesystem at the dedicated account's home before enabling services, so the default `~/.local/share/containers/storage` and named volumes stay there. Preserve permissions, subordinate UID/GID mappings and SELinux labels. Do not change `--root`/`--runroot`: health-timer acceptance failed with a custom store. Do not put rootless Podman's store directly on NFS/SMB. A virtual disk on a hypervisor-managed NAS datastore is different: the guest sees a block device. [L, E1]
- **Engine [L/I]:** native Linux, Podman **5.8+**, delegated cgroup v2, systemd user manager, pasta, dedicated account, subordinate IDs and user API socket. Enable linger and the user socket as described in [setup and operations](/stack/README.md#provision-the-dedicated-engine). The socket controls every container in that account: dedicate it to the stack. Rootless means a smaller host blast radius, not hostile-notebook isolation.
- **Boot recovery [D/L/I]:** **linger plus `podman.socket` is not proof that Compose services restart after reboot.** The Compose services use `unless-stopped`; Podman documents `podman-restart.service` for reboot recovery. Explicitly configure and test the dedicated user's boot-restart path, or an operator-owned systemd user unit invoking the existing Compose deployment. A socket activates an API, not `compose up`. Do not rerun demo initialization at boot. If converting containers to systemd-managed units, let systemd own restart policy instead of competing restart mechanisms. Verify health/dependency recovery, not only container presence. Dynamic notebook kernels need their own recovery/session checks. [E2]
- **Network [I]:** one VM NIC on a controlled application network, stable DNS/address, outbound access for initial images/packages and approved sources. Keep database, object store and engine socket unexposed. The current browser ports bind to loopback: put the HTTPS ingress connector/reverse proxy on that VM, or deliberately adapt bindings plus host/network ACLs for an external proxy. A WAF cannot reach a different VM's loopback. Preserve WebSockets and prevent direct-backend/header-spoof bypasses; remote access remains a separate acceptance gate.
- **Templates [I]:** template the OS and prerequisites, **not a populated workspace**. Clean image identity/cloud-init state; generate unique application credentials after cloning. Do not clone database identities, encryption secrets, notebook sessions or a live Podman store into a second running instance.

### Backup and HA are separate controls

**Use application-consistent backups plus independently stored VM backups; snapshots are short-lived rollback aids.** VMware explicitly says snapshots are not backups. A running-VM snapshot or filesystem freeze alone does not establish a coordinated DuckLake/PostgreSQL/object-store recovery point. [V4, I]

For a small pilot, use an intentional maintenance window [I]: stop notebook sessions and all scheduled/interactive writers; take consistent PostgreSQL dumps of **every application/reporting/lake database plus globals/roles**; stop SeaweedFS and copy its complete persisted mini-mode state, including metadata and volume data; capture hub/project storage, configuration and encryption keys securely. Keep writes paused across the coordinated capture. Alternatively, cleanly stop the complete stack and take an independent backup of all persisted disks/volumes and configuration. Do not copy live PostgreSQL files as though they were a logical dump. Restore into an isolated VM and check reporting, hub projects/secrets and DuckLake object references together. See [enterprise operations](/docs/operations.md) for the tested PostgreSQL dump/restore detail. [L/I, B1]

Hypervisor HA reduces host-failure downtime, but does not fix a corrupt database, deleted objects, compromised credentials or a failed application inside an otherwise running VM. Reserve recovery capacity, protect storage independently and measure the reboot/recovery time. A whole-stack single VM is an intentionally simple restartable unit, not zero-downtime HA. [V2-V3, P3, N3, I]

## Guest distribution: choose a version, not a family name

**Use Fedora 44 for initial clean-VM evaluation; use RHEL 10.2 or a corresponding AlmaLinux/Rocky Linux 10.2 image as the longer-lived enterprise candidate after the same acceptance tests.** This is a recommendation, not a compatibility claim. All need package installation and account setup; "ships Podman" does not mean a minimal cloud image already contains it. [I]

- **Fedora 44:** official package evidence lists Podman **5.8.1** in the release and newer 5.8 updates. This minimizes change from the tested Podman 5.8+ baseline, though Fedora's shorter lifecycle needs regular OS upgrades. [D: D1]
- **RHEL 10.2:** release notes list Podman **5.8.2**. RHEL 10 container documentation specifies cgroup v2 and pasta defaults. **RHEL 10.1 lists 5.6**, so "RHEL 10" alone is insufficient. [D: D2-D3]
- **AlmaLinux 10.2 / Rocky Linux 10.2:** official AlmaLinux package advisory and Rocky release announcement confirm **5.8.2**. Verify the image's actual package set, cgroup delegation, pasta and hypervisor CPU model rather than assuming all RHEL derivatives or older 10.x images match. [D/I: D4-D5]
- **Debian 13/trixie:** official stable package is **5.4.2**, below this recipe's floor. A separately maintained newer package source/backport would need validation; not the simple stock-package choice. [D/I: D6]
- **Ubuntu 26.04/resolute:** official package page lists **5.7.0**, also below the floor; `passt` is recommended, not a hard dependency. Do not advertise this as a stock 5.8+ target. [D/I: D7]

Before accepting any image, verify the actual Podman version, rootless status, `systemd` cgroup manager, cgroup v2 controllers delegated to the service account, pasta availability, default graph root, working user socket, health timers and **enforced limits on a dynamically launched kernel**. Package-version evidence is not end-to-end runtime evidence. [I]

## Platform notes

### VMware vCenter / vSphere

vCenter manages the VM; install the container engine **inside the Linux guest**, not on ESXi/vCenter. Build a clean template with open-vm-tools/VMware Tools and cloud-init. The VMware datasource supports GuestInfo and guest customization; customization has explicit datasource settings and vSphere-version requirements. Select a method supported by the installed vSphere version, rather than mixing two first-boot mechanisms. Use vSphere HA only with datastore/network accessibility and admission capacity verified. Guest-agent quiescing complements, but does not replace, the application backup procedure. [D/I: V1-V4]

### Proxmox VE: VM rather than LXC

Proxmox provides a straightforward cloud-image/template/clone route. Its own container documentation recommends a QEMU VM for application containers when isolation and live migration matter. [D: P1-P2]

**Rootless Podman inside unprivileged LXC is a possible advanced experiment, not an accepted target here.** Nested user namespaces/subordinate-ID mappings, nesting permissions, writable/delegated cgroup v2 controllers and storage-driver compatibility all need validation. `nesting=1` alone is not proof. If the selected combination requires `fuse-overlayfs`, FUSE access adds another host/container configuration requirement; Proxmox warns FUSE/freezer interactions can interfere with snapshot/suspend backups. Do not present FUSE as mandatory for every modern Podman guest, or disable security controls just to make a demo start. A VM avoids most of this nested container configuration and owns its kernel/cgroups. [D/I: P1, E1]

### Nutanix AHV

Use a Linux reference image/VM template with cloud-init installed; Prism/API supports guest customization on creation/cloning. Treat template support and cloud-init as provisioning features, not an application installer. The same guest disks, rootless account and backup procedure apply. Verify HA capacity reservation, guest boot recovery and network placement with the platform team; best-effort HA is not guaranteed spare capacity. [D/I: N1-N3]

### TrueNAS: use a VM for the full stack

**The full stack belongs in a Linux VM, not directly in TrueNAS Apps.** The 25.10 baseline documents Docker Compose custom Apps, disk-image import and VM Start on Boot. It does **not** document a supported rootless Podman appliance-host deployment. Developer-mode package installation is explicitly unsupported; do not modify the NAS OS to meet this recipe. These are 25.10-specific findings, not a claim that 25.10 is today's newest release. [D/I: T1-T4]

Giving marimohub the NAS's root Docker socket would allow control equivalent to root on the storage host. Running the hub process as a non-root UID, or mounting that socket read-only, does not remove API authority. Keep the rootless socket inside the dedicated VM. VM isolation still does not resolve this project's dynamic-kernel hardening gate. [D/I: T5]

A **reduced custom App without marimohub, its kernel image and notebook sign-in proxy** is a possible alternative for Metabase, Windmill, PostgreSQL and SeaweedFS. None needs an engine socket. However, Docker is outside this launcher's accepted target; this would be a separate, untested deployment adaptation with TrueNAS dataset permissions, persistent bind mounts, secrets and network restrictions to validate, not a paste-and-go supported option. Windmill job authors remain trusted. [L/I]

Use the normal **Virtual Machines** screen and explicitly check Start on Boot. Legacy VMs left on the **Containers** screen do not autostart in 25.10+. A bridge is required when the VM must access storage on its own TrueNAS host. The reviewed VM guide documents image import, but not a cloud-init/template workflow; an ISO install or imported prepared image is the conservative starting point. [D: T2-T3]

TrueNAS can instead provide **NFS/SMB backup storage or a hypervisor datastore**, leaving application compute elsewhere. An S3 endpoint requires an explicitly deployed and supported S3 service/app; do not infer one from old TrueNAS CORE S3 documentation. SeaweedFS in the VM can remain the S3 endpoint while its virtual disk resides on NAS-backed storage. This keeps the guest container store local-filesystem-based. Keeping primary data and its only backup on the same NAS does not protect against NAS loss. [I]

### Kubernetes: acknowledge the path, defer the project

**Windmill, marimohub and SeaweedFS have upstream Helm charts; no first-party production Metabase chart was established.** CloudNativePG's own operator and cluster charts provide a PostgreSQL option, not a chart maintained by PostgreSQL core. [D: K1-K2]

marimohub's Kubernetes compute backend launches kernels as Kubernetes workloads rather than through this local Podman socket. That removes the local-engine topology, not the need for RBAC, workload privilege/PID/resource controls, network policy, storage, ingress and recovery acceptance. Move when a single VM's downtime or concurrent workload contention is unacceptable and a Kubernetes platform already has an operational owner. [D/I: K1]

## Clean-VM adoption checklist

1. Provision a fresh Fedora 44 guest (or AlmaLinux/Rocky Linux 10.2 after the same validation) with 4 vCPU, 16 GiB RAM and 40 GiB free disk for small evaluations.
2. Create the dedicated `grcstack` user, keep Podman's default storage under its home directory, install `stack/containers.conf`, enable linger and `podman.socket`, and run `./scripts/quickstart --demo`.
3. Verify cold-start downloads, sign-in across Metabase, marimohub and Windmill, sample data, notebook kernel launch and **actual kernel cgroup PID/privilege enforcement**.
4. Configure the boot-restart path (`podman-restart.service` or an operator systemd user unit), then perform an **unattended guest reboot with no interactive login** and confirm the user engine, all Compose services and dashboards recover cleanly.
5. Take a coordinated backup of all PostgreSQL databases/roles, SeaweedFS object/filer data, hub projects, configuration and keys, restore into a separate blank guest, and verify reports, projects and DuckLake references before production use.

## Sources

- **E1:** [Podman 5.8 rootless operation, cgroups and storage](https://docs.podman.io/en/v5.8.0/markdown/podman.1.html).
- **E2:** [Podman 5.8 restart policies and reboot service](https://docs.podman.io/en/v5.8.0/markdown/podman-run.1.html#restart-policy).
- **D1:** [Fedora 44 Podman package](https://packages.fedoraproject.org/pkgs/podman/podman/fedora-44.html), [current package overview](https://packages.fedoraproject.org/pkgs/podman/podman/).
- **D2:** [RHEL 10.2 container-tool updates](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/10.2_release_notes/new-features-and-enhancements), [10.1 updates](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/10.1_release_notes/new-features-and-enhancements).
- **D3:** [RHEL 10 container defaults](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/considerations_in_adopting_rhel_10/containers).
- **D4:** [AlmaLinux 10.2 Podman advisory/package versions](https://errata.almalinux.org/10/ALSA-2026-88202.html).
- **D5:** [Rocky Linux 10.2 release announcement](https://rockylinux.org/news/rocky-linux-10-2-ga-release).
- **D6:** [Debian trixie Podman](https://packages.debian.org/trixie/podman).
- **D7:** [Ubuntu resolute Podman](https://packages.ubuntu.com/resolute/podman).
- **V1:** [cloud-init VMware datasource](https://docs.cloud-init.io/en/latest/reference/datasources/vmware.html).
- **V2:** [Broadcom: HA restarts after host failure](https://knowledge.broadcom.com/external/article?legacyId=2036555).
- **V3:** [Broadcom: compatible host/datastore/network requirements](https://knowledge.broadcom.com/external/article/343894/hafdm-fails-to-restart-a-virtual-machine.html).
- **V4:** [Broadcom: snapshots are not backups](https://knowledge.broadcom.com/external/article?legacyId=1025279).
- **P1:** [Proxmox container guide](https://pve.proxmox.com/pve-docs/chapter-pct.html), [configuration feature warnings](https://github.com/proxmox/pve-docs/blob/master/generated/pct.conf.5-opts.adoc).
- **P2:** [Proxmox cloud-init support](https://pve.proxmox.com/wiki/Cloud-Init_Support).
- **P3:** [Proxmox HA manager](https://pve.proxmox.com/pve-docs/chapter-ha-manager.html).
- **N1:** [Nutanix cloud-init VM creation example](https://www.nutanix.dev/code_samples/create-linux-vm-customised-with-cloud-init/).
- **N2:** [Nutanix AHV administration guide, cloud-init and VM templates](https://www.nutanix.com/content/dam/nutanix/documents/certifications/ahv-admin.pdf).
- **N3:** [Nutanix: best-effort versus reserved-capacity HA](https://next.nutanix.com/how-it-works-22/configuring-ha-in-acropolis-37424).
- **T1:** [TrueNAS custom Docker Compose Apps](https://apps.truenas.com/managing-apps/installing-custom-apps/).
- **T2:** [TrueNAS 25.10 virtualization/apps and bridging](https://www.truenas.com/docs/scale/25.10/gettingstarted/configure/vmandappconfigscale/).
- **T3:** [TrueNAS 25.10 VM creation, image import and Start on Boot](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/).
- **T4:** [TrueNAS developer mode is unsupported](https://www.truenas.com/docs/scale/systemsettings/advanced/developermode/).
- **T5:** [Docker daemon/socket attack surface](https://docs.docker.com/engine/security/).
- **B1:** [PostgreSQL 17 backup methods](https://www.postgresql.org/docs/17/backup.html).
- **K1:** [Windmill self-host and Helm](https://www.windmill.dev/docs/advanced/self_host), [marimohub official Helm](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/deploying/helm.md), [SeaweedFS 4.56 official Helm chart](https://github.com/seaweedfs/seaweedfs/tree/4.56/k8s/charts/seaweedfs).
- **K2:** [CloudNativePG official Helm repository](https://github.com/cloudnative-pg/charts).
