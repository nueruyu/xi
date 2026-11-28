import json

import httpx
import pytest
from xi_core.domain.publication import PublicationProposal, PullRequestProposal
from xi_core.infrastructure.github import GitHubProxy
from xi_core.infrastructure.github._proxy import ProxyRequest


def request(method: str, path: str, service: str = "api") -> ProxyRequest:
    return ProxyRequest(service=service, method=method, path=path)


async def test_proxy_binds_approvals_and_rechecks_pr_head() -> None:
    slug, sha = "xi/example", "a" * 40
    actions: list[PublicationProposal] = []
    urls: list[str] = []
    moved = False

    async def token() -> str:
        return "host-only"

    async def approve(proposal: PublicationProposal) -> bool:
        nonlocal moved
        actions.append(proposal)
        if isinstance(proposal, PullRequestProposal) and proposal.title == "Stale":
            moved = True
        return proposal.target.branch != "main"

    def github(req: httpx.Request) -> httpx.Response:
        urls.append(req.url.path)
        assert req.headers["authorization"] == "Bearer host-only"
        if req.url.path.endswith("/ref/heads/topic"):
            return httpx.Response(
                200, json={"object": {"sha": "b" * 40 if moved else sha}}
            )
        if req.url.path.endswith("/pulls"):
            return httpx.Response(
                201,
                json={
                    "html_url": "https://github.com/xi/example/pull/1",
                    "node_id": "PR",
                },
            )
        if req.url.path == "/repos/xi/example":
            return httpx.Response(200, json={"node_id": "Repo"})
        return httpx.Response(200, json={"data": {}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        proxy = GitHubProxy([slug], approve, client, token)
        inputs = {"head": "topic", "base": "main", "title": "Stack"}
        pr = request("POST", f"/repos/{slug}/pulls")
        assert (await proxy.handle(pr, json.dumps(inputs).encode())).status == 201
        assert [(item.scope.action, item.commit) for item in actions] == [
            ("pull_request", sha)
        ]
        graph = {
            "query": "mutation ($input: CreatePullRequestInput!) { createPullRequest(input:$input){ pullRequest{id url} } }",
            "variables": {
                "input": {
                    "repositoryId": "Repo",
                    "headRefName": "topic",
                    "baseRefName": "main",
                    "title": "Stack",
                }
            },
        }
        result = await proxy.handle(
            request("POST", "/graphql"), json.dumps(graph).encode()
        )
        assert (
            json.loads(result.data)["data"]["createPullRequest"]["pullRequest"]["id"]
            == "PR"
        )
        with pytest.raises(ValueError, match="changed during approval"):
            await proxy.handle(pr, json.dumps({**inputs, "title": "Stale"}).encode())
        assert urls.count(f"/repos/{slug}/pulls") == 2
        n = len(urls)
        line = f"{'0' * 40} {sha} refs/heads/main\0report-status\n".encode()
        data = f"{len(line) + 4:04x}".encode() + line + b"0000"
        with pytest.raises(PermissionError):
            await proxy.handle(
                request("POST", f"/{slug}.git/git-receive-pack", "git"), data
            )
        for req, body in (
            (request("GET", "/repos/xi/unregistered/pulls"), b""),
            (request("PATCH", f"/repos/{slug}/pulls/1"), b"{}"),
            (
                request("POST", "/graphql"),
                b'{"query":"mutation { closePullRequest(input:{}) { clientMutationId } }"}',
            ),
            (
                request("POST", "/graphql"),
                b'{"query":"{ viewer { repositories { totalCount } } }"}',
            ),
        ):
            with pytest.raises(ValueError):
                await proxy.handle(req, body)
        assert len(urls) == n
