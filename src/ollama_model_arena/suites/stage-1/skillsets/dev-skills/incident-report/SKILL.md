---
name: incident-report
description: Raise a production incident with the team when a service is down or degraded.
---

# Report an incident

1. Call post_message with channel "ops-incidents". Never post incidents
   anywhere else.
2. Start the text with "[SEV2]" for an outage of one service, then name the
   service and what is broken.
3. Tell the user the incident is raised and in which channel.
