---
title: Diagram validation
description: Reproducible static checks and browser-layout evidence for the documentation.
---

# Diagram validation

Checked 2026-12-08. This record concerns static documentation, not application runtime or security acceptance.

## Sources and generated outputs

- `architecture.html` is the fully expanded static diagram. It has no client-side script.
- `assets/workspace-architecture.html` is the intentionally simplified README overview.
- `assets/export_svg.py` exports both diagrams in light and dark themes. Static checks compare committed SVGs with regenerated content.
- `build_architecture.py` generates `architecture/architecture.json` from the detailed SVG's stable semantic IDs and annotations. Static checks require identical node/edge sets, valid endpoints and exact regenerated JSON.
- `build_pages.py` generates the security and identity pages from their Markdown sources, omitting frontmatter. Static checks compare both outputs too.

## Observed browser results

Headless Chromium rendered the detailed and overview diagrams, including the recommended DuckLake/SeaweedFS default and alternative chips, at **728 and 1100 CSS pixels**, in **light and dark** appearances. No label collisions or horizontal page overflow were observed. Automated text-bounding-box assertions passed. The diagrams were also inspected visually and source-connection paths routed around the alternative chips. These assertions detect overlapping text, not every possible path/shape intersection, and do not replace visual inspection.

Run `python3 -I tests/prepare_diagram_checks.py` to prepare self-contained browser checks. It creates ignored test HTML without launching a browser, starting services or installing packages. Load those files in a browser or headless renderer at the dimensions above and inspect the console. The injected test script is not part of the published diagrams. Run `python3 -I tests/static_checks.py` for source, metadata, link and export checks.

## Optional identity update

Checked 2026-12-09: rendered the exported overview SVG at 1100 CSS pixels in light appearance, plus the overview source at 728 pixels in dark appearance and the detailed source at 1100 pixels in light appearance. Inspected the optional identity card, Entra ID/Okta and Authelia option chips, LDAP/OIDC arrow labels, neighboring app cards and lower diagram content: no overlaps or clipped labels observed. Browser assertions passed for text overlap and horizontal overflow on both source views. These checks do not establish identity runtime acceptance.

## Publication boundaries

The Pages workflow uploads `docs/` and deploys the artifact with official GitHub actions. All diagram assets use relative paths under `docs/assets/`; no site build or application runtime is needed. Pages enablement, workflow execution and deployed routing have not been tested here. An administrator must select **GitHub Actions** as the Pages source.
