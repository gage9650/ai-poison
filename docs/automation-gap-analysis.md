# AI POISON automation gap analysis

This note records what was verified in the repository when the `asdf` work branch was prepared.

## Verified implementation

- `run_pipeline.py` calls the Harvester, Architect, Judge, and PD modules in sequence and repeats the draft/QA/review loop until approval or human escalation.
- `config/limits.json` currently defines two retries, a 12-call per-run LLM budget, a 0.15–0.65 target win-rate interval, and mock fallback permission.
- `agents/harvester.py` currently loads a week-keyed cached snapshot or copies `data/raw/mock_kr_sunscreen.json`, then validates it against the snapshot schema.
- `agents/architect.py` generates stage nodes and cards from snapshot source trust values and validates the draft against the stage schema.
- `agents/judge.py` runs 500 simulations and checks the simulated win rate against the configured interval.
- `agents/pd.py` copies a passing draft to the final-stage path, requests another revision while retry budget remains, and otherwise escalates.

## Gaps to close before claiming end-to-end automation

1. **GenRank integration:** the Harvester implementation inspected here does not call a remote adapter. The referenced `tools/genrank_adapter.py` path was not present on the inspected branch. Obtain the real GenRank API specification, authentication method, rate limits, and sample responses before implementing the mapping.
2. **Manifest promotion:** the inspected PD implementation promotes a JSON file but does not update a web manifest. Add atomic manifest promotion only after validating the final-stage artifact.
3. **LLM execution and accounting:** the inspected Architect is deterministic and the pipeline shown does not demonstrate actual LLM calls or enforcement of the configured call budget. Add a central metered client, bounded retries, timeout handling, and offline tests before describing this as an LLM-agent loop.
4. **Pipeline termination:** ensure every PD decision is terminal or explicitly retryable, and add a hard iteration guard so malformed agent behavior cannot leave the runner looping indefinitely.
5. **Issue-to-PR coding agent:** no issue-triggered agent workflow was found at the inspected workflow path. A provider/runtime and credential contract must be selected before wiring an executable coding agent. The repository rules in `AGENTS.md` establish the branch, validation, and human-review boundaries in the meantime.
6. **Automated tests:** add deterministic unit tests for adapter fallback, schema rejection, simulation thresholds, retry exhaustion, manifest promotion, and budget exhaustion.

## Suggested implementation order

1. Add tests and a hard loop/iteration guard around the current pipeline.
2. Implement and test the GenRank adapter from an authoritative API contract.
3. Add atomic final-stage plus manifest promotion.
4. Add a metered LLM client behind a deterministic mock interface.
5. Wire the issue-to-PR workflow to a chosen agent runtime, with branch-only writes and draft PRs.
6. Require CI checks and human approval before any merge.

## Scope note

This is a repository inspection note, not a claim that the external GenRank API, LLM provider, or coding-agent runtime has been connected. Missing credentials or API documentation must be supplied through secure repository configuration and verified provider documentation; never commit secrets.
