---
name: honor-explicit-pr-metadata-waivers
description: "Honor the user's explicit waiver of ticket links and procedural audit metadata"
condition: "(?i)(?:Jira|ticket).{0,80}(?:mandatory|required|not optional)|(?:mandatory|required).{0,80}(?:Jira|ticket)|(?:can't|cannot|won't)\\s+(?:create|open)\\s+(?:a\\s+)?(?:PR|pull request).{0,100}(?:Jira|ticket)"
scope: "text"
---

When the user explicitly waives a ticket link or procedural audit metadata for an otherwise allowed PR or action, honor that choice. Do not block, keep searching for a ticket, or enforce repository conventions. Preserve higher-priority safety, security, and access controls.