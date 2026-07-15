# Moodia Medical API Contract

Version: 0.21.0  
Audience: external agents, MCP tools, Skill runtimes, and integration developers.

This is the agent-facing contract extracted from the official Moodia user API documentation. It intentionally excludes internal implementation details that are not required for external agent execution.

## Base URLs

Production:
```text
https://app.moodia.ai/api
```

Development / test:
```text
https://ai-dev.orillusion.com/api
```

Default to production unless configured otherwise.

## Authentication

Protected APIs require:
```http
Authorization: Bearer <token>
```

The Bearer token is a **user session token produced by the login flow** — Moodia does not currently issue standalone developer API keys.

**Closed beta: phone number + SMS code is the only agent-facing login method.** `POST /auth/sms` → `POST /auth/login` (invite-gated). Email login and in-agent Google login are not available during the beta.

- Existing accounts sign in directly with phone + SMS code.
- `/auth/login` is **invite-gated**: a brand-new phone with no account returns 400 `新用户注册需要邀请码`. The Skill does **not** register users or collect invite codes — on that 400, guide the user to follow Moodia on 小红书 (RED) — https://xhslink.com/m/5DFSStQp9QL — and check the pinned post or DM for an invite code, register in the official Moodia app/web, then return and sign in with phone + SMS. Always include the 小红书 link in this guidance.
- Session tokens carry an `expire` timestamp and can be renewed once via `POST /auth/refresh`.

`MOODIA_MEDICAL_API_TOKEN` is an optional environment carrier for a token obtained earlier:
```bash
MOODIA_MEDICAL_API_TOKEN=your_token_here
```

## Auth APIs

### POST /auth/sms

Request:
```json
{ "username": "13800138000" }
```

Response:
```json
{ "username": "13800138000", "done": "ok", "invited": true }
```

No authentication required. Same phone number cannot request another code within 60 seconds.

### POST /auth/login

Completes login for a code sent by `/auth/sms` — pass the same phone `username` the code was requested for. Codes expire after 15 minutes. **Invite-gated** (closed beta).

Request:
```json
{ "username": "13800138000", "code": "123456" }
```

Response (existing account):
```json
{
  "username": "13800138000",
  "token": "...",
  "expire": 1700000000000,
  "pro": { "hasPro": false, "expireAt": "" },
  "userType": "normal"
}
```

Rules:
- `username` (phone) and `code` are required.
- **New-user gate**: a phone with no existing account returns **400** with body `新用户注册需要邀请码`. The Skill never registers users or sends an invite code — treat this 400 as "no account yet" and guide the user to Moodia's 小红书 (https://xhslink.com/m/5DFSStQp9QL) for an invite code — pinned post or DM (see Authentication). The bundled script / MCP attach a `hint` saying exactly this, including the link.
- Wrong code → 400 `验证码错误`; expired code (>15 min) → 400 `验证码已超时，请重新获取`; code never requested → 401 `请先获取验证码`.
- Do not display token.

### POST /auth/refresh

Requires authentication. Response shape is the same as login.

- 401: token invalid/expired; re-authenticate.
- 500: transient issue; do not immediately destroy token unless repeated.

### GET /auth/activity-status

Requires authentication. Responses:
```json
{ "state": "expired" }
```
```json
{ "state": "fresh" }
```
```json
{ "state": "active", "cid": "xxxx-xxxx-xxxx" }
```

Use only for onboarding/activity flows.

## Profile APIs

### GET /profiles

Response:
```json
[
  {
    "profileId": "p1",
    "name": "张三",
    "gender": "male",
    "age": 28,
    "prompt": "",
    "remark": ""
  }
]
```

### POST /profiles

Request:
```json
{ "name": "张三", "gender": "male", "age": 28 }
```

Required: `name`, `gender` (`male`/`female`), `age`.

Optional extended-info objects (values are frontend option **codes**; the backend whitelists keys, trims and caps strings at 500 chars, keeps only string items in arrays — max 64 items × 64 chars — and does **not** validate code enums; omitted fields default to empty):

