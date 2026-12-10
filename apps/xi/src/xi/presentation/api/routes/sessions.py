from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response

from ....application import environment_config, session
from ....composition import AppContainer


def session_routes(container: AppContainer) -> APIRouter:
    router = APIRouter(prefix="/sessions", tags=["sessions"])

    @router.get("")
    async def list_sessions() -> session.ListSessionsResponse:
        return await container.list_sessions.execute()

    @router.post("", status_code=201)
    async def create_session(
        request: session.CreateSessionRequest,
    ) -> session.CreateSessionResponse:
        return await container.create_session.execute(request)

    @router.get("/{session_id}")
    async def get_session(session_id: str) -> session.GetSessionResponse:
        return await container.get_session.execute(session_id)

    @router.get("/{session_id}/conversation")
    async def get_conversation(
        session_id: str,
        run_page: session.ConversationPageDirection = "latest",
        run_anchor: Annotated[str | None, Query(min_length=1)] = None,
    ) -> session.GetConversationResponse:
        return await container.get_conversation.execute(
            session_id, run_page, run_anchor
        )

    @router.get("/{session_id}/search-index")
    async def get_session_search_index(
        session_id: str,
    ) -> session.SessionHistoryIndexResponse:
        return await container.get_session_search_index.execute(session_id)

    @router.get("/{session_id}/changes-index")
    async def get_session_changes_index(
        session_id: str,
    ) -> session.SessionHistoryIndexResponse:
        return await container.get_session_changes_index.execute(session_id)

    @router.get("/{session_id}/run-index")
    async def get_session_run_index(
        session_id: str,
    ) -> session.SessionRunIndexResponse:
        return await container.get_session_run_index.execute(session_id)

    @router.get(
        "/{session_id}/repository-policy",
        include_in_schema=False,
        response_model_exclude={"inherited_https_hosts"},
    )
    @router.get("/{session_id}/environment-policy")
    async def get_session_policy(
        session_id: str,
    ) -> environment_config.SessionPolicyDTO:
        return await container.get_session_config.execute(session_id)

    @router.put(
        "/{session_id}/repository-policy",
        include_in_schema=False,
        response_model_exclude={"inherited_https_hosts"},
    )
    @router.put("/{session_id}/environment-policy")
    async def save_session_policy(
        session_id: str, request: environment_config.SaveSessionPolicyRequest
    ) -> environment_config.SessionPolicyDTO:
        return await container.save_session_config.execute(session_id, request)

    @router.post("/{session_id}/environment-config/preview")
    async def preview_session_config(
        session_id: str, request: environment_config.PreviewSessionConfigRequest
    ) -> environment_config.EnvironmentConfigPreviewResponse:
        return await container.preview_session_config.execute(session_id, request)

    @router.patch("/{session_id}")
    async def rename_session(
        session_id: str, request: session.RenameSessionRequest
    ) -> session.SessionDTO:
        return await container.rename_session.execute(session_id, request)

    @router.delete("/{session_id}", status_code=204)
    async def delete_session(session_id: str) -> Response:
        await container.delete_session.execute(session_id)
        return Response(status_code=204)

    return router
