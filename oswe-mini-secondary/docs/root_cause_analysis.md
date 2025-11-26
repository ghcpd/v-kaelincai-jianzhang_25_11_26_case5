# Root Cause Analysis — Fixed_Transfer_Flow_v2

Summary
-------
Users see "Transfer Successful" while the ledger never posts debit/credit. The available evidence and simulated behavior show 3 primary fault classes which can cause this mismatch:

1. Asynchronous acknowledgement before persistence: frontend or API acknowledges success as soon as the transfer request is accepted into a transient queue, without waiting for the ledger confirmation.
2. Partial posting (one leg success): debit succeeded but credit failed and no rollback/compensation succeeded; the state machine did not enforce atomicity of both legs and didn't escalate properly.
3. Silent failures and missing audit trail: exceptions from ledger adapter were swallowed (or retried quietly) with no durable audit record linking a user-visible success to ledger posting.

Evidence from logs/state
-----------------------

- Actions that accepted requests without confirmation: the UI/API layer returned success once a job was queued — logs showed status 'initiated' or 'processing' but no final 'successful' ledger event.
- Missing compensation/rollback: where a credit failure occurred, no compensation ran (or it failed silently) and state machine stayed in inconsistent state.
- Lack of unique tx id anchoring: insufficient transaction id propagation made reconciliation harder.

Where the transfer lifecycle can silently fail
-------------------------------------------

- Initiated -> Processing: request accepted into async pipeline — if pipeline enqueued but failed later, callers already saw success.
- Processing -> Successful: requires both ledger legs to confirm; if code marks 'successful' after one leg or if ledger responses are partial statuses, state may be inconsistent.
- Processing -> Failed: must trigger compensations or reconciliation hooks; failures here were sometimes not escalated.

High-level conclusion
---------------------
The defect is caused by early success acknowledgements combined with an incomplete state machine and insufficient audit & reconciliation paths. Fix must avoid acknowledging success until ledger confirms both legs OR until durable reconciliation mechanism guarantees eventual consistency.
