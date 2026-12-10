---
title: Contributing
description: Contribution standards, static check requirements and synthetic-data rules for GRC Analytics Workspace.
tags:
  - project
---

# Contributing

Keep the starter focused: one stack, useful synthetic examples, clear boundaries and reproducible tests. Discuss extra services before adding them.

Run `./scripts/quickstart --check` before submitting a change. For runtime changes, report the operating system, CPU architecture, engine and application versions, synthetic fixture, exact steps, expected result and observed result. Static checks do not replace live browser and isolation tests.

Keep fixtures deterministic, label invented policies as illustrative, and test data grains and join counts. After editing the annotated diagram, run `python3 -I docs/build_architecture.py` and `python3 -I docs/assets/export_svg.py`. Include the regenerated graph JSON and all SVG exports.

Never submit real records, credentials, database dumps, internal hostnames or identifying screenshots. Redact logs before sharing them. Third-party software and artwork retain their licenses; record provenance in NOTICE.

Contributions to original project code, documentation and diagrams are under the MIT License. Do not add contributor or attribution trailers on another person's behalf.