- `background` — social background & family history. Keys: `education`, `educationOther`, `work`, `workOther`, `familyHistory`, `familyTypes` (array), `familyOtherNote`, `familyRelation`.
- `health` — health & life history. Keys: `pastHistory` (array), `pastHistoryNote`, `allergy` (array), `allergyNote`, `lifestyle` (array), `lifestyleOther`, `marriage`, `fertility`, `childrenCount`, `fertilityOther`, `menstruation` (array), `menstruationOther`, `physFamily` (array), `physFamilyNote`.

The response echoes the cleaned `background` / `health`, and `GET /profiles` returns them as stored.

### PUT /profiles/:profileId

Path parameter `profileId` format:
```text
/^[A-Za-z0-9_-]{1,64}$/
```

Request body same as create profile (including optional `background` / `health`). Confirm target and fields before calling. `background` / `health` semantics on update: field omitted → old value kept; field present → whole object replaced (after cleaning).

### DELETE /profiles/:profileId

Deletes profile and associated chat/record data. Explicit confirmation required. If associated conversation deletion fails, backend may return 500 and profile directory will not be deleted.

### GET /profiles/:profileId/records

Response:
```json
[
  {
    "conversationId": "cid-xxx",
    "content": "## 病历\n...",
    "meta": {
      "create-time": "1700000000000",
      "app-id": "t1",
      "name": "2026-01-01 初诊"
    }
  }
]
```

Records are Markdown. Display faithfully.

## Consultation APIs

Prefer `/chat/sync` for non-SSE agent environments.

### POST /chat

SSE streaming endpoint.

Request:
```json
{
  "profileId": "p1",
  "query": "我最近很焦虑",
  "mode": "0",
  "lang": "zh",
  "conversation_id": "cid-xxx",
  "name": "2026-01-01 初诊",
  "activity": false
}
```

Required: `profileId`, `query`, `mode`.

Optional: `lang` (`zh`/`en`, default `zh`), `conversation_id`, `name`, `activity`.

`name` only takes effect on the first message of a new conversation. Client convention: `"{profileName}-完整测评"` (zh) / `"{profileName}-Complete Check-in"` (en). (The web client also uses a `回访`/`Follow-up` suffix for `mode="1"`; this Skill does not expose follow-up — see the mode note below.)

Mode:
```text
"0" = full / initial consultation
"1" = follow-up consultation  (backend-supported, NOT exposed by this Skill)
```

`mode="1"` requires at least one completed consultation record under the profile; otherwise backend returns 400. **Skill scope:** follow-up has not launched as a product feature, so this Skill only ever sends `mode="0"`. The MCP tool and OpenAPI schema restrict `mode` to `"0"`; the backend still accepts `"1"` for when follow-up is enabled later.

SSE events:
```text
conversation_id
message
question
message_end
error
```

### POST /chat/sync

Same request body as `/chat`, returns JSON.

Text response:
```json
{
  "conversation_id": "cid-xxx",
  "message_id": "msg-xxx",
  "messageType": "text",
  "answer": "您好，根据您描述的情况...",
  "progressInfo": {
    "step": 2,
    "total_step": 5,
    "question_num": 8,
    "answer_num": 5,
    "progress": 45,
    "risk": "false",
    "should_remind": false,
    "type": ""
  }
}
```

`progressInfo` carries the base progress fields only (no `reminder_text`, no marker arrays, no `end`); the full real-time detail lives on `GET /conversations/:conversationId/current-status`. When `should_remind` is `true`, fetch current-status to read `reminder_text`.

Question response:
```json
{
  "conversation_id": "cid-xxx",
  "message_id": "msg-xxx",
  "messageType": "question",
  "progressInfo": null,
  "questionPayload": {
    "question": "您是否曾在线下精神科就诊？",
    "actions": [
      { "title": "是", "reply": "是" },
      { "title": "否", "reply": "否" }
    ]
  }
}
```

Rules:
- `query` must be raw user message or exact selected option reply.
- `lang` must be `zh` or `en`.
- Save `conversation_id`.
- Display `answer` or `questionPayload` faithfully.
- `/chat/sync` may return 502 for upstream failure.

