#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ReArq worker复用service.sh的启停和日志能力。
export APP_NAME="${REARQ_APP_NAME:-fastapi-rearq}"
export APP_ENTRY="${REARQ_APP_ENTRY:-${SCRIPT_DIR}/main.py}"
export APP_MODE="${REARQ_APP_MODE:-worker}"
export RUNTIME_DIR="${REARQ_RUNTIME_DIR:-${SCRIPT_DIR}}"
export PID_FILE="${REARQ_PID_FILE:-${RUNTIME_DIR}/${APP_NAME}.pid}"
export LOG_DIR="${REARQ_LOG_DIR:-${SCRIPT_DIR}/logs}"
export LOG_FILE="${REARQ_LOG_FILE:-${LOG_DIR}/rearq-process.log}"
export RUNNER="${REARQ_RUNNER:-${RUNNER:-auto}}"

exec "${SCRIPT_DIR}/service.sh" "$@"
