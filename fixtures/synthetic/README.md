---
title: Synthetic practice data
description: Deterministic fictional dataset covering vendor assurance, quarterly access reviews and policy attestations.
tags:
  - data
  - synthetic
---

# Synthetic practice data

All entities, relationships, dates, review states and rules in this folder are invented for learning. They do not represent any real deployment or its controls. Small arithmetic sequences, rather than sampled operational records, generate the casebook.

`company_controls.csv` contains 12 invented control-review rows across three fictional companies. A blank `review_completed` means a review is open. With the fixed reporting date **2026-12-03**, an open review is overdue only when its due date is earlier than that date. Evidence status and review status are separate concepts.

## Casebook

`seed.sql` invents all three cases. `scripts/publish_demo.py` evaluates it in memory with DuckDB and emits a PostgreSQL transaction; no extension or storage service is required. Quickstart loads the sample tables once, using a restricted publisher role.

- **Vendor assurance:** 29 fictional vendors and 70 company/vendor relationships. Annual reviews follow the recorded review date: 24 are past due, 10 have no linked review, and 36 are current. Only critical vendors are asked for a SOC 2 report. The invented rule asks for a newer report when its period end is more than 15 months before the cutoff. A report's period end is not an expiration date. Report issue dates are also retained; this simple exercise does not assess scope or report contents.
- **Quarterly access reviews:** 147 accounts across seven fictional applications, with one review per account for 2026-Q4. Reviewers have made 88 Keep and 29 Revoke decisions; 30 remain undecided, of which 10 are overdue. Due today is not overdue. A recorded revocation decision is not proof of implemented removal. Each account belongs to an employee at the application's company.
- **Policy attestations:** 111 employees in four departments, each assigned four fictional policies (444 assignments). A dated attestation completes the assignment. There are 238 on-time completions, 25 late completions, 37 open overdue assignments and 144 pending assignments. Due today is not overdue, and no completion after the cutoff is visible. A late completion is not counted as open overdue work.

The fictional companies are Pebbleorbit Works, Lanternfin Studio and Bramblekite Co-op. Application names include Copperpetal Planner and Mothwheel Lab. Employee and account labels are generated identifiers, not real identities. No exported records or real telemetry are used.

The Metabase starter dashboard covers all three investigations with seven saved questions, including publication freshness.
