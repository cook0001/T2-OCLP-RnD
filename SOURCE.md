# Build and Run from Source

OpenCore Legacy Patcher T2 is a Python-based GUI and CLI application invoked through `OpenCore-Patcher-GUI.command`.

## Prerequisites

Install Python 3.11 (Universal2) from [python.org](https://www.python.org/downloads/macos/). System Python and Xcode Command Line Tools Python are not supported for building distributable binaries.

```sh
git clone https://github.com/cook0001/T2-OCLP-RnD.git
cd T2-OCLP-RnD
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m pip install -r requirements.txt
```

## Running from Source

```sh
# Launch GUI
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 OpenCore-Patcher-GUI.command

# Run read-only Apple T2 pre-flight diagnostics on a Tahoe-dropped T2 Mac
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 OpenCore-Patcher-GUI.command --t2_preflight

# Stage verified local pre-Tahoe donor Wi-Fi firmware (SSV-safe)
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 OpenCore-Patcher-GUI.command --stage_t2_wifi

# Build an OpenCore EFI for a Tahoe-dropped T2 Mac
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 OpenCore-Patcher-GUI.command --build --model MacBookAir8,2 --verbose

# Run the unit test suite and ocvalidate build validation
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s tests -v
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 OpenCore-Patcher-GUI.command --validate
```

Pass `--help` to see all supported CLI flags.

## Building App and Installer Packages

```sh
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 Build-Project.command
```

This generates:

* `dist/OpenCore-Patcher.app`
* `dist/OpenCore-Patcher.pkg`
* `dist/OpenCore-Patcher-Uninstaller.pkg`
