"""
package_scripts.py: Generate preinstall, postinstall, and uninstall scripts for PKG installers.
"""


class ZSHFunctions:

    def generate_standard_pkg_parameters(self) -> str:
        return (
            "# MARK: PackageKit Parameters\n"
            "# " + "-" * 27 + "\n\n"
            "pathToScript=$0          # ex. /tmp/PKInstallSandbox.*/Scripts/*/preinstall\n"
            "pathToPackage=$1         # ex. ~/Downloads/Installer.pkg\n"
            "pathToTargetLocation=$2  # ex. '/', '/Applications', etc\n"
            "pathToTargetVolume=$3    # ex. '/', '/Volumes/MyVolume', etc\n"
            "pathToStartupDisk=$4     # ex. '/'\n"
        )

    def generate_script_remove_file(self) -> str:
        return (
            "function _removeFile() {\n"
            "    local file=$1\n\n"
            "    if [[ ! -e $file ]]; then\n"
            "        if [[ -L $file ]]; then\n"
            '            echo "Removing symbolic link: $file"\n'
            "            /bin/rm -f $file\n"
            "        fi\n"
            "        return\n"
            "    fi\n\n"
            '    echo "Removing file: $file"\n\n'
            "    if [[ -d $file ]]; then\n"
            "        /bin/rm -rf $file\n"
            "    else\n"
            "        /bin/rm -f $file\n"
            "    fi\n"
            "}\n"
        )

    def generate_script_create_parent_directory(self) -> str:
        return (
            "function _createParentDirectory() {\n"
            "    local file=$1\n\n"
            '    local parentDirectory="$(/usr/bin/dirname $file)"\n\n'
            "    if [[ ! -d $parentDirectory ]]; then\n"
            '        echo "Creating parent directory: $parentDirectory"\n'
            "        /bin/mkdir -p $parentDirectory\n"
            "    fi\n"
            "}\n"
        )

    def generate_set_suid_bit(self) -> str:
        return (
            "function _setSUIDBit() {\n"
            "    local binaryPath=$1\n\n"
            '    echo "Setting SUID bit on: $binaryPath"\n\n'
            "    if [[ -d $binaryPath ]]; then\n"
            "        /bin/chmod -R +s $binaryPath\n"
            "    else\n"
            "        /bin/chmod +s $binaryPath\n"
            "    fi\n"
            "}\n"
        )

    def generate_create_alias(self) -> str:
        return (
            "function _createAlias() {\n"
            "    local mainPath=$1\n"
            "    local aliasPath=$2\n\n"
            "    if [[ -e $aliasPath ]]; then\n"
            "        if [[ -L $aliasPath ]]; then\n"
            '            echo "Removing old symbolic link: $aliasPath"\n'
            "            /bin/rm -f $aliasPath\n"
            "        else\n"
            '            echo "Removing old file: $aliasPath"\n'
            "            /bin/rm -rf $aliasPath\n"
            "        fi\n"
            "    fi\n\n"
            '    echo "Creating symbolic link: $aliasPath"\n'
            "    /bin/ln -s $mainPath $aliasPath\n"
            "}\n"
        )

    def generate_prewarm_gatekeeper(self) -> str:
        return (
            "function _prewarmGatekeeper() {\n"
            "    local appPath=$1\n\n"
            "    if [[ ! -e /usr/bin/gktool ]]; then\n"
            '        echo "Host doesn\'t support Gatekeeper prewarming, skipping..."\n'
            "        return\n"
            "    fi\n\n"
            '    echo "Prewarming Gatekeeper for application: $appPath"\n'
            "    /usr/bin/gktool scan $appPath\n"
            "}\n"
        )

    def generate_clean_launch_service(self) -> str:
        return (
            "function _cleanLaunchService() {\n"
            '    local domain="com.dortania.opencore-legacy-patcher"\n\n'
            '    for launchServiceVariant in "$pathToTargetVolume/Library/LaunchAgents" "$pathToTargetVolume/Library/LaunchDaemons"; do\n'
            "        if [[ ! -d $launchServiceVariant ]]; then\n"
            "            continue\n"
            "        fi\n\n"
            "        for launchServiceFile in $(/bin/ls -1 $launchServiceVariant | /usr/bin/grep $domain); do\n"
            '            local launchServicePath="$launchServiceVariant/$launchServiceFile"\n\n'
            "            _removeFile $launchServicePath\n"
            "        done\n"
            "    done\n"
            "}\n"
        )

    def generate_preinstall_main(self) -> str:
        return (
            "function _main() {\n"
            "    for file in $filesToRemove; do\n"
            "        _removeFile $pathToTargetVolume/$file\n"
            "        _createParentDirectory $pathToTargetVolume/$file\n"
            "    done\n"
            "}\n"
        )

    def generate_postinstall_main(self) -> str:
        return (
            "function _main() {\n"
            '    _setSUIDBit "$pathToTargetVolume/$helperPath"\n'
            '    _createAlias "$pathToTargetVolume/$mainAppPath" "$pathToTargetVolume/$shimAppPath"\n'
            '    _prewarmGatekeeper "$pathToTargetVolume/$mainAppPath"\n'
            "}\n"
        )

    def generate_uninstall_main(self) -> str:
        return (
            "function _main() {\n"
            "    _cleanLaunchService\n"
            "    for file in $filesToRemove; do\n"
            "        _removeFile $pathToTargetVolume/$file\n"
            "    done\n"
            "}\n"
        )


