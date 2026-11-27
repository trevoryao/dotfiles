---
name: stop-on-aws-auth-denial
description: "Stop when AWS access fails; let the user authenticate with the correct role."
condition: ["(?i)aws\\s+sts\\s+assume-role|aws\\s+sso\\s+login|aws\\s+[^\\n]{0,80}--profile\\s+\\S+", "(?i)(?:accessdenied|not authorized|unauthorized|\\b401\\b|\\b403\\b).{0,120}(?:dbx|databricks|assume.?role|different profile|alternate credentials|another role|switch profiles?)|(?:dbx|databricks|assume.?role|different profile|alternate credentials|another role).{0,120}(?:accessdenied|not authorized|unauthorized|\\b401\\b|\\b403\\b)"]
scope: ["tool", "text"]
---

After an AWS access denial or wrong-account/role result, stop. Do not assume roles, switch profiles or credentials, or use another data service to work around it. Tell the user the active principal/account, denied action and resource, and the role needed; wait for them to authenticate before resuming.