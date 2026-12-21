# AI POISON

AI POISON is a multi-agent prototype for generating and evaluating strategy-simulation scenarios. It combines a content pipeline with a separate, deliberately constrained self-improvement workflow.

## Main pipeline

The existing pipeline is kept intact:

1. **Harvester** loads the current input snapshot.
2. **Architect** creates a candidate simulation stage.
3. **Judge** evaluates the stage with repeatable simulations and checks the configured win-rate bounds.
4. **PD** approves the stage, requests a bounded retry, or escalates for human review.

Run the original pipeline with:

    python run_pipeline.py

## Self-improvement agents

The self-improvement workflow is separate from the original simulation pipeline:

1. **Observer** (agents/self_improver.py) inspects repository signals and creates improvement proposals. It does not edit source files.
2. **Planner** (agents/planner.py) turns proposals into small, validated task specifications.
3. **Coder** (agents/coder.py) applies only allowlisted file changes on a new task branch. The default mock mode supports deterministic maintenance tasks; a configured OpenAI-compatible model can handle other approved tasks.
4. **Reviewer** (agents/reviewer.py) independently checks the changed-file allowlist, protected paths, file sizes, UTF-8 text, and secret-like patterns.
5. **QA** (agents/qa.py) runs fixed regression-test and compile checks and verifies that only declared files changed.
6. **Publisher** is the final GitHub Actions step. It pushes a task branch and opens a draft pull request only after Reviewer and QA succeed.

The automated workflow never changes the default branch or merges a pull request. Human review remains required.

## Run checks locally

    python -m unittest discover -s tests -v
    python -m compileall -q agents tools

To run the read-only assessment and planning stages:

    python -m agents.self_improver
    python -m agents.planner

The default model provider is mock. See docs/MODEL_PROVIDER_SETUP.md before connecting an external model.

## Safety boundaries

- Task file paths must be explicitly proposed and pass path/protected-file validation.
- The Coder does not execute model-generated shell commands.
- Tests run before any GitHub token is provided to the publishing step.
- Only fixed Git operations are used for publishing.
- A successful run creates a draft pull request for human review; it does not auto-merge.

## Project layout

- agents/ — pipeline and self-improvement agents
- config/ — bounded runtime and policy settings
- schemas/ — JSON schema validation
- shared_state/ — persistent pipeline state and knowledge log
- data/ — input snapshots, generated stages, and QA reports
- tests/ — regression tests
- .github/workflows/ — scheduled and manually triggered automation
