from app.core.config import Settings
from app.main import create_app


def test_every_operation_documents_the_real_error_format(offline_settings: Settings) -> None:
    document = create_app(offline_settings).openapi()

    for path, operations in document["paths"].items():
        for method, operation in operations.items():
            where = f"{method} {path}"
            assert list(operation["responses"]["default"]["content"]) == [
                "application/problem+json"
            ], where
            # The operation ID becomes the function name in the generated web client.
            assert operation["operationId"].isalnum(), where
    assert "HTTPValidationError" not in document["components"]["schemas"]
