from uuid import UUID


class BusinessRuleViolation(ValueError):
    def __init__(self, *, code: str, field: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.field = field
        self.message = message


class ProviderUnavailableError(RuntimeError):
    """Raised when no trustworthy provider decision can be obtained."""


class TransactionExecutionUnavailable(RuntimeError):
    def __init__(self, transaction_id: UUID) -> None:
        super().__init__("No fue posible obtener una respuesta válida del proveedor externo.")
        self.transaction_id = transaction_id
        self.code = "PROVIDER_UNAVAILABLE"
