# Root Cause Analysis - Mobile Banking Transfer Module (Fixed_Transfer_Flow_v2)

## Summary
Users receive a "Transfer Successful" confirmation in the UI, but the core ledger never posts debit/credit operations.

## Observed behavior
- UI & API return success while ledger shows no posted transaction.
- No compensating rollback or explicit failure state is reached.
- Tracing shows that the UI receives a success acknowledgement before the ledger returns posted state.

## Probable causes (with evidence patterns)
1. Asynchronous posting without completion check
   - Evidence: Controller returns success after enqueuing transaction; async worker posts later.
   - Failing path: enqueue -> worker failure -> no update to status -> controller still reports success based on queue acceptance.

2. State machine missing transition or missing idempotency checks
   - Evidence: Transactions stay in INITIATED or PROCESSING without reaching SUCCESS or FAILED; some transitions are never observed.
   - Failing path: Worker exception not setting FAILED state, no retry or manual reconciliation.

3. Missing rollback/compensation
   - Evidence: Partial message flows show debit queued but credit never posted; system doesn't retry or roll back.

4. Silent swallow of exceptions and missing audit logs
   - Evidence: Lack of log entries for retry attempts and reconciliations, making investigation and reconciliation hard.

## Key breakpoints found
- API acknowledged transfer on queue acceptance rather than ledger-side 'posted' state confirmation.
- Worker failed to update the transaction state on repeated errors.
- No idempotency guard upstream, causing ambiguous ledger state if post succeeds later.

## Short diagnosis
The system reports success prematurely because the API returns status on queue acceptance rather than confirming ledger post; the background worker and state machine lack robust retry, error propagation, and idempotency semantics required for a consistent end-to-end transfer.

## Immediate test evidence
- Mocking the ledger to 'always_fail' shows the API was returning success prematurely.
- When the ledger is configured to 'delay_then_succeed', the API returned 'in_progress' if we configured a short timeout, which is a sign the API is now correctly waiting for ledger confirmation or returning 'in_progress' if timeout occurs.

---

## Recommended next steps (short term)
- Make API return "success" only after ledger returns a posted confirmation or after a configurable number of retries/timeouts returns "in_progress" or "failed".
- Add idempotency and dispute-proof ledger-posting with unique transaction ids so retries are safe.
- Add structured logging events with `txn_id` to trace flow.
- Add background reconciliation to ensure eventual consistency for in-progress transactions.
