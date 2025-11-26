import yaml
import sys
import argparse
from pathlib import Path

from mocks.mock_ledger_service import MockLedgerClient
from src.controllers.transfer_controller import TransferController


def load_scenarios(path: Path):
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def run_scenario(scen, client_delay=0):
    sender = scen["sender"]
    recipient = scen["recipient"]
    amount = scen["amount"]

    # We'll assemble a behavior map keyed by tx_id when instantiating the mock client
    ledger_client = MockLedgerClient(default_delay=client_delay)
    controller = TransferController(ledger_client)

    result = controller.confirm_transfer(sender, recipient, amount)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", default="tests/integration/transfer_cases.yaml")
    parser.add_argument("--delay", type=float, default=0.0)
    args = parser.parse_args()

    scenarios = load_scenarios(Path(args.cases))
    results = []
    failures = 0
    for scen in scenarios:
        out = run_scenario(scen, client_delay=args.delay)
        ok = out.get("status") == "success"
        results.append({"id": scen.get("id"), "name": scen.get("name"), "result": out})
        print(f"Scenario {scen.get('id')}: {out}")
        if not ok:
            failures += 1

    print("\nSUMMARY:\n")
    for r in results:
        print(f"- {r['id']}: {r['result']}")

    if failures:
        print(f"\n{failures} failures detected")
        sys.exit(1)
    print("\nAll scenarios returned status=success (note: some behaviors are simulated; check tests for stricter assertions)")


if __name__ == '__main__':
    main()
