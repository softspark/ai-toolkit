---
title: "Model compatibility for skills and agents"
category: reference
service: ai-toolkit
tags: [models, skills, agents, codex, copilot, claude, effort]
version: "1.8.1"
created: "2026-09-23"
last_updated: "2026-12-26"
description: "Dated model snapshot and rules separating runtime selection, API parameters and prompt guidance."
---

# Model compatibility for skills and agents

Reviewed 2026-12-26 (Antigravity), 2026-12-21 (Claude) and 2026-12-12 (the rest). Check the active client's picker, project policy and user
selection before choosing a model. Account access varies by provider and client.

## Runtime selection and API examples are different surfaces

All 44 native Claude agents declare a tier alias (18 Opus, 25 Sonnet, one Haiku).
Thirteen set effort (12 `high`, one `xhigh`). Of 118 skills, only `orchestrate`,
`swarm` and `workflow` set a model, each using Opus. Skill effort declarations
comprise 13 `low`, 76 `medium`, 26 `high`, one `xhigh` and two omitted. Use the
configured role in delegation examples unless the user requests an override.

| Surface | Selection contract | Toolkit behavior |
|---------|--------------------|------------------|
| Claude Code | Named models and `opus`/`sonnet`/`haiku` aliases; resolution depends on provider and configuration | Existing agent tiers remain aliases; skill and agent frontmatter are Claude-specific unless an adapter explicitly maps them |
| Codex | Client model picker/configuration and native custom-agent configuration | Generated agents omit model overrides, preserving the host's selection; Claude skill `effort` is not a Codex reasoning setting |
| Copilot | Account/client model availability, picker and supported custom-agent configuration | Generated agents omit provider-specific model defaults; Claude aliases are not portable Copilot model IDs |
| Other editor agents | Cursor and Antigravity emit `model: inherit`. Augment, Gemini and OpenCode omit the model field. | Each host resolves its own model selection. |
| Antigravity headless executor | Exact `agy --model` slug; an optional canonical role is sent as prompt guidance from the managed agent definition, never as `--agent` | Claude may delegate only through the audited task bridge; no alias translation, credential export or raw-proxy use |
| Aider | New toolkit configuration files set `model` and `editor-model` to `claude-sonnet-5-5` | The global installer preserves an existing configuration file. |
| API examples | Explicit provider model ID plus that model's endpoint and capability contract | Receive configured models, budgets and rates; application fallback must use an approved compatible set |