class GenerateScripts:

    def __init__(self) -> None:
        self.zsh_functions = ZSHFunctions()
        self.files = [
            "Applications/OpenCore-Patcher.app",
            "Library/Application Support/Dortania/Update.plist",
            "Library/Application Support/Dortania/OpenCore-Patcher.app",
            "Library/PrivilegedHelperTools/com.dortania.opencore-legacy-patcher.privileged-helper",
        ]

    @staticmethod
    def _shebang() -> str:
        return "#!/bin/zsh --no-rcs\n"

    @staticmethod
    def _header_bar() -> str:
        return "# " + "-" * 54 + "\n"

    @staticmethod
    def _label_bar() -> str:
        return "# " + "-" * 27 + "\n"

    def preinstall_pkg(self) -> str:
        files_block = "".join(f'    "{item}"\n' for item in self.files)
        return (
            self._shebang()
            + self._header_bar()
            + "# OpenCore Legacy Patcher T2 Preinstall Script\n"
            + self._header_bar()
            + "# Remove old files, and prepare directories.\n"
            + self._header_bar()
            + "\n\n"
            + self.zsh_functions.generate_standard_pkg_parameters()
            + "\n\n# MARK: Variables\n"
            + self._label_bar()
            + "\nfilesToRemove=(\n"
            + files_block
            + ")\n\n\n# MARK: Functions\n"
            + self._label_bar()
            + "\n"
            + self.zsh_functions.generate_script_remove_file()
            + "\n"
            + self.zsh_functions.generate_script_create_parent_directory()
            + "\n"
            + self.zsh_functions.generate_preinstall_main()
            + "\n\n# MARK: Main\n"
            + self._label_bar()
            + '\necho "Starting preinstall script..."\n_main\n'
        )

    def postinstall_pkg(self) -> str:
        return (
            self._shebang()
            + self._header_bar()
            + "# OpenCore Legacy Patcher T2 Post Install Script\n"
            + self._header_bar()
            + "# Set SUID bit on helper tool, and create app alias.\n"
            + self._header_bar()
            + "\n\n"
            + self.zsh_functions.generate_standard_pkg_parameters()
            + "\n\n# MARK: Variables\n"
            + self._label_bar()
            + '\nhelperPath="Library/PrivilegedHelperTools/com.dortania.opencore-legacy-patcher.privileged-helper"\n'
            + 'mainAppPath="Library/Application Support/Dortania/OpenCore-Patcher.app"\n'
            + 'shimAppPath="Applications/OpenCore-Patcher.app"\n\n\n'
            + "# MARK: Functions\n"
            + self._label_bar()
            + "\n"
            + self.zsh_functions.generate_set_suid_bit()
            + "\n"
            + self.zsh_functions.generate_create_alias()
            + "\n"
            + self.zsh_functions.generate_prewarm_gatekeeper()
            + "\n"
            + self.zsh_functions.generate_postinstall_main()
            + "\n\n# MARK: Main\n"
            + self._label_bar()
            + '\necho "Starting postinstall script..."\n_main\n'
        )

    def uninstall(self) -> str:
        files_block = "".join(f'    "{item}"\n' for item in self.files)
        return (
            self._shebang()
            + self._header_bar()
            + "# OpenCore Legacy Patcher T2 Uninstall Script\n"
            + self._header_bar()
            + "# Remove OpenCore Legacy Patcher files and directories.\n"
            + self._header_bar()
            + "\n\n"
            + self.zsh_functions.generate_standard_pkg_parameters()
            + "\n\n# MARK: Variables\n"
            + self._label_bar()
            + "\nfilesToRemove=(\n"
            + files_block
            + ")\n\n\n# MARK: Functions\n"
            + self._label_bar()
            + "\n"
            + self.zsh_functions.generate_script_remove_file()
            + "\n"
            + self.zsh_functions.generate_clean_launch_service()
            + "\n"
            + self.zsh_functions.generate_uninstall_main()
            + "\n\n# MARK: Main\n"
            + self._label_bar()
            + '\necho "Starting uninstall script..."\n_main\n'
        )
