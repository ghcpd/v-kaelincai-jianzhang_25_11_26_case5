# Remediation Plan — Fixed_Transfer_Flow_v2

## Goals
- **Never claim success before ledger debit+credit confirmation.**
- **Complete state chain** (`initiated → processing → success|failed`) with enforced transitions.
- **Robust retries & compensation** for transient/permanent failures.
- **Traceable audit logs** with schema validation and PII-safe fields.
- **Repeatable integration tests** (5 cases) runnable via single command.

---

## Architecture Changes
1. **State Machine Enforcement**
   - `TransferStatus` enum and `transition()` guard invalid moves.
   - Terminal states: `success`, `failed`.

2. **Transfer Service Orchestration**
   - `create_transfer()` → `initiated` + audit entry.
   - `process_transfer()` → `processing` then ledger posting with retries.
   - **Success gate:** requires non-null `ledger_txn_id`.
   - **Failure path:** marks `failed`, emits audit, triggers compensation hook.

3. **Ledger Adapter Abstraction**
   - Interface `LedgerAdapter.post_transfer()` returns `LedgerPostResult`.
   - Mock adapter wraps `MockLedgerService` for controlled scenarios.

4. **Retry & Backoff**
   - Manual retry loop with exponential backoff; retriable errors (`timeout`, `unavailable`) retried.
   - Non-retriable errors (e.g., `INSUFFICIENT_FUNDS`) fail fast.

5. **Audit & Observability**
   - Structured JSON logs (`logs/audit_schema.json`), fields: `txn_id`, `correlation_id`, `state`, `event`, `details`, `error`.
   - Unique transaction identifiers (UUID).
   - Schema validation in tests; no sensitive data (only account last4).

6. **Async Queue Simulation**
   - `TransferQueue` mimics async worker (`enqueue` → `drain` calls `process_transfer`).

---

## Prioritized Task List
1. **Implement state machine & service orchestration** (`src/transfer/*`).
2. **Add mock ledger & adapter** for controlled outcomes (`mocks/mock_ledger_service.py`).
3. **Add structured audit logging** with schema & examples (`logs/audit_schema.json`).
4. **Build integration harness** (YAML cases + runner) covering 5 mandated scenarios.
5. **Ship single-command runner & setup scripts** (`scripts/run_transfer_suite.sh`, `run_tests.sh`, `setup.sh`).
6. **Document RCA & remediation** (this file + `root_cause_analysis.md`).

---

## Testing Strategy
- **Integration Suite (5 cases)**
  1. Normal success.
  2. Posting failure (non-retriable).
  3. Network retry (transient timeout succeeds on retry).
  4. Timeout with rollback (retries exhausted).
  5. Audit verification (schema + events + PII check).
- **Execution:** `./scripts/run_transfer_suite.sh` (or `./run_tests.sh`).
- **Exit criteria:** All cases pass; audit logs validate against schema.

---

## Rollout & Risk Mitigation
- Deploy behind a **feature flag**; shadow-write to audit logs during soak.
- Monitor **retry rates** and **failure transitions**; alert on spikes.
- Provide **runbook** for operations (re-run `process_transfer` idempotently; inspect audit logs).
- **Backfill remediation:** Reprocess dangling `initiated`/`processing` records with the new worker.

---

## Follow-ups
- Integrate with real ledger via adapter; add **idempotency keys** to ledger calls.
- Persist transfers in durable storage (DB) with **outbox pattern** for audit logs.
- Add **metrics** (Prometheus) for success/failure counts, retry attempts, latency.
