---
title: Security policy
description: Synthetic-data scope, vulnerability reporting guidance and local credential rotation steps.
tags:
  - security
  - project
---

# Security

This experimental starter is for synthetic local data. See [security status](docs/security-status.md) before adoption. No supported hardened release or guaranteed vulnerability-response service is offered.

Do not post secrets, real data or exploitable details about a running deployment in a public issue. If the repository host offers private vulnerability reporting, use that channel. Otherwise request a private contact channel without including sensitive details; do not assume private reporting has been enabled.

If a local credential is exposed, stop the affected service and rotate it in both the application/database and its configuration. Editing `.env` alone does not change existing database credentials. Preserve relevant evidence privately and avoid publishing runtime stores or logs.
