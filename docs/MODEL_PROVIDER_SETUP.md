# Model provider setup

AI POISON uses a small provider adapter in `agents/model_client.py`.
The default provider is `mock`, so tests and scheduled planning work without
an API key or paid model service.

## Enable an OpenAI-compatible endpoint

In GitHub, open the repository's **Settings → Secrets and variables → Actions**.

Add these repository variables:

- `AI_POISON_MODEL_PROVIDER`: `openai_compatible`
- `AI_POISON_API_BASE`: the provider's API base URL, including its version prefix
  when required (for example, an OpenAI-compatible `/v1` base)
- `AI_POISON_MODEL`: the exact model identifier supported by that endpoint

Add this repository secret:

- `AI_POISON_API_KEY`: the API key for that provider

Never commit API keys to source files, JSON configuration, issues, or logs.
If the provider is not configured, leave the provider variable unset: the
workflow defaults to mock mode.

## Request and cost limits

- At most 2 improvement tasks are sent to the model per workflow run.
- Prompt input is capped by `max_prompt_chars` in
  `config/self_improvement.json`.
- Model output is capped by `max_output_tokens` in `config/model.json`.
- Each request has a bounded timeout.
- There are no automatic model retries in this milestone.

## Current capability boundary

The model only converts a detected improvement proposal into a structured task
specification. It cannot edit repository files, run shell commands, change
workflow permissions, create branches, or open pull requests. The task planner
validates the response against the proposal's allowed file list and protected
paths. The Coder remains disabled until its isolated execution and QA gates
are implemented.
