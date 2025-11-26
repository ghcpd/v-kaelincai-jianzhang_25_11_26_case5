# Remediation Plan — Fixed_Transfer_Flow_v2

## Goals
- Ensure the API only reports "Transfer Successful" after the ledger confirms both debit and credit.
- Implement retries and circuit-breaker for transient ledger errors.
- Implement compensation for partial success (debit succeeded but credit failed).
- Provide structured logging and reconciliation data with a unique `tx_id`.
- Implement repeatable integration tests verifying behavior in different failure modes.

## Architectural changes
1. Transfer State Machine
   - States: initiated -> processing -> success | failed
   - State transitions persisted in transaction store (in-memory or DB)

2. Orchestration & Retry
   - An orchestrator that runs as part of the API call ensures ledger writes succeed or fail definitively.
   - Retries: exponential backoff (max 3 attempts) for transient network errors.

3. Compensation
   - If debit succeeded and credit fails: attempt to refund; if refund fails, mark as failed and generate an operator reconciliation event (ex: out-of-band compensation ticket).

4. Logging & Audit
   - Structured JSON logs with `tx_id`, event names, timestamps, masked account identifiers, and amounts.
   - Save audit entries in an append-only store for reconciliation.

5. Testing & Simulations
   - Create local mock ledger with controllable behaviors.
   - Integration tests (YAML-driven) exercising normal success, ledger failure, network retry, timeouts, and audit verification.

## Prioritized Task List
1. Implement `tx_id` instrumentation and structured logging (High)
2. Implement synchronous confirmation of debit+credit by default (High)
3. Add retry and compensation logic (High)
4. Add tests & harness to validate all scenarios (Medium)
5. Add monitoring and reconciliation batch tools (Low)

## Rollout plan
- Create a feature-flag guarded `fast_ack` variant (disabled by default) so we can test asynchronous mode in non-production.
- Deploy to staging, validate via integration tests and reconciliation; then roll to canary with feature off, then fully on.

## Monitoring and Alerts
- Alert on any transfer in `processing` state longer than 2 minutes.
- Health checks on ledger latency and retry/error spikes.

## Operational Controls
- Expose a reconciliation endpoint to re-run failed/processing transfers in batch with safe retries and operator approval for high risk operations.

