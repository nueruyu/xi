export interface paths {
    "/api/environments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Environments */
        get: operations["list_environments_api_environments_get"];
        put?: never;
        /** Create Environment */
        post: operations["create_environment_api_environments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/environments/{environment_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Update Environment */
        put: operations["update_environment_api_environments__environment_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/environments/config/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview Environment Config */
        post: operations["preview_environment_config_api_environments_config_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Sessions */
        get: operations["list_sessions_api_sessions_get"];
        put?: never;
        /** Create Session */
        post: operations["create_session_api_sessions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Session */
        get: operations["get_session_api_sessions__session_id__get"];
        put?: never;
        post?: never;
        /** Delete Session */
        delete: operations["delete_session_api_sessions__session_id__delete"];
        options?: never;
        head?: never;
        /** Rename Session */
        patch: operations["rename_session_api_sessions__session_id__patch"];
        trace?: never;
    };
    "/api/sessions/{session_id}/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Session Summary */
        get: operations["get_session_summary_api_sessions__session_id__summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/run-page": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run Page */
        get: operations["get_run_page_api_sessions__session_id__run_page_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/searchable-messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Searchable Messages */
        get: operations["get_searchable_messages_api_sessions__session_id__searchable_messages_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Session Changes */
        get: operations["get_session_changes_api_sessions__session_id__changes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/run-list": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run List */
        get: operations["get_run_list_api_sessions__session_id__run_list_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/environment-policy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Session Policy */
        get: operations["get_session_policy_api_sessions__session_id__environment_policy_get"];
        /** Save Session Policy */
        put: operations["save_session_policy_api_sessions__session_id__environment_policy_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/environment-config/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Preview Session Config */
        post: operations["preview_session_config_api_sessions__session_id__environment_config_preview_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/instruction-text": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Get Instruction Text
         * @description Read original instructions or the same character summaries used for archived answers.
         */
        post: operations["get_instruction_text_api_sessions__session_id__instruction_text_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/message-characters": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Message Characters
         * @description Return literal character sets, or null when the full message needs checking.
         *
         *     With bucketed=true, a leading tilde marks a hexadecimal mask. A character's
         *     bucket is its Unicode code point modulo 960. A clear bit rules it out.
         */
        get: operations["get_message_characters_api_sessions__session_id__message_characters_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/message-bodies": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Message Bodies */
        get: operations["get_message_bodies_api_sessions__session_id__message_bodies_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/patches/{event_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Patch */
        get: operations["get_patch_api_sessions__session_id__patches__event_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/run-event-page": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run Event Page */
        get: operations["get_run_event_page_api_sessions__session_id__run_event_page_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/runs/{run_id}/tools": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tool Activity */
        get: operations["get_tool_activity_api_sessions__session_id__runs__run_id__tools_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/activity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Activity */
        get: operations["list_activity_api_sessions__session_id__activity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/events/{event_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Event */
        get: operations["get_event_api_sessions__session_id__events__event_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/tool-executions/{execution_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tool Execution */
        get: operations["get_tool_execution_api_sessions__session_id__tool_executions__execution_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Stream Events */
        get: operations["stream_events_api_sessions__session_id__events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Session Run */
        get: operations["get_session_run_api_sessions__session_id__runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Send Message */
        post: operations["send_message_api_sessions__session_id__messages_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/runs/{run_id}/follow-ups": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Send Follow Up */
        post: operations["send_follow_up_api_sessions__session_id__runs__run_id__follow_ups_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/runs/{run_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cancel Queued Run */
        post: operations["cancel_queued_run_api_sessions__session_id__runs__run_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/runs/{run_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Stop Run */
        post: operations["stop_run_api_sessions__session_id__runs__run_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/model-profiles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Model Profiles */
        get: operations["list_model_profiles_api_model_profiles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/publication-approvals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Publication Approvals */
        get: operations["publication_approvals_api_sessions__session_id__publication_approvals_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/publication-approvals/{approval_id}/diff": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Publication Diff */
        get: operations["publication_diff_api_sessions__session_id__publication_approvals__approval_id__diff_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/publication-approvals/revoke": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Revoke Publication */
        post: operations["revoke_publication_api_sessions__session_id__publication_approvals_revoke_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/managed-targets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Set Managed Target */
        post: operations["set_managed_target_api_sessions__session_id__managed_targets_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/sessions/{session_id}/publication-approvals/{approval_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Decide Publication */
        post: operations["decide_publication_api_sessions__session_id__publication_approvals__approval_id__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * AgentMetrics
         * @description Agent execution statistics, independent of model consumption.
         */
        AgentMetrics: {
            /** Tool Calls */
            tool_calls: number;
            /** Peak Context Window Used */
            peak_context_window_used?: number | null;
            /** History Tokens Estimate */
            history_tokens_estimate?: number | null;
        };
        /** CodingModelProfileDTO */
        CodingModelProfileDTO: {
            profile: components["schemas"]["ModelProfile"];
            /** Model */
            model: string;
            /** Reasoning Effort */
            reasoning_effort: string | null;
        };
        /** CreateSessionRequest */
        CreateSessionRequest: {
            /** Environment Id */
            environment_id: string;
            /** Title */
            title?: string | null;
        };
        /** CreateSessionResponse */
        CreateSessionResponse: {
            session: components["schemas"]["SessionDTO"];
        };
        /** DecidePublicationRequest */
        DecidePublicationRequest: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "once" | "session" | "deny";
        };
        /** EnvironmentConfigPreviewResponse */
        EnvironmentConfigPreviewResponse: {
            /** Text */
            text: string;
            resolution: components["schemas"]["EnvironmentConfigResolutionDTO"];
        };
        /** EnvironmentConfigResolutionDTO */
        EnvironmentConfigResolutionDTO: {
            network: components["schemas"]["NetworkResolutionDTO"];
            web_research: components["schemas"]["WebResearchResolutionDTO"];
            /** Repositories */
            repositories: components["schemas"]["RepositoryRuleResolutionDTO"][];
        };
        /** EnvironmentList */
        EnvironmentList: {
            /** Environments */
            environments: components["schemas"]["EnvironmentPayload"][];
        };
        /** EnvironmentPayload */
        EnvironmentPayload: {
            /** Environment Policy */
            environment_policy: string;
            /** Id */
            id: string;
            /** Name */
            name: string;
            /** Image */
            image: string;
            /** Repositories */
            repositories: string[];
            /** Https Hosts */
            https_hosts: string[];
            /** Repository Policy */
            readonly repository_policy: string;
        };
        /** EnvironmentResult */
        EnvironmentResult: {
            environment: components["schemas"]["EnvironmentPayload"];
        };
        /** EnvironmentWrite */
        EnvironmentWrite: {
            /** Name */
            name: string;
            /**
             * Image
             * @default nikolaik/python-nodejs:python3.11-nodejs24-bookworm
             */
            image?: string;
            /** Repositories */
            repositories: string[];
            /** Environment Policy */
            environment_policy?: string | null;
            /** Repository Policy */
            repository_policy?: string | null;
            /** Https Hosts */
            https_hosts?: string[] | null;
        };
        /** FollowUpDTO */
        FollowUpDTO: {
            /** Prompt Ref */
            prompt_ref?: string | null;
            /** Id */
            id: string;
            /** Prompt */
            prompt: string;
            /** Delivered */
            delivered: boolean;
        };
        /** GetRunEventPageResponse */
        GetRunEventPageResponse: {
            /** Runs */
            runs: components["schemas"]["RunDTO"][];
            /** Events */
            events: components["schemas"]["SessionTimelineEntryDTO"][];
            /** History Through */
            history_through?: number | null;
        };
        /** GetRunPageResponse */
        GetRunPageResponse: {
            summary?: components["schemas"]["SessionSummaryDTO"] | null;
            session_usage?: components["schemas"]["SessionUsage"] | null;
            session: components["schemas"]["SessionDTO"];
            /** Runs */
            runs: components["schemas"]["RunDTO"][];
            /** Events */
            events: components["schemas"]["SessionTimelineEntryDTO"][];
            run_page_info: components["schemas"]["RunPageInfoDTO"];
            run_page_start: components["schemas"]["RunPageStartDTO"];
        };
        /** GetSessionResponse */
        GetSessionResponse: {
            summary?: components["schemas"]["SessionSummaryDTO"] | null;
            session_usage?: components["schemas"]["SessionUsage"] | null;
            session: components["schemas"]["SessionDTO"];
            /** Runs */
            runs: components["schemas"]["RunDTO"][];
            /** Events */
            events: components["schemas"]["SessionTimelineEntryDTO"][];
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** HttpsHostAccessDTO */
        HttpsHostAccessDTO: {
            /** Host */
            host: string;
            /**
             * Source
             * @enum {string}
             */
            source: "default" | "environment" | "session";
            /** Allowed */
            allowed: boolean;
        };
        /** InstructionTextRequest */
        InstructionTextRequest: {
            /** Ids */
            ids: string[];
            /**
             * Characters Only
             * @default false
             */
            characters_only?: boolean;
            /**
             * Bucketed
             * @default false
             */
            bucketed?: boolean;
        };
        /** ListSessionEventsResponse */
        ListSessionEventsResponse: {
            /** Events */
            events: components["schemas"]["SessionTimelineEntryDTO"][];
        };
        /** ListSessionsResponse */
        ListSessionsResponse: {
            /** Sessions */
            sessions: components["schemas"]["SessionListItemDTO"][];
        };
        /** ManagedTargetDTO */
        ManagedTargetDTO: {
            /** Repository */
            repository: string;
            /** Branch */
            branch?: string | null;
            /** Number */
            number?: number | null;
        };
        /**
         * ModelProfile
         * @enum {string}
         */
        ModelProfile: "low" | "medium" | "high";
        /**
         * ModelUsage
         * @description Cumulative measured model consumption.
         */
        ModelUsage: {
            /** Requests */
            requests: number;
            /** Input Tokens */
            input_tokens: number;
            /** Output Tokens */
            output_tokens: number;
            /** Cache Read Tokens */
            cache_read_tokens: number;
            /** Cache Write Tokens */
            cache_write_tokens: number;
            /** Reasoning Tokens */
            reasoning_tokens: number;
            /** Cost Usd */
            cost_usd: string | null;
            /**
             * Unmeasured Requests
             * @default 0
             */
            unmeasured_requests?: number;
            /**
             * Cost Incomplete
             * @default false
             */
            cost_incomplete?: boolean;
            /**
             * Usage Incomplete
             * @default false
             */
            usage_incomplete?: boolean;
        };
        /** NetworkPolicyDTO */
        NetworkPolicyDTO: {
            /** Inherit */
            inherit: boolean;
            /** Add */
            add: string[];
            /** Remove */
            remove: string[];
        };
        /** NetworkResolutionDTO */
        NetworkResolutionDTO: {
            /** Default Hosts */
            default_hosts: string[];
            environment: components["schemas"]["NetworkPolicyDTO"];
            session: components["schemas"]["NetworkPolicyDTO"] | null;
            /** Environment Hosts */
            environment_hosts: string[];
            /** Effective Hosts */
            effective_hosts: string[];
            /** Hosts */
            hosts: components["schemas"]["HttpsHostAccessDTO"][];
        };
        /** PreviewEnvironmentConfigRequest */
        PreviewEnvironmentConfigRequest: {
            /** Text */
            text: string;
            /** Edits */
            edits?: components["schemas"]["TomlEditDTO"][];
            /** Repositories */
            repositories: string[];
        };
        /** PreviewSessionConfigRequest */
        PreviewSessionConfigRequest: {
            /** Text */
            text: string;
            /** Edits */
            edits?: components["schemas"]["TomlEditDTO"][];
        };
        /** PublicationApprovalsDTO */
        PublicationApprovalsDTO: {
            /** Pending */
            pending: components["schemas"]["PublicationProposalDTO"][];
            /** Grants */
            grants: components["schemas"]["PublicationScopeDTO"][];
            /** Managed Targets */
            managed_targets: components["schemas"]["ManagedTargetDTO"][];
        };
        /** PublicationDiffDTO */
        PublicationDiffDTO: {
            /** Base Commit */
            base_commit: string;
            /** Commit */
            commit: string;
            /** Patch */
            patch: string;
        };
        /** PublicationProposalDTO */
        PublicationProposalDTO: {
            /**
             * Action
             * @enum {string}
             */
            action: "read" | "push" | "pull_request" | "pull_request_update" | "pull_request_merge" | "issue_write" | "comment_write" | "manage_branch" | "manage_pull_request";
            /** Repository */
            repository: string;
            /** Branch */
            branch: string;
            /** Number */
            number?: number | null;
            /** Comment Id */
            comment_id?: string | null;
            /**
             * Can Grant
             * @default true
             */
            can_grant?: boolean;
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Commit */
            commit: string;
            /** Title */
            title: string | null;
            /** Body */
            body: string | null;
            /** Base Branch */
            base_branch: string | null;
            /** Operation */
            operation?: string | null;
            /** Changes */
            changes?: string | null;
        };
        /** PublicationScopeDTO */
        PublicationScopeDTO: {
            /**
             * Action
             * @enum {string}
             */
            action: "read" | "push" | "pull_request" | "pull_request_update" | "pull_request_merge" | "issue_write" | "comment_write" | "manage_branch" | "manage_pull_request";
            /** Repository */
            repository: string;
            /** Branch */
            branch: string;
            /** Number */
            number?: number | null;
            /** Comment Id */
            comment_id?: string | null;
        };
        /** RenameSessionRequest */
        RenameSessionRequest: {
            /** Title */
            title: string;
        };
        /** RepositoryRuleResolutionDTO */
        RepositoryRuleResolutionDTO: {
            /** Repository */
            repository: string;
            /**
             * Operation
             * @enum {string}
             */
            operation: "read" | "push.session_branch" | "push.other_branches" | "create_pull_request" | "pull_request.write.managed" | "pull_request.write.other" | "pull_request.merge" | "issue.write" | "comment.write";
            /**
             * Default
             * @enum {string}
             */
            default: "allow" | "ask" | "deny";
            /** Environment */
            environment: ("allow" | "ask" | "deny") | null;
            /** Session */
            session: ("allow" | "ask" | "deny") | null;
            /**
             * Effective
             * @enum {string}
             */
            effective: "allow" | "ask" | "deny";
            /** Can Grant */
            can_grant: boolean;
            /**
             * Source
             * @enum {string}
             */
            source: "default" | "environment" | "session";
        };
        /** RunDTO */
        RunDTO: {
            usage?: components["schemas"]["UsageBreakdown"] | null;
            metrics?: components["schemas"]["AgentMetrics"] | null;
            /** Prompt Ref */
            prompt_ref?: string | null;
            summary?: components["schemas"]["RunSummaryDTO"] | null;
            /** Id */
            id: string;
            /** Prompt */
            prompt: string;
            /**
             * Status
             * @enum {string}
             */
            status: "queued" | "running" | "stopping" | "stopped" | "cancelled" | "completed" | "failed" | "interrupted";
            model_profile: components["schemas"]["ModelProfile"];
            /** Created At */
            created_at: string;
            /** Follow Ups */
            follow_ups: components["schemas"]["FollowUpDTO"][];
        };
        /** RunListResponse */
        RunListResponse: {
            summary?: components["schemas"]["SessionSummaryDTO"] | null;
            session: components["schemas"]["SessionDTO"];
            /** Runs */
            runs: components["schemas"]["RunDTO"][];
        };
        /** RunPageInfoDTO */
        RunPageInfoDTO: {
            /** First Run Number */
            first_run_number: number;
            /** Total Runs */
            total_runs: number;
            /** Active Run Id */
            active_run_id: string | null;
            /** Active Status */
            active_status: ("running" | "stopping") | null;
            /** Queued Runs */
            queued_runs: number;
        };
        /** RunPageStartDTO */
        RunPageStartDTO: {
            /** Covered Run Ids */
            covered_run_ids: string[];
            /** Live Resume Cursor */
            live_resume_cursor: number;
        };
        /** RunSummaryDTO */
        RunSummaryDTO: {
            /** Title */
            title: string;
            /** Content */
            content: string;
        };
        /** SaveSessionPolicyRequest */
        SaveSessionPolicyRequest: {
            /** Session */
            session: string;
        };
        /** SearchableMessagesResponse */
        SearchableMessagesResponse: {
            /** Runs */
            runs: components["schemas"]["RunDTO"][];
            /** Events */
            events: components["schemas"]["SessionTimelineEntryDTO"][];
        };
        /** SendFollowUpRequest */
        SendFollowUpRequest: {
            /** Prompt */
            prompt: string;
            /** Submission Id */
            submission_id?: string | null;
        };
        /** SendMessageRequest */
        SendMessageRequest: {
            /** Prompt */
            prompt: string;
            /** Submission Id */
            submission_id?: string | null;
            /** @default medium */
            model_profile?: components["schemas"]["ModelProfile"];
        };
        /** SendMessageResponse */
        SendMessageResponse: {
            run: components["schemas"]["RunDTO"];
        };
        /** SessionChangesResponse */
        SessionChangesResponse: {
            /** Runs */
            runs: components["schemas"]["RunDTO"][];
            /** Events */
            events: components["schemas"]["SessionTimelineEntryDTO"][];
        };
        /** SessionDTO */
        SessionDTO: {
            /** Id */
            id: string;
            /** Environment Id */
            environment_id: string;
            /** Environment Name */
            environment_name: string;
            /** Repositories */
            repositories: string[];
            /** Title */
            title: string | null;
            /** Summary Title */
            summary_title?: string | null;
            /** Created At */
            created_at: string;
            /** Deleting */
            deleting: boolean;
        };
        /** SessionListItemDTO */
        SessionListItemDTO: {
            /** Id */
            id: string;
            /** Environment Id */
            environment_id: string;
            /** Environment Name */
            environment_name: string;
            /** Repositories */
            repositories: string[];
            /** Title */
            title: string | null;
            /** Summary Title */
            summary_title?: string | null;
            /** Created At */
            created_at: string;
            /** Deleting */
            deleting: boolean;
            /** Work State */
            work_state: ("approval" | "running" | "stopping" | "queued") | null;
            /** Queued Runs */
            queued_runs: number;
            /**
             * Last Event Id
             * @default 0
             */
            last_event_id?: number;
        };
        /** SessionPolicyDTO */
        SessionPolicyDTO: {
            /** Session */
            session: string;
            /** Environment */
            environment: string;
            /** Inherited Https Hosts */
            inherited_https_hosts: string[];
        };
        /** SessionSummaryDTO */
        SessionSummaryDTO: {
            /** Title */
            title: string | null;
            /** Content */
            content: string;
        };
        /** SessionTimelineEntryDTO */
        SessionTimelineEntryDTO: {
            /** Id */
            id: number;
            /** Run Id */
            run_id: string;
            /** Kind */
            kind: string;
            /** Text */
            text: string;
            /** Detail */
            detail: string | null;
            /** Repository */
            repository: string | null;
            /** Tool State */
            tool_state?: ("queued" | "running") | ("completed" | "failed" | "cancelled" | "interrupted") | null;
            /** Tool Call Id */
            tool_call_id?: string | null;
            /** Observed At */
            observed_at?: string | null;
            /** Diff Lines */
            diff_lines?: number | null;
            /**
             * Text Deferred
             * @default false
             */
            text_deferred?: boolean;
            /**
             * Detail Deferred
             * @default false
             */
            detail_deferred?: boolean;
            /** Activity Id */
            activity_id?: number | null;
            /** Output Id */
            output_id?: string | null;
            /** Tool Execution Id */
            tool_execution_id?: string | null;
            /** Model Request Id */
            model_request_id?: number | null;
        };
        /** SessionUsage */
        SessionUsage: {
            recorded: components["schemas"]["UsageBreakdown"] | null;
            /** Missing Runs */
            missing_runs: number;
            metrics?: components["schemas"]["AgentMetrics"] | null;
        };
        /** SetManagedTargetRequest */
        SetManagedTargetRequest: {
            /** Repository */
            repository: string;
            /** Branch */
            branch?: string | null;
            /** Number */
            number?: number | null;
            /** Managed */
            managed: boolean;
        };
        /** TomlEditDTO */
        TomlEditDTO: {
            /**
             * Op
             * @enum {string}
             */
            op: "set" | "remove";
            /** Path */
            path: string[];
            /** Value */
            value?: string | boolean | string[] | null;
        };
        /** ToolExecutionResponse */
        ToolExecutionResponse: {
            /** Id */
            id: string;
            /** Run Id */
            run_id: string;
            /** Call Id */
            call_id: string;
            /** Name */
            name: string;
            /** Arguments */
            arguments: string | null;
            /** State */
            state: ("queued" | "running") | ("completed" | "failed" | "cancelled" | "interrupted");
            /** Result */
            result: string | null;
            summary: components["schemas"]["ToolExecutionSummaryDTO"] | null;
        };
        /** ToolExecutionSummaryDTO */
        ToolExecutionSummaryDTO: {
            /** Content */
            content: string;
            /** Original Bytes */
            original_bytes: number;
            /** Summary Bytes */
            summary_bytes: number;
            /** Metadata */
            metadata: {
                [key: string]: unknown;
            };
        };
        /** UsageBreakdown */
        UsageBreakdown: {
            total: components["schemas"]["ModelUsage"];
            /** By Purpose */
            by_purpose: {
                [key: string]: components["schemas"]["ModelUsage"];
            };
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** WebResearchPolicyDTO */
        WebResearchPolicyDTO: {
            /**
             * Mode
             * @enum {string}
             */
            mode: "public" | "allowlist" | "disabled";
            /** Allowed Hosts */
            allowed_hosts: string[];
        };
        /** WebResearchResolutionDTO */
        WebResearchResolutionDTO: {
            default: components["schemas"]["WebResearchPolicyDTO"];
            environment: components["schemas"]["WebResearchPolicyDTO"] | null;
            session: components["schemas"]["WebResearchPolicyDTO"] | null;
            effective: components["schemas"]["WebResearchPolicyDTO"];
            /**
             * Source
             * @enum {string}
             */
            source: "default" | "environment" | "session";
        };
        /** GenerationPreview */
        GenerationPreview: {
            /** Run Id */
            run_id: string;
            /** Text */
            text: string;
            /**
             * Tool Name
             * @default null
             */
            tool_name?: string | null;
            /**
             * Kind
             * @default text
             * @enum {string}
             */
            kind?: "text" | "reasoning" | "tool";
            /**
             * Output Id
             * @default null
             */
            output_id?: string | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    list_environments_api_environments_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EnvironmentList"];
                };
            };
        };
    };
    create_environment_api_environments_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EnvironmentWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EnvironmentResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_environment_api_environments__environment_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                environment_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["EnvironmentWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EnvironmentResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_environment_config_api_environments_config_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreviewEnvironmentConfigRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EnvironmentConfigPreviewResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_sessions_api_sessions_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ListSessionsResponse"];
                };
            };
        };
    };
    create_session_api_sessions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateSessionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CreateSessionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_api_sessions__session_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GetSessionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_session_api_sessions__session_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rename_session_api_sessions__session_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RenameSessionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_summary_api_sessions__session_id__summary_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionSummaryDTO"] | null;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_page_api_sessions__session_id__run_page_get: {
        parameters: {
            query?: {
                run_page?: "latest" | "before" | "after" | "at";
                run_anchor?: string | null;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GetRunPageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_searchable_messages_api_sessions__session_id__searchable_messages_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SearchableMessagesResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_changes_api_sessions__session_id__changes_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionChangesResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_list_api_sessions__session_id__run_list_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_policy_api_sessions__session_id__environment_policy_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionPolicyDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_session_policy_api_sessions__session_id__environment_policy_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SaveSessionPolicyRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionPolicyDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    preview_session_config_api_sessions__session_id__environment_config_preview_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreviewSessionConfigRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EnvironmentConfigPreviewResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_instruction_text_api_sessions__session_id__instruction_text_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["InstructionTextRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_message_characters_api_sessions__session_id__message_characters_get: {
        parameters: {
            query: {
                ids: number[];
                bucketed?: boolean;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string | null;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_message_bodies_api_sessions__session_id__message_bodies_get: {
        parameters: {
            query: {
                ids: number[];
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_patch_api_sessions__session_id__patches__event_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                event_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_run_event_page_api_sessions__session_id__run_event_page_get: {
        parameters: {
            query?: {
                run_id?: string | null;
                cursor?: number;
                summarize_patches?: boolean;
                /** @description Return run previews and a bounded first page. Continue through history_through when present. */
                page_size?: number;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GetRunEventPageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tool_activity_api_sessions__session_id__runs__run_id__tools_get: {
        parameters: {
            query: {
                through: number;
                cursor?: number;
            };
            header?: never;
            path: {
                session_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ListSessionEventsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_activity_api_sessions__session_id__activity_get: {
        parameters: {
            query?: {
                cursor?: number;
                model_request_id?: number | null;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ListSessionEventsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_event_api_sessions__session_id__events__event_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                event_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SessionTimelineEntryDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tool_execution_api_sessions__session_id__tool_executions__execution_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolExecutionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stream_events_api_sessions__session_id__events_get: {
        parameters: {
            query?: {
                cursor?: number;
                defer_patches?: boolean;
                include_preview?: boolean;
                include_reasoning_preview?: boolean;
                compact?: boolean;
                defer_patch_inputs?: boolean;
                run_id?: string | null;
                summarize_patches?: boolean;
                through?: number | null;
            };
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_run_api_sessions__session_id__runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_message_api_sessions__session_id__messages_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SendMessageRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SendMessageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_follow_up_api_sessions__session_id__runs__run_id__follow_ups_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SendFollowUpRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_queued_run_api_sessions__session_id__runs__run_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stop_run_api_sessions__session_id__runs__run_id__stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_model_profiles_api_model_profiles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CodingModelProfileDTO"][];
                };
            };
        };
    };
    publication_approvals_api_sessions__session_id__publication_approvals_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PublicationApprovalsDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publication_diff_api_sessions__session_id__publication_approvals__approval_id__diff_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PublicationDiffDTO"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_publication_api_sessions__session_id__publication_approvals_revoke_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PublicationScopeDTO"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    set_managed_target_api_sessions__session_id__managed_targets_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SetManagedTargetRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    decide_publication_api_sessions__session_id__publication_approvals__approval_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DecidePublicationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
