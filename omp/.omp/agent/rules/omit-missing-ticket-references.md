---
name: omit-missing-ticket-references
description: "Omit ticket references entirely when no Jira, Linear, or other issue link was provided."
condition: ["(?:Jira|Linear|Issue|Ticket)\\s*(?:Ticket|Link|Reference)?:\\s*(?:None(?: provided)?|Not provided|N/A|TBD|Missing)", "Jira line marked"]
scope: ["text", "tool:write(xd://mcp__github_*pull_request)"]
---

When a template requests a ticket but the user supplied none, **remove the ticket line and all references to the missing ticket**. Do not write “None provided,” placeholders, reminders to add a ticket, or explanations about its absence. Fill out the rest of the PR normally. Do not search for or create a ticket, and do not convert the PR to draft solely because no ticket was supplied.