# Remediation Plan - Fixed_Transfer_Flow_v2

## Goals
- Guarantee that any success acknowledged to users implies the ledger has posted debit+credit.
- Provide traceable logs and reconciliation facilities to address partial failures.
- Allow configurable timeouts and safe background reconciliation.

## Architecture changes
1. API behavior
   - Do not return success on queue acceptance. Either block until ledger confirmation or return `in_progress` with a `txn_id` and a status endpoint.
   - Default: block until confirmation only if the operation can be posted within `sync_timeout` (configurable).

2. Ledger adapter
   - Implement idempotency by using `txn_id` as idempotence key and support checking final status via the ledger.
   - Implement retry logic with exponential backoff for transient errors.

3. State machine
   - Explicit states: INITIATED -> PROCESSING -> SUCCESS | FAILED | IN_PROGRESS
   - Transition rules: after a failed post, set state to IN_PROGRESS and trigger background reconciliation; after persistent failure, set FAILED.

4. Background reconciliation
   - Periodic job picks IN_PROGRESS transactions, attempts posting with stronger retry policies, and updates the state and emits audit logs.

5. Logging and audit
   - Structured logs with `txn_id` and masked account values. No sensitive data in logs.
   - Transaction lifecycle events: created, processing, ledger.posted, ledger.failed, reconciliation.start, reconciliation.success, reconciliation.failed.

6. Tests & Validation
   - Integration scenarios for success, permanent failure, intermittent failures, timeouts, and audit verification.
   - Automated harness for running these tests and presenting pass/fail metrics.

## Prioritization
1. Stop premature success acknowledgments (high priority): change controller to block or return `in_progress` only.
2. Implement ledger adapter idempotency and retries (high priority).
3. Add structured audit logs (medium priority).
4. Background reconciliation & manual reconciliation tools (medium priority).
5. Add integration tests & run harness (low/medium priority).

## Acceptance criteria
- No transfers are acknowledged as `success` unless the ledger confirms posting.
- Structured logs exist for every transaction event with `txn_id`, masked account data, and minimal sensitive data exposure.
- Integration tests pass (5 cases) using mock ledger and the single-command runner.

---

## Rollout
- Implement as opt-in feature flag. Run in staging using mock ledger; enable in production once monitoring and reconciliation tools are in place.
