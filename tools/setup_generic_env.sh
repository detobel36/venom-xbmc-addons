#!/usr/bin/env bash
set -euo pipefail

TOOLS_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${TOOLS_DIR}/.venv"
PYTHON="${PYTHON:-python3}"

if ! command -v "${PYTHON}" >/dev/null 2>&1; then
    echo "Python was not found: ${PYTHON}" >&2
    exit 1
fi

"${PYTHON}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' || {
    echo "Jexflow requires Python 3.12 or newer. Selected interpreter: ${PYTHON}" >&2
    exit 1
}

if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
    "${PYTHON}" -m venv "${VENV_DIR}"
fi

"${VENV_DIR}/bin/python" -m pip install --upgrade pip
"${VENV_DIR}/bin/python" -m pip install -r "${TOOLS_DIR}/requirements-generic.txt"

echo
echo "Generic-site environment is ready: ${VENV_DIR}"
echo "Activate it with: source tools/.venv/bin/activate"
