# Moodia Mind Check · AI 心理状态评估

> 通过专业对话，帮助每个人更全面地了解自己的情绪与心理状态。

Claude Code plugin marketplace for **Moodia Mind Check** — an agent-native interface to
Moodia's structured, multi-turn mental-health assessment. The plugin ships the skill
(consultation behavior) **and** a typed MCP server, so it works right after install.

The Skill **never diagnoses**. All workflow control, risk recognition, diagnosis-support
output, records, and reports are produced by the **Moodia backend**. It is not a
substitute for emergency care, crisis intervention, or an in-person clinician.

## Install (Claude Code)

```
/plugin marketplace add moodia-ai/moodia-mind-check
/plugin install moodia-mind-check@moodia
```

Then just say something like “我想做个心理评估” / “最近很焦虑，想聊聊”.
The bundled MCP server (`moodia-mind-check`) is started automatically — no build step.

## Access

Installing is free. A live assessment needs a signed-in Moodia account.

- **Closed beta: phone number + SMS code only.** A brand-new phone with no account
  returns `新用户注册需要邀请码`.
- **No account?** Follow Moodia on 小红书 (RED) — https://xhslink.com/m/5DFSStQp9QL —
  **check the pinned post or send a DM to get an invite code**, register in the official
  Moodia app/web, then come back and sign in with phone + SMS. The Skill never registers
  users or collects invite codes.
- Already have a token? Set `MOODIA_MEDICAL_API_TOKEN` in the environment to skip login.

## What you get

- Structured multi-turn assessment (basic → precise → differential → summary), with a
  live progress line each turn.
- DSM-5-informed coverage across 20+ directions; a readable state report at the end —
  turning “something feels off” into something you can describe.
- Chinese / English, profile management, records & reports.
- Privacy redaction (phone / tokens masked); risk flagged by the backend with a safety note.

## Other runtimes

- **Codex CLI / other Agent-Skills hosts:** copy `plugins/moodia-mind-check/skills/moodia-mind-check`
  into the host's skills directory.
- **ChatGPT:** import the skill's OpenAPI as Custom GPT Actions (see the main repo).

## Structure

```
.claude-plugin/marketplace.json          # marketplace "moodia"
plugins/moodia-mind-check/
  .claude-plugin/plugin.json             # plugin "moodia-mind-check" v0.21.0
  skills/moodia-mind-check/              # SKILL.md + API_CONTRACT.md + scripts + tests
  mcp/moodia-mind-check-mcp.mjs          # self-contained MCP server (node, no deps)
  .mcp.json                              # wires the MCP server via ${CLAUDE_PLUGIN_ROOT}
```

---

© Moodia. See `LICENSE`. Report & account entitlements (Pro, paid unlock, activity
pricing) are governed by the Moodia backend and the official app/web.