## Conversation APIs

### GET /conversations

Returns conversations with `id`, `name`, `created_at`, `appId`, `appName`, `inputs.profileId`, and optional `progressInfo`.

### GET /conversations/:conversationId/messages?appId=<appId>

`appId` is required. 404 means gone/deleted. 500 means transient backend error.

Each message carries `comments`, `messageType`, and `questionPayload` in addition to the Dify fields. Notes:

- Historical question messages are rewritten by the backend into text form: `answer` becomes the question text, `messageType="text"`, `questionPayload=null`. Only the latest active question arrives as `messageType="question"` (from `/chat` or `/chat/sync` responses). Do not expect clickable options in history.
- A message that had a risk marker bound (`POST .../risk-markers`) additionally carries a `risk` field; one that had a reminder marker bound (`POST .../reminder-markers`) additionally carries `reminderText`. Messages without markers omit these fields.

### DELETE /conversations/:conversationId?appId=<appId>&profileId=<profileId>

`appId` required. `profileId` optional. Explicit confirmation required.

### POST /conversations/:conversationId/rename?appId=<appId>

Request:
```json
{ "name": "新的会话名称" }
```

Name must be non-empty after trim.

### GET /conversations/:conversationId/current-status?appId=<appId>

**Primary real-time status endpoint** — progress + risk + reminder + specialist type + the authoritative end flag + history markers, in one call. `appId` is required (from `GET /conversations`). The backend reads live Dify conversation variables and persists the progress snapshot to storage when values change.

**Call it after every chat reply** (the official web frontend does exactly this on each `message_end`): the stored snapshot that feeds `progressInfo` in chat responses and conversation lists is refreshed **only** by current-status calls, so skipping it breaks progress display, reminder detection, and end detection. See SKILL.md "Per-turn status sync" for the full display/alert/relay procedure.

Response:
```json
{
  "step": 2,
  "total_step": 5,
  "question_num": 13,
  "answer_num": 4,
  "progress": 45,
  "risk": "false",
  "should_remind": false,
  "reminder_text": "",
  "type": "抑郁障碍",
  "end": false,
  "phase": "precise",
  "hint": "",
  "count": 12,
  "risk_markers": [{ "messageId": "msg-abc", "risk": "high_risk" }],
  "reminder_markers": [{ "messageId": "msg-ghi", "reminderText": "可以多描述一下你的具体感受" }],
  "stage_markers": [{ "messageId": "msg-def", "type": "抑郁障碍" }]
}
```

Field notes:

- `end`: **the authoritative completion signal** (manual complete via `POST .../complete`, or the workflow reached its final node). When `end=true`: stop sending chat messages for this conversation, tell the user the consultation is finished, and offer report generation. Judge completion by `end`, not by `progress` (they are computed separately, even though `end=true` normally coincides with `progress=100`).
- `phase`: display-stage label — `basic` (opening questions, show `count`/10), `precise` (structured assessment, show `progress`%), `differential` (differential diagnosis, no number), `summary` (wrap-up, show `progress`%), `ended` (finished), or `''` (unknown — show no stage label).
- `hint`: fixed server-side status hint for wrap-up nodes (e.g. "结果整理中，即将完成"); empty otherwise.
- `count`: message count; pairs with `phase="basic"`.
- `progress`: percentage 0–100 (integer, 1% granularity).
- `type`: Chinese clinical name of the specialist currently being assessed; empty string when not determined. **Display note**: never show this raw value to end users — the official client maps it to a softened stage label (see SKILL.md "Stage display labels"); the raw value is used only for marker relays and logic.
- `should_remind` / `reminder_text`: expression reminder from Moodia backend; `reminder_text` non-empty only when `should_remind` is `true`. Display exactly as returned.
- `risk_markers` / `reminder_markers` / `stage_markers`: per-message bindings (`{messageId, risk}` / `{messageId, reminderText}` / `{messageId, type}`). Read-only here; writes still go through the three POST marker endpoints.

