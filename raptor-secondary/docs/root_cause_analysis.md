# Root Cause Analysis — Mobile Banking Transfer “False Success”

## Executive Summary
- **Symptom:** UI/API responded with “Transfer Successful” while core ledger never debited/credited.
- **Root Cause:** Transfer pipeline acknowledged success upon enqueueing to an async ledger poster; **no confirmation gating** on ledger commit, and **exceptions in the async worker were swallowed** without state transition to `failed`.
- **Impact:** Customers saw false positives; funds never moved; reconciliation required manual investigation; elevated financial and compliance risk.

---

## Transfer Lifecycle (Target State)
```
initiated -> processing -> success
                     \-> failed
```
**States & Events**
- `initiated`: API accepts request; audit entry created; idempotency key issued.
- `processing`: Job enqueued; ledger posting attempts begin (with retries/backoff).
- `success`: Ledger confirms debit+credit; audit trail finalized.
- `failed`: Retries exhausted or non-retriable ledger error; compensation/rollback triggered.

**Guardrails**
- Success is gated on **ledger confirmation** (presence of `ledger_txn_id`).
- Any exception in posting path **transitions to `failed`** and emits audit events.
- Idempotent replays respect terminal states.

---

## Observed Defects (Production vCurrent)
| # | Failure Point | Evidence | Consequence |
|---|---------------|----------|-------------|
| 1 | **Success acknowledged before ledger commit** | API returned 200/“success” immediately after enqueue; no subsequent ledger callback check | False-success UX; no funds movement |
| 2 | **Async worker swallowed exceptions** | Worker’s try/except logged errors but didn’t update transfer state | State remained `processing`; reconciliation saw dangling items |
| 3 | **Missing state transition `initiated -> processing`** | Records found stuck in `initiated` with audit gaps | Retry/orchestration skipped; no ledger attempts |
| 4 | **No retry/backoff for transient errors** | Network blips caused perma-failure on first attempt | Resiliency gap |
| 5 | **Audit logging incomplete** | No correlation between API request and ledger attempts; PII risk in raw logs | Slow investigations; compliance risk |

---

## Detailed Trace (Representative Incident)
- **Txn ID:** `4f2b8d7b-...`
- **API Request:** Marked success, wrote `initiated` only.
- **Async Poster:** Raised `TimeoutError` on ledger call; exception logged but not re-raised; state untouched.
- **Final State:** `initiated` (never advanced), no ledger debit/credit.

```
[before fix]
2025-11-25T10:02:01Z event=transfer_initiated state=initiated
2025-11-25T10:02:02Z event=enqueue_success state=initiated
2025-11-25T10:02:03Z event=ledger_post attempt=1 -> TimeoutError (logged only)
# no transfer_failed, no compensation, UI already showed success
```

---

## Canonical Root Causes
1. **Missing confirmation gate**: Success returned on enqueue completion rather than ledger confirmation.
2. **State machine gaps**: No enforced transitions; worker bypassed `processing`/`failed` updates.
3. **Exception handling flaws**: Errors in async posting were logged but not propagated to a compensating handler.
4. **Lack of retries**: Transient ledger/network failures weren’t retried; reliance on single attempt.
5. **Audit/traceability gaps**: No structured, correlated logs; sensitive data risks; no schema validation.

---

## Fix Overview (see `docs/remediation_plan.md`)
- Introduce **explicit state machine** (`initiated → processing → success/failed`).
- Gate **success acknowledgement** on **ledger confirmation** (`ledger_txn_id` required).
- Add **retry with exponential backoff** for retriable errors; mark `failed` after exhaustion.
- Implement **compensation hook** on failure (e.g., release holds).
- Emit **structured audit logs** with **unique `txn_id`** and **PII-safe details**; validate via JSON schema.
- Provide **integration suite** (5 cases) covering success, failures, retries, timeouts, and audit verification.

---

## Artifacts
- Code: `src/transfer/*` (state machine, service, audit, ledger adapter)
- Mock ledger: `mocks/mock_ledger_service.py`
- Tests: `tests/integration/transfer_cases.yaml`, `tests/run_suite.py`
- Audit schema: `logs/audit_schema.json`

---

## Glossary
- **Ledger confirmation**: Core banking system acknowledgement providing a `ledger_txn_id`.
- **Compensation**: Steps to revert/cleanup a failed distributed transaction (e.g., release holds).
- **PII-safe**: Only non-sensitive data (e.g., account last4) appears in logs.
