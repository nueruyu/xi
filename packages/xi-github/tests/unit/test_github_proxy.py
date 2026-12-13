import json

import httpx
import pytest
from xi_github import (
    BranchPush,
    GitHubProxy,
    MetadataWrite,
    ProxyRequest,
    PullRequestCreation,
    RepositoryOperation,
    RepositoryRead,
)


def request(method: str, path: str, service: str = "api") -> ProxyRequest:
    return ProxyRequest(service=service, method=method, path=path)


async def test_proxy_binds_approvals_and_rechecks_pr_head() -> None:
    slug, sha = "xi/example", "a" * 40
    actions: list[RepositoryOperation] = []
    urls: list[str] = []
    moved = False

    async def token(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == (slug,)
        return access

    async def approve(proposal: RepositoryOperation) -> bool:
        nonlocal moved
        actions.append(proposal)
        if isinstance(proposal, PullRequestCreation) and proposal.title == "Stale":
            moved = True
        return not isinstance(proposal, BranchPush) or proposal.branch != "main"

    def github(req: httpx.Request) -> httpx.Response:
        urls.append(req.url.path)
        auth = req.headers["authorization"]
        if req.url.path == "/graphql" and b"createPullRequest" in req.content:
            assert auth == "Bearer pull_request"
            return httpx.Response(
                200, json={"data": {"createPullRequest": {"pullRequest": {"id": "PR"}}}}
            )
        if req.method == "POST" and req.url.path.endswith("/pulls"):
            assert auth == "Bearer pull_request"
        else:
            assert auth == "Bearer read"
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
        assert actions == [
            RepositoryRead(slug),
            PullRequestCreation(slug, "topic", sha, "main", "Stack", ""),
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
        assert urls.count(f"/repos/{slug}/pulls") == 1
        arbitrary = {
            "query": 'query { repository(owner: "xi", name: "example") { issues(first:1) { nodes { lockReason } } } }'
        }
        assert (
            await proxy.handle(
                request("POST", "/graphql"), json.dumps(arbitrary).encode()
            )
        ).status == 200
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
                json.dumps(
                    {"query": '{ repository(owner: "other", name: "repo") { name } }'}
                ).encode(),
            ),
        ):
            with pytest.raises(ValueError):
                await proxy.handle(req, body)
        assert len(urls) == n


