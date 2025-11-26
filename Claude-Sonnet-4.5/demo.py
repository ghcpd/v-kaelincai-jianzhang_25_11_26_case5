"""
Transfer Demo Script

Demonstrates the Fixed_Transfer_Flow_v2 remediation in action.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from src.controllers.transfer_controller import (
    TransferController,
    TransferRequest
)
from src.adapters.ledger_adapter import LedgerAdapter
from src.services.compensation_service import CompensationService
from src.logging.audit_logger import AuditLogger
from mocks.mock_ledger_service import create_reliable_ledger
import logging


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


async def demo_successful_transfer():
    """Demonstrate a successful transfer."""
    print("\n" + "="*80)
    print("DEMO 1: Successful Transfer")
    print("="*80)
    
    # Setup
    ledger_service = create_reliable_ledger()
    ledger_adapter = LedgerAdapter(ledger_service)
    compensation_service = CompensationService(ledger_adapter)
    audit_logger = AuditLogger()
    
    controller = TransferController(
        ledger_adapter=ledger_adapter,
        compensation_service=compensation_service,
        audit_logger=audit_logger
    )
    
    # Create accounts
    sender = ledger_service.create_account("1234567890", initial_balance=1000.0)
    recipient = ledger_service.create_account("0987654321", initial_balance=500.0)
    
    print(f"Initial balances:")
    print(f"  Sender (****7890): ${sender.balance:.2f}")
    print(f"  Recipient (****4321): ${recipient.balance:.2f}")
    
    # Execute transfer
    request = TransferRequest(
        from_account="1234567890",
        to_account="0987654321",
        amount=250.0,
        currency="USD"
    )
    
    print(f"\nExecuting transfer: $250.00 from ****7890 to ****4321")
    response = await controller.execute_transfer(request)
    
    print(f"\n✅ RESULT: {response.status.upper()}")
    print(f"Message: {response.message}")
    print(f"Transaction ID: {response.transaction_id}")
    print(f"Final State: {response.current_state}")
    
    if response.ledger_confirmation:
        print(f"\nLedger Confirmation:")
        print(f"  Debit Posted: {response.ledger_confirmation['debit_posted']}")
        print(f"  Credit Posted: {response.ledger_confirmation['credit_posted']}")
    
    # Check final balances
    print(f"\nFinal balances:")
    print(f"  Sender (****7890): ${sender.balance:.2f}")
    print(f"  Recipient (****4321): ${recipient.balance:.2f}")
    
    print(f"\n✓ KEY FIX: Success only reported AFTER ledger confirmation!")


async def demo_insufficient_funds():
    """Demonstrate failure with insufficient funds."""
    print("\n" + "="*80)
    print("DEMO 2: Insufficient Funds - Proper Failure Handling")
    print("="*80)
    
    # Setup
    ledger_service = create_reliable_ledger()
    ledger_adapter = LedgerAdapter(ledger_service)
    compensation_service = CompensationService(ledger_adapter)
    audit_logger = AuditLogger()
    
    controller = TransferController(
        ledger_adapter=ledger_adapter,
        compensation_service=compensation_service,
        audit_logger=audit_logger
    )
    
    # Create accounts
    sender = ledger_service.create_account("1234567890", initial_balance=150.0)
    recipient = ledger_service.create_account("0987654321", initial_balance=500.0)
    
    print(f"Initial balances:")
    print(f"  Sender (****7890): ${sender.balance:.2f} (insufficient!)")
    print(f"  Recipient (****4321): ${recipient.balance:.2f}")
    
    # Execute transfer
    request = TransferRequest(
        from_account="1234567890",
        to_account="0987654321",
        amount=500.0,
        currency="USD"
    )
    
    print(f"\nAttempting transfer: $500.00 from ****7890 to ****4321")
    response = await controller.execute_transfer(request)
    
    print(f"\n❌ RESULT: {response.status.upper()}")
    print(f"Message: {response.message}")
    print(f"Transaction ID: {response.transaction_id}")
    print(f"Final State: {response.current_state}")
    
    if response.error:
        print(f"\nError Details:")
        print(f"  Code: {response.error['code']}")
        print(f"  Details: {response.error['details']}")
    
    # Check balances unchanged
    print(f"\nFinal balances (unchanged):")
    print(f"  Sender (****7890): ${sender.balance:.2f}")
    print(f"  Recipient (****4321): ${recipient.balance:.2f}")
    
    print(f"\n✓ KEY FIX: User sees failure, NOT false success!")


async def demo_rollback():
    """Demonstrate rollback when credit fails."""
    print("\n" + "="*80)
    print("DEMO 3: Credit Failure - Automatic Rollback")
    print("="*80)
    
    # Setup
    ledger_service = create_reliable_ledger()
    ledger_adapter = LedgerAdapter(ledger_service)
    compensation_service = CompensationService(ledger_adapter)
    audit_logger = AuditLogger()
    
    controller = TransferController(
        ledger_adapter=ledger_adapter,
        compensation_service=compensation_service,
        audit_logger=audit_logger
    )
    
    # Create accounts (recipient locked)
    sender = ledger_service.create_account("1234567890", initial_balance=1000.0)
    recipient = ledger_service.create_account("0987654321", initial_balance=500.0, is_locked=True)
    
    print(f"Initial balances:")
    print(f"  Sender (****7890): ${sender.balance:.2f}")
    print(f"  Recipient (****4321): ${recipient.balance:.2f} (LOCKED!)")
    
    # Execute transfer
    request = TransferRequest(
        from_account="1234567890",
        to_account="0987654321",
        amount=300.0,
        currency="USD"
    )
    
    print(f"\nAttempting transfer: $300.00 from ****7890 to ****4321 (locked)")
    response = await controller.execute_transfer(request)
    
    print(f"\n❌ RESULT: {response.status.upper()}")
    print(f"Message: {response.message}")
    print(f"Transaction ID: {response.transaction_id}")
    print(f"Final State: {response.current_state}")
    
    # Check balances restored
    print(f"\nFinal balances (restored by rollback):")
    print(f"  Sender (****7890): ${sender.balance:.2f}")
    print(f"  Recipient (****4321): ${recipient.balance:.2f}")
    
    print(f"\n✓ KEY FIX: Debit automatically reversed when credit failed!")


async def main():
    """Run all demos."""
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + " "*20 + "Fixed_Transfer_Flow_v2 Demo" + " "*31 + "║")
    print("║" + " "*78 + "║")
    print("║" + "  Demonstrating the fix for the 'false success' defect" + " "*22 + "║")
    print("╚" + "="*78 + "╝")
    
    try:
        await demo_successful_transfer()
        await demo_insufficient_funds()
        await demo_rollback()
        
        print("\n" + "="*80)
        print("SUMMARY")
        print("="*80)
        print("✅ Demo 1: Success ONLY after ledger confirmation")
        print("✅ Demo 2: Failure reported honestly (no false success)")
        print("✅ Demo 3: Automatic rollback maintains consistency")
        print("\n🎯 KEY ACHIEVEMENT: Zero false success messages!")
        print("="*80 + "\n")
        
    except Exception as e:
        print(f"\n❌ Demo failed with error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