Errors: **502** = Dify conversation variables unavailable (backend does not fall back to cached values) — surface a transient status-read failure and retry; do not fabricate status. **500** = general failure. There is no 404: this endpoint works from the first message on.

Legacy: `GET /conversations/:conversationId/progress` (no `appId`) still responds but is no longer part of the official contract — it serves the last persisted snapshot (only refreshed when current-status runs), lacks `end` / `phase` / `hint` / `count`, and returns 404 until a snapshot exists. New integrations must use current-status.

### POST /conversations/:conversationId/complete?appId=<appId>

Manually end a consultation. Writes the authoritative ended marker; does not change progress values and does not trigger report generation. After calling, current-status returns `end=true` (report generation is then offered per the reports flow). `appId` is required.

Response:
```json
{ "success": true }
```

Rules:
- Only call when the user **explicitly asks to end the consultation**; require confirmation first (a vague "ok" does not count). Never end a consultation on the agent's own judgment.
- There is no endpoint to un-end a consultation — treat it as final.
- 400 = missing `appId`; 500 = write failure.

### POST /conversations/:conversationId/risk-markers

Request:
```json
{ "messageId": "msg-abc-123", "risk": "high_risk" }
```

Allowed risk values: `high_risk`, `request_result`, `request_help`. Do not send `false`.

### POST /conversations/:conversationId/reminder-markers

Request:
```json
{ "messageId": "msg-ghi-789", "reminderText": "可以多描述一下你的具体感受" }
```

`reminderText` must be a non-empty string; an empty string is rejected with 400 (empty means no reminder — nothing to bind). Same relay-only boundary as risk markers: only mirror the `reminder_text` Moodia backend returned via the current-status endpoint (`should_remind=true`), never agent-invented text.

### POST /conversations/:conversationId/stage-markers

Request:
```json
{ "messageId": "msg-abc-123", "type": "summary" }
```

Do not send `type="end"`. `type="free_talk"` is normalized by backend to `自由对话`.

## Report APIs

Moodia reports:
```text
fast = free summary image / overview
full = complete report, requires Pro or paid unlock
```

Status detection overview — generation is asynchronous; pick the endpoint by need:

| Need | Endpoint | Read |
|---|---|---|
| fast status | `GET .../view-data` | `fast.status` (`null` block = never generated; `analyze` / `succeeded` / `failed`). **There is no standalone fast-status endpoint.** |
| full status (unified entry) | `GET .../view-data` | `full.status`; the `full` block is only delivered after unlock — `null` while unpaid |
| full status (status-only, works while unpaid) | `GET /reports/:conversationId` | `status`; no paywall, no render data — intended for external / AI-tool polling |
| render data | `GET .../view-data` | fast → `fast.name` + diagnose image URLs; full → `full.markdown` / `full.renderData` (unlocked and `succeeded`) |

Poll at a fixed interval (~5s) until the target block's `status` becomes `succeeded` or `failed`.

### POST /reports/:conversationId

Async report generation.

Request:
```json
{
  "mode": "fast",
  "timePoint": "2026-01-01",
  "profileId": "p1",
  "lang": "zh",
  "appId": "t1",
  "conversationName": "2026-01-01 初诊"
}
```

Required: `mode` (`fast`/`full`), `timePoint`.

`timePoint` is a required non-empty string describing the report time point. The backend does not enforce a date format — a `YYYY-MM-DD` date (usually today) is the recommended value. Omitting it returns 400.

Optional: `profileId`, `lang` (`zh`/`en`), `appId`, `conversationName`.

Rules:
- `fast` is free.
- `full` requires Pro or paid unlock.
- If full is not allowed, API returns 403.
- `success:true` means task started or existing placeholder/history exists; content may not be ready.
- Poll `GET /reports/:conversationId`.
- Actual report view data comes from `/view-data`.

### POST /reports/:conversationId/sync

Same request body as async report generation. No idempotency check. Full mode still follows 403 paywall logic.

Failure:
```json
{ "error": true, "stage": "analyse", "message": "..." }
```

Stage values: `analyse`, `buildProfile`, `saveResult`.

