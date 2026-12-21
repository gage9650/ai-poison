# Model provider setup

AI POISON defaults to a deterministic mock provider. It requires no API key and can run repository assessment, planning, and the built-in maintenance tasks.

## Enable an OpenAI-compatible endpoint

In GitHub, open the repository's **Settings → Secrets and variables → Actions**.

Add these repository variables:

- AI_POISON_MODEL_PROVIDER: openai_compatible
- AI_POISON_API_BASE: the provider's API base URL, including its version prefix when required (for example, an OpenAI-compatible /v1 base)
- AI_POISON_MODEL: the exact model identifier supported by that endpoint

Add this repository secret:

- AI_POISON_API_KEY: the API key for that provider

Never commit API keys to source files, JSON configuration, issues, or logs. If the provider is not configured, leave the provider variable unset: the workflow defaults to mock mode. External model calls may incur usage charges; check the provider's pricing and account limits before enabling them.

## Automation flow

- Observer scans the repository and creates proposals without editing source files.
- Planner converts a proposal into a constrained JSON task and validates its file list.
- Coder uses the selected model to generate complete UTF-8 file contents for explicitly approved paths. It does not execute model-generated commands. The default mock mode supports deterministic README and Python bytecode maintenance tasks.
- Reviewer independently re-checks the changed-file allowlist, protected paths, file sizes, UTF-8 text, and secret-like patterns.
- QA verifies that the working-tree changes exactly match the Coder's declared file list, then runs unit tests, compile checks, and git diff --check.
- Publisher runs only after QA passes. It pushes an isolated task branch and creates a draft PR against feature/multi-agent-automation.

## Request and change limits

- At most 2 tasks are processed per workflow run.
- A task can name at most 20 files.
- Each file is limited to 100 KB.
- The task prompt is capped; provider request timeout and output token limits are bounded in config/model.json.
- There are no automatic model retries.
- Protected paths include workflow, config, schemas, shared state, and automation control files.
- The workflow does not auto-merge. Human review is required.

## GitHub Actions permissions

The workflow declares read-only permissions globally and grants contents: write plus pull-requests: write only to its automation job. The checkout step disables credential persistence. The GitHub token is not available during Coder or QA; it is supplied only to the fixed Publisher step after QA passes.

Repository Actions settings must allow the workflow's GITHUB_TOKEN to write contents and pull requests. Also enable **Settings → Actions → General → Allow GitHub Actions to create and approve pull requests**. When this setting is off, the workflow leaves the verified task branch in place and reports that a manual draft PR is needed. Organization-level policy may further restrict these permissions.

## Limitations

The OpenAI-compatible adapter expects a /chat/completions endpoint that supports JSON-object responses. Compatibility varies by provider. The model's output is not trusted: paths, output shape, sizes, and secret-like strings are checked again before changes are applied. These checks reduce risk but do not prove generated source code is safe; review every draft PR before merging.

## Branch-only activation note

- The `push` trigger has been verified on `feature/multi-agent-automation`.
- GitHub requires `workflow_dispatch` and `schedule` workflow files to exist on the default branch. Because this work intentionally changes only the feature branch, manual dispatch and weekly scheduling will not activate until the workflow file is also merged or copied to the default branch.
- Automatic draft PR creation also requires **Settings → Actions → General → Allow GitHub Actions to create and approve pull requests**. When disabled, the workflow completes with a warning and leaves the verified task branch available for a manually created PR.

