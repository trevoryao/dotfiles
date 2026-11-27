---
name: plain-pr-requests-use-cpcp
description: "Use the lightweight PR workflow for ordinary create-PR requests, not autopilot"
condition: "skill://autopilot"
scope: "tool:read(*autopilot*)"
---

For a plain request to create/open a PR, use the lightweight commit-push-create-PR workflow; do not select autopilot. Use autopilot only when the user explicitly asks for it.