## Summary

Describe the change and why it is needed.

## Affected Apple T2 Models

List the Tahoe-dropped T2 Mac models tested or impacted (e.g. `MacBookAir8,2`, `MacBookPro15,1`, `Macmini8,1`, `iMacPro1,1`, or all 10 models).

## Verification

- [ ] `python3 -m unittest discover -s tests -v` passes
- [ ] `python3 OpenCore-Patcher-GUI.command --validate` passes (for EFI/config changes)
- [ ] `ruff check opencore_legacy_patcher ci_tooling tests .github/scripts` passes
- [ ] Changes preserve SIP (`0x0`), AMFI, and sealed APFS SSV (no root patching)
