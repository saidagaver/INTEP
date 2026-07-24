from .base import AppException


class DatabaseException(AppException):
    default_error_code = "DATABASE_ERROR"
    default_http_status = 500


class ConnectionPoolExhaustedException(DatabaseException):
    default_error_code = "DB_POOL_EXHAUSTED"


class TransactionException(DatabaseException):
    default_error_code = "DB_TRANSACTION_FAILED"


class RepositoryException(DatabaseException):
    """For errors that occur in the repository layer (e.g. an unexpected
    zero-row result, a unique-constraint violation) — the caller looks at
    this instead of the raw `sqlite3.Error`."""
    default_error_code = "REPOSITORY_ERROR"


class EntityNotFoundException(RepositoryException):
    default_error_code = "ENTITY_NOT_FOUND"
    default_http_status = 404

    def __init__(self, entity_name: str, identifier: object):
        super().__init__(f"{entity_name} tapılmadı: {identifier!r}",
                          error_code=self.default_error_code,
                          details={"entity": entity_name, "identifier": str(identifier)})


class DuplicateEntityException(RepositoryException):
    default_error_code = "DUPLICATE_ENTITY"
    default_http_status = 409

    def __init__(self, entity_name: str, identifier: object):
        super().__init__(f"{entity_name} artıq mövcuddur: {identifier!r}",
                          error_code=self.default_error_code,
                          details={"entity": entity_name, "identifier": str(identifier)})
