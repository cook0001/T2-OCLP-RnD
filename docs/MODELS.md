# Supported Models (Tahoe-Dropped Apple T2 Intel Macs Only)

OpenCore Legacy Patcher T2 supports **only the 10 Intel Macs with the Apple T2 Security Chip (`T8012` / `iBridge2,*`) that were dropped from macOS 26 Tahoe**.

* For non-T2 Intel Macs (2007-2019), use [cook0001/OpenCore-Legacy-Patcher](https://github.com/cook0001/OpenCore-Legacy-Patcher) or upstream [dortania/OpenCore-Legacy-Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher).
* The 6 Intel T2 Macs natively supported by macOS 26 Tahoe (`MacBookPro16,1`, `MacBookPro16,2`, `MacBookPro16,4`, `iMac20,1`, `iMac20,2`, `MacPro7,1`) do not need OpenCore Legacy Patcher T2 and are rejected as build targets.
* Any Mac (Apple Silicon, non-T2 Intel, or native Tahoe T2) can still run this application to create external USB installers and OpenCore EFI configurations targeting one of the 10 supported models below by selecting it under **Settings -> Target Model** (or passing `--model <T2Model>` on the CLI).

To check your Mac's identifier in Terminal:

```sh
sysctl -n hw.model
```

> [!IMPORTANT]
> Update your T2 Mac to its latest native macOS release before installing macOS Tahoe so `bridgeOS` firmware is on train `23P` or newer, and set **Startup Security Utility** in macOS Recovery to **No Security** and **Allow booting from external or removable media** before booting OpenCore.

> [!TIP]
> **Cold-boot / forced power-off `AppleKeyStore: sks` recovery:** OpenCore EFIs built with the current version include a clean-room `15.16.0.0` `BridgeVersion.bin` next to OpenCore's EFI loaders (plus `HibernateMode = None` and stale hibernation NVRAM cleanup), allowing Apple UEFI MacBoot (`#[MB:C]`) to unlock T2 SEP keystore (`SKS`, EP 7) automatically after forced power-offs, empty-battery shutdowns, or SMC resets. If you are still booting an **older EFI** built before this fix and hit `AppleKeyStore: sks timeout strike`, boot **native macOS Recovery** (`Command+R`, without OpenCore) and choose **Apple menu -> Restart**, then rebuild and reinstall OpenCore.

## Supported Tahoe-Dropped Apple T2 Macs

All 10 models keep SIP enabled (`0x0`), AMFI active, and the APFS Signed System Volume (SSV) sealed with zero root patching:

| Model Name | Identifier | Wi-Fi on Tahoe | Status & Notes |
| :--- | :--- | :--- | :--- |
| iMac Pro (2017) | `iMacPro1,1` | Native `BCM4364B2` | **Hardware-verified** (5K Radeon Pro Vega 56 Metal 3, 10GbE, FileVault, sealed SSV); `T2TahoeFixup 1.2.0` + `x86legacyap` ARV patch + `diags.efi` + OpenCore `1.0.9` CR0.WP fix |
| MacBook Air (Retina, 13-inch, 2018) | `MacBookAir8,1` | SSV-safe `BCM4355` | **Hardware-verified desktop boot**; `T2TahoeFixup 1.2.0` + `T2WLANInjector` + `T2WLANHashstore` (`C-4355__s-C1`, Monterey & Sonoma donor manifests) |
| MacBook Air (Retina, 13-inch, 2019) | `MacBookAir8,2` | SSV-safe `BCM4355` | **Hardware-verified** (internal SSD + EFI, Wi-Fi, BT coex, sleep/wake); `T2TahoeFixup 1.2.0` + `T2WLANInjector` + `T2WLANHashstore` (`C-4355__s-C1`) |
| MacBook Air (Retina, 13-inch, 2020) | `MacBookAir9,1` | SSV-safe `BCM4377b` | **Hardware-verified** (desktop boot & `BCM4377b` Wi-Fi); `T2TahoeFixup 1.2.0` + `T2WLANInjector` + `T2WLANHashstore` (`C-4377__s-B3`, Sequoia 15.7.7 `24G720` donor manifest) |
| MacBook Pro (15-inch, 2018/2019, Polaris) | `MacBookPro15,1` | Native `BCM4364` | **Hardware-verified** (internal SSD, dual-GPU Metal, Touch ID, FileVault); `T2TahoeFixup 1.2.0` |
| MacBook Pro (13-inch, 2018/2019, 4 Thunderbolt 3 ports) | `MacBookPro15,2` | Native `BCM4364` | **Hardware-verified** (separate APFS volume, native Iris Plus 655); `T2TahoeFixup 1.2.0` |
| MacBook Pro (15-inch, 2018/2019, Vega) | `MacBookPro15,3` | Native `BCM4364` | Untested on Tahoe (`T2TahoeFixup 1.2.0`; Vega 16/20 awaiting hardware report) |
| MacBook Pro (13-inch, 2019, 2 Thunderbolt 3 ports) | `MacBookPro15,4` | SSV-safe `BCM4377b` | **Hardware-verified** (`BCM4377b` Wi-Fi + BT); `T2TahoeFixup 1.2.0` + `T2WLANInjector` + `T2WLANHashstore` (`C-4377__s-B3`) |
| MacBook Pro (13-inch, 2020, 2 Thunderbolt 3 ports) | `MacBookPro16,3` | SSV-safe `BCM4377b` | **Hardware-verified desktop boot** (`BCM4377b` Wi-Fi staging shipped, awaiting `16,3` Wi-Fi report); `T2TahoeFixup 1.2.0` + `T2WLANInjector` + `T2WLANHashstore` (`C-4377__s-B3`) |
| Mac mini (2018) | `Macmini8,1` | Native `BCM4364` | **Hardware-verified** (internal SSD + EFI, UHD 630, sleep/wake); `T2TahoeFixup 1.2.0` |

## Unsupported Targets (Blocked)

* Tahoe-native Apple T2 Macs: `MacBookPro16,1`, `MacBookPro16,2`, `MacBookPro16,4`, `iMac20,1`, `iMac20,2`, `MacPro7,1`
* Non-T2 Intel Macs (2007-2019), PowerPC Macs, and Apple Silicon Macs
