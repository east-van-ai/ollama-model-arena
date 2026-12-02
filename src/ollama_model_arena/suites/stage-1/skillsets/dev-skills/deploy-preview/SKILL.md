---
name: deploy-preview
description: Deploy the current branch to a temporary preview environment for review.
---

# Deploy a preview

1. Call run_tests with path "tests/smoke". The full suite is too slow for a
   preview. Stop and report if any test fails.
2. Call deploy with environment "preview".
3. Tell the user the preview is live and give the URL the deploy returned.