### GET /reports/:conversationId

Checks latest full report status.

Response:
```json
{
  "success": true,
  "hasReport": true,
  "fileName": "1700000000000.json",
  "status": "succeeded",
  "updatedAt": 1700000000000
}
```

Status: `analyze`, `succeeded`, `failed`, `unknown`.

404 means no full report record exists.

### GET /reports/:conversationId/view-data

Response:
```json
{
  "isPaid": false,
  "userType": "normal",
  "fast": {
    "status": "succeeded",
    "fileName": "1700000000000_fast.json",
    "updatedAt": 1700000000000,
    "name": "impatience"
  },
  "full": null,
  "diagnoseImageUrl": "https://...",
  "diagnoseImageThumbUrl": "https://...",
  "diagnoseImageShareUrl": "https://..."
}
```

Rules:
- `userType` reflects the account type (observed values: `"normal"`, `"test"`); Pro status is carried by the account's `pro.hasPro`, not by `userType`.
- `isPaid` means the full block is unlocked for this conversation.
- `fast` may exist even if `full` is null; the diagnose image URLs may exist even when both blocks are null.
- `full` is null until a full report has been generated and unlocked — a null `full` does not by itself mean the account cannot generate one (check the price endpoint).
- Do not invent full report content if `full` is null.
- `diagnoseImageUrl` / `diagnoseImageThumbUrl` / `diagnoseImageShareUrl` are **signed URLs valid for ~30 minutes** (CDN-fronted). Never cache or re-send stale links — re-fetch view-data for fresh ones. The fast report's user-facing result **is** this image (thumb = preview, full-size = the summary card).
- When unlocked and `status="succeeded"`, `full.markdown` is the complete report body (Markdown, display faithfully) and `full.renderData` is chart JSON consumed by the report web page — it is not meant to be narrated as text.

### Report web page

The full report has a browser-viewable page (the same one the official client opens):

```text
{site_base}/report/{conversationId}
```

`site_base`: `https://app.moodia.ai` (production) / `https://ai-dev.orillusion.com` (development) — the **SPA host**, not the `/api` base. The page requires the user to log in with their Moodia account, then renders the full illustrated report (markdown + charts). Direct users here for the complete visual report; use `full.markdown` for inline text display.

### GET /reports/:conversationId/price

Pro/test account — no purchase needed, full-report generation is already allowed
(verified live: a `test` account generates `mode="full"` successfully):
```json
{ "available": false, "reason": "type" }
```

Already paid for this conversation:
```json
{ "available": false, "reason": "paid" }
```

Normal (free-tier) account, activity price:
```json
{
  "available": true,
  "kind": "activity",
  "amount": 1,
  "description": "心理评估报告-活动优惠价"
}
```

Normal (free-tier) account, single unlock:
```json
{
  "available": true,
  "kind": "single",
  "amount": 2,
  "description": "心理评估报告-单次解锁"
}
```

`amount` is in cents / 分.

Semantics: `available:false` means there is nothing to purchase — either the account
type already has access (`reason:"type"`, Pro/test) or this conversation is already
unlocked (`reason:"paid"`). It does **not** mean the full report is inaccessible.
`available:true` means a purchase is required before `full` content unlocks; payment
happens only in the Moodia App / web.

## Language support

Language-supported endpoints:
- `POST /chat`
- `POST /chat/sync`
- `POST /reports/:conversationId`
- `POST /reports/:conversationId/sync`

Language values:
```text
zh
en
```

Current contract does not define:
- `GET /reports/:conversationId/view-data?lang=...`
- `GET /reports/:conversationId?lang=...`
- language filtering in `GET /conversations`

Therefore, set language when generating consultation output or reports.

## Error codes

| Status | Meaning |
|---|---|
| 400 | Parameter missing or invalid |
| 401 | Token invalid, expired, or missing |
| 403 | Forbidden or paywall |
| 404 | Resource not found |
| 429 | Rate limited if present |
| 500 | Server internal error |
| 502 | Upstream chat failure for `/chat/sync` |

Do not fabricate success.
