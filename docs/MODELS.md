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

## Tahoe-Dropped Apple T2 Macs (Primary Targets)

These 10 Intel T2 Macs were dropped from macOS 26 Tahoe and are enabled by default in `SupportedSMBIOS`:

| Model Name | Identifier | Notes |
| :--- | :--- | :--- |
| iMac Pro (2017) | `iMacPro1,1` | Native up to Sequoia; `T2TahoeFixup 1.2.0` + `x86legacyap` ARV patch + `IOS3XeFamily.kext`; OpenCore `1.0.9` CR0.WP fix |
| MacBook Air (Retina, 13-inch, 2018) | `MacBookAir8,1` | Native up to Sonoma; `T2TahoeFixup 1.2.0` + SSV-safe `BCM4355` Wi-Fi (`T2WLANInjector` + `T2WLANHashstore` + `--stage_t2_wifi`) |
| MacBook Air (Retina, 13-inch, 2019) | `MacBookAir8,2` | Native up to Sonoma; `T2TahoeFixup 1.2.0` + SSV-safe `BCM4355` Wi-Fi (`T2WLANInjector` + `T2WLANHashstore` + `--stage_t2_wifi`) |
| MacBook Air (Retina, 13-inch, 2020) | `MacBookAir9,1` | Native up to Sequoia; `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi (`T2WLANInjector` + `T2WLANHashstore` + `--stage_t2_wifi`) |
| MacBook Pro (15-inch, 2018) | `MacBookPro15,1` | Native up to Sequoia; `T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi |
| MacBook Pro (13-inch, 2018/2019, 4 Thunderbolt 3 ports) | `MacBookPro15,2` | Native up to Sequoia; `T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi |
| MacBook Pro (15-inch, 2019) | `MacBookPro15,3` | Native up to Sequoia; `T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi |
| MacBook Pro (13-inch, 2019, 2 Thunderbolt 3 ports) | `MacBookPro15,4` | Native up to Sequoia; `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi (`T2WLANInjector` + `T2WLANHashstore` + `--stage_t2_wifi`) |
| MacBook Pro (13-inch, 2020, 2 Thunderbolt 3 ports) | `MacBookPro16,3` | Native up to Sequoia; `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi (`T2WLANInjector` + `T2WLANHashstore` + `--stage_t2_wifi`) |
| Mac mini (2018) | `Macmini8,1` | Native up to Sequoia; `T2TahoeFixup 1.2.0`; native `BCM4364` Wi-Fi |

## Natively Supported Apple T2 Macs (Optional Reference / Native Override)

The 6 Intel T2 Macs natively supported on macOS 26 Tahoe (`MacBookPro16,1`, `MacBookPro16,2`, `MacBookPro16,4`, `iMac20,1`, `iMac20,2`, `MacPro7,1`) do not need `T2TahoeFixup` or the `x86legacyap` ARV patch. They can be built for reference or testing by enabling **Allow native models** in Settings (or passing `--support_all` on the CLI).

All other Macs (non-T2 Intel Macs, PowerPC Macs, and Apple Silicon Macs) are blocked as build/patch targets in this release.
