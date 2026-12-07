from decimal import Decimal

import pytest

from app.domain.entities import NewTransaction, TransactionType
from app.domain.exceptions import BusinessRuleViolation
from app.domain.rules import validate_transaction


def command(
    *,
    transaction_type: TransactionType = TransactionType.CREDIT,
    amount: str = "1500.00",
    currency: str = "MXN",
) -> NewTransaction:
    return NewTransaction(
        account_id="acc-123456",
        type=transaction_type,
        amount=Decimal(amount),
        currency=currency,
        description="Transferencia recibida",
    )


@pytest.mark.parametrize("amount", ["1.00", "0.99", "-10.00"])
def test_rejects_amounts_that_are_not_greater_than_one(amount: str) -> None:
    with pytest.raises(BusinessRuleViolation, match="mayor a 1.00") as error:
        validate_transaction(command(amount=amount))

    assert error.value.code == "AMOUNT_TOO_LOW"


@pytest.mark.parametrize("amount", ["10.001", "12.988", "999.999"])
def test_rejects_more_than_two_decimal_places(amount: str) -> None:
    with pytest.raises(BusinessRuleViolation) as error:
        validate_transaction(command(amount=amount))

    assert error.value.code == "INVALID_AMOUNT_SCALE"


def test_rejects_debit_above_ten_thousand() -> None:
    with pytest.raises(BusinessRuleViolation) as error:
        validate_transaction(
            command(transaction_type=TransactionType.DEBIT, amount="10000.01")
        )

    assert error.value.code == "DEBIT_LIMIT_EXCEEDED"


def test_allows_credit_above_ten_thousand() -> None:
    validate_transaction(command(transaction_type=TransactionType.CREDIT, amount="10000.01"))


def test_rejects_non_mxn_currency() -> None:
    with pytest.raises(BusinessRuleViolation) as error:
        validate_transaction(command(currency="USD"))

    assert error.value.code == "UNSUPPORTED_CURRENCY"


def test_accepts_the_debit_boundary() -> None:
    validate_transaction(command(transaction_type=TransactionType.DEBIT, amount="10000.00"))
