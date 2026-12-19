# Forever: long-term technical vision

This document describes the architecture Forever should grow toward. It is a design direction, not a claim that all capabilities already exist.

## Core principles

- Keep the language readable and consistent.
- Make capabilities explicit: file, network, model, and process access should be granted rather than silently available.
- Make failures inspectable with useful errors and logs.
- Keep the interpreter, standard library, agent runtime, and AI/ML integrations separable.
- Prefer reproducible builds, tests, versioned interfaces, and documented behavior.

## 1. A language that can improve itself

The goal is a controlled self-improvement workflow:

1. Inspect current source and language tests.
2. Generate a proposed patch in a separate working copy or branch.
3. Run formatting, unit tests, compatibility checks, and security checks.
4. Present the exact diff and test results for review.
5. Install only an approved, verified release.
6. Keep the previous working version available for rollback.

A running Forever program must not silently replace its interpreter, bypass review, or execute untrusted generated code. Self-improvement should be an auditable development workflow, not unrestricted self-modification.

## 2. AI agent development

The agent layer is growing around:

- Agent definitions with a name, purpose, and allowed tools.
- Structured task inputs, outputs, and status transitions.
- Explicit host registration of trusted tools.
- Permission scopes, tool-call limits, and traceable actions.
- Error handling and human approval for consequential actions.

Host applications own the registered callbacks and must review their permissions and side effects. Tool execution should be isolated from the language runtime where practical.

## 3. AI and machine-learning development

A future AI/ML layer should grow in stages:

- Numerical arrays and efficient data operations.
- Dataset loading, validation, splitting, and preprocessing.
- Model interfaces with train, evaluate, save, load, and predict operations.
- Integration adapters for established ML frameworks.
- Reproducible training configuration, metrics, and model versioning.
- Inference interfaces for local or remote models.

Large-scale numerical kernels should use proven native libraries rather than being reimplemented in the interpreter.

## 4. Suggested development sequence

| Stage | Foundation |
| --- | --- |
| 0.5 | Modules and imports |
| 0.6 | Structured types, error handling, safe file APIs |
| 0.7 | Numerical vectors/matrices, baseline regression, model persistence |
| 0.8 | Agent definitions, task state, allowlisted host tools |
| 0.9 | Reviewable self-improvement and update/rollback workflow |
| 1.0 | Initial language and runtime reference specification |

## v0.9 update workflow

The `forever.updates.UpdateManager` host API can stage UTF-8 text changes in memory, produce a unified diff, apply a proposal only when the host explicitly supplies `approved=True`, and return a receipt for rollback. It checks project-relative paths, rejects symlink path components, verifies that the target has not changed since the proposal, and refuses rollback if the applied file has since changed. Writes use a temporary file and atomic replacement.

This API is intentionally host-side: Forever source cannot approve or apply its own update through a built-in. It does not generate patches, run tests, install interpreter releases, or guarantee protection against filesystem races or a hostile process with write access. The host must review the diff, run its test/security checks, and make the approval decision. It is a first controlled update primitive, not autonomous self-upgrading.

## v1.0 specification\n\nThe initial reference specification is maintained in [`language-spec-v1.md`](language-spec-v1.md). It describes the syntax and runtime behavior implemented by the interpreter, plus explicit limitations and security boundaries. Tests are the executable reference for edge cases. Future breaking changes must be documented rather than silently changing established syntax or behavior.\n\n## Current boundary

Forever v1.0 documents the current language and runtime contract, building on the v0.9 host-controlled, reviewable update API on top of v0.8 agent descriptors, task lifecycle state, and allowlisted host-tool calls with a per-run call limit. Host applications explicitly register trusted callbacks; Forever programs cannot invoke arbitrary host functions. This is not an autonomous LLM agent framework and does not include model prompting, network access, or shell execution. The v0.7 numerical helpers remain a small educational ML foundation. Self-updating is still a future goal.
