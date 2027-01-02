"""Load test of the API: `uv run --group load locust -f loadtests/locustfile.py`.

Point it at a staging stack, never at production: `--host https://staging.example.com`. Each
simulated person signs in with an account made beforehand, for example with the seed script:

    LOAD_EMAIL=load@example.com LOAD_PASSWORD=... LOAD_WORKSPACE=<id>

The targets are in docs/REQUIREMENTS.md (NFR-PERF). Locust reports the 95th percentile per request.
"""

import os
import random
import uuid

from locust import FastHttpUser, between, task

EMAIL = os.environ.get("LOAD_EMAIL", "load@example.com")
PASSWORD = os.environ.get("LOAD_PASSWORD", "")
WORKSPACE = os.environ.get("LOAD_WORKSPACE", "")
WORDS = ("plan", "meeting", "budget", "design", "notes", "roadmap", "review")


class Person(FastHttpUser):
    """Someone who reads and writes pages, searches and looks at databases."""

    wait_time = between(1, 5)

    def on_start(self) -> None:
        self.client.headers["Origin"] = self.host or ""
        response = self.client.post(
            "/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD}
        )
        response.raise_for_status()
        self.client.headers["X-CSRF-Token"] = self.client.cookiejar.get("csrf", "")
        pages = self.client.get(f"/api/v1/workspaces/{WORKSPACE}/pages").json()["data"]
        self.pages = [page["id"] for page in pages] or []
        self.databases = [page["id"] for page in pages if page["kind"] == "database"]

    @task(10)
    def open_page(self) -> None:
        if self.pages:
            page = random.choice(self.pages)
            self.client.get(f"/api/v1/pages/{page}", name="/pages/{id}")
            self.client.get(f"/api/v1/pages/{page}/content", name="/pages/{id}/content")

    @task(5)
    def expand_sidebar(self) -> None:
        if self.pages:
            parent = random.choice(self.pages)
            self.client.get(
                f"/api/v1/workspaces/{WORKSPACE}/pages?parent_id={parent}",
                name="/workspaces/{id}/pages?parent_id",
            )

    @task(4)
    def search(self) -> None:
        self.client.get(
            f"/api/v1/search?q={random.choice(WORDS)}&workspace_id={WORKSPACE}", name="/search"
        )

    @task(3)
    def query_database(self) -> None:
        if self.databases:
            database = random.choice(self.databases)
            self.client.post(
                f"/api/v1/databases/{database}/query", json={}, name="/databases/{id}/query"
            )

    @task(2)
    def check_inbox(self) -> None:
        self.client.get(
            f"/api/v1/workspaces/{WORKSPACE}/notifications/unread-count",
            name="/notifications/unread-count",
        )

    @task(1)
    def write_page(self) -> None:
        page_id = str(uuid.uuid4())
        body = {"id": page_id, "workspace_id": WORKSPACE, "title": random.choice(WORDS)}
        if self.client.post("/api/v1/pages", json=body, name="/pages").status_code == 201:
            self.client.patch(
                f"/api/v1/pages/{page_id}", json={"title": "Renamed"}, name="/pages/{id}"
            )
            self.client.delete(f"/api/v1/pages/{page_id}", name="/pages/{id}")
