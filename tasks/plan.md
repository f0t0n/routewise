# Implementation Plan: patch 0.5.1 (R16)

Spec: [SPEC.md](../SPEC.md), R16 (Objective item 22), success criterion 21 (approved 2026-12-04 with every proposed answer; assumptions R, S, T hold). Tasks: [todo.md](todo.md). Earlier plans: [done/](done/).

## Overview

Three small changes after 0.5.0: the release archive carries the zsh-safe README (already on main), `update` tells a submodule how to update itself with git, and `AGENTS.md` makes host steps a logged script, with `/tmp/` in the root `.gitignore`. Nothing routewise writes into a project changes.

## Architecture decisions

- **`refuse` gets the version.** `refuse(folder, root, kept, version)` builds the submodule message; `update` already has `version`. The rule stays one branch: `.git` present → refuse; only the text depends on `paths.is_submodule_of_parent(folder)` (the audited S9 reader, read-only, any error means "not a submodule", so the clone message). `<folder>` in the git commands goes through `shlex.quote`.
- **Archive test reads the README out of `git archive HEAD`**, next to the existing R1 archive test, and reuses the f268c6b assertions (quoted values, no unquoted `--proto =https`).
- **No code for the host-script rule:** `AGENTS.md` text and `.gitignore`; a test pins `/tmp/` in `.gitignore` (criterion 21).

## Task list

### Phase 1
- [x] Task 1: `update` in a submodule names the git commands (R16 bullet 2)
- [ ] Task 2: the README in the release archive is zsh-safe (R16 bullet 1)
- [ ] Task 3: host steps as a script in `AGENTS.md`; `/tmp/` in `.gitignore` (R16 bullet 3)

### Checkpoint A (after Tasks 1–3)
- [ ] `make check` green; `make self` no drift
- [ ] `reviewer` on the whole change, `auditor` on Task 1; mutation suggestions run; stopping rule
- [ ] Maintainer reviews before Ship

### Ship
- [ ] Version 0.5.1, dated `CHANGELOG.md`, `tasks/release-0.5.1.md` checked by `reviewer`, archive checked, tag on request; `tmp/publish-0.5.1.sh` for the maintainer (push, release, live check: `routewise/update 0.5.1` from 0.5.0 in zsh, the submodule refusal message, the archive README)

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| The submodule check in `update` changes which `.git` is refused | Med | The refusal branch stays `lexists(.git)`; tests check every `.git` kind still exits 2 byte-identical; `auditor` on Task 1. |
| A wrong git hint (wrong version or path) | Low | The test asserts the exact message with the asked version, also with a folder path holding a space. |
| The publish script pushes something unintended | Med | It checks `main` is clean and that only the expected commits are ahead before pushing; the agent shows what it does and asks before handing it over. |

## Open questions

None: R16's five questions were answered on 2026-12-04.
