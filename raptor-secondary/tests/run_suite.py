import argparse
import json
import os
import sys
import tempfile
from typing import Any, Dict, List

import yaml

# Ensure project roots are on sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
SRC_PATH = os.path.join(ROOT, "src")
MOCKS_PATH = os.path.join(ROOT, "mocks")
for p in (ROOT, SRC_PATH, MOCKS_PATH):
    if p not in sys.path:
        sys.path.insert(0, p)

from transfer.services import TransferService
from transfer.ledger_adapter import MockLedgerAdapter
from transfer.tasks import TransferQueue
from transfer.models import TransferStatus
from mocks.mock_ledger_service import MockLedgerService


def load_cases(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_audit_schema(path: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def read_audit_logs(log_path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(log_path):
        return []
    lines = []
    with open(log_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                lines.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return lines


def filter_logs_by_txn(logs: List[Dict[str, Any]], txn_id: str) -> List[Dict[str, Any]]:
    return [l for l in logs if l.get("txn_id") == txn_id]


def validate_logs_schema(logs: List[Dict[str, Any]], schema: Dict[str, Any]):
    try:
        from jsonschema import validate
    except ImportError:
        raise RuntimeError("jsonschema is required for audit validation")

    for entry in logs:
        validate(instance=entry, schema=schema)


def run_case(case: Dict[str, Any], audit_log_path: str, audit_schema: Dict[str, Any], max_retries: int = 3) -> Dict[str, Any]:
    # Fresh service & ledger per case to isolate state
    ledger = MockLedgerService()
    adapter = MockLedgerAdapter(ledger)
    service = TransferService(ledger_adapter=adapter, max_retries=max_retries, audit_log_path=audit_log_path)
    queue = TransferQueue()

    # Create transfer
    inp = case["input"]
    rec = service.create_transfer(
        source_account=inp["source_account"],
        destination_account=inp["destination_account"],
        amount=inp["amount"],
        metadata=inp.get("metadata", {}),
        correlation_id=case.get("id"),
    )

    # Process via queue to mimic async
    queue.enqueue(rec.id)
    queue.drain(service)

    # Fetch final record
    final_rec = service.get_transfer(rec.id)
    expected = case["expected"]
    ok = True
    reasons = []

    # Status checks
    if final_rec.status.value != expected["final_status"]:
        ok = False
        reasons.append(f"Expected status {expected['final_status']} got {final_rec.status.value}")

    # Attempt count checks
    if final_rec.attempt_count < expected.get("min_attempts", 1) or final_rec.attempt_count > expected.get("max_attempts", max_retries):
        ok = False
        reasons.append(f"Attempt count {final_rec.attempt_count} outside expected range")

    # Ledger success check
    if expected.get("ledger_success", False):
        if final_rec.status != TransferStatus.SUCCESS or not final_rec.ledger_txn_id:
            ok = False
            reasons.append("Ledger success expected but not achieved")
    else:
        if final_rec.status == TransferStatus.SUCCESS:
            ok = False
            reasons.append("Ledger failure expected but status is success")

    # Audit log checks
    logs = read_audit_logs(audit_log_path)
    txn_logs = filter_logs_by_txn(logs, final_rec.id)

    # Error code validation via logs
    if "error_code" in expected:
        codes = [l.get("details", {}).get("error_code") for l in txn_logs if l.get("event") == "ledger_post_failed"]
        codes = [c for c in codes if c]
        if expected["error_code"] not in codes:
            ok = False
            reasons.append(f"Expected error_code {expected['error_code']} not found in logs {codes}")

    if expected.get("verify_audit", False):
        # Validate schema
        try:
            validate_logs_schema(txn_logs, audit_schema)
        except Exception as e:
            ok = False
            reasons.append(f"Audit schema validation failed: {e}")
        # Ensure required events present
        required_events = {"transfer_initiated", "transfer_processing_started", "ledger_post_attempt", "transfer_posted"}
        present_events = {l.get("event") for l in txn_logs}
        missing = required_events - present_events
        if missing:
            ok = False
            reasons.append(f"Missing audit events: {missing}")
        # PII check: ensure full account numbers not present (only last4 in details)
        for l in txn_logs:
            details = l.get("details", {}) or {}
            for k, v in details.items():
                if isinstance(v, str) and len(v) > 8 and v.isdigit():
                    ok = False
                    reasons.append(f"Potential PII leak in details.{k}={v}")

    return {
        "case_id": case.get("id"),
        "ok": ok,
        "reasons": reasons,
        "attempts": final_rec.attempt_count,
        "status": final_rec.status.value,
    }


def main():
    parser = argparse.ArgumentParser(description="Run transfer integration suite")
    parser.add_argument("--cases", default=os.path.join(os.path.dirname(__file__), "integration", "transfer_cases.yaml"))
    parser.add_argument("--audit-schema", default=os.path.join(os.path.dirname(__file__), os.pardir, "logs", "audit_schema.json"))
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--report", help="Optional path to write JSON report", default=None)
    args = parser.parse_args()

    cases = load_cases(args.cases)
    audit_schema = load_audit_schema(args.audit_schema)

    # Use a shared temp audit log for the whole run
    with tempfile.NamedTemporaryFile(delete=False) as tmp_log:
        audit_log_path = tmp_log.name
    os.environ["TRANSFER_AUDIT_LOG"] = audit_log_path

    results = []
    passed = 0
    for case in cases:
        res = run_case(case, audit_log_path, audit_schema, max_retries=args.max_retries)
        results.append(res)
        if res["ok"]:
            passed += 1
        status_str = "PASS" if res["ok"] else "FAIL"
        print(f"[{status_str}] {res['case_id']} status={res['status']} attempts={res['attempts']}")
        if res["reasons"]:
            for reason in res["reasons"]:
                print(f"  - {reason}")

    total = len(results)
    summary = {"total": total, "passed": passed, "failed": total - passed}
    print("\nSummary:", summary)

    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump({"results": results, "summary": summary}, f, indent=2)

    # Exit non-zero if any failures
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
