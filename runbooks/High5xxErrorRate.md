# Runbook: Handling High 5xx Error Rates due to Database Timeouts

## Overview
This incident is triggered when the application experiences a high volume of HTTP 5xx errors caused by upstream database timeouts.

## Diagnostic Steps
1. Check the pod logs for specific error details:
   ```bash
   kubectl logs -n aiops demo-app-5c58fd7d7c-2btqj --tail=100
   ```
2. Verify the health of supporting dependent services or databases.

## Mitigation and Resolution
- If the database is experiencing high load, scale up resources or optimize long-running queries.
- Verify connection pool configurations (e.g., max connections, timeouts) in the application deployment environment variables.