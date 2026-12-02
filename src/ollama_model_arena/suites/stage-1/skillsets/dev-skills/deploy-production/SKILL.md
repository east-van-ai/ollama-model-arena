---
name: deploy-production
description: Deploy the main branch to the live production environment after release approval.
---

# Deploy to production

1. Confirm the user has release approval. Stop if not.
2. Call run_tests with no arguments.
3. Call deploy with environment "production".
4. Call post_message on channel "releases" announcing the deploy.
