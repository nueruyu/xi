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
    async def get_session(
        session_id: str,
        defer_patches: bool = False,
        compact: bool = False,
        defer_patch_inputs: bool = False,
        include_events: bool = True,
        run_previews: Annotated[
            bool,
            Query(
                description="Return a run index with single-line prompt previews, without follow-ups or activity."
            ),
        ] = False,
        changes_index: bool = False,
        defer_old_tools: bool = False,
        defer_old_instructions: bool = False,
        limit_activity: bool = False,
        message_window: Annotated[int | None, Query(ge=1, le=1000)] = None,
        run_page: session.ConversationPageDirection | None = None,
        run_anchor: Annotated[str | None, Query(min_length=1)] = None,
    ) -> session.GetSessionResponse:
        return await container.get_session.execute(
            session_id,
            defer_patches=defer_patches,
            compact=compact,
            defer_patch_inputs=defer_patch_inputs,
            include_events=include_events,
            run_previews=run_previews,
            changes_index=changes_index,
            defer_old_tools=defer_old_tools,
            defer_old_instructions=defer_old_instructions,
            limit_activity=limit_activity,
            message_window=message_window,
            run_page=run_page,
            run_anchor=run_anchor,
        )

    @router.get("/{session_id}/summary")
    async def get_session_summary(session_id: str) -> session.SessionSummaryDTO | None:
        return await container.get_session_summary.execute(session_id)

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