Claude aliases do not imply the same concrete model on every provider. The
current Claude Code reference maps Anthropic API `opus` to Opus 5.6, `sonnet`
to Sonnet 5.6 and `haiku` to Haiku 5.5, while other providers can resolve
differently. By default, `fable` selects Fable 5.2 except in Claude apps gateway
sessions, where it selects Fable 5. Opus 5.6 and Sonnet 5.6 need Claude Code
2.1.354 or later; Opus 5.5 needs 2.1.280, Sonnet 5.5 2.1.284 and Haiku 5.5
2.1.293. See
[Claude Code model configuration](https://code.claude.com/docs/en/model-config).

The toolkit's agents and skills use the aliases, so Claude Code 2.1.354 moves them
from the 5.5 to the 5.6 models without a toolkit change. To stay on Opus 5.5, set
`ANTHROPIC_DEFAULT_OPUS_MODEL=claude-opus-5-5`
([2.1.354 release notes](https://github.com/anthropics/claude-code/releases/tag/v2.1.354)).

## Reviewed model families

| Provider/surface | Current examples at review time | Important boundary |
|------------------|---------------------------------|--------------------|
| OpenAI API | `gpt-6.3-astra`, `gpt-6.2-astra` and `gpt-6.2-sol` | Use Responses for tool calling. Use `low` when migrating a request from `none` or `minimal`; `gpt-6.3-astra` takes `low`, `medium`, `high`, `xhigh` or `max` (no `none`) and $8 / $40 per million input / output tokens, with long-context rates above 272,000 input tokens. Keep prefix history stable across turns. |
| Codex | `gpt-6.2-sol` for everyday coding, `gpt-6.3-astra` for demanding work where the account's picker lists it, `gpt-6.1-terra` for visual and writing tasks, `gpt-6-luna` for focused work | `gpt-6.2-astra` and earlier Sol IDs remain in the model catalog. Preserve configured choices within the account's available models. |
| Claude API | `claude-opus-5-6`, `claude-fable-5-2`, `claude-sonnet-5-6`, `claude-haiku-5-5` | Opus, Sonnet 5.6 and Haiku default to `medium`; Fable and Sonnet 5.5 default to `high`. All support `low`, `medium`, `high`, `xhigh` and `max`. `claude-opus-5-5`, `claude-sonnet-5-5` and Fable 5.1 remain selectable by ID. |
| GitHub Copilot | Offers models from multiple providers, including current GPT-6 and Claude families | Plan, organization policy and client determine the actual list; utility models are not selectable session models |
| Antigravity CLI 1.6.2 | `gemini-4-neon-low`, `medium`, `high`, `xhigh`, plus `gemini-pro-orchestrator-neon` when available | Availability depends on account/plan. `agy models` lists Opus 5.5 and Sonnet 5.5 but not the 5.6 models (2026-12-26); the toolkit bridge accepts only the Gemini slugs. The unmodified harness is a task executor, not a Gemini API or Claude model override. |

Sources: [OpenAI latest model guide](https://developers.openai.com/api/docs/guides/latest-model),
[GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra),
[Codex models](https://learn.chatgpt.com/docs/models),
[Claude models](https://platform.claude.com/docs/en/models/overview),
[Claude effort](https://platform.claude.com/docs/en/build-with-claude/effort),
[Copilot availability](https://docs.github.com/en/copilot/reference/ai-models/supported-models).

### Claude Opus 5.6 and 5.5

Read on 2026-12-21 from Anthropic's pages; each row names its source.

| Property | Opus 5.6 | Opus 5.5 | Source |
|----------|----------|----------|--------|
| API ID | `claude-opus-5-6` | `claude-opus-5-5` | [5.6](https://platform.claude.com/docs/en/models/opus-5-6/overview), [5.5](https://platform.claude.com/docs/en/models/opus-5-5/overview) |
| Status | Active (latest); retirement not before 2027-12-21 | Active (legacy); retirement not before 2027-09-22 | [Deprecations](https://platform.claude.com/docs/en/about-claude/model-deprecations) |
| Context window / max output | 1M / 128K tokens | 1M / 128K tokens | [Models overview](https://platform.claude.com/docs/en/models/overview) |
| Batch output up to 300K (beta header) | No | Yes | [What's new](https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6) |
| Input / output per million tokens | $4 / $20 | $4 / $20 | [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cache write, 5 minutes / 1 hour | $5 / $8 | $5 / $8 | [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| Cache read | $0.20 (5% of input) | $0.20 (5% of input) | [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| Minimum cacheable prompt | 512 tokens | 512 tokens | [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) |
| Effort levels, default | `low` to `max`, `medium` | `low` to `max`, `medium` | [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| Thinking | Adaptive, always on | Adaptive, always on | [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| Data retention | 30 days required, unless eligible for zero retention | No such requirement | [What's new](https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6) |

Unconfirmed: the Opus 5.6 pages do not say whether its tokenizer differs from
that of 5.5. Measure token counts before you reuse a 5.5 budget.

Retirement is also surface-specific. At this review date, Codex with ChatGPT
sign-in has retired GPT-5.4/mini and GPT-5.5 (2026-10-14).
That notice does not retire those models from the OpenAI API or establish
Copilot availability. Check the relevant account/client instead of applying
one product's retirement list globally. See the Codex models reference above.

## Effort, caching and prompting

Opus 5.6 API migrations from 5.5 keep the prices and the thinking, effort and tool
choice settings, but not the behavior. Editing an earlier turn that carries
thinking blocks returns a 400 error by default. Structured outputs can end with
the stop reason `schema_enforcement_failed`, and most nonstandard schema keywords
(`nullable`) are rejected. Thinking blocks work only in the account that produced
them and do not carry over to other models. Forced `tool_choice` (`any`, `tool`)
returns a 400 error. An effort level gives a different amount of thinking.
[What's new](https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6),
[migration guide](https://platform.claude.com/docs/en/models/opus-5-6/migration-guide).

Sonnet 5.5 API migrations are not model-name substitutions: forced `tool_choice`
values `any` and `tool` are rejected, and thinking-block handling changed.
Existing examples targeting Sonnet 5 remain examples for that model until their
full request/response contract is migrated.
[Migration guide](https://platform.claude.com/docs/en/models/sonnet-5-5/migration-guide).

- Preserve effective effort when supported. An API's `reasoning.effort`,
  Claude's `output_config.effort`, and an editor's reasoning control are not
  interchangeable schemas. Do not forward unsupported sampling parameters to
  reasoning requests.
- Claude Code skill effort applies for the turn or fork. For an agent with no
  effort setting, the session's chosen effort applies when the agent uses the
  same model. Invocation overrides, `CLAUDE_CODE_EFFORT_LEVEL` and managed caps
  affect the effective level. [Claude Code model configuration](https://code.claude.com/docs/en/model-config).
- On the Claude API, changing effective top-level effort can invalidate cached
  messages. Setting the model's default explicitly is equivalent to omitting it.
  Supported per-message updates keep earlier cached content. [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching).
- Ask for a concrete result, constraints, evidence and acceptance criteria.
  Avoid blanket requests to expose chain-of-thought, unsupported universal
  performance claims, or unconditional maximum effort for every reviewer.
- A failed task is a signal to inspect context and evidence. Escalate to another
  model only within an approved routing policy; uncertainty scores alone do not
  establish which output is correct.

## Conditional Claude external executors

The Claude orchestrator and authoring/workflow skills apply
`model-routing-patterns`. The native defaults are Opus `high` for coordination,
Sonnet `high` for bounded implementation and tests, and Opus `xhigh` for hard
debugging. External executors never become Claude models or teammates.

The Codex plugin route requires an installed, effectively enabled
`codex@openai-codex` plus a callable `codex:codex-rescue` in the current Claude
session. A cache directory or SessionStart hint alone is not enough.

When the plugin is missing, disabled or unavailable, use installed native agents
with their configured models and effort. Never install/enable a plugin, change
the current model or force a cross-provider call merely to satisfy routing.
Explicit task-level model choices take precedence.

When available, Codex can own an implementation task before Claude gets stuck.
An approved read-only review of source or configuration may use `gpt-6.3-astra`
at `xhigh`, or `gpt-6.2-astra` where the account's picker does not list 6.3 yet. The review returns static evidence, mitigations and safe regression
checks. If the model is unavailable, report it and use the configured native
auditor only within the approved routing policy. An access denial or safety
refusal ends that route. Hard debugging uses `xhigh` or the native debugger.
Routine implementation keeps its configured model and effort.

The supervisor supplies working directory, owned paths, acceptance criteria and
checks; it collects final results, reviews changes and validates tests. A job ID,
empty output or a partial result is not completion. Each delegated review
retains the caller's scope and permissions.

The Antigravity route invokes the unmodified `agy` runtime through
`scripts/antigravity_harness.py`. It accepts a complete bounded task in a clean
isolated worktree, selects an exact available Neon or Orchestrator-Neon slug and
optional canonical agent independently, and uses sandboxed stream-json without
dangerous permission bypass. The agent role comes from the trusted
toolkit-managed Antigravity definition and travels as guidance in the task
prompt: agy 1.5.22 never returns a `--json-schema` result from a custom
`--agent` session. The wrapper never passes `--disable-slash-commands`:
with it agy 1.5.22 warns that `--mode plan` has no effect and runs shell
commands in a read-only task.
The role does not restrict tools: the definition's `tools:` list is not
applied, and a live run under the former `--agent` route already used tools
outside that list. Treat the role as guidance and rely on the access mode,
owned paths and the supervisor's diff review. Configured MCP servers stay
reachable, so a filesystem server can expose paths outside the worktree. The bridge validates the terminal status,
structured result, bounded/redacted diagnostics, changed paths and access mode.
Codex and Antigravity may work in parallel only on disjoint owned paths.
This route requires Linux, macOS or WSL process-group isolation. Native Windows
fails closed. Hidden Git index flags and ignored worktree content are rejected
so ownership checks cannot be bypassed through Git visibility controls.

Antigravity credentials and entitlements stay inside the official runtime. The
bridge must not expose tokens, call an internal model endpoint, create a reusable
inference proxy or silently switch model/account. For raw Gemini calls use an
approved Gemini API or Enterprise Agent Platform route instead. See the
[Antigravity Terms](https://antigravity.google/terms),
[FAQ](https://antigravity.google/docs/faq) and
[headless contract](https://antigravity.google/docs/cli/headless/).

Claude-only instruction blocks are omitted from generated native agents,
commands and materialized skills for other clients. Marker-only skills preserve
their native frontmatter and resources. Clients that read canonical skills via
catalogue pointers must ignore the explicitly scoped blocks. Codex and other
hosts use native delegation; they never delegate back to the Claude plugin.

## Cost and validation

Keep pricing outside executable prompt examples. Resolve current rates for the
actual model and account, use explicit per-million-token units, and record input,
cached input and output usage where the API reports them. Unknown rates must be
reported rather than treated as free usage. API dollar rates do not describe
Copilot credits or subscription plan usage.

Contract tests cover emitted metadata, resource preservation, fake-client
request shapes and deterministic parsing/calculation behavior. They do not
measure the quality, latency or actual token spend of every model. Live evals
require representative tasks, available models and an explicitly bounded budget.

See [review plan and evidence](../history/completed/model-compatibility-refresh-20260923.md).
