# Contract-pack tools (853) — by section

> Source: `am-core-services/services/am-mcp-server/contract-packs/services/<service>/tools.json` (generated from each service's OpenAPI). Counted 853 tools in 25 sections on 2026-12-19.
> These are **not** the curated MCP `@Tool`s (27 reads in `MarketTools`, `PortfolioTools`, etc.). They are raw, auto-named API wrappers. Fin AI ignores them unless `FIN_CONTRACT_MCP_TOOLS_ENABLED=true`, and then loads at most 40 (`FIN_CONTRACT_MCP_TOOL_LIMIT`).
> Referenced by [`FIN_AGENTS_2_TOOL_PLAN.md`](./FIN_AGENTS_2_TOOL_PLAN.md): "do not dump 853 packs into fin-agent".

## Summary

| # | Section (service) | Tools | Fin AI prefix allowed? |
|--:|---|--:|---|
| 1 | [`am-analysis`](#am-analysis) | 4 | **Yes** (finance-safe) |
| 2 | [`am-api-gateway`](#am-api-gateway) | 28 | No |
| 3 | [`am-asrax-corp`](#am-asrax-corp) | 41 | No |
| 4 | [`am-cloudinary-manager`](#am-cloudinary-manager) | 5 | No |
| 5 | [`am-db-agent`](#am-db-agent) | 5 | No |
| 6 | [`am-document-processor`](#am-document-processor) | 7 | No |
| 7 | [`am-email-extractor`](#am-email-extractor) | 7 | No |
| 8 | [`am-fin-agent`](#am-fin-agent) | 8 | No |
| 9 | [`am-identity`](#am-identity) | 47 | No |
| 10 | [`am-logging`](#am-logging) | 6 | No |
| 11 | [`am-market-data`](#am-market-data) | 104 | **Yes** (finance-safe) |
| 12 | [`am-mcp-server`](#am-mcp-server) | 29 | No |
| 13 | [`am-news`](#am-news) | 11 | No |
| 14 | [`am-notification`](#am-notification) | 12 | No |
| 15 | [`am-oms`](#am-oms) | 16 | **Yes** (finance-safe) |
| 16 | [`am-parser`](#am-parser) | 29 | No |
| 17 | [`am-portfolio`](#am-portfolio) | 53 | **Yes** (finance-safe) |
| 18 | [`am-qa-agents`](#am-qa-agents) | 136 | No |
| 19 | [`am-qa-agents-specs`](#am-qa-agents-specs) | 136 | No |
| 20 | [`am-subscription`](#am-subscription) | 19 | No |
| 21 | [`am-support-agent`](#am-support-agent) | 21 | No |
| 22 | [`am-tool-agent`](#am-tool-agent) | 13 | No |
| 23 | [`am-trade-management-service`](#am-trade-management-service) | 98 | **Yes** (finance-safe) |
| 24 | [`am-ui-test-agent`](#am-ui-test-agent) | 6 | No |
| 25 | [`am-user-platform`](#am-user-platform) | 12 | **Yes** (finance-safe) |
| | **Total** | **853** | Allowed sections hold 287 |

## Why this matters for the "never delete a portfolio" rule

The finance-allowed prefixes are `api_am_portfolio_`, `api_am_market_data_`, `api_am_trade_management_service_`, `api_am_analysis_`, `api_am_user_platform_` and `api_am_oms_`. If the contract-pack flag were ever turned on, these sections would expose **19 DELETE tools** to the agent, with no confirm step. The plan's deny-list (step 3.10b) must block them. The complete list is below.

| Section | Tool | Path |
|---|---|---|
| am-market-data | `api_am_market_data_deleteWatchlist` | `/v1/watchlists/{watchlistId}` |
| am-market-data | `api_am_market_data_removeStockFromWatchlist` | `/v1/watchlists/{watchlistId}/items/{symbol}` |
| am-portfolio | `api_am_portfolio_deleteBasketDraft` | `/v1/basket/drafts/{draftId}` |
| am-portfolio | `api_am_portfolio_deleteBasket` | `/v1/basket/{basketId}` |
| am-portfolio | `api_am_portfolio_dismissDemoPortfolio` | `/v1/portfolios/demo` |
| am-portfolio | `api_am_portfolio_deleteSnapshot` | `/v1/portfolios/dev/snapshot` |
| am-trade-management-service | `api_am_trade_management_service_deleteTradeReplay` | `/v1/analytics/trade-replays/{replayId}` |
| am-trade-management-service | `api_am_trade_management_service_deleteMultipleFilters` | `/v1/filters/bulk` |
| am-trade-management-service | `api_am_trade_management_service_deleteFilter` | `/v1/filters/{filterId}` |
| am-trade-management-service | `api_am_trade_management_service_deleteTemplate` | `/v1/journal-templates/{templateId}` |
| am-trade-management-service | `api_am_trade_management_service_deleteJournalEntry` | `/v1/journal/{entryId}` |
| am-trade-management-service | `api_am_trade_management_service_removeAttachment` | `/v1/journal/{entryId}/attachments` |
| am-trade-management-service | `api_am_trade_management_service_deleteNotebookItem` | `/v1/notebook/items/{itemId}` |
| am-trade-management-service | `api_am_trade_management_service_deleteNotebookTag` | `/v1/notebook/tags/{tagId}` |
| am-trade-management-service | `api_am_trade_management_service_deletePortfolio` | `/v1/portfolios/{portfolioId}` |
| am-trade-management-service | `api_am_trade_management_service_deleteTradeSummary` | `/v1/trade-summary/{id}` |
| am-trade-management-service | `api_am_trade_management_service_deleteTrade` | `/v1/trades/details/{tradeId}` |
| am-user-platform | `api_am_user_platform_delete_session_v1_user_platform_ai_sessions__session_id__delete` | `/v1/user-platform/ai/sessions/{session_id}` |
| am-user-platform | `api_am_user_platform_purge_user_ai_data_internal_ai_users__user_id__data_delete` | `/internal/ai/users/{user_id}/data` |

Method counts (all sections): GET 400, POST 325, DELETE 54, PUT 45, PATCH 17, OPTIONS 8, HEAD 4.

Note: `am-qa-agents` and `am-qa-agents-specs` have 136 tools each with different names; they look like two packs for the same API, so the real unique count may be lower than 853.

---

## am-analysis

4 tools · Fin AI: **allowed prefix** `api_am_analysis_` (still off by default)

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_analysis_getTopMoversByEntity` | GET | `/api/v1/analysis/{type}/{id}/top-movers` | analysis-controller |
| 2 | `api_am_analysis_getPerformance` | GET | `/api/v1/analysis/{type}/{id}/performance` | analysis-controller |
| 3 | `api_am_analysis_getAllocation` | GET | `/api/v1/analysis/{type}/{id}/allocation` | analysis-controller |
| 4 | `api_am_analysis_getTopMoversByCategory` | GET | `/api/v1/analysis/{type}/top-movers` | analysis-controller |

## am-api-gateway

28 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_api_gateway_health_check_health_get` | GET | `/health` | System |
| 2 | `api_am_api_gateway_health_check_router_health_get` | GET | `/router/health` | System |
| 3 | `api_am_api_gateway_root__get` | GET | `/` | System |
| 4 | `api_am_api_gateway_root_router_get` | GET | `/router` | System |
| 5 | `api_am_api_gateway_dynamic_proxy_am__service_name___path__get` | GET | `/am/{service_name}/{path}` | Proxy |
| 6 | `api_am_api_gateway_dynamic_proxy_am__service_name___path__post` | POST | `/am/{service_name}/{path}` | Proxy |
| 7 | `api_am_api_gateway_dynamic_proxy_am__service_name___path__put` | PUT | `/am/{service_name}/{path}` | Proxy |
| 8 | `api_am_api_gateway_dynamic_proxy_am__service_name___path__patch` | PATCH | `/am/{service_name}/{path}` | Proxy |
| 9 | `api_am_api_gateway_dynamic_proxy_am__service_name___path__delete` | **DELETE** | `/am/{service_name}/{path}` | Proxy |
| 10 | `api_am_api_gateway_dynamic_proxy_am__service_name___path__options` | OPTIONS | `/am/{service_name}/{path}` | Proxy |
| 11 | `api_am_api_gateway_dynamic_proxy_router_am__service_name___path__get` | GET | `/router/am/{service_name}/{path}` | Proxy |
| 12 | `api_am_api_gateway_dynamic_proxy_router_am__service_name___path__post` | POST | `/router/am/{service_name}/{path}` | Proxy |
| 13 | `api_am_api_gateway_dynamic_proxy_router_am__service_name___path__put` | PUT | `/router/am/{service_name}/{path}` | Proxy |
| 14 | `api_am_api_gateway_dynamic_proxy_router_am__service_name___path__patch` | PATCH | `/router/am/{service_name}/{path}` | Proxy |
| 15 | `api_am_api_gateway_dynamic_proxy_router_am__service_name___path__delete` | **DELETE** | `/router/am/{service_name}/{path}` | Proxy |
| 16 | `api_am_api_gateway_dynamic_proxy_router_am__service_name___path__options` | OPTIONS | `/router/am/{service_name}/{path}` | Proxy |
| 17 | `api_am_api_gateway_dynamic_direct_proxy__first_segment___path__get` | GET | `/{first_segment}/{path}` | Direct Proxy |
| 18 | `api_am_api_gateway_dynamic_direct_proxy__first_segment___path__post` | POST | `/{first_segment}/{path}` | Direct Proxy |
| 19 | `api_am_api_gateway_dynamic_direct_proxy__first_segment___path__put` | PUT | `/{first_segment}/{path}` | Direct Proxy |
| 20 | `api_am_api_gateway_dynamic_direct_proxy__first_segment___path__patch` | PATCH | `/{first_segment}/{path}` | Direct Proxy |
| 21 | `api_am_api_gateway_dynamic_direct_proxy__first_segment___path__delete` | **DELETE** | `/{first_segment}/{path}` | Direct Proxy |
| 22 | `api_am_api_gateway_dynamic_direct_proxy__first_segment___path__options` | OPTIONS | `/{first_segment}/{path}` | Direct Proxy |
| 23 | `api_am_api_gateway_dynamic_direct_proxy_router__first_segment___path__get` | GET | `/router/{first_segment}/{path}` | Direct Proxy |
| 24 | `api_am_api_gateway_dynamic_direct_proxy_router__first_segment___path__post` | POST | `/router/{first_segment}/{path}` | Direct Proxy |
| 25 | `api_am_api_gateway_dynamic_direct_proxy_router__first_segment___path__put` | PUT | `/router/{first_segment}/{path}` | Direct Proxy |
| 26 | `api_am_api_gateway_dynamic_direct_proxy_router__first_segment___path__patch` | PATCH | `/router/{first_segment}/{path}` | Direct Proxy |
| 27 | `api_am_api_gateway_dynamic_direct_proxy_router__first_segment___path__delete` | **DELETE** | `/router/{first_segment}/{path}` | Direct Proxy |
| 28 | `api_am_api_gateway_dynamic_direct_proxy_router__first_segment___path__options` | OPTIONS | `/router/{first_segment}/{path}` | Direct Proxy |

## am-asrax-corp

41 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_asrax_corp_health_health_get` | GET | `/health` |  |
| 2 | `api_am_asrax_corp_get_company_master_api_v1_master_company_get` | GET | `/api/v1/master/company` |  |
| 3 | `api_am_asrax_corp_get_employees_master_api_v1_master_employees_get` | GET | `/api/v1/master/employees` |  |
| 4 | `api_am_asrax_corp_create_employee_master_api_v1_master_employees_post` | POST | `/api/v1/master/employees` |  |
| 5 | `api_am_asrax_corp_get_employee_master_api_v1_master_employees__employee_id__get` | GET | `/api/v1/master/employees/{employee_id}` |  |
| 6 | `api_am_asrax_corp_update_employee_master_api_v1_master_employees__employee_id__put` | PUT | `/api/v1/master/employees/{employee_id}` |  |
| 7 | `api_am_asrax_corp_delete_employee_master_api_v1_master_employees__employee_id__delete` | **DELETE** | `/api/v1/master/employees/{employee_id}` |  |
| 8 | `api_am_asrax_corp_get_employee_profile_api_v1_master_employees__employee_id__profile_get` | GET | `/api/v1/master/employees/{employee_id}/profile` |  |
| 9 | `api_am_asrax_corp_put_employee_profile_api_v1_master_employees__employee_id__profile_put` | PUT | `/api/v1/master/employees/{employee_id}/profile` |  |
| 10 | `api_am_asrax_corp_get_employee_documents_api_v1_master_employees__employee_id__documents_get` | GET | `/api/v1/master/employees/{employee_id}/documents` |  |
| 11 | `api_am_asrax_corp_post_employee_document_api_v1_master_employees__employee_id__documents_post` | POST | `/api/v1/master/employees/{employee_id}/documents` |  |
| 12 | `api_am_asrax_corp_post_employee_document_base64_api_v1_master_employees__employee_id__documents_` | POST | `/api/v1/master/employees/{employee_id}/documents/base64` |  |
| 13 | `api_am_asrax_corp_download_employee_document_api_v1_master_employees__employee_id__documents__do` | GET | `/api/v1/master/employees/{employee_id}/documents/{doc_id}` |  |
| 14 | `api_am_asrax_corp_remove_employee_document_api_v1_master_employees__employee_id__documents__doc_` | **DELETE** | `/api/v1/master/employees/{employee_id}/documents/{doc_id}` |  |
| 15 | `api_am_asrax_corp_download_id_card_api_v1_master_employees__employee_id__id_card_get` | GET | `/api/v1/master/employees/{employee_id}/id-card` |  |
| 16 | `api_am_asrax_corp_get_employee_payslips_api_v1_master_employees__employee_id__payslips_get` | GET | `/api/v1/master/employees/{employee_id}/payslips` |  |
| 17 | `api_am_asrax_corp_resend_payslip_email_api_v1_master_employees__employee_id__payslips_resend_ema` | POST | `/api/v1/master/employees/{employee_id}/payslips/resend-email` |  |
| 18 | `api_am_asrax_corp_payroll_preview_api_v1_payroll_preview_post` | POST | `/api/v1/payroll/preview` |  |
| 19 | `api_am_asrax_corp_list_payslips_api_v1_payslips_get` | GET | `/api/v1/payslips` |  |
| 20 | `api_am_asrax_corp_download_payslip_api_v1_payslips__employee_id___period__get` | GET | `/api/v1/payslips/{employee_id}/{period}` |  |
| 21 | `api_am_asrax_corp_upload_payslip_api_v1_payslips__employee_id___period__post` | POST | `/api/v1/payslips/{employee_id}/{period}` |  |
| 22 | `api_am_asrax_corp_delete_payslip_api_v1_payslips__employee_id___period__delete` | **DELETE** | `/api/v1/payslips/{employee_id}/{period}` |  |
| 23 | `api_am_asrax_corp_payroll_run_api_v1_payroll_run_post` | POST | `/api/v1/payroll/run` |  |
| 24 | `api_am_asrax_corp_leave_balances_api_v1_leave_balances_get` | GET | `/api/v1/leave/balances` |  |
| 25 | `api_am_asrax_corp_leave_balance_one_api_v1_leave_balances__employee_id__get` | GET | `/api/v1/leave/balances/{employee_id}` |  |
| 26 | `api_am_asrax_corp_leave_balance_put_api_v1_leave_balances__employee_id__put` | PUT | `/api/v1/leave/balances/{employee_id}` |  |
| 27 | `api_am_asrax_corp_leave_calendar_api_v1_leave_calendar_get` | GET | `/api/v1/leave/calendar` |  |
| 28 | `api_am_asrax_corp_leave_entries_api_v1_leave_entries_get` | GET | `/api/v1/leave/entries` |  |
| 29 | `api_am_asrax_corp_leave_apply_api_v1_leave_entries_post` | POST | `/api/v1/leave/entries` |  |
| 30 | `api_am_asrax_corp_leave_approve_api_v1_leave_entries__entry_id__approve_post` | POST | `/api/v1/leave/entries/{entry_id}/approve` |  |
| 31 | `api_am_asrax_corp_leave_reject_api_v1_leave_entries__entry_id__reject_post` | POST | `/api/v1/leave/entries/{entry_id}/reject` |  |
| 32 | `api_am_asrax_corp_leave_cancel_api_v1_leave_entries__entry_id__cancel_post` | POST | `/api/v1/leave/entries/{entry_id}/cancel` |  |
| 33 | `api_am_asrax_corp_leave_quarterly_report_api_v1_leave_report__employee_id__get` | GET | `/api/v1/leave/report/{employee_id}` |  |
| 34 | `api_am_asrax_corp_leave_month_impact_api_v1_leave_month_impact__employee_id__get` | GET | `/api/v1/leave/month-impact/{employee_id}` |  |
| 35 | `api_am_asrax_corp_generate_offer_letter_api_v1_generate_offer_letter_post` | POST | `/api/v1/generate/offer-letter` |  |
| 36 | `api_am_asrax_corp_generate_payslip_api_v1_generate_payslip_post` | POST | `/api/v1/generate/payslip` |  |
| 37 | `api_am_asrax_corp_generate_amfi_pack_api_v1_generate_amfi_mfd_pack_post` | POST | `/api/v1/generate/amfi-mfd-pack` |  |
| 38 | `api_am_asrax_corp_generate_board_resolution_api_v1_generate_board_resolution_post` | POST | `/api/v1/generate/board-resolution` |  |
| 39 | `api_am_asrax_corp_generate_share_certificate_api_v1_generate_share_certificate_post` | POST | `/api/v1/generate/share-certificate` |  |
| 40 | `api_am_asrax_corp_receive_webhook_webhooks__provider__post` | POST | `/webhooks/{provider}` | webhooks |
| 41 | `api_am_asrax_corp_list_webhook_providers_webhooks__get` | GET | `/webhooks/` | webhooks |

## am-cloudinary-manager

5 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_cloudinary_manager_uploadFile` | POST | `/v1/cloudinary/upload` | Cloudinary API |
| 2 | `api_am_cloudinary_manager_generateSignature` | POST | `/v1/cloudinary/signature` | Cloudinary API |
| 3 | `api_am_cloudinary_manager_listResources` | GET | `/v1/cloudinary/resources` | Cloudinary API |
| 4 | `api_am_cloudinary_manager_getResource` | GET | `/v1/cloudinary/resources/{*publicId}` | Cloudinary API |
| 5 | `api_am_cloudinary_manager_deleteResource` | **DELETE** | `/v1/cloudinary/resources/{*publicId}` | Cloudinary API |

## am-db-agent

5 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_db_agent_db_query_api_v1_db_query_post` | POST | `/api/v1/db/query` |  |
| 2 | `api_am_db_agent_db_plan_api_v1_db_plan_post` | POST | `/api/v1/db/plan` |  |
| 3 | `api_am_db_agent_db_execute_api_v1_db_execute_post` | POST | `/api/v1/db/execute` |  |
| 4 | `api_am_db_agent_health_health_get` | GET | `/health` |  |
| 5 | `api_am_db_agent_ready_ready_get` | GET | `/ready` |  |

## am-document-processor

7 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_document_processor_processDocument` | POST | `/documents/process` | Documents |
| 2 | `api_am_document_processor_processBatchDocuments` | POST | `/documents/batch-process` | Documents |
| 3 | `api_am_document_processor_getProcessingStatus` | GET | `/documents/status/{processId}` | Documents |
| 4 | `api_am_document_processor_submitBatchSync` | POST | `/documents/sync` | Documents |
| 5 | `api_am_document_processor_getBatchSyncStatus` | GET | `/documents/sync/{batchId}/status` | Documents |
| 6 | `api_am_document_processor_streamBatchSyncProgress` | GET | `/documents/sync/{batchId}/stream` | Documents |
| 7 | `api_am_document_processor_getSupportedDocumentTypes` | GET | `/documents/types` | Documents |

## am-email-extractor

7 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_email_extractor_get_api_v1_health` | GET | `/api/v1/health` |  |
| 2 | `api_am_email_extractor_get_api_v1_brokers` | GET | `/api/v1/brokers` |  |
| 3 | `api_am_email_extractor_get_api_v1_gmail_connect` | GET | `/api/v1/gmail/connect` |  |
| 4 | `api_am_email_extractor_get_api_v1_gmail_status` | GET | `/api/v1/gmail/status` |  |
| 5 | `api_am_email_extractor_delete_api_v1_gmail_disconnect` | **DELETE** | `/api/v1/gmail/disconnect` |  |
| 6 | `api_am_email_extractor_get_api_v1_extract_gmail__broker` | GET | `/api/v1/extract/gmail/{broker}` |  |
| 7 | `api_am_email_extractor_post_api_v1_extract_upload__broker` | POST | `/api/v1/extract/upload/{broker}` |  |

## am-fin-agent

8 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_fin_agent_root__get` | GET | `/` |  |
| 2 | `api_am_fin_agent_chat_api_v1_ai_chat_post` | POST | `/api/v1/ai/chat` |  |
| 3 | `api_am_fin_agent_chat_stream_api_v1_ai_chat_stream_get` | GET | `/api/v1/ai/chat/stream` |  |
| 4 | `api_am_fin_agent_chat_stream_api_v1_ai_chat_stream_post` | POST | `/api/v1/ai/chat/stream` |  |
| 5 | `api_am_fin_agent_feedback_api_v1_ai_feedback_post` | POST | `/api/v1/ai/feedback` |  |
| 6 | `api_am_fin_agent_confirm_action_api_v1_ai_actions_confirm_post` | POST | `/api/v1/ai/actions/confirm` |  |
| 7 | `api_am_fin_agent_health_health_get` | GET | `/health` |  |
| 8 | `api_am_fin_agent_ready_ready_get` | GET | `/ready` |  |

## am-identity

47 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_identity_health_health_get` | GET | `/health` |  |
| 2 | `api_am_identity_register_user_auth_register_post` | POST | `/auth/register` | auth |
| 3 | `api_am_identity_login_auth_login_post` | POST | `/auth/login` | auth |
| 4 | `api_am_identity_login_otp_auth_login_otp_post` | POST | `/auth/login/otp` | auth |
| 5 | `api_am_identity_google_auth_url_auth_google_url_post` | POST | `/auth/google/url` | auth |
| 6 | `api_am_identity_google_callback_auth_google_callback_post` | POST | `/auth/google/callback` | auth |
| 7 | `api_am_identity_google_token_auth_google_token_post` | POST | `/auth/google/token` | auth |
| 8 | `api_am_identity_refresh_auth_refresh_post` | POST | `/auth/refresh` | auth |
| 9 | `api_am_identity_logout_auth_logout_post` | POST | `/auth/logout` | auth |
| 10 | `api_am_identity_password_reset_auth_password_reset_post` | POST | `/auth/password-reset` | auth |
| 11 | `api_am_identity_password_reset_confirm_auth_password_reset_confirm_post` | POST | `/auth/password-reset/confirm` | auth |
| 12 | `api_am_identity_resend_verify_email_auth_verify_email_resend_post` | POST | `/auth/verify-email/resend` | auth |
| 13 | `api_am_identity_confirm_verify_email_auth_verify_email_confirm_post` | POST | `/auth/verify-email/confirm` | auth |
| 14 | `api_am_identity_change_password_auth_change_password_post` | POST | `/auth/change-password` | auth |
| 15 | `api_am_identity_start_device_link_auth_device_link_start_post` | POST | `/auth/device-link/start` | device-link |
| 16 | `api_am_identity_device_link_status_auth_device_link__device_link_id__status_get` | GET | `/auth/device-link/{device_link_id}/status` | device-link |
| 17 | `api_am_identity_device_link_preview_auth_device_link__device_link_id__preview_get` | GET | `/auth/device-link/{device_link_id}/preview` | device-link |
| 18 | `api_am_identity_device_link_approve_auth_device_link__device_link_id__approve_post` | POST | `/auth/device-link/{device_link_id}/approve` | device-link |
| 19 | `api_am_identity_device_link_deny_auth_device_link__device_link_id__deny_post` | POST | `/auth/device-link/{device_link_id}/deny` | device-link |
| 20 | `api_am_identity_device_link_cancel_auth_device_link__device_link_id__cancel_post` | POST | `/auth/device-link/{device_link_id}/cancel` | device-link |
| 21 | `api_am_identity_web_otp_send_auth_web_otp_send_post` | POST | `/auth/web/otp/send` | web-otp |
| 22 | `api_am_identity_web_otp_verify_auth_web_otp_verify_post` | POST | `/auth/web/otp/verify` | web-otp |
| 23 | `api_am_identity_step_up_auth_step_up_post` | POST | `/auth/step-up` | step-up |
| 24 | `api_am_identity_bff_me_bff_me_get` | GET | `/bff/me` | bff |
| 25 | `api_am_identity_bff_audit_bff_audit_get` | GET | `/bff/audit` | bff |
| 26 | `api_am_identity_get_me_users_me_get` | GET | `/users/me` | users |
| 27 | `api_am_identity_request_deletion_users_me_request_deletion_post` | POST | `/users/me/request-deletion` | users |
| 28 | `api_am_identity_restore_account_users_me_restore_post` | POST | `/users/me/restore` | users |
| 29 | `api_am_identity_update_my_settings_users_me_settings_patch` | PATCH | `/users/me/settings` | users |
| 30 | `api_am_identity_list_security_events_users_me_security_events_get` | GET | `/users/me/security-events` | users |
| 31 | `api_am_identity_acknowledge_security_event_users_me_security_events__event_id__ack_post` | POST | `/users/me/security-events/{event_id}/ack` | users |
| 32 | `api_am_identity_list_login_sessions_users_me_login_sessions_get` | GET | `/users/me/login-sessions` | users |
| 33 | `api_am_identity_revoke_all_login_sessions_users_me_login_sessions_delete` | **DELETE** | `/users/me/login-sessions` | users |
| 34 | `api_am_identity_revoke_login_session_users_me_login_sessions__session_id__delete` | **DELETE** | `/users/me/login-sessions/{session_id}` | users |
| 35 | `api_am_identity_list_roles_admin_roles_get` | GET | `/admin/roles` | admin |
| 36 | `api_am_identity_list_users_admin_users_get` | GET | `/admin/users` | admin |
| 37 | `api_am_identity_create_user_admin_users_post` | POST | `/admin/users` | admin |
| 38 | `api_am_identity_get_user_admin_users__user_id__get` | GET | `/admin/users/{user_id}` | admin |
| 39 | `api_am_identity_update_user_admin_users__user_id__patch` | PATCH | `/admin/users/{user_id}` | admin |
| 40 | `api_am_identity_set_enabled_admin_users__user_id__enabled_post` | POST | `/admin/users/{user_id}/enabled` | admin |
| 41 | `api_am_identity_send_verify_email_admin_users__user_id__send_verify_email_post` | POST | `/admin/users/{user_id}/send-verify-email` | admin |
| 42 | `api_am_identity_logout_user_admin_users__user_id__logout_post` | POST | `/admin/users/{user_id}/logout` | admin |
| 43 | `api_am_identity_add_roles_admin_users__user_id__roles_post` | POST | `/admin/users/{user_id}/roles` | admin |
| 44 | `api_am_identity_replace_roles_admin_users__user_id__roles_put` | PUT | `/admin/users/{user_id}/roles` | admin |
| 45 | `api_am_identity_remove_role_admin_users__user_id__roles__role__delete` | **DELETE** | `/admin/users/{user_id}/roles/{role}` | admin |
| 46 | `api_am_identity_get_internal_user_internal_users__user_id__get` | GET | `/internal/users/{user_id}` | internal |
| 47 | `api_am_identity_issue_service_token_internal_auth_service_token_post` | POST | `/internal/auth/service-token` | internal |

## am-logging

6 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_logging_list_logs_v1_logs_get` | GET | `/v1/logs` | Logs |
| 2 | `api_am_logging_ingest_log_v1_logs_post` | POST | `/v1/logs` | Logs |
| 3 | `api_am_logging_ingest_telemetry_v1_telemetry_events_post` | POST | `/v1/telemetry/events` | Telemetry |
| 4 | `api_am_logging_get_log_v1_logs__trace_id__get` | GET | `/v1/logs/{trace_id}` | Logs |
| 5 | `api_am_logging_update_log_status_v1_logs__trace_id__put` | PUT | `/v1/logs/{trace_id}` | Logs |
| 6 | `api_am_logging_health_health_get` | GET | `/health` | System |

## am-market-data

104 tools · Fin AI: **allowed prefix** `api_am_market_data_` (still off by default)

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_market_data_getBalanceSheet` | GET | `/api/v1/stocks/{symbol}/balance-sheet` | StockPortfolio |
| 2 | `api_am_market_data_get_api_v1_stocks__symbol__board_of_directors` | GET | `/api/v1/stocks/{symbol}/board-of-directors` | StockPortfolio |
| 3 | `api_am_market_data_get_api_v1_stocks__symbol__cash_flow` | GET | `/api/v1/stocks/{symbol}/cash-flow` | StockPortfolio |
| 4 | `api_am_market_data_get_api_v1_stocks__symbol__factsheet_dividend` | GET | `/api/v1/stocks/{symbol}/factsheet-dividend` | StockPortfolio |
| 5 | `api_am_market_data_get_api_v1_stocks__symbol__profit_and_loss` | GET | `/api/v1/stocks/{symbol}/profit-and-loss` | StockPortfolio |
| 6 | `api_am_market_data_get_api_v1_stocks__symbol__quaterly_financials` | GET | `/api/v1/stocks/{symbol}/quaterly-financials` | StockPortfolio |
| 7 | `api_am_market_data_checkAllEndpoints` | GET | `/health/check/all` | ApiHealth |
| 8 | `api_am_market_data_checkEndpoint` | GET | `/health/check/{endpointId}` | ApiHealth |
| 9 | `api_am_market_data_getOverallStatus` | GET | `/health/status` | ApiHealth |
| 10 | `api_am_market_data_getHealthStatus` | GET | `/health/{endpointId}` | ApiHealth |
| 11 | `api_am_market_data_scrapeCookies` | GET | `/scraper/cookies` | CookieScraper |
| 12 | `api_am_market_data_getAllApiResponses` | GET | `/tradebrain/api-responses` | TradeBrain |
| 13 | `api_am_market_data_getAllEndpoints` | GET | `/tradebrain/endpoints` | TradeBrain |
| 14 | `api_am_market_data_getEndpoint` | GET | `/tradebrain/endpoints/{endpointId}` | TradeBrain |
| 15 | `api_am_market_data_checkEndpointsHealth` | GET | `/tradebrain/health` | TradeBrain |
| 16 | `api_am_market_data_getAllIndices` | GET | `/tradebrain/indices` | TradeBrain |
| 17 | `api_am_market_data_getStockDetails` | GET | `/tradebrain/stock/{symbol}` | TradeBrain |
| 18 | `api_am_market_data_startIngestion` | POST | `/v1/admin/ingestion/start` | MarketDataAdmin |
| 19 | `api_am_market_data_stopIngestion` | POST | `/v1/admin/ingestion/stop` | MarketDataAdmin |
| 20 | `api_am_market_data_getLogs` | GET | `/v1/admin/logs` | MarketDataAdmin |
| 21 | `api_am_market_data_getJobDetails` | GET | `/v1/admin/logs/{jobId}` | MarketDataAdmin |
| 22 | `api_am_market_data_setNseCookies` | PUT | `/v1/admin/nse/cookies` | MarketDataAdmin |
| 23 | `api_am_market_data_getNseCookiesStatus` | GET | `/v1/admin/nse/cookies/status` | MarketDataAdmin |
| 24 | `api_am_market_data_triggerCookieRefresh` | POST | `/v1/admin/scheduler/cookie/refresh` | MarketDataAdmin |
| 25 | `api_am_market_data_triggerEveningIndicesFetch` | POST | `/v1/admin/scheduler/indices/evening` | MarketDataAdmin |
| 26 | `api_am_market_data_forceTriggerIndicesProcessing` | POST | `/v1/admin/scheduler/indices/force-process` | MarketDataAdmin |
| 27 | `api_am_market_data_triggerMorningIndicesFetch` | POST | `/v1/admin/scheduler/indices/morning` | MarketDataAdmin |
| 28 | `api_am_market_data_triggerIndicesProcessing` | POST | `/v1/admin/scheduler/indices/process` | MarketDataAdmin |
| 29 | `api_am_market_data_triggerIndicesRetry` | POST | `/v1/admin/scheduler/indices/retry` | MarketDataAdmin |
| 30 | `api_am_market_data_triggerMarketClose` | POST | `/v1/admin/scheduler/market/close` | MarketDataAdmin |
| 31 | `api_am_market_data_triggerMarketOpen` | POST | `/v1/admin/scheduler/market/open` | MarketDataAdmin |
| 32 | `api_am_market_data_triggerPreviousCloseFetch` | POST | `/v1/admin/scheduler/prev-close/trigger` | MarketDataAdmin |
| 33 | `api_am_market_data_triggerRedisCleanup` | POST | `/v1/admin/scheduler/redis/cleanup` | MarketDataAdmin |
| 34 | `api_am_market_data_triggerStreamerStart` | POST | `/v1/admin/scheduler/streamer/start` | MarketDataAdmin |
| 35 | `api_am_market_data_triggerStreamerStop` | POST | `/v1/admin/scheduler/streamer/stop` | MarketDataAdmin |
| 36 | `api_am_market_data_refreshSymbolUniverse` | POST | `/v1/admin/scheduler/symbols/refresh` | MarketDataAdmin |
| 37 | `api_am_market_data_triggerGlobalSync` | POST | `/v1/admin/sync/global` | MarketDataAdmin |
| 38 | `api_am_market_data_triggerHistoricalSync` | POST | `/v1/admin/sync/historical` | MarketDataAdmin |
| 39 | `api_am_market_data_syncIpo` | POST | `/v1/admin/sync/ipo` | MarketDataAdmin |
| 40 | `api_am_market_data_syncMarketCalendar` | POST | `/v1/admin/sync/market-calendar` | MarketDataAdmin |
| 41 | `api_am_market_data_calculateBreakeven` | GET | `/v1/brokerage/breakeven` | BrokerageCalculator |
| 42 | `api_am_market_data_calculateBrokerage` | POST | `/v1/brokerage/calculate` | BrokerageCalculator |
| 43 | `api_am_market_data_post_v1_brokerage_calculate_async` | POST | `/v1/brokerage/calculate-async` | BrokerageCalculator |
| 44 | `api_am_market_data_get_v1_fundamentals__symbol_` | GET | `/v1/fundamentals/{symbol}` | FundamentalAnalysis |
| 45 | `api_am_market_data_get_v1_fundamentals__symbol__analytics` | GET | `/v1/fundamentals/{symbol}/analytics` | FundamentalAnalysis |
| 46 | `api_am_market_data_get_v1_fundamentals__symbol__corporate_actions` | GET | `/v1/fundamentals/{symbol}/corporate-actions` | FundamentalAnalysis |
| 47 | `api_am_market_data_get_v1_fundamentals__symbol__financials` | GET | `/v1/fundamentals/{symbol}/financials` | FundamentalAnalysis |
| 48 | `api_am_market_data_get_v1_fundamentals__symbol__peers` | GET | `/v1/fundamentals/{symbol}/peers` | FundamentalAnalysis |
| 49 | `api_am_market_data_get_v1_fundamentals__symbol__profile` | GET | `/v1/fundamentals/{symbol}/profile` | FundamentalAnalysis |
| 50 | `api_am_market_data_get_v1_fundamentals__symbol__ratios` | GET | `/v1/fundamentals/{symbol}/ratios` | FundamentalAnalysis |
| 51 | `api_am_market_data_get_v1_fundamentals__symbol__shareholding` | GET | `/v1/fundamentals/{symbol}/shareholding` | FundamentalAnalysis |
| 52 | `api_am_market_data_getAvailableIndices` | GET | `/v1/indices/available` | MarketIndex |
| 53 | `api_am_market_data_post_v1_indices_batch` | POST | `/v1/indices/batch` | MarketIndex |
| 54 | `api_am_market_data_getAvailableGlobalIndices` | GET | `/v1/indices/global/available` | MarketIndex |
| 55 | `api_am_market_data_searchInstruments` | POST | `/v1/instruments/search` | Instrument |
| 56 | `api_am_market_data_updateInstruments` | POST | `/v1/instruments/update` | Instrument |
| 57 | `api_am_market_data_get_v1_ipo` | GET | `/v1/ipo` | Ipo |
| 58 | `api_am_market_data_syncMeta` | GET | `/v1/ipo/meta/sync` | Ipo |
| 59 | `api_am_market_data_bySymbol` | GET | `/v1/ipo/{symbol}` | Ipo |
| 60 | `api_am_market_data_detail` | GET | `/v1/ipo/{symbol}/{openDate}` | Ipo |
| 61 | `api_am_market_data_subscription` | GET | `/v1/ipo/{symbol}/{openDate}/subscription` | Ipo |
| 62 | `api_am_market_data_post_v1_margin_calculate` | POST | `/v1/margin/calculate` | MarginCalculator |
| 63 | `api_am_market_data_post_v1_margin_calculate_async` | POST | `/v1/margin/calculate-async` | MarginCalculator |
| 64 | `api_am_market_data_holidays` | GET | `/v1/market-calendar/holidays` | MarketCalendar |
| 65 | `api_am_market_data_holiday` | GET | `/v1/market-calendar/holidays/{date}` | MarketCalendar |
| 66 | `api_am_market_data_status` | GET | `/v1/market-calendar/status` | MarketCalendar |
| 67 | `api_am_market_data_timings` | GET | `/v1/market-calendar/timings` | MarketCalendar |
| 68 | `api_am_market_data_getLoginUrl` | GET | `/v1/market-data/auth/login-url` | MarketData |
| 69 | `api_am_market_data_logout` | POST | `/v1/market-data/auth/logout` | MarketData |
| 70 | `api_am_market_data_generateSession` | GET | `/v1/market-data/auth/session` | MarketData |
| 71 | `api_am_market_data_getHistoricalData` | POST | `/v1/market-data/historical-data` | MarketData |
| 72 | `api_am_market_data_get_v1_market_data_ipo` | GET | `/v1/market-data/ipo` | UpstoxIpo |
| 73 | `api_am_market_data_triggerSync` | POST | `/v1/market-data/ipo/admin/sync` | UpstoxIpo |
| 74 | `api_am_market_data_get_v1_market_data_ipo_counts` | GET | `/v1/market-data/ipo/counts` | UpstoxIpo |
| 75 | `api_am_market_data_get_v1_market_data_ipo__id_` | GET | `/v1/market-data/ipo/{id}` | UpstoxIpo |
| 76 | `api_am_market_data_getLiveLTP` | GET | `/v1/market-data/live-ltp` | MarketData |
| 77 | `api_am_market_data_getLivePrices` | GET | `/v1/market-data/live-prices` | MarketData |
| 78 | `api_am_market_data_getMutualFundDetails` | GET | `/v1/market-data/mutual-fund/{schemeCode}` | MarketData |
| 79 | `api_am_market_data_getMutualFundNavHistory` | GET | `/v1/market-data/mutual-fund/{schemeCode}/history` | MarketData |
| 80 | `api_am_market_data_post_v1_market_data_ohlc` | POST | `/v1/market-data/ohlc` | MarketData |
| 81 | `api_am_market_data_getOptionChain` | GET | `/v1/market-data/option-chain` | MarketData |
| 82 | `api_am_market_data_getQuotes` | GET | `/v1/market-data/quotes` | MarketData |
| 83 | `api_am_market_data_post_v1_market_data_quotes` | POST | `/v1/market-data/quotes` | MarketData |
| 84 | `api_am_market_data_connect` | POST | `/v1/market-data/stream/connect` | MarketDataStream |
| 85 | `api_am_market_data_disconnect` | POST | `/v1/market-data/stream/disconnect` | MarketDataStream |
| 86 | `api_am_market_data_initiate` | POST | `/v1/market-data/stream/initiate` | MarketDataStream |
| 87 | `api_am_market_data_getSymbolsForExchange` | GET | `/v1/market-data/symbols/{exchange}` | MarketData |
| 88 | `api_am_market_data_getChangeOi` | GET | `/v1/market-info/change-oi` | MarketInfo |
| 89 | `api_am_market_data_getDii` | GET | `/v1/market-info/dii` | MarketInfo |
| 90 | `api_am_market_data_getFii` | GET | `/v1/market-info/fii` | MarketInfo |
| 91 | `api_am_market_data_getFlowsOverview` | GET | `/v1/market-info/flows-overview` | MarketInfo |
| 92 | `api_am_market_data_getOi` | GET | `/v1/market-info/oi` | MarketInfo |
| 93 | `api_am_market_data_listSchedulers` | GET | `/v1/scheduler/jobs` | Scheduler |
| 94 | `api_am_market_data_triggerScheduler` | POST | `/v1/scheduler/trigger/{jobName}` | Scheduler |
| 95 | `api_am_market_data_batchSearch` | POST | `/v1/securities/batch-search` | Security |
| 96 | `api_am_market_data_bulkUpdate` | POST | `/v1/securities/bulk-update` | Security |
| 97 | `api_am_market_data_search` | GET | `/v1/securities/search` | Security |
| 98 | `api_am_market_data_searchAdvanced` | POST | `/v1/securities/search` | Security |
| 99 | `api_am_market_data_checkSymbolAcrossWatchlists` | GET | `/v1/watchlists/check/{symbol}` | Watchlist |
| 100 | `api_am_market_data_renameWatchlist` | PUT | `/v1/watchlists/{watchlistId}` | Watchlist |
| 101 | `api_am_market_data_deleteWatchlist` | **DELETE** | `/v1/watchlists/{watchlistId}` | Watchlist |
| 102 | `api_am_market_data_getWatchlistItems` | GET | `/v1/watchlists/{watchlistId}/items` | Watchlist |
| 103 | `api_am_market_data_addStockToWatchlist` | POST | `/v1/watchlists/{watchlistId}/items` | Watchlist |
| 104 | `api_am_market_data_removeStockFromWatchlist` | **DELETE** | `/v1/watchlists/{watchlistId}/items/{symbol}` | Watchlist |

## am-mcp-server

29 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_mcp_server_health` | GET | `/actuator/health` | actuator |
| 2 | `api_am_mcp_server_ask_finance_agent` | POST | `/tools/ask_finance_agent` | mcp-tools |
| 3 | `api_am_mcp_server_calculate_basket_quantities` | POST | `/tools/calculate_basket_quantities` | mcp-tools |
| 4 | `api_am_mcp_server_filter_trades` | POST | `/tools/filter_trades` | mcp-tools |
| 5 | `api_am_mcp_server_get_basket_allocations` | POST | `/tools/get_basket_allocations` | mcp-tools |
| 6 | `api_am_mcp_server_get_basket_exposure` | POST | `/tools/get_basket_exposure` | mcp-tools |
| 7 | `api_am_mcp_server_get_basket_opportunities` | POST | `/tools/get_basket_opportunities` | mcp-tools |
| 8 | `api_am_mcp_server_get_basket_preview` | POST | `/tools/get_basket_preview` | mcp-tools |
| 9 | `api_am_mcp_server_get_historical_data` | POST | `/tools/get_historical_data` | mcp-tools |
| 10 | `api_am_mcp_server_get_holding_detail` | POST | `/tools/get_holding_detail` | mcp-tools |
| 11 | `api_am_mcp_server_get_holdings` | POST | `/tools/get_holdings` | mcp-tools |
| 12 | `api_am_mcp_server_get_indices_data` | POST | `/tools/get_indices_data` | mcp-tools |
| 13 | `api_am_mcp_server_get_market_cap_allocation` | POST | `/tools/get_market_cap_allocation` | mcp-tools |
| 14 | `api_am_mcp_server_get_market_movers` | POST | `/tools/get_market_movers` | mcp-tools |
| 15 | `api_am_mcp_server_get_portfolio_advanced_analytics` | POST | `/tools/get_portfolio_advanced_analytics` | mcp-tools |
| 16 | `api_am_mcp_server_get_portfolio_by_id` | POST | `/tools/get_portfolio_by_id` | mcp-tools |
| 17 | `api_am_mcp_server_get_portfolio_overviews` | POST | `/tools/get_portfolio_overviews` | mcp-tools |
| 18 | `api_am_mcp_server_get_portfolio_summary` | POST | `/tools/get_portfolio_summary` | mcp-tools |
| 19 | `api_am_mcp_server_get_recent_activity` | POST | `/tools/get_recent_activity` | mcp-tools |
| 20 | `api_am_mcp_server_get_sector_allocation` | POST | `/tools/get_sector_allocation` | mcp-tools |
| 21 | `api_am_mcp_server_get_sector_performance` | POST | `/tools/get_sector_performance` | mcp-tools |
| 22 | `api_am_mcp_server_get_stock_quote` | POST | `/tools/get_stock_quote` | mcp-tools |
| 23 | `api_am_mcp_server_get_top_movers` | POST | `/tools/get_top_movers` | mcp-tools |
| 24 | `api_am_mcp_server_get_trade_history` | POST | `/tools/get_trade_history` | mcp-tools |
| 25 | `api_am_mcp_server_get_trade_metrics` | POST | `/tools/get_trade_metrics` | mcp-tools |
| 26 | `api_am_mcp_server_get_trade_portfolio_summaries` | POST | `/tools/get_trade_portfolio_summaries` | mcp-tools |
| 27 | `api_am_mcp_server_get_trades_by_date_range` | POST | `/tools/get_trades_by_date_range` | mcp-tools |
| 28 | `api_am_mcp_server_get_unrealised_pnl` | POST | `/tools/get_unrealised_pnl` | mcp-tools |
| 29 | `api_am_mcp_server_search_instruments` | POST | `/tools/search_instruments` | mcp-tools |

## am-news

11 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_news_health` | GET | `/health` | Health |
| 2 | `api_am_news_ready` | GET | `/ready` | Health |
| 3 | `api_am_news_getCurrentAffairs` | GET | `/v1/current-affairs` | Current affairs |
| 4 | `api_am_news_postInsight` | POST | `/v1/insight` | Insight |
| 5 | `api_am_news_getHoldings` | GET | `/v1/holdings` | Holdings |
| 6 | `api_am_news_startFeed` | POST | `/v1/admin/feed/start` | Admin |
| 7 | `api_am_news_stopFeed` | POST | `/v1/admin/feed/stop` | Admin |
| 8 | `api_am_news_getFeed` | GET | `/v1/admin/feed` | Admin |
| 9 | `api_am_news_listRaw` | GET | `/v1/admin/raw` | Admin |
| 10 | `api_am_news_replayPending` | POST | `/v1/admin/replay` | Admin |
| 11 | `api_am_news_replayRaw` | POST | `/v1/admin/replay/{raw_id}` | Admin |

## am-notification

12 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_notification_health_health_get` | GET | `/health` |  |
| 2 | `api_am_notification_health_live_health_live_get` | GET | `/health/live` |  |
| 3 | `api_am_notification_health_ready_health_ready_get` | GET | `/health/ready` |  |
| 4 | `api_am_notification_list_my_notifications_notifications_me_get` | GET | `/notifications/me` | notifications |
| 5 | `api_am_notification_unread_count_notifications_me_unread_count_get` | GET | `/notifications/me/unread-count` | notifications |
| 6 | `api_am_notification_mark_notification_read_notifications__notification_id__read_patch` | PATCH | `/notifications/{notification_id}/read` | notifications |
| 7 | `api_am_notification_mark_all_read_notifications_read_all_patch` | PATCH | `/notifications/read-all` | notifications |
| 8 | `api_am_notification_mark_read_batch_notifications_mark_read_post` | POST | `/notifications/mark-read` | notifications |
| 9 | `api_am_notification_get_preferences_notifications_preferences_get` | GET | `/notifications/preferences` | preferences |
| 10 | `api_am_notification_update_preferences_notifications_preferences_put` | PUT | `/notifications/preferences` | preferences |
| 11 | `api_am_notification_internal_send_notifications_internal_send_post` | POST | `/notifications/internal/send` | internal |
| 12 | `api_am_notification_novu_webhook_webhooks_novu_post` | POST | `/webhooks/novu` | webhooks |

## am-oms

16 tools · Fin AI: **allowed prefix** `api_am_oms_` (still off by default)

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_oms_live_health_live_get` | GET | `/health/live` |  |
| 2 | `api_am_oms_live_health_get` | GET | `/health` |  |
| 3 | `api_am_oms_ready_health_ready_get` | GET | `/health/ready` |  |
| 4 | `api_am_oms_list_wallets_v1_wallets_get` | GET | `/v1/wallets` | wallets |
| 5 | `api_am_oms_create_wallet_v1_wallets_post` | POST | `/v1/wallets` | wallets |
| 6 | `api_am_oms_get_wallet_v1_wallets__wallet_id__get` | GET | `/v1/wallets/{wallet_id}` | wallets |
| 7 | `api_am_oms_list_positions_v1_wallets__wallet_id__positions_get` | GET | `/v1/wallets/{wallet_id}/positions` | wallets |
| 8 | `api_am_oms_ledger_v1_wallets__wallet_id__ledger_get` | GET | `/v1/wallets/{wallet_id}/ledger` | wallets |
| 9 | `api_am_oms_list_orders_v1_orders_get` | GET | `/v1/orders` | orders |
| 10 | `api_am_oms_create_order_v1_orders_post` | POST | `/v1/orders` | orders |
| 11 | `api_am_oms_cancel_all_v1_orders_cancel_all_post` | POST | `/v1/orders/cancel-all` | orders |
| 12 | `api_am_oms_get_order_v1_orders__order_id__get` | GET | `/v1/orders/{order_id}` | orders |
| 13 | `api_am_oms_cancel_order_v1_orders__order_id__cancel_post` | POST | `/v1/orders/{order_id}/cancel` | orders |
| 14 | `api_am_oms_replace_order_v1_orders__order_id__replace_post` | POST | `/v1/orders/{order_id}/replace` | orders |
| 15 | `api_am_oms_get_prefs_v1_prefs_get` | GET | `/v1/prefs` | prefs |
| 16 | `api_am_oms_put_prefs_v1_prefs_put` | PUT | `/v1/prefs` | prefs |

## am-parser

29 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_parser_upload_excel_async_v1_upload_excel_async_post` | POST | `/v1/upload-excel-async` | Background Jobs |
| 2 | `api_am_parser_get_job_status_v1__job_id__status_get` | GET | `/v1/{job_id}/status` | Background Jobs |
| 3 | `api_am_parser_get_job_result_v1__job_id__result_get` | GET | `/v1/{job_id}/result` | Background Jobs |
| 4 | `api_am_parser_cancel_job_v1__job_id__delete` | **DELETE** | `/v1/{job_id}` | Background Jobs |
| 5 | `api_am_parser_list_jobs_v1__get` | GET | `/v1/` | Background Jobs |
| 6 | `api_am_parser_fix_stuck_job_v1_admin_fix_stuck_job__job_id__post` | POST | `/v1/admin/fix-stuck-job/{job_id}` | Background Jobs |
| 7 | `api_am_parser_recover_all_stuck_jobs_v1_admin_recover_stuck_jobs_post` | POST | `/v1/admin/recover-stuck-jobs` | Background Jobs |
| 8 | `api_am_parser_fetch_all_etf_holdings_v1_fetch_all_holdings_post` | POST | `/v1/fetch-all-holdings` | ETF Holdings |
| 9 | `api_am_parser_search_etfs_v1_search_get` | GET | `/v1/search` | ETF Holdings |
| 10 | `api_am_parser_fetch_holdings_for_etf_v1_fetch_holdings__symbol__post` | POST | `/v1/fetch-holdings/{symbol}` | ETF Holdings |
| 11 | `api_am_parser_get_etf_holdings_v1_holdings__symbol__get` | GET | `/v1/holdings/{symbol}` | ETF Holdings |
| 12 | `api_am_parser_get_cache_statistics_v1_cache_stats_get` | GET | `/v1/cache-stats` | ETF Holdings |
| 13 | `api_am_parser_get_etf_stats_v1_stats_get` | GET | `/v1/stats` | ETF Holdings |
| 14 | `api_am_parser_load_etfs_from_json_v1_load_from_json_post` | POST | `/v1/load-from-json` | ETF Holdings |
| 15 | `api_am_parser_root__get` | GET | `/` |  |
| 16 | `api_am_parser_health_check_health_get` | GET | `/health` |  |
| 17 | `api_am_parser_list_portfolios_v1_portfolios_get` | GET | `/v1/portfolios` | Mutual Funds |
| 18 | `api_am_parser_save_portfolio_v1_portfolios_post` | POST | `/v1/portfolios` | Mutual Funds |
| 19 | `api_am_parser_get_portfolio_v1_portfolios__portfolio_id__get` | GET | `/v1/portfolios/{portfolio_id}` | Mutual Funds |
| 20 | `api_am_parser_search_portfolios_v1_portfolios_search_get` | GET | `/v1/portfolios/search` | Mutual Funds |
| 21 | `api_am_parser_get_holdings_by_isin_v1_holdings__isin_code__get` | GET | `/v1/holdings/{isin_code}` | Mutual Funds |
| 22 | `api_am_parser_get_fund_statistics_v1_funds__fund_name__statistics_get` | GET | `/v1/funds/{fund_name}/statistics` | Mutual Funds |
| 23 | `api_am_parser_upload_file_v1_upload_post` | POST | `/v1/upload` | Mutual Funds |
| 24 | `api_am_parser_upload_excel_complete_v1_upload_excel_post` | POST | `/v1/upload/excel` | Mutual Funds |
| 25 | `api_am_parser_process_file_v1_process__file_id__post` | POST | `/v1/process/{file_id}` | Mutual Funds |
| 26 | `api_am_parser_parse_sheet_v1_parse__sheet_id__post` | POST | `/v1/parse/{sheet_id}` | Mutual Funds |
| 27 | `api_am_parser_list_files_v1_files_get` | GET | `/v1/files` | Mutual Funds |
| 28 | `api_am_parser_get_file_status_v1_files__file_id__get` | GET | `/v1/files/{file_id}` | Mutual Funds |
| 29 | `api_am_parser_parse_all_sheets_v1_parse_all__file_id__post` | POST | `/v1/parse-all/{file_id}` | Mutual Funds |

## am-portfolio

53 tools · Fin AI: **allowed prefix** `api_am_portfolio_` (still off by default)

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_portfolio_getAdvancedAnalytics` | POST | `/v1/analytics/index/{indexSymbol}/advanced` | Index Analytics |
| 2 | `api_am_portfolio_getAllPortfoliosAdvancedAnalytics` | POST | `/v1/analytics/portfolio/all/advanced` | Portfolio Analytics |
| 3 | `api_am_portfolio_getAllPortfoliosIntelligence` | POST | `/v1/analytics/portfolio/all/intelligence` | Portfolio Analytics |
| 4 | `api_am_portfolio_runAllPortfoliosStress` | POST | `/v1/analytics/portfolio/all/stress` | Portfolio Analytics |
| 5 | `api_am_portfolio_suggestAllPortfoliosIntelligence` | GET | `/v1/analytics/portfolio/all/suggest` | Portfolio Analytics |
| 6 | `api_am_portfolio_runAllPortfoliosWhatIf` | POST | `/v1/analytics/portfolio/all/what-if` | Portfolio Analytics |
| 7 | `api_am_portfolio_getAdvancedAnalytics` | POST | `/v1/analytics/portfolio/{portfolioId}/advanced` | Portfolio Analytics |
| 8 | `api_am_portfolio_getIntelligence` | POST | `/v1/analytics/portfolio/{portfolioId}/intelligence` | Portfolio Analytics |
| 9 | `api_am_portfolio_reportPreview` | POST | `/v1/analytics/portfolio/{portfolioId}/report/preview` | Portfolio Analytics |
| 10 | `api_am_portfolio_runStress` | POST | `/v1/analytics/portfolio/{portfolioId}/stress` | Portfolio Analytics |
| 11 | `api_am_portfolio_suggest` | GET | `/v1/analytics/portfolio/{portfolioId}/suggest` | Portfolio Analytics |
| 12 | `api_am_portfolio_runWhatIf` | POST | `/v1/analytics/portfolio/{portfolioId}/what-if` | Portfolio Analytics |
| 13 | `api_am_portfolio_getBasketAllocations` | POST | `/v1/basket/allocations` | Basket |
| 14 | `api_am_portfolio_applySubstitutes` | POST | `/v1/basket/apply-substitutes` | Basket |
| 15 | `api_am_portfolio_calculateQuantities` | POST | `/v1/basket/calculate-quantities` | Basket |
| 16 | `api_am_portfolio_calculateQuantitiesFinalPreview` | POST | `/v1/basket/calculate-quantities/final-preview` | Basket |
| 17 | `api_am_portfolio_getBasketCatalog` | GET | `/v1/basket/catalog` | Basket |
| 18 | `api_am_portfolio_upsertBasketCatalog` | PUT | `/v1/basket/catalog` | Basket |
| 19 | `api_am_portfolio_createBasketPortfolio` | POST | `/v1/basket/create-portfolio` | Basket |
| 20 | `api_am_portfolio_listBasketDrafts` | GET | `/v1/basket/drafts` | Basket |
| 21 | `api_am_portfolio_upsertBasketDraftPost` | POST | `/v1/basket/drafts` | Basket |
| 22 | `api_am_portfolio_upsertBasketDraft` | PUT | `/v1/basket/drafts` | Basket |
| 23 | `api_am_portfolio_getBasketDraft` | GET | `/v1/basket/drafts/{draftId}` | Basket |
| 24 | `api_am_portfolio_deleteBasketDraft` | **DELETE** | `/v1/basket/drafts/{draftId}` | Basket |
| 25 | `api_am_portfolio_getBasketExposure` | POST | `/v1/basket/exposure` | Basket |
| 26 | `api_am_portfolio_getMyBaskets` | GET | `/v1/basket/my` | Basket |
| 27 | `api_am_portfolio_getOpportunities` | POST | `/v1/basket/opportunities` | Basket |
| 28 | `api_am_portfolio_getPreview` | POST | `/v1/basket/preview` | Basket |
| 29 | `api_am_portfolio_getBasketDetail` | GET | `/v1/basket/{basketId}` | Basket |
| 30 | `api_am_portfolio_deleteBasket` | **DELETE** | `/v1/basket/{basketId}` | Basket |
| 31 | `api_am_portfolio_getRawMarketData` | GET | `/v1/debug/market-data/raw` | Market Data Debug |
| 32 | `api_am_portfolio_getRawNseIndicesData` | GET | `/v1/debug/nse-indices/raw` | Market Data Debug |
| 33 | `api_am_portfolio_getAllMarketIndices` | GET | `/v1/market-index/all` | Market Indices |
| 34 | `api_am_portfolio_dismissDemoPortfolio` | **DELETE** | `/v1/portfolios/demo` | Portfolio Management |
| 35 | `api_am_portfolio_backfillSnapshots` | POST | `/v1/portfolios/dev/backfill-snapshots` | Portfolio Management |
| 36 | `api_am_portfolio_migrateGrowwNames` | POST | `/v1/portfolios/dev/migrate-groww` | Portfolio Management |
| 37 | `api_am_portfolio_normalizeStoredSymbols` | POST | `/v1/portfolios/dev/normalize-symbols` | Portfolio Management |
| 38 | `api_am_portfolio_deleteSnapshot` | **DELETE** | `/v1/portfolios/dev/snapshot` | Portfolio Management |
| 39 | `api_am_portfolio_triggerCatchUpForUser` | POST | `/v1/portfolios/dev/trigger-catchup` | Portfolio Management |
| 40 | `api_am_portfolio_triggerSnapshotForUser` | POST | `/v1/portfolios/dev/trigger-snapshot` | Portfolio Management |
| 41 | `api_am_portfolio_getPortfolioHistory` | GET | `/v1/portfolios/history` | Portfolio Management |
| 42 | `api_am_portfolio_getPortfolioHoldings` | GET | `/v1/portfolios/holdings` | Portfolio Management |
| 43 | `api_am_portfolio_getAllPortfoliosIntraday` | GET | `/v1/portfolios/intraday` | Portfolio Management |
| 44 | `api_am_portfolio_getPortfolioBasicDetails` | GET | `/v1/portfolios/list` | Portfolio Management |
| 45 | `api_am_portfolio_getPortfolioSummary` | GET | `/v1/portfolios/summary` | Portfolio Management |
| 46 | `api_am_portfolio_syncPortfolioFromTrade` | POST | `/v1/portfolios/sync` | Portfolio Management |
| 47 | `api_am_portfolio_triggerSnapshot` | POST | `/v1/portfolios/trigger-snapshot` | Portfolio Management |
| 48 | `api_am_portfolio_getPortfolioById` | GET | `/v1/portfolios/{portfolioId}` | Portfolio Management |
| 49 | `api_am_portfolio_getPortfolioAnalysis` | GET | `/v1/portfolios/{portfolioId}/analysis` | Portfolio Management |
| 50 | `api_am_portfolio_replaceAssetClassList` | PUT | `/v1/portfolios/{portfolioId}/asset-classes/{assetClass}` | Portfolio Management |
| 51 | `api_am_portfolio_getSpecificPortfolioHistory` | GET | `/v1/portfolios/{portfolioId}/history` | Portfolio Management |
| 52 | `api_am_portfolio_getPortfolioIntraday` | GET | `/v1/portfolios/{portfolioId}/intraday` | Portfolio Management |
| 53 | `api_am_portfolio_getPortfolios` | GET | `/v1/portfolios` | Portfolio Management |

## am-qa-agents

136 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_qa_agents_health_health_get` | GET | `/health` | platform |
| 2 | `api_am_qa_agents_ready_ready_get` | GET | `/ready` | platform |
| 3 | `api_am_qa_agents_api_catalog_api_catalog_get` | GET | `/api/catalog` | platform |
| 4 | `api_am_qa_agents_api_service_overview_api_services__service_key__overview_get` | GET | `/api/services/{service_key}/overview` | platform |
| 5 | `api_am_qa_agents_api_service_onboard_api_services__service__onboard_post` | POST | `/api/services/{service}/onboard` | platform |
| 6 | `api_am_qa_agents_api_service_onboard_latest_api_services__service__onboard_latest_get` | GET | `/api/services/{service}/onboard/latest` | platform |
| 7 | `api_am_qa_agents_api_service_onboard_status_api_services__service__onboard__workflow_id__get` | GET | `/api/services/{service}/onboard/{workflow_id}` | platform |
| 8 | `api_am_qa_agents_api_catalog_registrations_api_catalog_registrations_get` | GET | `/api/catalog/registrations` | platform |
| 9 | `api_am_qa_agents_api_service_apis_api_catalog__service__apis_get` | GET | `/api/catalog/{service}/apis` | platform |
| 10 | `api_am_qa_agents_api_service_target_api_catalog__service__target_get` | GET | `/api/catalog/{service}/target` | platform |
| 11 | `api_am_qa_agents_api_service_openapi_document_api_catalog__service__openapi_document_get` | GET | `/api/catalog/{service}/openapi/document` | platform |
| 12 | `api_am_qa_agents_api_service_openapi_effective_api_catalog__service__openapi_effective_get` | GET | `/api/catalog/{service}/openapi/effective` | platform |
| 13 | `api_am_qa_agents_api_service_openapi_api_catalog__service__openapi_get` | GET | `/api/catalog/{service}/openapi` | platform |
| 14 | `api_am_qa_agents_api_service_openapi_sync_api_catalog__service__openapi_sync_post` | POST | `/api/catalog/{service}/openapi/sync` | platform |
| 15 | `api_am_qa_agents_api_service_openapi_tools_api_catalog__service__openapi_tools_get` | GET | `/api/catalog/{service}/openapi/tools` | platform |
| 16 | `api_am_qa_agents_api_service_openapi_tool_call_api_catalog__service__openapi_tools_call_post` | POST | `/api/catalog/{service}/openapi/tools/call` | platform |
| 17 | `api_am_qa_agents_api_service_openapi_tools_run_api_catalog__service__openapi_tools_run_post` | POST | `/api/catalog/{service}/openapi/tools/run` | platform |
| 18 | `api_am_qa_agents_api_payloads_build_api_payloads_build_post` | POST | `/api/payloads/build` | platform |
| 19 | `api_am_qa_agents_api_payloads_ensure_working_api_payloads_ensure_working_post` | POST | `/api/payloads/ensure-working` | platform |
| 20 | `api_am_qa_agents_api_payloads_generate_all_api_payloads_generate_all_post` | POST | `/api/payloads/generate-all` | platform |
| 21 | `api_am_qa_agents_api_payloads_import_api_payloads_import_post` | POST | `/api/payloads/import` | platform |
| 22 | `api_am_qa_agents_api_payloads_prepare_mcp_api_payloads_prepare_mcp_post` | POST | `/api/payloads/prepare-mcp` | platform |
| 23 | `api_am_qa_agents_api_service_openapi_overlay_api_catalog__service__openapi_overlay_get` | GET | `/api/catalog/{service}/openapi/overlay` | platform |
| 24 | `api_am_qa_agents_api_service_openapi_versions_api_catalog__service__openapi_versions_get` | GET | `/api/catalog/{service}/openapi/versions` | platform |
| 25 | `api_am_qa_agents_api_platform_health_api_platform_health_get` | GET | `/api/platform/health` | platform |
| 26 | `api_am_qa_agents_api_platform_try_token_api_platform_try_token_get` | GET | `/api/platform/try-token` | platform |
| 27 | `api_am_qa_agents_api_platform_clear_cache_api_platform_clear_cache_post` | POST | `/api/platform/clear-cache` | platform |
| 28 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | GET | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 29 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | POST | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 30 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | PUT | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 31 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | PATCH | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 32 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | **DELETE** | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 33 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | HEAD | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 34 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment___path__post` | OPTIONS | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 35 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | GET | `/api/catalog/{service}/try/{environment}` | platform |
| 36 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | POST | `/api/catalog/{service}/try/{environment}` | platform |
| 37 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | PUT | `/api/catalog/{service}/try/{environment}` | platform |
| 38 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | PATCH | `/api/catalog/{service}/try/{environment}` | platform |
| 39 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | **DELETE** | `/api/catalog/{service}/try/{environment}` | platform |
| 40 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | HEAD | `/api/catalog/{service}/try/{environment}` | platform |
| 41 | `api_am_qa_agents_api_service_try_proxy_api_catalog__service__try__environment__post` | OPTIONS | `/api/catalog/{service}/try/{environment}` | platform |
| 42 | `api_am_qa_agents_api_scripts_api_scripts_get` | GET | `/api/scripts` | platform |
| 43 | `api_am_qa_agents_config_preview_config_get` | GET | `/config` | platform |
| 44 | `api_am_qa_agents_api_list_credentials_api_credentials_get` | GET | `/api/credentials` | flows |
| 45 | `api_am_qa_agents_api_create_credential_api_credentials_post` | POST | `/api/credentials` | flows |
| 46 | `api_am_qa_agents_api_get_credential_api_credentials__cred_id__get` | GET | `/api/credentials/{cred_id}` | flows |
| 47 | `api_am_qa_agents_api_update_credential_api_credentials__cred_id__put` | PUT | `/api/credentials/{cred_id}` | flows |
| 48 | `api_am_qa_agents_api_delete_credential_api_credentials__cred_id__delete` | **DELETE** | `/api/credentials/{cred_id}` | flows |
| 49 | `api_am_qa_agents_api_list_flows_api_flows_get` | GET | `/api/flows` | flows |
| 50 | `api_am_qa_agents_api_create_flow_api_flows_post` | POST | `/api/flows` | flows |
| 51 | `api_am_qa_agents_api_get_execution_api_flows_executions__execution_id__get` | GET | `/api/flows/executions/{execution_id}` | flows |
| 52 | `api_am_qa_agents_api_stop_execution_api_flows_executions__execution_id__stop_post` | POST | `/api/flows/executions/{execution_id}/stop` | flows |
| 53 | `api_am_qa_agents_api_get_flow_api_flows__flow_id__get` | GET | `/api/flows/{flow_id}` | flows |
| 54 | `api_am_qa_agents_api_update_flow_api_flows__flow_id__put` | PUT | `/api/flows/{flow_id}` | flows |
| 55 | `api_am_qa_agents_api_delete_flow_api_flows__flow_id__delete` | **DELETE** | `/api/flows/{flow_id}` | flows |
| 56 | `api_am_qa_agents_api_flow_graph_api_flows__flow_id__graph_get` | GET | `/api/flows/{flow_id}/graph` | flows |
| 57 | `api_am_qa_agents_api_execute_flow_api_flows__flow_id__execute_post` | POST | `/api/flows/{flow_id}/execute` | flows |
| 58 | `api_am_qa_agents_api_list_runs_api_runs_get` | GET | `/api/runs` |  |
| 59 | `api_am_qa_agents_api_compare_runs_api_runs_compare_get` | GET | `/api/runs/compare` |  |
| 60 | `api_am_qa_agents_api_get_run_api_runs__run_id__get` | GET | `/api/runs/{run_id}` |  |
| 61 | `api_am_qa_agents_api_run_progress_api_runs__run_id__progress_post` | POST | `/api/runs/{run_id}/progress` |  |
| 62 | `api_am_qa_agents_api_run_sample_api_runs__run_id__sample_post` | POST | `/api/runs/{run_id}/sample` |  |
| 63 | `api_am_qa_agents_api_run_apis_api_runs__run_id__apis_get` | GET | `/api/runs/{run_id}/apis` |  |
| 64 | `api_am_qa_agents_api_run_traces_api_runs__run_id__traces_get` | GET | `/api/runs/{run_id}/traces` |  |
| 65 | `api_am_qa_agents_api_run_trace_at_index_api_runs__run_id__traces__index__get` | GET | `/api/runs/{run_id}/traces/{index}` |  |
| 66 | `api_am_qa_agents_api_run_api_trace_api_runs__run_id__apis__api_id__trace_get` | GET | `/api/runs/{run_id}/apis/{api_id}/trace` |  |
| 67 | `api_am_qa_agents_api_save_payload_from_run_api_runs__run_id__apis__api_id__save_payload_post` | POST | `/api/runs/{run_id}/apis/{api_id}/save-payload` |  |
| 68 | `api_am_qa_agents_api_list_payloads_api_payloads_get` | GET | `/api/payloads` |  |
| 69 | `api_am_qa_agents_api_create_payload_api_payloads_post` | POST | `/api/payloads` |  |
| 70 | `api_am_qa_agents_api_list_payloads_for_api_api_payloads__service___api_id__get` | GET | `/api/payloads/{service}/{api_id}` |  |
| 71 | `api_am_qa_agents_api_get_payload_api_payloads__service___api_id___name__get` | GET | `/api/payloads/{service}/{api_id}/{name}` |  |
| 72 | `api_am_qa_agents_api_list_payload_sets_api_payload_sets_get` | GET | `/api/payload-sets` |  |
| 73 | `api_am_qa_agents_api_create_payload_set_api_payload_sets_post` | POST | `/api/payload-sets` |  |
| 74 | `api_am_qa_agents_api_list_payload_sets_path_api_payload_sets__service__get` | GET | `/api/payload-sets/{service}` |  |
| 75 | `api_am_qa_agents_api_get_payload_set_api_payload_sets__service___version__get` | GET | `/api/payload-sets/{service}/{version}` |  |
| 76 | `api_am_qa_agents_api_delete_payload_set_api_payload_sets__service___version__delete` | **DELETE** | `/api/payload-sets/{service}/{version}` |  |
| 77 | `api_am_qa_agents_api_ensure_payload_set_api_payload_sets__service__ensure_post` | POST | `/api/payload-sets/{service}/ensure` |  |
| 78 | `api_am_qa_agents_api_activate_payload_set_api_payload_sets__service___version__activate_post` | POST | `/api/payload-sets/{service}/{version}/activate` |  |
| 79 | `api_am_qa_agents_api_upsert_payload_set_api_api_payload_sets__service__apis__api_id__put` | PUT | `/api/payload-sets/{service}/apis/{api_id}` |  |
| 80 | `api_am_qa_agents_api_remove_payload_set_apis_api_payload_sets__service___version__apis_delete` | **DELETE** | `/api/payload-sets/{service}/{version}/apis` |  |
| 81 | `api_am_qa_agents_api_delete_payload_api_payloads__service___api_id___name___version__delete` | **DELETE** | `/api/payloads/{service}/{api_id}/{name}/{version}` |  |
| 82 | `api_am_qa_agents_api_execute_run_api_runs_execute_post` | POST | `/api/runs/execute` |  |
| 83 | `api_am_qa_agents_api_run_baseline_api_runs__run_id__baseline_get` | GET | `/api/runs/{run_id}/baseline` |  |
| 84 | `api_am_qa_agents_api_stop_run_api_runs__run_id__stop_post` | POST | `/api/runs/{run_id}/stop` |  |
| 85 | `api_am_qa_agents_api_list_configs_api_configs_get` | GET | `/api/configs` |  |
| 86 | `api_am_qa_agents_api_create_config_api_configs_post` | POST | `/api/configs` |  |
| 87 | `api_am_qa_agents_api_list_profiles_api_profiles_get` | GET | `/api/profiles` |  |
| 88 | `api_am_qa_agents_api_create_profile_api_profiles_post` | POST | `/api/profiles` |  |
| 89 | `api_am_qa_agents_api_default_profile_api_profiles_default_get` | GET | `/api/profiles/default` |  |
| 90 | `api_am_qa_agents_api_get_profile_api_profiles__config_id__get` | GET | `/api/profiles/{config_id}` |  |
| 91 | `api_am_qa_agents_api_update_profile_api_profiles__config_id__put` | PUT | `/api/profiles/{config_id}` |  |
| 92 | `api_am_qa_agents_api_delete_profile_api_profiles__config_id__delete` | **DELETE** | `/api/profiles/{config_id}` |  |
| 93 | `api_am_qa_agents_api_default_config_api_configs_default_get` | GET | `/api/configs/default` |  |
| 94 | `api_am_qa_agents_api_get_config_api_configs__config_id__get` | GET | `/api/configs/{config_id}` |  |
| 95 | `api_am_qa_agents_api_update_config_api_configs__config_id__put` | PUT | `/api/configs/{config_id}` |  |
| 96 | `api_am_qa_agents_api_delete_config_api_configs__config_id__delete` | **DELETE** | `/api/configs/{config_id}` |  |
| 97 | `api_am_qa_agents_api_save_config_from_run_api_runs__run_id__save_config_post` | POST | `/api/runs/{run_id}/save-config` |  |
| 98 | `api_am_qa_agents_api_export_run_api_runs__run_id__export_get` | GET | `/api/runs/{run_id}/export` |  |
| 99 | `api_am_qa_agents_api_ui_test_profiles_api_ui_test_profiles_get` | GET | `/api/ui-test/profiles` |  |
| 100 | `api_am_qa_agents_api_ui_create_flow_api_ui_test_flows_post` | POST | `/api/ui-test/flows` |  |
| 101 | `api_am_qa_agents_api_ui_update_flow_api_ui_test_flows__flow_id__put` | PUT | `/api/ui-test/flows/{flow_id}` |  |
| 102 | `api_am_qa_agents_api_ui_delete_flow_api_ui_test_flows__flow_id__delete` | **DELETE** | `/api/ui-test/flows/{flow_id}` |  |
| 103 | `api_am_qa_agents_api_ui_create_suite_api_ui_test_suites_post` | POST | `/api/ui-test/suites` |  |
| 104 | `api_am_qa_agents_api_ui_update_suite_api_ui_test_suites__suite_id__put` | PUT | `/api/ui-test/suites/{suite_id}` |  |
| 105 | `api_am_qa_agents_api_ui_delete_suite_api_ui_test_suites__suite_id__delete` | **DELETE** | `/api/ui-test/suites/{suite_id}` |  |
| 106 | `api_am_qa_agents_api_run_ui_report_api_runs__run_id__ui_report_get` | GET | `/api/runs/{run_id}/ui-report` |  |
| 107 | `api_am_qa_agents_api_run_artifacts_api_runs__run_id__artifacts_get` | GET | `/api/runs/{run_id}/artifacts` |  |
| 108 | `api_am_qa_agents_api_run_artifact_file_api_runs__run_id__artifacts__name__get` | GET | `/api/runs/{run_id}/artifacts/{name}` |  |
| 109 | `api_am_qa_agents_api_run_playwright_trace_api_runs__run_id__playwright_trace_get` | GET | `/api/runs/{run_id}/playwright-trace` |  |
| 110 | `api_am_qa_agents_smoke_smoke_post` | POST | `/smoke` |  |
| 111 | `api_am_qa_agents_run_test_suite_api_v1_test_run_post` | POST | `/api/v1/test/run` |  |
| 112 | `api_am_qa_agents_run_auth_flow_test_api_v1_test_run_auth_post` | POST | `/api/v1/test/run/auth` |  |
| 113 | `api_am_qa_agents_run_profile_test_api_v1_test_run_profile_post` | POST | `/api/v1/test/run/profile` |  |
| 114 | `api_am_qa_agents_run_suite_test_api_v1_test_run_suite_post` | POST | `/api/v1/test/run/suite` |  |
| 115 | `api_am_qa_agents_list_profiles_api_v1_test_profiles_get` | GET | `/api/v1/test/profiles` |  |
| 116 | `api_am_qa_agents_get_test_status_api_v1_test_status__testId__get` | GET | `/api/v1/test/status/{testId}` |  |
| 117 | `api_am_qa_agents_get_test_report_html_api_v1_test_report__testId__get` | GET | `/api/v1/test/report/{testId}` |  |
| 118 | `api_am_qa_agents_get_test_report_json_api_v1_test_report__testId__json_get` | GET | `/api/v1/test/report/{testId}/json` |  |
| 119 | `api_am_qa_agents_get_test_report_pdf_api_v1_test_report__testId__pdf_get` | GET | `/api/v1/test/report/{testId}/pdf` |  |
| 120 | `api_am_qa_agents_get_test_trace_zip_api_v1_test_trace__testId__get` | GET | `/api/v1/test/trace/{testId}` |  |
| 121 | `api_am_qa_agents_get_step_screenshot_api_v1_test_screenshot__testId___filename__get` | GET | `/api/v1/test/screenshot/{testId}/{filename}` |  |
| 122 | `api_am_qa_agents_promote_design_baseline_api_v1_design_baseline_promote_post` | POST | `/api/v1/design/baseline/promote` |  |
| 123 | `api_am_qa_agents_start_release_readiness_v2_workflows_release_readiness_post` | POST | `/v2/workflows/release-readiness` |  |
| 124 | `api_am_qa_agents_github_webhook_webhooks_github_post` | POST | `/webhooks/github` |  |
| 125 | `api_am_qa_agents_get_run_v2_runs__tracking_id__get` | GET | `/v2/runs/{tracking_id}` |  |
| 126 | `api_am_qa_agents_signal_run_v2_runs__tracking_id__signals__signal_name__post` | POST | `/v2/runs/{tracking_id}/signals/{signal_name}` |  |
| 127 | `api_am_qa_agents_promote_candidate_v2_learning_promote_post` | POST | `/v2/learning/promote` |  |
| 128 | `api_am_qa_agents_start_release_ops_now_v2_releases_ops_start_post` | POST | `/v2/releases/ops/start` |  |
| 129 | `api_am_qa_agents_request_release_ops_v2_releases_request_post` | POST | `/v2/releases/request` |  |
| 130 | `api_am_qa_agents_get_release_request_v2_releases__request_id__get` | GET | `/v2/releases/{request_id}` |  |
| 131 | `api_am_qa_agents_approve_release_link_v2_releases__request_id__approve_get` | GET | `/v2/releases/{request_id}/approve` |  |
| 132 | `api_am_qa_agents_reject_release_link_v2_releases__request_id__reject_get` | GET | `/v2/releases/{request_id}/reject` |  |
| 133 | `api_am_qa_agents_cliq_release_webhook_webhooks_cliq_release_post` | POST | `/webhooks/cliq/release` |  |
| 134 | `api_am_qa_agents_start_service_onboard_v2_v2_workflows_service_onboard_post` | POST | `/v2/workflows/service-onboard` |  |
| 135 | `api_am_qa_agents_get_service_onboard_v2_v2_workflows_service_onboard__workflow_id__get` | GET | `/v2/workflows/service-onboard/{workflow_id}` |  |
| 136 | `api_am_qa_agents_unified_health_unified_health_get` | GET | `/unified/health` |  |

## am-qa-agents-specs

136 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_qa_agents_specs_health_health_get` | GET | `/health` | platform |
| 2 | `api_am_qa_agents_specs_ready_ready_get` | GET | `/ready` | platform |
| 3 | `api_am_qa_agents_specs_api_catalog_api_catalog_get` | GET | `/api/catalog` | platform |
| 4 | `api_am_qa_agents_specs_api_service_overview_api_services__service_key__overview_get` | GET | `/api/services/{service_key}/overview` | platform |
| 5 | `api_am_qa_agents_specs_api_service_onboard_api_services__service__onboard_post` | POST | `/api/services/{service}/onboard` | platform |
| 6 | `api_am_qa_agents_specs_api_service_onboard_latest_api_services__service__onboard_latest_get` | GET | `/api/services/{service}/onboard/latest` | platform |
| 7 | `api_am_qa_agents_specs_api_service_onboard_status_api_services__service__onboard__workflow_id__g` | GET | `/api/services/{service}/onboard/{workflow_id}` | platform |
| 8 | `api_am_qa_agents_specs_api_catalog_registrations_api_catalog_registrations_get` | GET | `/api/catalog/registrations` | platform |
| 9 | `api_am_qa_agents_specs_api_service_apis_api_catalog__service__apis_get` | GET | `/api/catalog/{service}/apis` | platform |
| 10 | `api_am_qa_agents_specs_api_service_target_api_catalog__service__target_get` | GET | `/api/catalog/{service}/target` | platform |
| 11 | `api_am_qa_agents_specs_api_service_openapi_document_api_catalog__service__openapi_document_get` | GET | `/api/catalog/{service}/openapi/document` | platform |
| 12 | `api_am_qa_agents_specs_api_service_openapi_effective_api_catalog__service__openapi_effective_get` | GET | `/api/catalog/{service}/openapi/effective` | platform |
| 13 | `api_am_qa_agents_specs_api_service_openapi_api_catalog__service__openapi_get` | GET | `/api/catalog/{service}/openapi` | platform |
| 14 | `api_am_qa_agents_specs_api_service_openapi_sync_api_catalog__service__openapi_sync_post` | POST | `/api/catalog/{service}/openapi/sync` | platform |
| 15 | `api_am_qa_agents_specs_api_service_openapi_tools_api_catalog__service__openapi_tools_get` | GET | `/api/catalog/{service}/openapi/tools` | platform |
| 16 | `api_am_qa_agents_specs_api_service_openapi_tool_call_api_catalog__service__openapi_tools_call_po` | POST | `/api/catalog/{service}/openapi/tools/call` | platform |
| 17 | `api_am_qa_agents_specs_api_service_openapi_tools_run_api_catalog__service__openapi_tools_run_pos` | POST | `/api/catalog/{service}/openapi/tools/run` | platform |
| 18 | `api_am_qa_agents_specs_api_payloads_build_api_payloads_build_post` | POST | `/api/payloads/build` | platform |
| 19 | `api_am_qa_agents_specs_api_payloads_ensure_working_api_payloads_ensure_working_post` | POST | `/api/payloads/ensure-working` | platform |
| 20 | `api_am_qa_agents_specs_api_payloads_generate_all_api_payloads_generate_all_post` | POST | `/api/payloads/generate-all` | platform |
| 21 | `api_am_qa_agents_specs_api_payloads_import_api_payloads_import_post` | POST | `/api/payloads/import` | platform |
| 22 | `api_am_qa_agents_specs_api_payloads_prepare_mcp_api_payloads_prepare_mcp_post` | POST | `/api/payloads/prepare-mcp` | platform |
| 23 | `api_am_qa_agents_specs_api_service_openapi_overlay_api_catalog__service__openapi_overlay_get` | GET | `/api/catalog/{service}/openapi/overlay` | platform |
| 24 | `api_am_qa_agents_specs_api_service_openapi_versions_api_catalog__service__openapi_versions_get` | GET | `/api/catalog/{service}/openapi/versions` | platform |
| 25 | `api_am_qa_agents_specs_api_platform_health_api_platform_health_get` | GET | `/api/platform/health` | platform |
| 26 | `api_am_qa_agents_specs_api_platform_try_token_api_platform_try_token_get` | GET | `/api/platform/try-token` | platform |
| 27 | `api_am_qa_agents_specs_api_platform_clear_cache_api_platform_clear_cache_post` | POST | `/api/platform/clear-cache` | platform |
| 28 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | GET | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 29 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | POST | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 30 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | PUT | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 31 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | PATCH | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 32 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | **DELETE** | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 33 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | HEAD | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 34 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment___path__post` | OPTIONS | `/api/catalog/{service}/try/{environment}/{path}` | platform |
| 35 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | GET | `/api/catalog/{service}/try/{environment}` | platform |
| 36 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | POST | `/api/catalog/{service}/try/{environment}` | platform |
| 37 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | PUT | `/api/catalog/{service}/try/{environment}` | platform |
| 38 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | PATCH | `/api/catalog/{service}/try/{environment}` | platform |
| 39 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | **DELETE** | `/api/catalog/{service}/try/{environment}` | platform |
| 40 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | HEAD | `/api/catalog/{service}/try/{environment}` | platform |
| 41 | `api_am_qa_agents_specs_api_service_try_proxy_api_catalog__service__try__environment__post` | OPTIONS | `/api/catalog/{service}/try/{environment}` | platform |
| 42 | `api_am_qa_agents_specs_api_scripts_api_scripts_get` | GET | `/api/scripts` | platform |
| 43 | `api_am_qa_agents_specs_config_preview_config_get` | GET | `/config` | platform |
| 44 | `api_am_qa_agents_specs_api_list_credentials_api_credentials_get` | GET | `/api/credentials` | flows |
| 45 | `api_am_qa_agents_specs_api_create_credential_api_credentials_post` | POST | `/api/credentials` | flows |
| 46 | `api_am_qa_agents_specs_api_get_credential_api_credentials__cred_id__get` | GET | `/api/credentials/{cred_id}` | flows |
| 47 | `api_am_qa_agents_specs_api_update_credential_api_credentials__cred_id__put` | PUT | `/api/credentials/{cred_id}` | flows |
| 48 | `api_am_qa_agents_specs_api_delete_credential_api_credentials__cred_id__delete` | **DELETE** | `/api/credentials/{cred_id}` | flows |
| 49 | `api_am_qa_agents_specs_api_list_flows_api_flows_get` | GET | `/api/flows` | flows |
| 50 | `api_am_qa_agents_specs_api_create_flow_api_flows_post` | POST | `/api/flows` | flows |
| 51 | `api_am_qa_agents_specs_api_get_execution_api_flows_executions__execution_id__get` | GET | `/api/flows/executions/{execution_id}` | flows |
| 52 | `api_am_qa_agents_specs_api_stop_execution_api_flows_executions__execution_id__stop_post` | POST | `/api/flows/executions/{execution_id}/stop` | flows |
| 53 | `api_am_qa_agents_specs_api_get_flow_api_flows__flow_id__get` | GET | `/api/flows/{flow_id}` | flows |
| 54 | `api_am_qa_agents_specs_api_update_flow_api_flows__flow_id__put` | PUT | `/api/flows/{flow_id}` | flows |
| 55 | `api_am_qa_agents_specs_api_delete_flow_api_flows__flow_id__delete` | **DELETE** | `/api/flows/{flow_id}` | flows |
| 56 | `api_am_qa_agents_specs_api_flow_graph_api_flows__flow_id__graph_get` | GET | `/api/flows/{flow_id}/graph` | flows |
| 57 | `api_am_qa_agents_specs_api_execute_flow_api_flows__flow_id__execute_post` | POST | `/api/flows/{flow_id}/execute` | flows |
| 58 | `api_am_qa_agents_specs_api_list_runs_api_runs_get` | GET | `/api/runs` |  |
| 59 | `api_am_qa_agents_specs_api_compare_runs_api_runs_compare_get` | GET | `/api/runs/compare` |  |
| 60 | `api_am_qa_agents_specs_api_get_run_api_runs__run_id__get` | GET | `/api/runs/{run_id}` |  |
| 61 | `api_am_qa_agents_specs_api_run_progress_api_runs__run_id__progress_post` | POST | `/api/runs/{run_id}/progress` |  |
| 62 | `api_am_qa_agents_specs_api_run_sample_api_runs__run_id__sample_post` | POST | `/api/runs/{run_id}/sample` |  |
| 63 | `api_am_qa_agents_specs_api_run_apis_api_runs__run_id__apis_get` | GET | `/api/runs/{run_id}/apis` |  |
| 64 | `api_am_qa_agents_specs_api_run_traces_api_runs__run_id__traces_get` | GET | `/api/runs/{run_id}/traces` |  |
| 65 | `api_am_qa_agents_specs_api_run_trace_at_index_api_runs__run_id__traces__index__get` | GET | `/api/runs/{run_id}/traces/{index}` |  |
| 66 | `api_am_qa_agents_specs_api_run_api_trace_api_runs__run_id__apis__api_id__trace_get` | GET | `/api/runs/{run_id}/apis/{api_id}/trace` |  |
| 67 | `api_am_qa_agents_specs_api_save_payload_from_run_api_runs__run_id__apis__api_id__save_payload_po` | POST | `/api/runs/{run_id}/apis/{api_id}/save-payload` |  |
| 68 | `api_am_qa_agents_specs_api_list_payloads_api_payloads_get` | GET | `/api/payloads` |  |
| 69 | `api_am_qa_agents_specs_api_create_payload_api_payloads_post` | POST | `/api/payloads` |  |
| 70 | `api_am_qa_agents_specs_api_list_payloads_for_api_api_payloads__service___api_id__get` | GET | `/api/payloads/{service}/{api_id}` |  |
| 71 | `api_am_qa_agents_specs_api_get_payload_api_payloads__service___api_id___name__get` | GET | `/api/payloads/{service}/{api_id}/{name}` |  |
| 72 | `api_am_qa_agents_specs_api_list_payload_sets_api_payload_sets_get` | GET | `/api/payload-sets` |  |
| 73 | `api_am_qa_agents_specs_api_create_payload_set_api_payload_sets_post` | POST | `/api/payload-sets` |  |
| 74 | `api_am_qa_agents_specs_api_list_payload_sets_path_api_payload_sets__service__get` | GET | `/api/payload-sets/{service}` |  |
| 75 | `api_am_qa_agents_specs_api_get_payload_set_api_payload_sets__service___version__get` | GET | `/api/payload-sets/{service}/{version}` |  |
| 76 | `api_am_qa_agents_specs_api_delete_payload_set_api_payload_sets__service___version__delete` | **DELETE** | `/api/payload-sets/{service}/{version}` |  |
| 77 | `api_am_qa_agents_specs_api_ensure_payload_set_api_payload_sets__service__ensure_post` | POST | `/api/payload-sets/{service}/ensure` |  |
| 78 | `api_am_qa_agents_specs_api_activate_payload_set_api_payload_sets__service___version__activate_po` | POST | `/api/payload-sets/{service}/{version}/activate` |  |
| 79 | `api_am_qa_agents_specs_api_upsert_payload_set_api_api_payload_sets__service__apis__api_id__put` | PUT | `/api/payload-sets/{service}/apis/{api_id}` |  |
| 80 | `api_am_qa_agents_specs_api_remove_payload_set_apis_api_payload_sets__service___version__apis_del` | **DELETE** | `/api/payload-sets/{service}/{version}/apis` |  |
| 81 | `api_am_qa_agents_specs_api_delete_payload_api_payloads__service___api_id___name___version__delet` | **DELETE** | `/api/payloads/{service}/{api_id}/{name}/{version}` |  |
| 82 | `api_am_qa_agents_specs_api_execute_run_api_runs_execute_post` | POST | `/api/runs/execute` |  |
| 83 | `api_am_qa_agents_specs_api_run_baseline_api_runs__run_id__baseline_get` | GET | `/api/runs/{run_id}/baseline` |  |
| 84 | `api_am_qa_agents_specs_api_stop_run_api_runs__run_id__stop_post` | POST | `/api/runs/{run_id}/stop` |  |
| 85 | `api_am_qa_agents_specs_api_list_configs_api_configs_get` | GET | `/api/configs` |  |
| 86 | `api_am_qa_agents_specs_api_create_config_api_configs_post` | POST | `/api/configs` |  |
| 87 | `api_am_qa_agents_specs_api_list_profiles_api_profiles_get` | GET | `/api/profiles` |  |
| 88 | `api_am_qa_agents_specs_api_create_profile_api_profiles_post` | POST | `/api/profiles` |  |
| 89 | `api_am_qa_agents_specs_api_default_profile_api_profiles_default_get` | GET | `/api/profiles/default` |  |
| 90 | `api_am_qa_agents_specs_api_get_profile_api_profiles__config_id__get` | GET | `/api/profiles/{config_id}` |  |
| 91 | `api_am_qa_agents_specs_api_update_profile_api_profiles__config_id__put` | PUT | `/api/profiles/{config_id}` |  |
| 92 | `api_am_qa_agents_specs_api_delete_profile_api_profiles__config_id__delete` | **DELETE** | `/api/profiles/{config_id}` |  |
| 93 | `api_am_qa_agents_specs_api_default_config_api_configs_default_get` | GET | `/api/configs/default` |  |
| 94 | `api_am_qa_agents_specs_api_get_config_api_configs__config_id__get` | GET | `/api/configs/{config_id}` |  |
| 95 | `api_am_qa_agents_specs_api_update_config_api_configs__config_id__put` | PUT | `/api/configs/{config_id}` |  |
| 96 | `api_am_qa_agents_specs_api_delete_config_api_configs__config_id__delete` | **DELETE** | `/api/configs/{config_id}` |  |
| 97 | `api_am_qa_agents_specs_api_save_config_from_run_api_runs__run_id__save_config_post` | POST | `/api/runs/{run_id}/save-config` |  |
| 98 | `api_am_qa_agents_specs_api_export_run_api_runs__run_id__export_get` | GET | `/api/runs/{run_id}/export` |  |
| 99 | `api_am_qa_agents_specs_api_ui_test_profiles_api_ui_test_profiles_get` | GET | `/api/ui-test/profiles` |  |
| 100 | `api_am_qa_agents_specs_api_ui_create_flow_api_ui_test_flows_post` | POST | `/api/ui-test/flows` |  |
| 101 | `api_am_qa_agents_specs_api_ui_update_flow_api_ui_test_flows__flow_id__put` | PUT | `/api/ui-test/flows/{flow_id}` |  |
| 102 | `api_am_qa_agents_specs_api_ui_delete_flow_api_ui_test_flows__flow_id__delete` | **DELETE** | `/api/ui-test/flows/{flow_id}` |  |
| 103 | `api_am_qa_agents_specs_api_ui_create_suite_api_ui_test_suites_post` | POST | `/api/ui-test/suites` |  |
| 104 | `api_am_qa_agents_specs_api_ui_update_suite_api_ui_test_suites__suite_id__put` | PUT | `/api/ui-test/suites/{suite_id}` |  |
| 105 | `api_am_qa_agents_specs_api_ui_delete_suite_api_ui_test_suites__suite_id__delete` | **DELETE** | `/api/ui-test/suites/{suite_id}` |  |
| 106 | `api_am_qa_agents_specs_api_run_ui_report_api_runs__run_id__ui_report_get` | GET | `/api/runs/{run_id}/ui-report` |  |
| 107 | `api_am_qa_agents_specs_api_run_artifacts_api_runs__run_id__artifacts_get` | GET | `/api/runs/{run_id}/artifacts` |  |
| 108 | `api_am_qa_agents_specs_api_run_artifact_file_api_runs__run_id__artifacts__name__get` | GET | `/api/runs/{run_id}/artifacts/{name}` |  |
| 109 | `api_am_qa_agents_specs_api_run_playwright_trace_api_runs__run_id__playwright_trace_get` | GET | `/api/runs/{run_id}/playwright-trace` |  |
| 110 | `api_am_qa_agents_specs_smoke_smoke_post` | POST | `/smoke` |  |
| 111 | `api_am_qa_agents_specs_run_test_suite_api_v1_test_run_post` | POST | `/api/v1/test/run` |  |
| 112 | `api_am_qa_agents_specs_run_auth_flow_test_api_v1_test_run_auth_post` | POST | `/api/v1/test/run/auth` |  |
| 113 | `api_am_qa_agents_specs_run_profile_test_api_v1_test_run_profile_post` | POST | `/api/v1/test/run/profile` |  |
| 114 | `api_am_qa_agents_specs_run_suite_test_api_v1_test_run_suite_post` | POST | `/api/v1/test/run/suite` |  |
| 115 | `api_am_qa_agents_specs_list_profiles_api_v1_test_profiles_get` | GET | `/api/v1/test/profiles` |  |
| 116 | `api_am_qa_agents_specs_get_test_status_api_v1_test_status__testId__get` | GET | `/api/v1/test/status/{testId}` |  |
| 117 | `api_am_qa_agents_specs_get_test_report_html_api_v1_test_report__testId__get` | GET | `/api/v1/test/report/{testId}` |  |
| 118 | `api_am_qa_agents_specs_get_test_report_json_api_v1_test_report__testId__json_get` | GET | `/api/v1/test/report/{testId}/json` |  |
| 119 | `api_am_qa_agents_specs_get_test_report_pdf_api_v1_test_report__testId__pdf_get` | GET | `/api/v1/test/report/{testId}/pdf` |  |
| 120 | `api_am_qa_agents_specs_get_test_trace_zip_api_v1_test_trace__testId__get` | GET | `/api/v1/test/trace/{testId}` |  |
| 121 | `api_am_qa_agents_specs_get_step_screenshot_api_v1_test_screenshot__testId___filename__get` | GET | `/api/v1/test/screenshot/{testId}/{filename}` |  |
| 122 | `api_am_qa_agents_specs_promote_design_baseline_api_v1_design_baseline_promote_post` | POST | `/api/v1/design/baseline/promote` |  |
| 123 | `api_am_qa_agents_specs_start_release_readiness_v2_workflows_release_readiness_post` | POST | `/v2/workflows/release-readiness` |  |
| 124 | `api_am_qa_agents_specs_github_webhook_webhooks_github_post` | POST | `/webhooks/github` |  |
| 125 | `api_am_qa_agents_specs_get_run_v2_runs__tracking_id__get` | GET | `/v2/runs/{tracking_id}` |  |
| 126 | `api_am_qa_agents_specs_signal_run_v2_runs__tracking_id__signals__signal_name__post` | POST | `/v2/runs/{tracking_id}/signals/{signal_name}` |  |
| 127 | `api_am_qa_agents_specs_promote_candidate_v2_learning_promote_post` | POST | `/v2/learning/promote` |  |
| 128 | `api_am_qa_agents_specs_start_release_ops_now_v2_releases_ops_start_post` | POST | `/v2/releases/ops/start` |  |
| 129 | `api_am_qa_agents_specs_request_release_ops_v2_releases_request_post` | POST | `/v2/releases/request` |  |
| 130 | `api_am_qa_agents_specs_get_release_request_v2_releases__request_id__get` | GET | `/v2/releases/{request_id}` |  |
| 131 | `api_am_qa_agents_specs_approve_release_link_v2_releases__request_id__approve_get` | GET | `/v2/releases/{request_id}/approve` |  |
| 132 | `api_am_qa_agents_specs_reject_release_link_v2_releases__request_id__reject_get` | GET | `/v2/releases/{request_id}/reject` |  |
| 133 | `api_am_qa_agents_specs_cliq_release_webhook_webhooks_cliq_release_post` | POST | `/webhooks/cliq/release` |  |
| 134 | `api_am_qa_agents_specs_start_service_onboard_v2_v2_workflows_service_onboard_post` | POST | `/v2/workflows/service-onboard` |  |
| 135 | `api_am_qa_agents_specs_get_service_onboard_v2_v2_workflows_service_onboard__workflow_id__get` | GET | `/v2/workflows/service-onboard/{workflow_id}` |  |
| 136 | `api_am_qa_agents_specs_unified_health_unified_health_get` | GET | `/unified/health` |  |

## am-subscription

19 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_subscription_health_health_get` | GET | `/health` |  |
| 2 | `api_am_subscription_list_plans_subscriptions_plans_get` | GET | `/subscriptions/plans` | plans |
| 3 | `api_am_subscription_create_subscription_subscriptions_post` | POST | `/subscriptions` | subscriptions |
| 4 | `api_am_subscription_get_my_subscription_subscriptions_me_get` | GET | `/subscriptions/me` | subscriptions |
| 5 | `api_am_subscription_cancel_subscription_subscriptions__subscription_id__cancel_patch` | PATCH | `/subscriptions/{subscription_id}/cancel` | subscriptions |
| 6 | `api_am_subscription_pause_subscription_subscriptions__subscription_id__pause_patch` | PATCH | `/subscriptions/{subscription_id}/pause` | subscriptions |
| 7 | `api_am_subscription_resume_subscription_subscriptions__subscription_id__resume_patch` | PATCH | `/subscriptions/{subscription_id}/resume` | subscriptions |
| 8 | `api_am_subscription_upgrade_subscription_subscriptions__subscription_id__upgrade_patch` | PATCH | `/subscriptions/{subscription_id}/upgrade` | subscriptions |
| 9 | `api_am_subscription_usage_history_subscriptions_usage_history_get` | GET | `/subscriptions/usage/history` | subscriptions |
| 10 | `api_am_subscription_get_my_referral_subscriptions_referrals_me_get` | GET | `/subscriptions/referrals/me` | referrals |
| 11 | `api_am_subscription_get_my_referral_history_subscriptions_referrals_me_history_get` | GET | `/subscriptions/referrals/me/history` | referrals |
| 12 | `api_am_subscription_get_user_entitlements_subscriptions_internal_entitlements__user_id__get` | GET | `/subscriptions/internal/entitlements/{user_id}` | internal |
| 13 | `api_am_subscription_check_entitlement_subscriptions_internal_check_post` | POST | `/subscriptions/internal/check` | internal |
| 14 | `api_am_subscription_record_meter_subscriptions_internal_meter_post` | POST | `/subscriptions/internal/meter` | internal |
| 15 | `api_am_subscription_bootstrap_subscription_subscriptions_internal_bootstrap__user_id__post` | POST | `/subscriptions/internal/bootstrap/{user_id}` | internal |
| 16 | `api_am_subscription_attribute_referral_subscriptions_internal_referrals_attribute_post` | POST | `/subscriptions/internal/referrals/attribute` | internal |
| 17 | `api_am_subscription_qualify_referral_subscriptions_internal_referrals_qualify_post` | POST | `/subscriptions/internal/referrals/qualify` | internal |
| 18 | `api_am_subscription_grant_pro_days_subscriptions_internal_grants_pro_days_post` | POST | `/subscriptions/internal/grants/pro-days` | internal |
| 19 | `api_am_subscription_provider_webhook_webhooks_provider_post` | POST | `/webhooks/provider` | webhooks |

## am-support-agent

21 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_support_agent_healthz_healthz_get` | GET | `/healthz` |  |
| 2 | `api_am_support_agent_readyz_readyz_get` | GET | `/readyz` |  |
| 3 | `api_am_support_agent_prometheus_metrics_metrics_get` | GET | `/metrics` |  |
| 4 | `api_am_support_agent_list_agents_v2_agents_get` | GET | `/v2/agents` |  |
| 5 | `api_am_support_agent_catalog_summary_v2_catalog_get` | GET | `/v2/catalog` |  |
| 6 | `api_am_support_agent_integrations_v2_integrations_get` | GET | `/v2/integrations` |  |
| 7 | `api_am_support_agent_canary_status_v2_canary_get` | GET | `/v2/canary` |  |
| 8 | `api_am_support_agent_canary_decide_v2_canary_decide_post` | POST | `/v2/canary/decide` |  |
| 9 | `api_am_support_agent_a2a_v2_a2a_post` | POST | `/v2/a2a` |  |
| 10 | `api_am_support_agent_task_status_v2_tasks__task_id__get` | GET | `/v2/tasks/{task_id}` |  |
| 11 | `api_am_support_agent_shadow_compare_v2_shadow_post` | POST | `/v2/shadow` |  |
| 12 | `api_am_support_agent_plan_only_v2_plan_post` | POST | `/v2/plan` |  |
| 13 | `api_am_support_agent_run_plan_v2_run_post` | POST | `/v2/run` |  |
| 14 | `api_am_support_agent_start_a2a_workflow_v2_workflows_a2a_post` | POST | `/v2/workflows/a2a` |  |
| 15 | `api_am_support_agent_start_alert_incident_v2_workflows_alert_incident_post` | POST | `/v2/workflows/alert-incident` |  |
| 16 | `api_am_support_agent_start_spt_v2_workflows_spt_post` | POST | `/v2/workflows/spt` |  |
| 17 | `api_am_support_agent_signal_workflow_v2_workflows__workflow_id__signals__signal_name__post` | POST | `/v2/workflows/{workflow_id}/signals/{signal_name}` |  |
| 18 | `api_am_support_agent_workflow_feedback_v2_workflows__workflow_id__feedback_post` | POST | `/v2/workflows/{workflow_id}/feedback` |  |
| 19 | `api_am_support_agent_workflow_approval_v2_workflows__workflow_id__approvals__purpose__post` | POST | `/v2/workflows/{workflow_id}/approvals/{purpose}` |  |
| 20 | `api_am_support_agent_workflow_status_v2_workflows__workflow_id__status_get` | GET | `/v2/workflows/{workflow_id}/status` |  |
| 21 | `api_am_support_agent_handoff_v2_handoff_post` | POST | `/v2/handoff` |  |

## am-tool-agent

13 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_tool_agent_list_capabilities_api_v1_tools_capabilities_get` | GET | `/api/v1/tools/capabilities` |  |
| 2 | `api_am_tool_agent_tools_query_api_v1_tools_query_post` | POST | `/api/v1/tools/query` |  |
| 3 | `api_am_tool_agent_tools_query_stream_api_v1_tools_query_stream_post` | POST | `/api/v1/tools/query/stream` |  |
| 4 | `api_am_tool_agent_tools_plan_api_v1_tools_plan_post` | POST | `/api/v1/tools/plan` |  |
| 5 | `api_am_tool_agent_tools_plan_stream_api_v1_tools_plan_stream_post` | POST | `/api/v1/tools/plan/stream` |  |
| 6 | `api_am_tool_agent_tools_execute_api_v1_tools_execute_post` | POST | `/api/v1/tools/execute` |  |
| 7 | `api_am_tool_agent_tools_execute_stream_api_v1_tools_execute_stream_post` | POST | `/api/v1/tools/execute/stream` |  |
| 8 | `api_am_tool_agent_tools_react_api_v1_agent_react_post` | POST | `/api/v1/agent/react` |  |
| 9 | `api_am_tool_agent_prompts_preview_api_v1_prompts_preview_post` | POST | `/api/v1/prompts/preview` |  |
| 10 | `api_am_tool_agent_prompts_reload_api_v1_prompts_reload_post` | POST | `/api/v1/prompts/reload` |  |
| 11 | `api_am_tool_agent_prompts_cache_api_v1_prompts_cache_get` | GET | `/api/v1/prompts/cache` |  |
| 12 | `api_am_tool_agent_health_health_get` | GET | `/health` |  |
| 13 | `api_am_tool_agent_ready_ready_get` | GET | `/ready` |  |

## am-trade-management-service

98 tools · Fin AI: **allowed prefix** `api_am_trade_management_service_` (still off by default)

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_trade_management_service_findTradeReplaysByDateRange` | GET | `/v1/analytics/trade-replays/date-range` | TradeReplay |
| 2 | `api_am_trade_management_service_findTradeReplaysByPortfolioId` | GET | `/v1/analytics/trade-replays/portfolio/{portfolioId}` | TradeReplay |
| 3 | `api_am_trade_management_service_findTradeReplaysByStrategyId` | GET | `/v1/analytics/trade-replays/strategy/{strategyId}` | TradeReplay |
| 4 | `api_am_trade_management_service_findTradeReplaysBySymbol` | GET | `/v1/analytics/trade-replays/symbol/{symbol}` | TradeReplay |
| 5 | `api_am_trade_management_service_findTradeReplaysByOriginalTradeId` | GET | `/v1/analytics/trade-replays/trade/{tradeId}` | TradeReplay |
| 6 | `api_am_trade_management_service_getTradeReplayById` | GET | `/v1/analytics/trade-replays/{replayId}` | TradeReplay |
| 7 | `api_am_trade_management_service_deleteTradeReplay` | **DELETE** | `/v1/analytics/trade-replays/{replayId}` | TradeReplay |
| 8 | `api_am_trade_management_service_comparePortfolios` | GET | `/v1/comparison/portfolios` | TradeComparison |
| 9 | `api_am_trade_management_service_compareStrategies` | GET | `/v1/comparison/strategies` | TradeComparison |
| 10 | `api_am_trade_management_service_compareTimePeriods` | GET | `/v1/comparison/time-periods` | TradeComparison |
| 11 | `api_am_trade_management_service_getMetricsWithFavoriteFilter` | GET | `/v1/filters/apply/{filterId}` | FavoriteFilter |
| 12 | `api_am_trade_management_service_deleteMultipleFilters` | **DELETE** | `/v1/filters/bulk` | FavoriteFilter |
| 13 | `api_am_trade_management_service_getDefaultFilter` | GET | `/v1/filters/default` | FavoriteFilter |
| 14 | `api_am_trade_management_service_saveCurrentFilter` | POST | `/v1/filters/save-current` | FavoriteFilter |
| 15 | `api_am_trade_management_service_getFilterById` | GET | `/v1/filters/{filterId}` | FavoriteFilter |
| 16 | `api_am_trade_management_service_updateFilter` | PUT | `/v1/filters/{filterId}` | FavoriteFilter |
| 17 | `api_am_trade_management_service_deleteFilter` | **DELETE** | `/v1/filters/{filterId}` | FavoriteFilter |
| 18 | `api_am_trade_management_service_setDefaultFilter` | PUT | `/v1/filters/{filterId}/default` | FavoriteFilter |
| 19 | `api_am_trade_management_service_getDailyHeatmap` | GET | `/v1/heatmap/daily` | ProfitLossHeatmap |
| 20 | `api_am_trade_management_service_getMonthlyHeatmap` | GET | `/v1/heatmap/monthly` | ProfitLossHeatmap |
| 21 | `api_am_trade_management_service_getYearlyHeatmap` | GET | `/v1/heatmap/yearly` | ProfitLossHeatmap |
| 22 | `api_am_trade_management_service_getFavoriteTemplates` | GET | `/v1/journal-templates/favorites` | JournalTemplate |
| 23 | `api_am_trade_management_service_getUserCustomTemplates` | GET | `/v1/journal-templates/my-templates` | JournalTemplate |
| 24 | `api_am_trade_management_service_getRecommendedTemplates` | GET | `/v1/journal-templates/recommended` | JournalTemplate |
| 25 | `api_am_trade_management_service_getTemplate` | GET | `/v1/journal-templates/{templateId}` | JournalTemplate |
| 26 | `api_am_trade_management_service_updateTemplate` | PUT | `/v1/journal-templates/{templateId}` | JournalTemplate |
| 27 | `api_am_trade_management_service_deleteTemplate` | **DELETE** | `/v1/journal-templates/{templateId}` | JournalTemplate |
| 28 | `api_am_trade_management_service_toggleFavorite` | POST | `/v1/journal-templates/{templateId}/favorite` | JournalTemplate |
| 29 | `api_am_trade_management_service_useTemplate` | POST | `/v1/journal-templates/{templateId}/use` | JournalTemplate |
| 30 | `api_am_trade_management_service_getAdherence` | GET | `/v1/journal/adherence` | TradeJournal |
| 31 | `api_am_trade_management_service_bulkArchive` | POST | `/v1/journal/bulk/archive` | TradeJournal |
| 32 | `api_am_trade_management_service_bulkDelete` | POST | `/v1/journal/bulk/delete` | TradeJournal |
| 33 | `api_am_trade_management_service_bulkAddTags` | POST | `/v1/journal/bulk/tags` | TradeJournal |
| 34 | `api_am_trade_management_service_getJournalEntriesByDateRange` | GET | `/v1/journal/date-range` | TradeJournal |
| 35 | `api_am_trade_management_service_exportCsv` | GET | `/v1/journal/export` | TradeJournal |
| 36 | `api_am_trade_management_service_createFromTrades` | POST | `/v1/journal/from-trades` | TradeJournal |
| 37 | `api_am_trade_management_service_importCsvFile` | POST | `/v1/journal/import` | TradeJournal |
| 38 | `api_am_trade_management_service_getLessons` | GET | `/v1/journal/lessons` | TradeJournal |
| 39 | `api_am_trade_management_service_getMistakesSummary` | GET | `/v1/journal/mistakes/summary` | TradeJournal |
| 40 | `api_am_trade_management_service_getReportCard` | GET | `/v1/journal/report-card` | TradeJournal |
| 41 | `api_am_trade_management_service_getSummary` | GET | `/v1/journal/summary` | TradeJournal |
| 42 | `api_am_trade_management_service_getJournalEntriesByTrade` | GET | `/v1/journal/trade/{tradeId}` | TradeJournal |
| 43 | `api_am_trade_management_service_getJournalEntriesByUser` | GET | `/v1/journal/user` | TradeJournal |
| 44 | `api_am_trade_management_service_getJournalEntry` | GET | `/v1/journal/{entryId}` | TradeJournal |
| 45 | `api_am_trade_management_service_updateJournalEntry` | PUT | `/v1/journal/{entryId}` | TradeJournal |
| 46 | `api_am_trade_management_service_deleteJournalEntry` | **DELETE** | `/v1/journal/{entryId}` | TradeJournal |
| 47 | `api_am_trade_management_service_listAttachments` | GET | `/v1/journal/{entryId}/attachments` | TradeJournal |
| 48 | `api_am_trade_management_service_addAttachment` | POST | `/v1/journal/{entryId}/attachments` | TradeJournal |
| 49 | `api_am_trade_management_service_removeAttachment` | **DELETE** | `/v1/journal/{entryId}/attachments` | TradeJournal |
| 50 | `api_am_trade_management_service_updateExecution` | PUT | `/v1/journal/{entryId}/execution` | TradeJournal |
| 51 | `api_am_trade_management_service_linkTrade` | POST | `/v1/journal/{entryId}/link-trade` | TradeJournal |
| 52 | `api_am_trade_management_service_updatePostReview` | PUT | `/v1/journal/{entryId}/post-review` | TradeJournal |
| 53 | `api_am_trade_management_service_updatePrePlan` | PUT | `/v1/journal/{entryId}/pre-plan` | TradeJournal |
| 54 | `api_am_trade_management_service_compareMetrics` | GET | `/v1/metrics/compare` | TradeMetrics |
| 55 | `api_am_trade_management_service_getMetricsTrends` | GET | `/v1/metrics/trends` | TradeMetrics |
| 56 | `api_am_trade_management_service_getAvailableMetricTypes` | GET | `/v1/metrics/types` | TradeMetrics |
| 57 | `api_am_trade_management_service_getNotebookItems` | GET | `/v1/notebook/items` | Notebook |
| 58 | `api_am_trade_management_service_createNotebookItem` | POST | `/v1/notebook/items` | Notebook |
| 59 | `api_am_trade_management_service_getNotebookItem` | GET | `/v1/notebook/items/{itemId}` | Notebook |
| 60 | `api_am_trade_management_service_updateNotebookItem` | PUT | `/v1/notebook/items/{itemId}` | Notebook |
| 61 | `api_am_trade_management_service_deleteNotebookItem` | **DELETE** | `/v1/notebook/items/{itemId}` | Notebook |
| 62 | `api_am_trade_management_service_getNotebookTags` | GET | `/v1/notebook/tags` | Notebook |
| 63 | `api_am_trade_management_service_createNotebookTag` | POST | `/v1/notebook/tags` | Notebook |
| 64 | `api_am_trade_management_service_updateNotebookTag` | PUT | `/v1/notebook/tags/{tagId}` | Notebook |
| 65 | `api_am_trade_management_service_deleteNotebookTag` | **DELETE** | `/v1/notebook/tags/{tagId}` | Notebook |
| 66 | `api_am_trade_management_service_getPortfolioSummariesForAuthenticatedUser` | GET | `/v1/portfolio-summary/by-owner` | PortfolioSummary |
| 67 | `api_am_trade_management_service_getPortfolioSummaryByOwnerIdFallback` | GET | `/v1/portfolio-summary/by-owner/{ownerId}` | PortfolioSummary |
| 68 | `api_am_trade_management_service_comparePortfolios` | GET | `/v1/portfolio-summary/compare` | PortfolioSummary |
| 69 | `api_am_trade_management_service_getPortfolioSummary` | GET | `/v1/portfolio-summary/{portfolioId}` | PortfolioSummary |
| 70 | `api_am_trade_management_service_getAssetAllocation` | GET | `/v1/portfolio-summary/{portfolioId}/asset-allocation` | PortfolioSummary |
| 71 | `api_am_trade_management_service_getPortfolioPerformance` | GET | `/v1/portfolio-summary/{portfolioId}/performance` | PortfolioSummary |
| 72 | `api_am_trade_management_service_recalculatePortfolio` | POST | `/v1/portfolio-summary/{portfolioId}/recalculate` | PortfolioSummary |
| 73 | `api_am_trade_management_service_updatePortfolio` | PUT | `/v1/portfolios/{portfolioId}` | Portfolio |
| 74 | `api_am_trade_management_service_deletePortfolio` | **DELETE** | `/v1/portfolios/{portfolioId}` | Portfolio |
| 75 | `api_am_trade_management_service_getDashboardPreferences` | GET | `/v1/preferences/dashboard` | UserPreferences |
| 76 | `api_am_trade_management_service_saveDashboardPreferences` | POST | `/v1/preferences/dashboard` | UserPreferences |
| 77 | `api_am_trade_management_service_resetDashboardPreferences` | POST | `/v1/preferences/dashboard/reset` | UserPreferences |
| 78 | `api_am_trade_management_service_getAllActiveBasicByOwnerId` | GET | `/v1/trade-summary/basic/by-owner/{ownerId}` | TradeSummary |
| 79 | `api_am_trade_management_service_getBasicTradeSummary` | GET | `/v1/trade-summary/basic/{id}` | TradeSummary |
| 80 | `api_am_trade_management_service_getCompositeTradeSummary` | GET | `/v1/trade-summary/composite/{id}` | TradeSummary |
| 81 | `api_am_trade_management_service_getDetailedTradeSummaryByBasicId` | GET | `/v1/trade-summary/detailed/by-basic/{basicId}` | TradeSummary |
| 82 | `api_am_trade_management_service_getDetailedTradeSummary` | GET | `/v1/trade-summary/detailed/{id}` | TradeSummary |
| 83 | `api_am_trade_management_service_getTradeDetailsByTimePeriod` | GET | `/v1/trade-summary/trades` | TradeSummary |
| 84 | `api_am_trade_management_service_deleteTradeSummary` | **DELETE** | `/v1/trade-summary/{id}` | TradeSummary |
| 85 | `api_am_trade_management_service_getTradeDetailsByDateRange` | GET | `/v1/trades/calendar/custom` | TradeManagement |
| 86 | `api_am_trade_management_service_getTradeDetailsByDay` | GET | `/v1/trades/calendar/day` | TradeManagement |
| 87 | `api_am_trade_management_service_getTradeDetailsByFinancialYear` | GET | `/v1/trades/calendar/financial-year` | TradeManagement |
| 88 | `api_am_trade_management_service_getTradeDetailsByMonth` | GET | `/v1/trades/calendar/month` | TradeManagement |
| 89 | `api_am_trade_management_service_getTradeDetailsByQuarter` | GET | `/v1/trades/calendar/quarter` | TradeManagement |
| 90 | `api_am_trade_management_service_addTrade` | POST | `/v1/trades/details` | Trade |
| 91 | `api_am_trade_management_service_addOrUpdateTrades` | POST | `/v1/trades/details/batch` | Trade |
| 92 | `api_am_trade_management_service_getTradeDetailsByTradeIds` | POST | `/v1/trades/details/by-ids` | Trade |
| 93 | `api_am_trade_management_service_filterTradeDetails` | POST | `/v1/trades/details/filter` | Trade |
| 94 | `api_am_trade_management_service_getTradeDetailsByPortfolioAndSymbols` | GET | `/v1/trades/details/portfolio/{portfolioId}` | Trade |
| 95 | `api_am_trade_management_service_updateTrade` | PUT | `/v1/trades/details/{tradeId}` | Trade |
| 96 | `api_am_trade_management_service_deleteTrade` | **DELETE** | `/v1/trades/details/{tradeId}` | Trade |
| 97 | `api_am_trade_management_service_getTradesByFilters` | GET | `/v1/trades/filter` | Trade |
| 98 | `api_am_trade_management_service_getTradeDetailsByPortfolio` | GET | `/v1/trades/portfolio-details/{portfolioId}` | TradeManagement |

## am-ui-test-agent

6 tools · Fin AI: not allowed

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_ui_test_agent_run_test_suite_api_v1_test_run_post` | POST | `/api/v1/test/run` |  |
| 2 | `api_am_ui_test_agent_run_auth_flow_test_api_v1_test_run_auth_post` | POST | `/api/v1/test/run/auth` |  |
| 3 | `api_am_ui_test_agent_get_test_status_api_v1_test_status__testId__get` | GET | `/api/v1/test/status/{testId}` |  |
| 4 | `api_am_ui_test_agent_get_test_report_html_api_v1_test_report__testId__get` | GET | `/api/v1/test/report/{testId}` |  |
| 5 | `api_am_ui_test_agent_promote_design_baseline_api_v1_design_baseline_promote_post` | POST | `/api/v1/design/baseline/promote` |  |
| 6 | `api_am_ui_test_agent_health_health_get` | GET | `/health` |  |

## am-user-platform

12 tools · Fin AI: **allowed prefix** `api_am_user_platform_` (still off by default)

| # | Tool | Method | Path | Tag |
|--:|---|---|---|---|
| 1 | `api_am_user_platform_health_health_get` | GET | `/health` |  |
| 2 | `api_am_user_platform_health_live_health_live_get` | GET | `/health/live` |  |
| 3 | `api_am_user_platform_ready_ready_get` | GET | `/ready` |  |
| 4 | `api_am_user_platform_list_sessions_v1_user_platform_ai_sessions_get` | GET | `/v1/user-platform/ai/sessions` | ai-sessions |
| 5 | `api_am_user_platform_create_session_v1_user_platform_ai_sessions_post` | POST | `/v1/user-platform/ai/sessions` | ai-sessions |
| 6 | `api_am_user_platform_get_session_v1_user_platform_ai_sessions__session_id__get` | GET | `/v1/user-platform/ai/sessions/{session_id}` | ai-sessions |
| 7 | `api_am_user_platform_update_session_v1_user_platform_ai_sessions__session_id__patch` | PATCH | `/v1/user-platform/ai/sessions/{session_id}` | ai-sessions |
| 8 | `api_am_user_platform_delete_session_v1_user_platform_ai_sessions__session_id__delete` | **DELETE** | `/v1/user-platform/ai/sessions/{session_id}` | ai-sessions |
| 9 | `api_am_user_platform_create_feedback_v1_user_platform_ai_feedback_post` | POST | `/v1/user-platform/ai/feedback` | ai-sessions |
| 10 | `api_am_user_platform_get_session_context_internal_ai_sessions__session_id__context_get` | GET | `/internal/ai/sessions/{session_id}/context` | internal-ai |
| 11 | `api_am_user_platform_append_session_messages_internal_ai_sessions__session_id__messages_post` | POST | `/internal/ai/sessions/{session_id}/messages` | internal-ai |
| 12 | `api_am_user_platform_purge_user_ai_data_internal_ai_users__user_id__data_delete` | **DELETE** | `/internal/ai/users/{user_id}/data` | internal-ai |

