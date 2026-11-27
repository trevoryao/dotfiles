---
name: no-unrequested-ticket-hunting
description: "Never search Jira/Linear for a ticket the user didn't mention; create the PR without one and move on"
condition: ["\"jql\"\\s*:", "(?i)searchjiraissuesusingjql|linear_server_(list_issues|search_issues|search_documentation)"]
scope: "tool"
---

Ticket trackers are not a prerequisite for doing the work.

- Search Jira/Linear **only** when the user names a ticket (`MLP-1234`, a URL) or explicitly asks you to find one. A PR template, commit convention, or PR-body checklist asking for a ticket link is not such a request.
- No ticket found or none exists: leave the field blank, a placeholder, or omit it. Do not call it out as a blocker, a gap, or something the user must fix.
- Never delay a commit, push, or PR while looking for a ticket. Do the work; if a ticket matters, the user will supply the key.