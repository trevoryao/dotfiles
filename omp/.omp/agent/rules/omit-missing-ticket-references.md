---
name: omit-missing-ticket-references
description: "Omit ticket references entirely when no Jira, Linear, or other issue link was provided."
condition: ["(?:Jira|Linear|Issue|Ticket)\\s*(?:Ticket|Link|Reference)?:\\s*(?:None(?: provided)?|Not provided|N/A|TBD|Missing)", "Jira line marked"]
scope: ["text", "tool:write(xd://mcp__github_*pull_request)"]
---

When a template requests a ticket and there is no usable reference—no user-supplied Jira/Linear issue key or URL, no Linear project URL, and no Linear issue key in the current branch—remove the ticket line and all references to the missing ticket. Do not write “None provided,” placeholders, reminders to add a ticket, or explanations about its absence. Fill out the rest of the PR normally. Do not search for or create a ticket, and do not convert the PR to draft solely because no ticket was supplied. If a Linear project URL or branch issue key exists, look up only that project and its linked issues or the exact branch issue, respectively; if this yields a relevant ticket link, use it instead of treating the ticket as missing.