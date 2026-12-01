---
name: explicit-commit-approval-gate
description: "Complete requested repository changes with verification, commit, push, and remote confirmation; honor explicit user restrictions."
alwaysApply: true
---

## Complete repository work on the remote

The user grants standing approval to commit and push task-related repository changes. A request to implement or fix something includes publishing those changes to the intended remote branch, unless the user explicitly requests review first, local-only work, no commit, or no push. Do not ask for repeated commit or push approval when this standing approval applies.

When the user requests review first, show the actual uncommitted changes promptly and pause for their decision. Repeated assurances that nothing was committed do not replace the review opportunity. Do not continue revising the patch while awaiting review unless requested.

Before declaring a repository task complete:

1. Review the actual changes and run the smallest relevant checks after the final edit. Preserve required commit and publication gates.
2. Commit the task's changes and push them to the intended remote branch. Include delegated work after integration and verification. Do not force-push or rewrite unrelated history.
3. Confirm the live remote branch SHA matches local HEAD. Inspect the working tree for uncommitted or untracked task files and check for unpublished task commits; a successful local commit alone is not completion.
4. Report the published commit and verification result. Leave unrelated user changes untouched and disclose any remaining local work instead of claiming the entire checkout is clean.

If a user restriction prevents publication, honor it and state exactly what remains local. If authentication, missing remote configuration, branch protection, a failed check, or a publication gate blocks completion, report the blocker; never claim the remote is updated or bypass a gate to make it so.

Apply these instructions to delegated agents and commit helpers. The integrating agent owns the final push and remote verification.