"""
security.py: Apple T2 security configuration for OpenCore EFI builds.
"""

import logging

from . import support
from .. import constants


class BuildSecurity:
    """
    Enforces Apple T2 security invariants: SIP enabled (0x0), sealed APFS SSV,
    SecureBootModel=Disabled (ApECID=0, DmgLoading=Any), and x86legacyap ARV root-hash
    redirection for Tahoe-dropped T2 Macs.
    """

    def __init__(self, model: str, global_constants: constants.Constants, config: dict) -> None:
        self.model: str = model
        self.config: dict = config
        self.constants: constants.Constants = global_constants

        self._build()

    def _build(self) -> None:
        # Keep SIP enabled and the APFS Signed System Volume sealed so FileVault,
        # Touch ID, Apple Pay, and hardware SEP stay intact on T2 Macs.
        self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["csr-active-config"] = b"\x00\x00\x00\x00"

        logging.info("- Configuring T2 Secure Boot pass-through (SecureBootModel=Disabled, DmgLoading=Any, ApECID=0)")
        self.config["Misc"]["Security"]["SecureBootModel"] = "Disabled"
        self.config["Misc"]["Security"]["DmgLoading"] = "Any"
        self.config["Misc"]["Security"]["ApECID"] = 0

        # Tahoe removed per-model OS.dmg.root_hash.<model>ap.im4m manifests for dropped T2 Macs.
        # Redirecting boot.efi to x86legacyap loads the shared Apple-signed manifest validated
        # natively by AppleImage4 under Startup Security Utility's No Security policy.
        logging.info("- Redirecting T2 ARV root-hash manifest lookup to x86legacyap")
        support.BuildSupport(self.model, self.constants, self.config).get_item_by_kv(
            self.config["Booter"]["Patch"],
            "Comment",
            "Redirect T2 ARV root-hash manifest to x86legacyap",
        )["Enabled"] = True
