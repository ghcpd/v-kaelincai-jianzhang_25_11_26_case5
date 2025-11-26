"""
Transaction State Machine for Transfer Module

Enforces valid state transitions and provides audit trail.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict
import logging


class TransactionState(Enum):
    """All possible transaction states."""
    INITIATED = "initiated"
    VALIDATING = "validating"
    VALIDATION_FAILED = "validation_failed"
    PROCESSING = "processing"
    PROCESSING_FAILED = "processing_failed"
    LEDGER_DEBIT = "ledger_debit"
    DEBIT_FAILED = "debit_failed"
    LEDGER_CREDIT = "ledger_credit"
    CREDIT_FAILED = "credit_failed"
    COMPENSATING = "compensating"
    ROLLED_BACK = "rolled_back"
    SUCCESS = "success"


class StateTransitionEvent(Enum):
    """Events that trigger state transitions."""
    VALIDATION_STARTED = "validation_started"
    VALIDATION_PASSED = "validation_passed"
    VALIDATION_REJECTED = "validation_rejected"
    PROCESSING_STARTED = "processing_started"
    PROCESSING_ERROR = "processing_error"
    DEBIT_INITIATED = "debit_initiated"
    DEBIT_CONFIRMED = "debit_confirmed"
    DEBIT_REJECTED = "debit_rejected"
    CREDIT_INITIATED = "credit_initiated"
    CREDIT_CONFIRMED = "credit_confirmed"
    CREDIT_REJECTED = "credit_rejected"
    COMPENSATION_STARTED = "compensation_started"
    COMPENSATION_COMPLETED = "compensation_completed"


class InvalidTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""
    pass


class StateTransition:
    """Represents a single state transition in the transaction lifecycle."""
    
    def __init__(
        self,
        from_state: TransactionState,
        to_state: TransactionState,
        event: StateTransitionEvent,
        timestamp: datetime,
        metadata: Optional[Dict] = None
    ):
        self.from_state = from_state
        self.to_state = to_state
        self.event = event
        self.timestamp = timestamp
        self.metadata = metadata or {}


class TransactionStateMachine:
    """
    State machine managing transfer transaction lifecycle.
    
    Ensures only valid state transitions occur and maintains complete
    audit trail of all state changes.
    """
    
    # Valid state transition map
    VALID_TRANSITIONS = {
        TransactionState.INITIATED: [
            TransactionState.VALIDATING,
            TransactionState.VALIDATION_FAILED
        ],
        TransactionState.VALIDATING: [
            TransactionState.PROCESSING,
            TransactionState.VALIDATION_FAILED
        ],
        TransactionState.VALIDATION_FAILED: [],  # Terminal state
        TransactionState.PROCESSING: [
            TransactionState.LEDGER_DEBIT,
            TransactionState.PROCESSING_FAILED
        ],
        TransactionState.PROCESSING_FAILED: [],  # Terminal state
        TransactionState.LEDGER_DEBIT: [
            TransactionState.LEDGER_CREDIT,
            TransactionState.DEBIT_FAILED
        ],
        TransactionState.DEBIT_FAILED: [],  # Terminal state
        TransactionState.LEDGER_CREDIT: [
            TransactionState.SUCCESS,
            TransactionState.CREDIT_FAILED
        ],
        TransactionState.CREDIT_FAILED: [
            TransactionState.COMPENSATING
        ],
        TransactionState.COMPENSATING: [
            TransactionState.ROLLED_BACK
        ],
        TransactionState.ROLLED_BACK: [],  # Terminal state
        TransactionState.SUCCESS: []  # Terminal state
    }
    
    # Terminal states (no further transitions allowed)
    TERMINAL_STATES = {
        TransactionState.VALIDATION_FAILED,
        TransactionState.PROCESSING_FAILED,
        TransactionState.DEBIT_FAILED,
        TransactionState.ROLLED_BACK,
        TransactionState.SUCCESS
    }
    
    # Success states (transaction completed successfully)
    SUCCESS_STATES = {
        TransactionState.SUCCESS
    }
    
    # Failure states (transaction failed)
    FAILURE_STATES = {
        TransactionState.VALIDATION_FAILED,
        TransactionState.PROCESSING_FAILED,
        TransactionState.DEBIT_FAILED,
        TransactionState.ROLLED_BACK
    }
    
    def __init__(self, transaction_id: str, initial_state: TransactionState = TransactionState.INITIATED):
        """
        Initialize state machine for a transaction.
        
        Args:
            transaction_id: Unique transaction identifier
            initial_state: Starting state (default: INITIATED)
        """
        self.transaction_id = transaction_id
        self.current_state = initial_state
        self.transition_history: List[StateTransition] = []
        self.logger = logging.getLogger(f"state_machine.{transaction_id}")
        
        # Record initial state
        self._record_transition(
            from_state=None,
            to_state=initial_state,
            event=None,
            metadata={"initialized": True}
        )
    
    def transition(
        self,
        to_state: TransactionState,
        event: StateTransitionEvent,
        metadata: Optional[Dict] = None
    ) -> StateTransition:
        """
        Attempt to transition to a new state.
        
        Args:
            to_state: Target state
            event: Event triggering the transition
            metadata: Additional context for audit trail
            
        Returns:
            StateTransition object representing the completed transition
            
        Raises:
            InvalidTransitionError: If transition is not allowed
        """
        # Validate transition is allowed
        if not self.can_transition_to(to_state):
            raise InvalidTransitionError(
                f"Invalid transition from {self.current_state.value} to {to_state.value}. "
                f"Allowed: {[s.value for s in self.VALID_TRANSITIONS[self.current_state]]}"
            )
        
        # Record the transition
        transition = self._record_transition(
            from_state=self.current_state,
            to_state=to_state,
            event=event,
            metadata=metadata
        )
        
        # Update current state
        old_state = self.current_state
        self.current_state = to_state
        
        self.logger.info(
            f"State transition: {old_state.value} -> {to_state.value}",
            extra={
                "transaction_id": self.transaction_id,
                "event": event.value if event else None,
                "metadata": metadata
            }
        )
        
        return transition
    
    def can_transition_to(self, to_state: TransactionState) -> bool:
        """Check if transition to target state is allowed."""
        return to_state in self.VALID_TRANSITIONS[self.current_state]
    
    def is_terminal(self) -> bool:
        """Check if current state is terminal (no further transitions)."""
        return self.current_state in self.TERMINAL_STATES
    
    def is_success(self) -> bool:
        """Check if transaction is in a success state."""
        return self.current_state in self.SUCCESS_STATES
    
    def is_failure(self) -> bool:
        """Check if transaction is in a failure state."""
        return self.current_state in self.FAILURE_STATES
    
    def get_status_message(self) -> str:
        """Get human-readable status message for current state."""
        messages = {
            TransactionState.INITIATED: "Transfer initiated",
            TransactionState.VALIDATING: "Validating transfer details",
            TransactionState.VALIDATION_FAILED: "Transfer validation failed",
            TransactionState.PROCESSING: "Processing transfer",
            TransactionState.PROCESSING_FAILED: "Transfer processing failed",
            TransactionState.LEDGER_DEBIT: "Debiting sender account",
            TransactionState.DEBIT_FAILED: "Failed to debit sender account",
            TransactionState.LEDGER_CREDIT: "Crediting recipient account",
            TransactionState.CREDIT_FAILED: "Failed to credit recipient account",
            TransactionState.COMPENSATING: "Reversing partial transaction",
            TransactionState.ROLLED_BACK: "Transfer rolled back due to failure",
            TransactionState.SUCCESS: "Transfer completed successfully"
        }
        return messages[self.current_state]
    
    def get_timeline(self) -> List[Dict]:
        """Get complete timeline of state transitions."""
        return [
            {
                "from_state": t.from_state.value if t.from_state else None,
                "to_state": t.to_state.value,
                "event": t.event.value if t.event else None,
                "timestamp": t.timestamp.isoformat(),
                "metadata": t.metadata
            }
            for t in self.transition_history
        ]
    
    def _record_transition(
        self,
        from_state: Optional[TransactionState],
        to_state: TransactionState,
        event: Optional[StateTransitionEvent],
        metadata: Optional[Dict] = None
    ) -> StateTransition:
        """Internal method to record a state transition."""
        transition = StateTransition(
            from_state=from_state,
            to_state=to_state,
            event=event,
            timestamp=datetime.utcnow(),
            metadata=metadata or {}
        )
        
        self.transition_history.append(transition)
        return transition
    
    def to_dict(self) -> Dict:
        """Serialize state machine to dictionary."""
        return {
            "transaction_id": self.transaction_id,
            "current_state": self.current_state.value,
            "is_terminal": self.is_terminal(),
            "is_success": self.is_success(),
            "is_failure": self.is_failure(),
            "status_message": self.get_status_message(),
            "timeline": self.get_timeline()
        }
