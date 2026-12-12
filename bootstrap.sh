#!/bin/sh
set -eu

PROJECT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
FRAMEWORKS_DIR="$HOME/.local/frameworks"
FRAMEWORK_DIR="$FRAMEWORKS_DIR/Python.framework"
PYTHON="$FRAMEWORK_DIR/Versions/3.15/bin/python3.15"
export DYLD_FRAMEWORK_PATH="$FRAMEWORKS_DIR${DYLD_FRAMEWORK_PATH:+:$DYLD_FRAMEWORK_PATH}"

if [ ! -x "$PYTHON" ] || ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info[:3] == (3, 15, 3) else 1)' 2>/dev/null; then
    if [ "$(uname -s)" != "Darwin" ]; then
        printf '%s\n' 'Install Python 3.15.3 for your operating system, then rerun this setup.' >&2
        exit 1
    fi
    TEMP_DIR=$(mktemp -d "${TMPDIR:-/tmp}/ou-python-3.15.3.XXXXXX")
    cleanup_temp() {
        python3 -c 'import shutil,sys; shutil.rmtree(sys.argv[1], ignore_errors=True)' "$TEMP_DIR"
    }
    trap cleanup_temp EXIT
    PACKAGE="$TEMP_DIR/python-3.15.3-macos11.pkg"
    PACKAGE_URL="https://www.python.org/ftp/python/3.15.3/python-3.15.3-macos11.pkg"
    EXPECTED_SHA256="b3a4851cd0153c630116a22fd61ecf1821778960b518ac1a3c88e3e309c03b39"
    curl --fail --location --show-error "$PACKAGE_URL" --output "$PACKAGE"
    ACTUAL_SHA256=$(shasum -a 256 "$PACKAGE" | awk '{print $1}')
    if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
        printf '%s\n' 'Python installer checksum did not match; setup stopped.' >&2
        exit 1
    fi
    pkgutil --check-signature "$PACKAGE"
    pkgutil --expand-full "$PACKAGE" "$TEMP_DIR/expanded"
    mkdir -p "$FRAMEWORKS_DIR"
    STAGING_FRAMEWORK="$TEMP_DIR/Python.framework"
    mkdir -p "$STAGING_FRAMEWORK"
    ditto "$TEMP_DIR/expanded/Python_Framework.pkg/Payload" "$STAGING_FRAMEWORK"
    rm -rf "$FRAMEWORK_DIR"
    ditto "$STAGING_FRAMEWORK" "$FRAMEWORK_DIR"
fi

"$PYTHON" -c 'import sys; assert sys.version_info[:3] == (3, 15, 3), sys.version'
"$PYTHON" -m venv --clear "$PROJECT_DIR/.venv"
"$PROJECT_DIR/.venv/bin/python" -m pip install --upgrade pip
"$PROJECT_DIR/.venv/bin/python" -m pip install -r "$PROJECT_DIR/requirements.txt"
printf '\n%s\n' 'Python 3.15.3 and project dependencies are ready.'
printf '%s\n' 'Next: ./manage.py setup_university && ./manage.py runserver'