async def test_query_uses_only_the_authorized_repositories_and_selected_operation() -> (
    None
):
    scopes: list[tuple[tuple[str, ...], str]] = []

    async def token(repositories: tuple[str, ...], access: str) -> str:
        scopes.append((repositories, access))
        return "limited"

    async def approve(proposal: RepositoryOperation) -> bool:
        return proposal.repository == "xi/allowed"

    def github(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer limited"
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        proxy = GitHubProxy(["xi/allowed", "xi/denied"], approve, client, token)
        graph = request("POST", "/graphql")
        named = {
            "operationName": "Inspect",
            "query": 'query Inspect($owner:String! = "xi") { ...R } fragment R on Query { repository(owner:$owner,name:"allowed"){ id } } mutation Update { somethingElse }',
        }
        assert (await proxy.handle(graph, json.dumps(named).encode())).status == 200
        with pytest.raises(ValueError, match="mutation is not enabled"):
            await proxy.handle(
                graph, json.dumps({**named, "operationName": "Update"}).encode()
            )
        with pytest.raises(PermissionError):
            await proxy.handle(
                graph,
                json.dumps(
                    {
                        "query": '{ a: repository(owner:"xi",name:"allowed"){name} b: repository(owner:"xi",name:"denied"){name}}'
                    }
                ).encode(),
            )
        await proxy.handle(
            graph, b'{"query":"{ viewer { id } }"}', repository="xi/allowed"
        )
        with pytest.raises(ValueError, match="Select a workspace"):
            await proxy.handle(graph, b'{"query":"{ viewer { id } }"}')
    assert scopes == [(("xi/allowed",), "read"), (("xi/allowed",), "read")]


async def test_api_root_uses_the_selected_repository_read_policy() -> None:
    allowed = False
    calls: list[str] = []

    async def token(repos: tuple[str, ...], access: str) -> str:
        assert allowed and repos == ("xi/one",) and access == "read"
        return "scoped"

    async def approve(proposal: RepositoryOperation) -> bool:
        assert isinstance(proposal, RepositoryRead) and proposal.repository == "xi/one"
        return allowed

    def github(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer scoped"
        calls.append(str(req.url))
        return httpx.Response(
            200, json={"current_user_url": "https://api.github.com/user"}
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        proxy = GitHubProxy(["xi/one", "xi/two"], approve, client, token)
        root = request("GET", "/")
        with pytest.raises(ValueError, match="Select a workspace"):
            await proxy.handle(root, b"")
        with pytest.raises(PermissionError):
            await proxy.handle(root, b"", repository="xi/one")
        allowed = True
        assert (await proxy.handle(root, b"", repository="xi/one")).status == 200
        for method, path in [("POST", "/"), ("GET", "/user")]:
            with pytest.raises(ValueError):
                await proxy.handle(request(method, path), b"", repository="xi/one")
    assert calls == ["https://api.github.com/"]


async def test_a_creation_cannot_return_repository_data_without_read_permission() -> (
    None
):
    async def token(repositories: tuple[str, ...], access: str) -> str:
        pytest.fail("A denied repository must not request a token.")

    async def approve(proposal: RepositoryOperation) -> bool:
        return isinstance(proposal, PullRequestCreation)

    def github(req: httpx.Request) -> httpx.Response:
        pytest.fail("A denied repository must not make an upstream request.")

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        proxy = GitHubProxy(["xi/one"], approve, client, token)
        query = {
            "query": "mutation($input:CreatePullRequestInput!) { createPullRequest(input:$input) { pullRequest { repository { description } } } }",
            "variables": {
                "input": {
                    "repositoryId": "Repo",
                    "headRefName": "topic",
                    "baseRefName": "main",
                    "title": "Change",
                }
            },
        }
        with pytest.raises(PermissionError):
            await proxy.handle(request("POST", "/graphql"), json.dumps(query).encode())
        with pytest.raises(PermissionError):
            await proxy.handle(
                request("POST", "/repos/xi/one/pulls"),
                b'{"head":"topic","base":"main","title":"Change"}',
            )


async def test_rest_pr_write_is_not_authorized_as_an_issue_write() -> None:
    slug = "xi/project"
    writes: list[MetadataWrite] = []

    async def approve(proposal: RepositoryOperation) -> bool:
        if isinstance(proposal, MetadataWrite):
            writes.append(proposal)
        return True

    async def token(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == (slug,)
        return access

    def github(req: httpx.Request) -> httpx.Response:
        if req.method == "GET":
            assert req.headers["authorization"] == "Bearer read"
            return httpx.Response(200, json={"number": 12, "pull_request": {}})
        assert req.method == "PATCH"
        assert req.url.path == f"/repos/{slug}/pulls/12"
        assert req.headers["authorization"] == "Bearer pull_request"
        return httpx.Response(200, json={"number": 12})

    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        proxy = GitHubProxy([slug], approve, client, token)
        with pytest.raises(ValueError, match="pull request endpoint"):
            await proxy.handle(
                request("PATCH", f"/repos/{slug}/issues/12"), b'{"state":"closed"}'
            )
        assert writes == []
        assert (
            await proxy.handle(
                request("PATCH", f"/repos/{slug}/pulls/12"), b'{"title":"Updated"}'
            )
        ).status == 200
        assert len(writes) == 1
        assert writes[0].action == "pull_request_update"
        assert writes[0].number == 12


async def test_graphql_update_resolves_repository_and_pr_before_approval() -> None:
    slug = "xi/project"
    writes: list[MetadataWrite] = []
    target_repository = slug

    async def approve(proposal: RepositoryOperation) -> bool:
        if isinstance(proposal, MetadataWrite):
            writes.append(proposal)
        return True

    async def token(repositories: tuple[str, ...], access: str) -> str:
        assert repositories == (slug,)
        return access

    def github(req: httpx.Request) -> httpx.Response:
        query = json.loads(req.content)["query"]
        if "query XiTarget" in query:
            assert req.headers["authorization"] == "Bearer read"
            return httpx.Response(
                200,
                json={
                    "data": {
                        "node": {
                            "__typename": "PullRequest",
                            "number": 19,
                            "repository": {"nameWithOwner": target_repository},
                        }
                    }
                },
            )
        assert req.headers["authorization"] == "Bearer pull_request"
        return httpx.Response(200, json={"data": {"updatePullRequest": {}}})

    body = json.dumps(
        {
            "query": "mutation ($input: UpdatePullRequestInput!) { updatePullRequest(input:$input){ clientMutationId } }",
            "variables": {"input": {"pullRequestId": "PR", "title": "Updated"}},
        }
    ).encode()
    async with httpx.AsyncClient(transport=httpx.MockTransport(github)) as client:
        proxy = GitHubProxy([slug], approve, client, token)
        assert (await proxy.handle(request("POST", "/graphql"), body)).status == 200
        assert len(writes) == 1
        assert writes[0].number == 19
        target_repository = "xi/other"
        with pytest.raises(ValueError, match="not in a registered repository"):
            await proxy.handle(request("POST", "/graphql"), body)
        assert len(writes) == 1
