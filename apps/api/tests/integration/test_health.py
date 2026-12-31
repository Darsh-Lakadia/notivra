from app.core.config import Settings
from app.integrations.storage import Storage
from app.main import create_app
from tests.client import running_client


# `storage` sets up the bucket.
async def test_ready_when_dependencies_answer(settings: Settings, storage: Storage) -> None:  # noqa: ARG001
    async with running_client(create_app(settings)) as client:
        response = await client.get("/api/readyz")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "valkey": "ok", "storage": "ok"},
    }


async def test_not_ready_names_the_failed_dependency(
    settings: Settings,
    offline_settings: Settings,
    storage: Storage,  # noqa: ARG001
) -> None:
    broken = settings.model_copy(update={"valkey_url": offline_settings.valkey_url})

    async with running_client(create_app(broken)) as client:
        response = await client.get("/api/readyz")

    assert response.status_code == 503
    assert response.json() == {
        "status": "failed",
        "checks": {"database": "ok", "valkey": "failed", "storage": "ok"},
    }


async def test_alive_even_when_every_dependency_is_down(offline_settings: Settings) -> None:
    async with running_client(create_app(offline_settings)) as client:
        assert (await client.get("/api/healthz")).json() == {"status": "ok"}
        assert (await client.get("/api/readyz")).status_code == 503
