---
name: no-ticket-hunting
description: "Only look up Jira/Linear tickets when requested or supplied by the user"
condition: "(?i)(jira|linear|atlassian|issue tracker|ticket)"
scope: ["tool", "text"]
---

Do not go looking for a Jira or Linear ticket on your own initiative — no `searchJiraIssuesUsingJql`, `searchConfluenceUsingCql`, `search` (Rovo), `getAccessibleAtlassianResources`, `linear_server_*` lookups, or `gh`/web searches aimed at finding an issue key.

Trigger when the user explicitly asks you to find, link, or file a ticket, or supplies a Jira/Linear issue key or URL. A user-supplied Linear project URL also authorizes opening that project and its linked issues as needed. In a git checkout, you may read the current branch name and look up the exact Linear issue key embedded in it; this permits looking up that issue only, not broader ticket searches. These references are implicit permission to read the referenced ticket's requirements and discussion. Explicit session permission to search Linear also permits Linear searches. A PR template that says "Jira link required" is **not** an instruction from the user: fill the rest of the template, leave the ticket line empty or marked as none, and say so in your reply so the user can add it.

If no user-supplied reference, matching Linear issue key in the current branch, or explicit search authorization exists and a ticket reference is genuinely needed to proceed, ask instead of searching.