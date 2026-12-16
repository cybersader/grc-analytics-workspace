---
title: Deployment targets and VM sizing
description: Running the stack on one dedicated Linux VM across VMware vSphere, Proxmox VE, Nutanix AHV and TrueNAS, plus Linux distribution floors and Kubernetes deferral.
tags:
  - deployment
  - infrastructure
---

# Deployment targets and VM sizing

Research checked **2026-12-09**. **Deploy the 7-container Compose stack ([stack/compose.yaml](https://github.com/cybersader/grc-analytics-workspace/blob/main/stack/compose.yaml)) inside one dedicated Linux VM regardless of hypervisor.** That keeps the container runtime, declarative Compose file, and backup/restore unit portable without turning a hypervisor or NAS into an application host. Our turnkey starter uses rootless Podman 5.8+ for strict no-egress notebook isolation, while Docker and Kubernetes shops can run the same OCI images on their existing platform ([runtime choices](/stack/README.md#container-runtime-choices-docker-podman-or-kubernetes)). Hypervisor HA restarts the VM; it does not provide zero-downtime application HA or fix dynamic-kernel [security gates](/docs/security-status.md).

| Platform | Recommended unit | Provisioning mechanism | Resilience boundary |
|---|---|---|---|
| VMware vCenter / vSphere | One Linux VM on ESXi | Guest template + VMware Tools + cloud-init | vSphere HA restarts the VM on eligible capacity. |
| Proxmox VE | One QEMU/KVM Linux VM (**not LXC**) | Cloud image + cloud-init template clone | Proxmox HA needs quorum, fencing, and shared storage. |
| Nutanix AHV | One Linux VM | Image template + Prism/API cloud-init | AHV HA restarts guests; reserved capacity protects failover. |
| TrueNAS SCALE / CE (`25.10`) | One VM via **Virtual Machines** (**not Apps**) | ISO or imported disk image on zvol, Start on Boot | Single NAS remains one failure domain; ZFS snapshots are not cross-host HA. |
| Kubernetes (any CNCF cluster) | Plain YAML + Kustomize (zero Helm) | [k8s/README.md](/k8s/README.md) — Zero-Dockerfile Core + optional `marimohub` component | Enforces Restricted PSS, `ReadWriteOnce` Filesystem PVCs, and `NetworkPolicy` isolation (verified locally on `k3s` + Calico + Traefik TLS). |

## Common VM contract

- **Capacity:** Start planning at **4 vCPU, 16 GiB RAM, and 40 GiB free guest disk** beyond the OS (estimate for examples and 1-2 notebooks; size upward for concurrent kernels, lake growth, and backup staging).
- **Disks & Podman store:** Use a small OS disk plus an expandable data disk formatted with a guest-local Linux filesystem mounted at the `grcstack` home directory before starting services. Keep Podman's default `~/.local/share/containers/storage` — custom `--root`/`--runroot` stalls Podman health timers, and putting rootless Podman storage directly on NFS/SMB is unsupported (a guest block device backed by a hypervisor NAS datastore is fine).
- **Engine & boot recovery:** Native Linux, **Podman 5.8+**, delegated cgroup v2, `pasta`, dedicated `grcstack` account, and `podman.socket` ([setup steps](/stack/README.md#provision-the-dedicated-engine)). **`loginctl enable-linger` + `podman.socket` does not restart Compose containers on reboot.** Configure and test `podman-restart.service` or a systemd user unit (without rerunning demo init), and verify health and dynamic kernels after an unattended reboot.
- **Network & templates:** Keep DB, SeaweedFS, and engine socket unexposed; place an HTTPS reverse proxy/WAF on the VM (or adapt loopback bindings + host ACLs carefully) and preserve WebSockets. Template only the OS and prerequisites — never clone a populated workspace, database credentials, or a live Podman store.

### Backup vs. HA

Snapshots and HA do not replace coordinated backups. During a maintenance window, stop notebooks and Windmill writers, dump **every PostgreSQL database (`reporting`, `lake_index`, Metabase, Windmill) plus globals/roles**, copy SeaweedFS's full mini-mode object/filer state, and securely back up hub projects, `.env`, and encryption keys together (or cleanly stop the whole stack before backing up volumes). See [enterprise operations](/docs/operations.md) for the PostgreSQL 17 bootstrap-superuser restore detail.

## Guest OS version floors

Choose an exact release version, not a family name (even "ships Podman" minimal images still need package installation and account setup):

- **Fedora 44:** ships Podman **5.8.1+** — closest to the validated baseline for initial VM evaluation (shorter lifecycle).
- **RHEL 10.2 / AlmaLinux 10.2 / Rocky Linux 10.2:** ship Podman **5.8.2** with cgroup v2 and `pasta` defaults — recommended long-lived enterprise candidates after clean-VM validation (**avoid 10.1**, which ships Podman `5.6`).
- **Debian 13 (trixie) & Ubuntu 26.04 (resolute):** stock repos ship Podman **5.4.2** and **5.7.0**, below this blueprint's 5.8+ floor.

Before accepting any template, verify `podman --version`, rootless `systemd` cgroup delegation, `pasta`, default graph root, working `podman.socket`, health timers, and enforced limits on a launched notebook kernel.

## Platform notes

<details>
<summary>VMware vCenter / vSphere</summary>

Install Podman inside the Linux guest, not on ESXi/vCenter. Build a clean template with `open-vm-tools` and `cloud-init` using one consistent customization mechanism (GuestInfo or vSphere guest customization, matched to vSphere version). Verify vSphere HA admission capacity, shared datastores, and guest-agent quiescing alongside coordinated app backups (VMware explicitly warns snapshots are not backups).

</details>

<details>
<summary>Proxmox VE: VM rather than LXC</summary>

Use a QEMU/KVM VM template with `cloud-init`. Proxmox docs recommend VMs over LXC for application containers when isolation and live migration matter; rootless Podman inside unprivileged LXC introduces nested user-namespace/cgroup delegation complexity and `fuse-overlayfs`/freezer snapshot caveats.

</details>

<details>
<summary>Nutanix AHV</summary>

Provision a Linux VM template with `cloud-init` through Prism/API, keeping the same dedicated `grcstack` disk layout and backup schedule. Confirm AHV HA reservation policy (best-effort HA does not guarantee failover capacity) and network placement.

</details>

<details>
<summary>TrueNAS SCALE / CE (25.10 baseline): VM rather than Apps</summary>

Run the full stack inside a TrueNAS **Virtual Machine** (zvol storage, `Start on Boot` checked, network bridge if the VM needs NAS storage access) rather than TrueNAS Apps or unsupported developer-mode OS modifications. Giving `marimohub` TrueNAS's root Docker socket is equivalent to granting root on the storage host (even read-only or non-root container UID). A reduced Custom App without `marimohub` avoids the socket, but Docker/dataset permissions remain untested here. TrueNAS works well as an independent NFS/SMB backup target or hypervisor datastore, though primary data and its sole backup must not share one NAS failure domain.

</details>

<details>
<summary>Kubernetes (plain YAML + Kustomize, zero Helm)</summary>

Plain, auditable Kubernetes manifests ship in [k8s/README.md](/k8s/README.md) — **no Helm charts and no custom operators required.** Teams can deploy the **Zero-Dockerfile Core** (`PostgreSQL`, `SeaweedFS`, `Metabase`, `Windmill` — 4 untouched stock images in 1 namespace) or enable the optional `marimohub` component (`grc-kernels` namespace, scoped pod/service/exec `Role`, and Calico/Cilium `NetworkPolicy` isolation) with zero container-engine socket mounts. Both namespaces enforce Kubernetes Restricted Pod Security Standards and use standard `ReadWriteOnce` (`volumeMode: Filesystem`) PVCs.

</details>

## Clean-VM adoption checklist

See the [Enterprise IT and InfoSec handoff](/docs/it-handoff.md) for ticket-ready intake checklists, WAF/edge platform cards, and the portable Day-0 starter files (`stack/bootstrap/cloud-init.yaml`, `scripts/doctor`, `stack/systemd/grc-analytics.service`, and `stack/compose.ingress.yaml`).

1. Provision a fresh Fedora 44 (or AlmaLinux/Rocky 10.2) guest with 4 vCPU, 16 GiB RAM, and 40 GiB free disk (or apply `stack/bootstrap/cloud-init.yaml`).
2. Create `grcstack`, keep Podman's default store on the home volume, install `stack/containers.conf`, enable linger and `podman.socket`, run `./scripts/doctor` to confirm prerequisites, and run `./scripts/quickstart --demo`.
3. Verify cold-start pulls, sign-in across Metabase/marimohub/Windmill, sample data, notebook kernel launch, and enforced per-kernel `pids_limit` and `NoNewPrivs`.
4. Install `stack/systemd/grc-analytics.service` (or `podman-restart.service`), run an **unattended reboot with no login**, and verify all services and dashboards recover.
5. Take a coordinated backup of all databases/roles, SeaweedFS state, hub projects, config, and keys; restore onto a blank guest and verify reports, projects, and DuckLake references.

<details>
<summary>Upstream documentation sources</summary>

- **Podman:** [rootless operation & cgroups](https://docs.podman.io/en/v5.8.0/markdown/podman.1.html), [restart policies & `podman-restart.service`](https://docs.podman.io/en/v5.8.0/markdown/podman-run.1.html#restart-policy)
- **Linux distros:** [Fedora 44 Podman](https://packages.fedoraproject.org/pkgs/podman/podman/fedora-44.html), [RHEL 10.2 release notes](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/10.2_release_notes/new-features-and-enhancements), [RHEL 10 containers](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/html/considerations_in_adopting_rhel_10/containers), [AlmaLinux 10.2 advisory](https://errata.almalinux.org/10/ALSA-2026-88202.html), [Rocky 10.2](https://rockylinux.org/news/rocky-linux-10-2-ga-release), [Debian trixie](https://packages.debian.org/trixie/podman), [Ubuntu resolute](https://packages.ubuntu.com/resolute/podman)
- **VMware:** [cloud-init VMware datasource](https://docs.cloud-init.io/en/latest/reference/datasources/vmware.html), [vSphere HA restarts](https://knowledge.broadcom.com/external/article?legacyId=2036555), [HA host/datastore rules](https://knowledge.broadcom.com/external/article/343894/hafdm-fails-to-restart-a-virtual-machine.html), [snapshots vs backups](https://knowledge.broadcom.com/external/article?legacyId=1025279)
- **Proxmox VE:** [container guide](https://pve.proxmox.com/pve-docs/chapter-pct.html), [`pct.conf` warnings](https://github.com/proxmox/pve-docs/blob/master/generated/pct.conf.5-opts.adoc), [cloud-init](https://pve.proxmox.com/wiki/Cloud-Init_Support), [HA manager](https://pve.proxmox.com/pve-docs/chapter-ha-manager.html)
- **Nutanix AHV:** [cloud-init API example](https://www.nutanix.dev/code_samples/create-linux-vm-customised-with-cloud-init/), [AHV admin PDF](https://www.nutanix.com/content/dam/nutanix/documents/certifications/ahv-admin.pdf), [HA best-effort vs reserved](https://next.nutanix.com/how-it-works-22/configuring-ha-in-acropolis-37424)
- **TrueNAS & security:** [TrueNAS Custom Apps](https://apps.truenas.com/managing-apps/installing-custom-apps/), [25.10 virtualization/bridging](https://www.truenas.com/docs/scale/25.10/gettingstarted/configure/vmandappconfigscale/), [25.10 VMs](https://www.truenas.com/docs/scale/25.10/scaletutorials/virtualmachines/), [developer mode unsupported](https://www.truenas.com/docs/scale/systemsettings/advanced/developermode/), [Docker socket attack surface](https://docs.docker.com/engine/security/)
- **Backup & Kubernetes:** [PostgreSQL 17 backup](https://www.postgresql.org/docs/17/backup.html), [Windmill Helm](https://www.windmill.dev/docs/advanced/self_host), [marimohub Helm](https://github.com/marimo-team/marimohub/blob/v0.7.3/docs/deploying/helm.md), [SeaweedFS 4.56 Helm](https://github.com/seaweedfs/seaweedfs/tree/4.56/k8s/charts/seaweedfs), [CloudNativePG charts](https://github.com/cloudnative-pg/charts)

</details>
