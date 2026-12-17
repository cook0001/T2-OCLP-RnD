"""
wireless.py: SSV-safe Apple T2 Broadcom Wi-Fi kext injection for OpenCore EFI builds.
"""

import logging

from .. import support
from ... import constants
from ...support import t2_wifi_firmware
from ...detections import device_probe


class BuildWirelessNetworking:
    """
    Injects T2WLANInjector.kext + T2WLANHashstore.kext (MinKernel 25.0.0) for
    Tahoe-dropped T2 Wi-Fi models while keeping SIP and APFS SSV intact:
    - BCM4355 (C-4355__s-C1): MacBookAir8,1, MacBookAir8,2
    - BCM4377b (C-4377__s-B3): MacBookAir9,1, MacBookPro15,4, MacBookPro16,3
    """

    def __init__(self, model: str, global_constants: constants.Constants, config: dict) -> None:
        self.model: str = model
        self.config: dict = config
        self.constants: constants.Constants = global_constants
        self.computer: device_probe.Computer = self.constants.computer

        self._t2_wifi_handling()

    def _t2_wifi_handling(self) -> None:
        spec = t2_wifi_firmware.get_model_wifi_spec(self.model)
        if spec is None:
            return

        chip, subdir, verified = spec
        if not verified:
            logging.info(
                f"- Skipping SSV-safe T2 Wi-Fi kexts for {self.model} ({chip}): "
                "verified donor SHA-256 digests are not populated in T2WLANHashstore"
            )
            return

        if not self.constants.custom_model:
            hardware_ok, hardware_message = t2_wifi_firmware.check_host_hardware(self.model, self.computer)
            if not hardware_ok:
                logging.info(f"- Skipping SSV-safe T2 Wi-Fi kexts: {hardware_message}")
                return

        logging.info(f"- Enabling SSV-safe T2 Wi-Fi kexts for {self.model} ({chip}, Tahoe MinKernel 25.0.0)")
        support.BuildSupport(self.model, self.constants, self.config).enable_t2_wifi_kexts()

        if not self.constants.custom_model and not self.constants.validate:
            if t2_wifi_firmware.is_firmware_staged(self.model):
                logging.info(f"- Verified {chip} firmware is already staged in /usr/local/share/firmware/wifi/{subdir}")
            else:
                logging.info(
                    f"- {chip} firmware not yet staged in /usr/local/share/firmware/wifi/{subdir}; "
                    "stage local pre-Tahoe donor firmware from T2 Pre-Flight & Wi-Fi or with '--stage_t2_wifi' without breaking SSV"
                )
