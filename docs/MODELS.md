# Supported Models (Apple T2 Intel Macs Only)

This `T2-OCLP-RnD` release supports **Intel Macs with the Apple T2 Security Chip (`T8012` / `iBridge2,*`) only**.

For non-T2 Intel Macs (2007-2019), use [cook0001/OpenCore-Legacy-Patcher](https://github.com/cook0001/OpenCore-Legacy-Patcher) or upstream [dortania/OpenCore-Legacy-Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher).

Apple Silicon and non-T2 Macs can still run this application to create external USB installers and OpenCore EFI configurations targeting a T2 Mac by selecting the target T2 model under **Settings -> Target Model** (or passing `--model <T2Model>` on the CLI).

To check your Mac's identifier in Terminal:

```sh
sysctl -n hw.model
```

> [!IMPORTANT]
> Update your T2 Mac to its latest native macOS release before installing macOS Tahoe so `bridgeOS` firmware is on train `23P` or newer, and set **Startup Security Utility** in macOS Recovery to **No Security** and **Allow booting from external or removable media** before booting OpenCore.

> [!TIP]
> **Recovering from `AppleKeyStore: sks timeout strike` after an unclean shutdown:** If a T2 Mac powers off uncleanly (forced power-off, freeze, kernel panic, or empty battery), the T2 Secure Enclave can stay wedged on the next boot. Simply boot **native macOS Recovery** (`Command+R`, without OpenCore) and choose **Apple menu -> Restart** — no `nvram -c` or NVRAM reset (`Option+Command+P+R`) is needed, keeping your Wi-Fi, audio, and boot settings intact ([BridgePatcher #1096](https://github.com/bridgepatcher/BridgePatcher/issues/1096)). OpenCore's own **Reset NVRAM** and **Shut Down** entries do not clear this wedged state.

## Tahoe-Dropped Apple T2 Macs (Primary Targets)

These 10 Intel T2 Macs were dropped from macOS 26 Tahoe and are enabled by default in `SupportedSMBIOS`:

| Model Name | Identifier | Notes |
| :--- | :--- | :--- |
| iMac Pro (2017) | `iMacPro1,1` | Native up to Sequoia; **hardware-verified** (5K Radeon Pro Vega 56 Metal 3, `BCM4364B2` Wi-Fi, 10GbE, FileVault, sealed SSV); `T2TahoeFixup 1.2.0` + `x86legacyap` ARV patch + `IOS3XeFamily.kext` + OpenCore `1.0.9` CR0.WP fix |
| MacBook Air (Retina, 13-inch, 2018) | `MacBookAir8,1` | Native up to Sonoma; **hardware-verified desktop boot**; `T2TahoeFixup 1.2.0` + SSV-safe `BCM4355` Wi-Fi (`T2WLANInjector` + `T2WLANHashstore` + `--stage_t2_wifi`) |
| MacBook Air (Retina, 13-inch, 2019) | `MacBookAir8,2` | Native up to Sonoma; **hardware-verified** (internal SSD + EFI, Wi-Fi, BT coex, sleep/wake); `T2TahoeFixup 1.2.0` + SSV-safe `BCM4355` Wi-Fi |
| MacBook Air (Retina, 13-inch, 2020) | `MacBookAir9,1` | Native up to Sequoia; **hardware-verified** (desktop boot & `BCM4377b` Wi-Fi); `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi |
| MacBook Pro (15-inch, 2018/2019, Polaris) | `MacBookPro15,1` | Native up to Sequoia; **hardware-verified** (internal SSD, dual-GPU Metal, Touch ID, FileVault); `T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi |
| MacBook Pro (13-inch, 2018/2019, 4 Thunderbolt 3 ports) | `MacBookPro15,2` | Native up to Sequoia; **hardware-verified** (separate APFS volume, native Iris Plus 655 & `BCM4364` Wi-Fi); `T2TahoeFixup 1.2.0` |
| MacBook Pro (15-inch, 2018/2019, Vega) | `MacBookPro15,3` | Native up to Sequoia; untested on Tahoe (`T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi, Vega 16/20 awaiting hardware report) |
| MacBook Pro (13-inch, 2019, 2 Thunderbolt 3 ports) | `MacBookPro15,4` | Native up to Sequoia; **hardware-verified** (`BCM4377b` Wi-Fi + BT); `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi |
| MacBook Pro (13-inch, 2020, 2 Thunderbolt 3 ports) | `MacBookPro16,3` | Native up to Sequoia; **hardware-verified desktop boot** (`BCM4377b` Wi-Fi staging shipped, awaiting `16,3` Wi-Fi report); `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi |
| Mac mini (2018) | `Macmini8,1` | Native up to Sequoia; **hardware-verified** (internal SSD + EFI, UHD 630, sleep/wake); `T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi |

## Natively Supported Apple T2 Macs (Optional Reference / Native Override)

The 6 Intel T2 Macs natively supported on macOS 26 Tahoe (`MacBookPro16,1`, `MacBookPro16,2`, `MacBookPro16,4`, `iMac20,1`, `iMac20,2`, `MacPro7,1`) do not need `T2TahoeFixup` or the `x86legacyap` ARV patch. They can be built for reference or testing by enabling **Allow native models** in Settings (or passing `--support_all` on the CLI).

All other Macs (non-T2 Intel Macs, PowerPC Macs, and Apple Silicon Macs) are blocked as build/patch targets in this release.
