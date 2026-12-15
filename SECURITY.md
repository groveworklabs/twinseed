# Security Policy

Twinseed runs code that a model wrote, grades it, and publishes the results as evidence for or against a harness change. A flaw that lets a candidate patch or an agent change its own verdict, read the evaluator-only checks, or reach the network or the host outside its container is a security issue. So is one that leaks a credential, model reasoning or private content into a published archive.

## Supported Versions

During pre-`v1.0.0` development, security fixes for `Twinseed` reach `main` through pull requests like any change and ship in the next minor or patch release. Once `v1.0.0` is released, security patches will be supported for the latest `v1.x` release line.

## Reporting a Vulnerability

**Please do not report security vulnerabilities via public GitHub Issues.**

Instead, please report them privately using **GitHub Private Vulnerability Reporting** (under the repository's **Security** tab -> **Report a vulnerability**) or by contacting the maintainer directly.

Please include:
- A clear description of the vulnerability and affected component(s).
- Steps to reproduce or a minimal proof-of-concept.
- Potential security impact (e.g., data exposure, privilege escalation, secret disclosure).

You can expect an initial acknowledgment within **48 hours** and a remediation timeline once reproduced.

## Core Security Invariants in Scope

- **Grader integrity:** a candidate patch changes its verdict only by making the required checks pass. The grader applies it in a fresh container from the clean base, copies the checks in afterwards into their own directory, and runs them with their own pytest configuration and plugin autoloading off. Missing, empty, errored or skipped cases never pass (`AGENTS.md` invariants 5 and 6).
- **Answer secrecy:** evaluator-only checks, correct patches and cheating candidates never reach an agent's workspace, its container or its tools (invariant 4).
- **Containment:** model-written code runs only inside a per-attempt or grader container with no network, recorded CPU and memory limits and a timeout, removed when it ends.
- **Effect counting:** committed previews are counted only from the writer's preview listing, never from an agent's response, and a duplicate or unapproved effect fails its case (invariant 7).
- **Record integrity:** the ledger is append-only and never rewritten. A held-out study's protocol is committed and pushed before its first attempt, and its digest opens the ledger (invariants 8 and 11).
- **Pinned inputs:** the `parcel-desk` commit, the model file's SHA-256 and the grader image digest are checked before they are used, and a mismatch stops the run.
- **Archive hygiene:** a published archive contains no model reasoning, credential or private content, only the sanitised ledger and export.
- **Secrets:** no credential is committed to the repository. Settings come from the environment, and `.env` is ignored.
- **Synthetic data:** tasks, fixtures and doubles use only Parcel Desk's invented shop data.
