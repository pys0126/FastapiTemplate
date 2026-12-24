#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.env"
UV_BIN="${UV_BIN:-uv}"

usage() {
  cat <<EOF2
Usage:
  $(basename "$0") up [--target VERSION]
  $(basename "$0") status
  $(basename "$0") down [--steps N]
  $(basename "$0") new <name>
  $(basename "$0") baseline

Examples:
  ./migrate.sh new add_order_table
  ./migrate.sh up
  ./migrate.sh status
  ./migrate.sh down --steps 1

迁移文件位于 migration/migrations/ 目录，命名为 <版本号>_<名称>.sql，回滚脚本为同名 .down.sql。
脚本读取项目根目录 .env 中的 MySQL 配置，可使用 MIGRATION_DIR 覆盖迁移目录。
Overrides: UV_BIN, UV_DEFAULT_INDEX, MIGRATION_DIR
EOF2
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || "${1:-}" == "help" ]]; then
  usage
  exit
fi

if [[ $# -lt 1 ]]; then
  usage >&2
  exit 2
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "配置文件不存在: ${ENV_FILE}；请先运行 ./manage.sh init 并填写配置。" >&2
  exit 1
fi

command -v "${UV_BIN}" >/dev/null 2>&1 || {
  echo "uv not found: ${UV_BIN}. Install uv and retry." >&2
  exit 1
}

cd "${SCRIPT_DIR}"
if [[ -z "${UV_DEFAULT_INDEX:-}" ]]; then
  index_value="$(sed -n 's/^UV_DEFAULT_INDEX=//p' "${ENV_FILE}" | head -n 1)"
  index_value="${index_value%$'\r'}"
  if [[ -n "${index_value}" ]]; then
    export UV_DEFAULT_INDEX="${index_value}"
  fi
fi

"${UV_BIN}" run --locked --env-file "${ENV_FILE}" python -m migration "$@"
