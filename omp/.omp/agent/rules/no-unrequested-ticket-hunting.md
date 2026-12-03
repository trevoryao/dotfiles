---
name: no-unrequested-ticket-hunting
description: "Never search Jira/Linear for a ticket the user didn't mention; create the PR without one and move on"
condition: ["\"jql\"\\s*:", "(?i)searchjiraissuesusingjql|linear_server_(list_issues|search_issues|search_documentation)"]
scope: "tool"
---

Ticket trackers are not a prerequisite for doing the work.

- Search Jira/Linear only when the user supplies an issue key or URL, a Linear project URL, or explicitly asks you to find one. A Linear project URL authorizes opening that project and its linked issues as needed. In a git checkout, you may read the branch name and look up its exact embedded Linear issue key; this authorizes that issue only, not broader searches. A PR template, commit convention, or PR-body checklist asking for a ticket link is not such a request.
- When none is found through those allowed references, do not treat it as a blocker or ask the user to fix the PR; follow `omit-missing-ticket-references` and remove the ticket line and references to its absence.
- Never delay a commit, push, or PR while looking for a ticket. If none of the allowed references identifies one and a ticket is not essential, proceed without it.