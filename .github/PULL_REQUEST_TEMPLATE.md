## Summary & Root Cause

Describe the problem being solved, the underlying root cause, and what this PR changes.

## Affected Apple T2 Models

List the Tahoe-dropped T2 Mac models tested or impacted (`iMacPro1,1`, `MacBookAir8,1`, `MacBookAir8,2`, `MacBookAir9,1`, `MacBookPro15,1`, `MacBookPro15,2`, `MacBookPro15,3`, `MacBookPro15,4`, `MacBookPro16,3`, `Macmini8,1`, or all 10 models).

## Invariants & Safety Impact

List which subsystems and repository invariants this change touches (for example: SIP `0x0` / AMFI / sealed APFS SSV with zero root patching, `SecureBootModel=Disabled` / `ApECID=0` / `DmgLoading=Any`, `x86legacyap` ARV Booter patch, dead/panic-halting boot-arg and NVRAM `Delete` scrubbing, 10-dropped-T2-model allowlist, `check_host_hardware()` and atomic SHA-256 Wi-Fi staging, or read-only `t2_preflight.py`) and explain how those invariants remain intact.

## Verification

Check every command you ran locally and summarize the real output:

- [ ] `ruff check opencore_legacy_patcher ci_tooling tests .github/scripts`
- [ ] `python3 -m unittest discover -s tests -v`
- [ ] `python3 -m compileall -q opencore_legacy_patcher ci_tooling tests OpenCore-Patcher-GUI.command Build-Project.command`
- [ ] `python3 .github/scripts/check_agent_policy.py --root .`
- [ ] `python3 OpenCore-Patcher-GUI.command --validate` (macOS, for EFI/config/payload changes)
- [ ] `actionlint` (if `.github/` was touched)

**Not verified locally:** (Explicitly state what could not be verified, such as macOS `--validate` on Linux, GUI paths, or untested real T2 hardware.)

## AI Assistance Disclosure

State honestly whether an AI coding agent was used to draft, analyze, or modify any part of this PR. If yes, note which parts it assisted with and confirm that you reviewed and understand every changed line.

## Pre-Merge Checklist

- [ ] Changes preserve SIP (`0x0`), AMFI, and sealed APFS SSV (zero root patching).
- [ ] `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, and `.github/CODEOWNERS` are intact.
- [ ] No proprietary Apple/Broadcom Wi-Fi firmware binaries are included.
- [ ] Unit or regression tests under `tests/` were added or updated for behavioral changes.
