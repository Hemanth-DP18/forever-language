# Forever: long-term technical vision

This document describes the architecture Forever should grow toward. It is a design direction, not a claim that these capabilities already exist.

## Core principles

- Keep the language readable and consistent.
- Make capabilities explicit: file access, network access, model access, and process execution should be granted rather than silently available.
- Make failures inspectable with useful errors and logs.
- Keep the interpreter, standard library, agent runtime, and AI/ML integrations as separable layers.
- Prefer reproducible builds, tests, versioned interfaces, and documented behavior.

## 1. A language that can improve itself

The goal is a controlled self-improvement workflow:

1. Inspect the current source and language tests.
2. Generate a proposed patch in a separate working copy or branch.
3. Run formatting, unit tests, compatibility checks, and security checks.
4. Present the exact diff and test results for review.
5. Install only an approved, signed or otherwise verified release.
6. Keep the previous working version available for rollback.

A running Forever program must not silently replace its interpreter, bypass review, or execute untrusted generated code. Self-improvement should be an auditable development workflow, not unrestricted self-modification.

## 2. AI agent development

A future agent layer should provide:

- Agent definitions with a name, purpose, instructions, and allowed tools.
- Structured inputs and outputs instead of free-form shell commands.
- Task state and explicit hand-off between agents.
- Permission scopes for tools and data.
- Time, step, and resource limits.
- Traceable actions, error handling, and human approval for consequential actions.

Agents should receive only the capabilities they need. Tool execution should be isolated from the language runtime where practical.

## 3. AI and machine-learning development

A future AI/ML layer should grow in stages:

- Numerical arrays and efficient data operations.
- Dataset loading, validation, splitting, and preprocessing.
- Model interfaces with train, evaluate, save, load, and predict operations.
- Integration adapters for established ML frameworks instead of rewriting every algorithm.
- Reproducible training configuration, metrics, and model versioning.
- Inference interfaces that can use local or remote models.

The language should make it easy to build, test, and connect models while keeping large-scale numerical kernels in proven native libraries.

## 4. Suggested development sequence

| Stage | Foundation |
| --- | --- |
| 0.5 | Modules and imports |
| 0.6 | Structured types, error handling, safe file APIs |\n| 0.7 | Numerical vectors/matrices, baseline regression, model persistence |
| 0.7 | Numerical computing and baseline ML foundations |
| 0.8 | Agent definitions, tools, task state, permissions |
| 0.9 | Reviewable self-improvement and update/rollback workflow |
| 1.0 | Stable language and runtime specification |

## Current boundary

Forever v0.8 adds agent descriptors, task lifecycle state, and allowlisted host-tool calls with a per-run call limit. Host applications explicitly register trusted callbacks; Forever programs cannot invoke arbitrary host functions. This is not an autonomous LLM agent framework and does not include model prompting, network access, or shell execution. The v0.7 numerical helpers remain a small educational ML foundation. Self-updating is still a future goal. Each future capability needs its own tests, permission model, and documentation before it is enabled.
