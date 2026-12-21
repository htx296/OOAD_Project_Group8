"""Payment gateway adapter and simulated stub (MVP-08).

Real payment gateway integration (VNPay/MoMo/ZaloPay/VietQR) is out of scope for this project.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
import logging
import secrets

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaymentResult:
    success: bool
    ref: str
    error: str | None = None


class PaymentGatewayAdapter(ABC):
    @abstractmethod
    def charge(self, order_id: int, amount: Decimal, method: str) -> PaymentResult:
        """Process a non-cash payment charge and return the gateway result."""


class SimulatedPaymentGatewayStub(PaymentGatewayAdapter):
    """STUB: simulates instant approval for non-cash payments (EWALLET / BANK_CARD)."""

    IS_SIMULATED = True

    def charge(self, order_id: int, amount: Decimal, method: str) -> PaymentResult:
        ref = f"SIM-{method}-{order_id}-{secrets.token_hex(4).upper()}"
        logger.info(
            "SIMULATED payment charge order_id=%s method=%s amount=%s ref=%s",
            order_id,
            method,
            amount,
            ref,
        )
        return PaymentResult(success=True, ref=ref)
