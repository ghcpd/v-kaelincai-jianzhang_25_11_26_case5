# Remediation Plan — Fixed_Transfer_Flow_v2

Goals
-----
- Ensure the system only reports "Transfer Successful" when a transfer is posted in the core ledger for both debit and credit legs, or otherwise returns "failed".
- Provide audible audit logs containing safe transaction identifiers for reconciliation.
- Add repeatable integration tests and a test harness that simulates ledger behaviors.

Short-term (immediate) fixes
----------------------------
- Stop acknowledging front-end success until ledger confirmations arrive — change the API to perform synchronous confirmation (or return an in-progress acknowledgement and require front-end polling of final status).
- Add unique transaction ids (UUID) to every transfer and propagate through the flow and logs.
- Use structured logs in JSON with tx_id, level, message and payload to support automated reconciliation.

Long-term changes / robust architecture
-------------------------------------
- Implement a durable task queue and worker which guarantees at-least-once delivery with idempotent ledger APIs.
- Adopt a two-phase commit-like or saga pattern: (a) debit, (b) credit, (c) if (b) fails, compensate (reverse) (a) or mark for manual reconciliation if compensation fails.
- Provide an automated reconciliation microservice to scan ambiguous transactions and either retry or escalate.

Prioritised implementation plan (v2)
----------------------------------
1. Add unique tx IDs + structured logs (low risk) — immediate.
2. Server-side: perform ledger posting and confirm both legs before returning success OR explicitly return in-progress and require final-state polling (medium risk).
3. Add retries and compensation logic to the service layer; mark failing compensations for reconciliation (medium risk).
4. Implement integration test suite with mock ledger to validate success and failure scenarios (low/medium risk).
5. Deploy to pre-prod and run reconciliation tests against mock ledger; add monitoring on number of in-progress vs successful transactions (high priority after fixes).
