from decimal import Decimal

from app.domain.entities import NewTransaction, TransactionType
from app.domain.exceptions import BusinessRuleViolation

MINIMUM_AMOUNT = Decimal("1.00")
MAXIMUM_DEBIT_AMOUNT = Decimal("10000.00")
SUPPORTED_CURRENCY = "MXN"
AMOUNT_SCALE_ERROR_MESSAGE = "El monto debe tener como máximo dos decimales."


def has_more_than_two_decimal_places(amount: Decimal) -> bool:
    _, _, exponent = amount.as_tuple()
    return exponent < -2
    
def validate_transaction(command: NewTransaction) -> None:
    if not command.amount.is_finite():
        raise BusinessRuleViolation(
            code="INVALID_AMOUNT",
            field="amount",
            message="El monto debe ser un número finito.",
        )

    if has_more_than_two_decimal_places(command.amount):
        raise BusinessRuleViolation(
            code="INVALID_AMOUNT_SCALE",
            field="amount",
            message=AMOUNT_SCALE_ERROR_MESSAGE,
        )

    if command.amount <= MINIMUM_AMOUNT:
        raise BusinessRuleViolation(
            code="AMOUNT_TOO_LOW",
            field="amount",
            message="El monto debe ser mayor a 1.00.",
        )

    if command.type is TransactionType.DEBIT and command.amount > MAXIMUM_DEBIT_AMOUNT:
        raise BusinessRuleViolation(
            code="DEBIT_LIMIT_EXCEEDED",
            field="amount",
            message="Una transacción DEBIT no puede exceder 10000.00.",
        )

    if command.currency != SUPPORTED_CURRENCY:
        raise BusinessRuleViolation(
            code="UNSUPPORTED_CURRENCY",
            field="currency",
            message="La única moneda soportada es MXN.",
        )
