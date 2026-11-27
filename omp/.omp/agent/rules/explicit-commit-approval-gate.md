---
name: explicit-commit-approval-gate
description: "Require explicit commit approval; that approval also authorizes pushing the same changes unless restricted."
condition: "(?i)\\b(?:nothing (?:has been|is) committed, pushed, or deployed|leave it uncommitted for your validation|before any commit or deployment)\\b"
scope: "text"
---

## Respect the review and commit boundary

Implementing locally is not authorization to commit or push. Before committing, obtain explicit user approval for those changes. Apply this requirement to delegated agents and commit helpers too.

When the user requests review first, show the actual uncommitted changes promptly and pause for their decision. Repeated assurances that nothing was committed do not replace the review opportunity. Do not continue revising the patch while awaiting review unless requested.

**Explicit approval to commit also authorizes pushing those same changes**, unless the user restricts that approval, such as “commit locally, do not push.” Do not demand separate push approval in the unrestricted case. Without applicable approval, leave the changes uncommitted and unpushed.