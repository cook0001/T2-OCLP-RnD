# OpenCore Legacy Patcher T2 Licenses

This product includes software developed by Dortania and OpenCore Legacy Patcher contributors. It is an independent fork maintained by Daniel Cook (`cook0001`) and is not affiliated with, endorsed by, or supported by Dortania, Dhinak G, Mykola Grymalyuk, Acidanthera, or Apple Inc.

Repository source files authored for OpenCore Legacy Patcher and this fork are distributed under the [BSD 4-Clause License](../LICENSE.txt) (upstream Copyright (c) 2020-2025 Dhinak G, Mykola Grymalyuk, and individual contributors; fork modifications Copyright (c) 2026 Daniel Cook).

Full verbatim third-party license texts and copyright notices for all bundled components are included in [THIRD-PARTY-NOTICES.txt](../THIRD-PARTY-NOTICES.txt) and packaged inside every distributed `.app` and `.pkg`.

## Bundled Components by License

### BSD 3-Clause

* [OpenCorePkg 1.0.9](https://github.com/acidanthera/OpenCorePkg/blob/master/LICENSE.txt) (`OpenCore.efi`, `OpenRuntime.efi`, `OpenCanopy.efi`, `OpenLinuxBoot.efi`, `ResetNvramEntry.efi`, `ocvalidate`, `disklabel`, `RsaTool`, `create_vault.sh`, `sign.command`)
* [T2TahoeFixup 1.2.0](https://github.com/cook0001/T2TahoeFixup/blob/main/LICENSE) (Daniel Cook, Matteo Iaccarino, Yan Zhaltkevich, and T2TahoeFixup contributors)
* [T2WLANInjector 1.2.0 & T2WLANHashstore 1.2.0](https://github.com/cook0001/T2TahoeFixup/blob/main/wifi/LICENSE) (Daniel Cook)
* [Lilu 1.7.2](https://github.com/acidanthera/Lilu/blob/master/LICENSE.txt)
* [DebugEnhancer 1.1.1](https://github.com/acidanthera/DebugEnhancer/blob/master/LICENSE.txt)
* [py_sip_xnu](https://github.com/khronokernel/py_sip_xnu), [macOS-Pkg-Builder](https://github.com/ripeda/macOS-Pkg-Builder), [mac-signing-buddy](https://github.com/ripeda/mac-signing-buddy), [idna](https://github.com/kjd/idna)

### BSD 2-Clause / Apache-2.0

* [packaging](https://github.com/pypa/packaging) (dual Apache-2.0 OR BSD-2-Clause)

### GNU GPL v2.0

* [PyInstaller](https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt) (GNU GPL v2.0-or-later with Bootloader Exception)

### GNU GPL v3.0-or-later

* [GNU Binutils 2.41 `strings`](https://ftp.gnu.org/gnu/binutils/binutils-2.41.tar.xz) (`payloads/Tools/CreateVault/strings`, GNU GPL v3.0-or-later)

### Apache License 2.0

* [OpenSSL 3.1.3](https://github.com/openssl/openssl/blob/master/LICENSE.txt) (`payloads/Tools/CreateVault/openssl`)
* [requests](https://github.com/psf/requests/blob/main/LICENSE)

### wxWindows Library Licence 3.1 (LGPL v2.0-or-later with wxWindows Exception)

* [wxPython 4.2.2 / wxWidgets](https://github.com/wxWidgets/wxWidgets/blob/master/docs/licence.txt)

### MPL 2.0, MIT, and Public Domain

* [certifi](https://github.com/certifi/python-certifi/blob/master/LICENSE) (MPL 2.0)
* [pyobjc](https://github.com/ronaldoussoren/pyobjc), [markdown2](https://github.com/trentm/python-markdown2), [urllib3](https://github.com/urllib3/urllib3), [charset-normalizer](https://github.com/jawah/charset_normalizer) (MIT)
* [py-applescript](https://github.com/rdhyee/py-applescript) (Public Domain)

### All Rights Reserved to Respective Authors

* `diags.efi` — Dortania (5K Dual DisplayPort chainloader for `iMacPro1,1`)
* `apfs_aligned.efi` — Apple Inc. / respective authors (macOS 26 FileVault 2 APFS driver)
