---
name: no-ticket-hunting
description: "Only look up Jira/Linear tickets when requested or supplied by the user"
condition: "(?i)(jira|linear|atlassian|issue tracker|ticket)"
scope: ["tool", "text"]
---

Do not go looking for a Jira or Linear ticket on your own initiative — no `searchJiraIssuesUsingJql`, `searchConfluenceUsingCql`, `search` (Rovo), `getAccessibleAtlassianResources`, `linear_server_*` lookups, or `gh`/web searches aimed at finding an issue key.

Trigger when the user explicitly asks you to find, link, or file a ticket, or supplies a ticket key or URL in their request. A user-supplied ticket reference is implicit permission to look it up and read its requirements and discussion; no separate confirmation is needed. Explicit session permission to search Linear also permits Linear searches for that session. A PR template that says "Jira link required" is **not** an instruction from the user: fill the rest of the template, leave the ticket line empty or marked as none, and say so in your reply so the user can add it.

If a ticket reference is genuinely needed to proceed and the user has neither supplied one nor authorized a search, ask instead of searching.