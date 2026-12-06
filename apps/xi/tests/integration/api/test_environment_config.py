from pathlib import Path

from fastapi.testclient import TestClient
from xi.composition import Settings
from xi.presentation.api.main import create_app

from .support import DeletionLog, RecordingAgent, make_container


def test_preview_environment_config_validates_draft(tmp_path: Path) -> None:
    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/environments/config/preview"
        text = (
            '[network.allowed_https_hosts]\nadd=["docs.example.org"]\n'
            'remove=["api.nuget.org"]'
        )
        response = client.post(
            path, json={"text": text, "repositories": ["owner/project"]}
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["text"] == text
        network = result["resolution"]["network"]
        assert "api.nuget.org" in network["default_hosts"]
        assert "api.nuget.org" not in network["effective_hosts"]
        assert "docs.example.org" in network["effective_hosts"]
        assert client.get("/api/environments").json()["environments"] == []
        assert (
            client.post(path, json={"text": "[", "repositories": []}).status_code == 422
        )


def test_preview_session_config_uses_snapshot_without_saving(tmp_path: Path) -> None:
    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        original = '[network.allowed_https_hosts]\nadd=["old.example.org"]'
        fields = {
            "name": "Test",
            "image": "local",
            "repositories": ["owner/project"],
            "environment_policy": original,
        }
        response = client.post("/api/environments", json=fields)
        assert response.status_code == 201, response.text
        environment_id = response.json()["environment"]["id"]
        created = client.post("/api/sessions", json={"environment_id": environment_id})
        assert created.status_code == 201, created.text
        session_id = created.json()["session"]["id"]
        response = client.put(
            f"/api/environments/{environment_id}",
            json={**fields, "environment_policy": ""},
        )
        assert response.status_code == 200, response.text
        preview_path = f"/api/sessions/{session_id}/environment-config/preview"
        response = client.post(
            preview_path,
            json={"text": '[network.allowed_https_hosts]\nadd=["new.example.org"]'},
        )
        assert response.status_code == 200, response.text
        network = response.json()["resolution"]["network"]
        assert "old.example.org" in network["environment_hosts"]
        assert "new.example.org" in network["effective_hosts"]
        stored = client.get(f"/api/sessions/{session_id}/environment-policy").json()
        assert stored["session"] == ""
        assert stored["environment"] == original
        assert client.post(preview_path, json={"text": "["}).status_code == 422
        assert (
            client.post(
                "/api/sessions/missing/environment-config/preview",
                json={"text": ""},
            ).status_code
            == 404
        )


def test_preview_applies_edits_without_persisting(tmp_path: Path) -> None:
    container = make_container(
        Settings(tmp_path),
        agent=RecordingAgent(),
        delete_workspace=DeletionLog().delete,
    )
    with TestClient(
        create_app(container, start_worker=False), base_url="http://localhost"
    ) as client:
        path = "/api/environments/config/preview"
        text = '[repositories."owner/project"]\nread = "allow" # keep this\n'
        response = client.post(
            path,
            json={
                "text": text,
                "repositories": ["owner/project"],
                "edits": [
                    {
                        "op": "set",
                        "path": ["repositories", "owner/project", "read"],
                        "value": "deny",
                    },
                    {
                        "op": "set",
                        "path": ["network", "allowed_https_hosts", "add"],
                        "value": ["docs.example.org"],
                    },
                ],
            },
        )
        assert response.status_code == 200, response.text
        result = response.json()
        assert 'read = "deny" # keep this' in result["text"]
        assert "docs.example.org" in result["resolution"]["network"]["effective_hosts"]
        assert result["resolution"]["repositories"][0]["effective"] == "deny"
        assert client.get("/api/environments").json()["environments"] == []
