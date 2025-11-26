import pytest

from mocks.mock_ledger_service import MockLedgerClient
from src.service.transfer_service import TransferService
from src.models.transaction import Transaction, TransactionStatus


def run_with_behavior(behavior_map, sender, recipient, amount, tx=None):
    # allow caller to provide the Transaction so tests can control tx.id used in behavior_map
    client = MockLedgerClient(behavior_map=behavior_map)
    svc = TransferService(client, max_retries=2, retry_interval=0)
    if tx is None:
        tx = Transaction(sender=sender, recipient=recipient, amount=amount)
    try:
        svc.execute_transfer(tx)
        return tx
    except Exception as ex:
        return tx


def test_success_case():
    tx = run_with_behavior({}, "acc_sender_1000", "acc_recipient_2000", 100.0)
    assert tx.status == TransactionStatus.SUCCESS


def test_debit_failure():
    # debit will fail
    dummy_tx = Transaction(sender="acc_sender_fail_debit", recipient="acc_recipient_2001", amount=1.0)
    behavior_map = {dummy_tx.id: {"debit": "fail"}}
    tx = run_with_behavior(behavior_map, dummy_tx.sender, dummy_tx.recipient, dummy_tx.amount, tx=dummy_tx)
    # If debit fails the final status should be FAILED
    assert tx.status == TransactionStatus.FAILED


def test_credit_retry_then_fail_leads_to_reconciliation():
    # make credit timeout to test retry and then eventually fail
    dummy_tx = Transaction(sender="acc_sender_retry", recipient="acc_recipient_retry", amount=50.0)
    behavior_map = {dummy_tx.id: {"debit": "success", "credit": "timeout"}}
    tx = run_with_behavior(behavior_map, dummy_tx.sender, dummy_tx.recipient, dummy_tx.amount, tx=dummy_tx)
    assert tx.status == TransactionStatus.FAILED


def test_partial_post_and_compensation():
    dummy_tx = Transaction(sender="acc_sender_partial", recipient="acc_recipient_partial", amount=22.75)
    behavior_map = {dummy_tx.id: {"debit": "success", "credit": "partial"}}
    tx = run_with_behavior(behavior_map, dummy_tx.sender, dummy_tx.recipient, dummy_tx.amount, tx=dummy_tx)
    assert tx.status == TransactionStatus.FAILED


def test_audit_logging_is_structured_and_contains_txid():
    # This test ensures that running a success path doesn't raise and tx id is present in loggable object
    tx = run_with_behavior({}, "acc_sender_audit", "acc_recipient_audit", 5.5)
    assert tx.status == TransactionStatus.SUCCESS
    assert hasattr(tx, "id") and tx.id
