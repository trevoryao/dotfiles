---
name: no-ui-workarounds-without-authorization
description: "Use the CLI or API unless the user explicitly requires a UI operation"
condition: "(?i)(\\bbrowser\\.(?:open|targets|tab)\\s*\\(|\\bagent-browser(?:\\s|$))"
scope: "tool"
---

Use the CLI, API, or MCP tools for operational checks. Do not use a browser or UI as a workaround for missing access or tool limitations. Use the UI only when the user explicitly asks for the operation to be performed through it.