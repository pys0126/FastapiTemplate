#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${SCRIPT_DIR}/.env"
UV_BIN="${UV_BIN:-uv}"
STOP_TIMEOUT="${STOP_TIMEOUT:-15}"
LOG_LINES="${LOG_LINES:-100}"

usage() {
  cat <<EOF
Usage:
  $(basename "$0") init
  $(basename "$0") lock|sync
  $(basename "$0") run <uv run arguments...>
  $(basename "$0") {web|worker} {start [pro|dev|debug]|stop|kill|restart [pro|dev|debug]|status|logs}

Examples:
  ./manage.sh init
  ./manage.sh sync
  ./manage.sh run python -m unittest discover -s tests
  ./manage.sh web start dev
  ./manage.sh worker start
  ./manage.sh web logs
  ./manage.sh worker stop

The script uses uv.lock and the project-root .env file; init copies .env.example.
Overrides: UV_BIN, UV_DEFAULT_INDEX, STOP_TIMEOUT, LOG_LINES
EOF
}

message() {
  printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S%z')" "$*"
}

init_env() {
  if [[ -e "${ENV_FILE}" ]]; then
    message ".env already exists; leaving it unchanged: ${ENV_FILE}"
    return
  fi

  cp "${SCRIPT_DIR}/.env.example" "${ENV_FILE}"
  chmod 600 "${ENV_FILE}"
  message "Created ${ENV_FILE}. Fill the required blank values, then start the app."
}

load_uv_settings() {
  if [[ -n "${UV_DEFAULT_INDEX:-}" ]]; then
    export UV_DEFAULT_INDEX
    return
  fi

  local index_value
  index_value="$(sed -n 's/^UV_DEFAULT_INDEX=//p' "${ENV_FILE}" | head -n 1)"
  index_value="${index_value%$'\r'}"
  if [[ "${index_value}" == \"*\" ]]; then
    index_value="${index_value#\"}"
    index_value="${index_value%\"}"
  elif [[ "${index_value}" == \'*\' ]]; then
    index_value="${index_value#\'}"
    index_value="${index_value%\'}"
  fi
  if [[ -n "${index_value}" ]]; then
    export UV_DEFAULT_INDEX="${index_value}"
  fi
}

resolve_log_dir() {
  "${UV_BIN}" run --locked --env-file "${ENV_FILE}" python -c \
    'from pathlib import Path; from dotenv import dotenv_values; root=Path.cwd(); path=Path(dotenv_values(".env", interpolate=False).get("LOG_DIR", "logs")); print((root / path).resolve() if not path.is_absolute() else path.resolve())'
}

run_uv_command() {
  if [[ ! -f "${ENV_FILE}" ]]; then
    init_env
    echo "Edit ${ENV_FILE} and retry." >&2
    return 1
  fi
  command -v "${UV_BIN}" >/dev/null 2>&1 || {
    echo "uv not found: ${UV_BIN}. Install uv and retry." >&2
    return 1
  }
  cd "${SCRIPT_DIR}"
  load_uv_settings
  "${UV_BIN}" "$@"
}

pid_file_for() {
  printf '%s/logs/.%s.pid\n' "${SCRIPT_DIR}" "${ROLE}"
}

log_file_for() {
  if [[ "${ROLE}" == "worker" ]]; then
    printf '%s/rearq-process.log\n' "${LOG_DIR}"
  else
    printf '%s/process.log\n' "${LOG_DIR}"
  fi
}

read_pid() {
  local pid_file
  pid_file="$(pid_file_for)"
  [[ -f "${pid_file}" ]] && awk 'NR == 1 {print $1}' "${pid_file}"
}

is_running() {
  local pid
  pid="$(read_pid 2>/dev/null || true)"
  [[ "${pid}" =~ ^[1-9][0-9]*$ ]] && kill -0 "${pid}" >/dev/null 2>&1
}

remove_stale_pid() {
  local pid_file
  pid_file="$(pid_file_for)"
  if [[ -f "${pid_file}" ]] && ! is_running; then
    rm -f "${pid_file}"
  fi
}

prepare_runtime() {
  if [[ ! -f "${ENV_FILE}" ]]; then
    init_env
    echo "Edit ${ENV_FILE} and retry." >&2
    return 1
  fi
  command -v "${UV_BIN}" >/dev/null 2>&1 || {
    echo "uv not found: ${UV_BIN}. Install uv and retry." >&2
    return 1
  }
  command -v setsid >/dev/null 2>&1 || {
    echo "setsid is required to manage Web and worker process groups." >&2
    return 1
  }

  cd "${SCRIPT_DIR}"
  load_uv_settings
  "${UV_BIN}" sync --locked
  "${UV_BIN}" run --locked --env-file "${ENV_FILE}" python -c \
    'from application.config.DatabaseConfig import MysqlConfig, RedisConfig; from application.config.EmailConfig import EmailConfig; from application.config.ServerConfig import ServerConfig; from application.config.WorkerConfig import WorkerConfig'
  LOG_DIR="$(resolve_log_dir)"
  mkdir -p "${SCRIPT_DIR}/logs"
  mkdir -p "${LOG_DIR}"
  [[ -w "${LOG_DIR}" ]] || {
    echo "Log directory is not writable: ${LOG_DIR}" >&2
    return 1
  }
}

start_app() {
  if is_running; then
    message "${ROLE} is already running. pid=$(read_pid)"
    return
  fi

  prepare_runtime
  remove_stale_pid

  local mode pid_file log_file
  mode="${APP_MODE}"
  if [[ "${ROLE}" == "web" && -n "${START_MODE:-}" ]]; then
    mode="${START_MODE}"
  fi
  pid_file="$(pid_file_for)"
  log_file="$(log_file_for)"
  touch "${log_file}"

  nohup setsid "${UV_BIN}" run --locked --env-file "${ENV_FILE}" \
    python "${SCRIPT_DIR}/main.py" "${mode}" \
    >>"${log_file}" 2>&1 </dev/null &
  local pid="$!"
  printf '%s\n' "${pid}" >"${pid_file}"
  sleep 1

  if is_running; then
    message "${ROLE} started. pid=${pid}, log=${log_file}"
    return
  fi

  rm -f "${pid_file}"
  message "${ROLE} failed to start. Check ${log_file}"
  return 1
}

stop_app() {
  remove_stale_pid
  if ! is_running; then
    message "${ROLE} is not running."
    return
  fi

  local pid elapsed=0 pid_file
  pid="$(read_pid)"
  pid_file="$(pid_file_for)"
  message "Stopping ${ROLE}. pid=${pid}"
  kill -TERM -- "-${pid}" >/dev/null 2>&1 || true

  while kill -0 -- "-${pid}" >/dev/null 2>&1 && (( elapsed < STOP_TIMEOUT )); do
    sleep 1
    elapsed=$((elapsed + 1))
  done

  if kill -0 -- "-${pid}" >/dev/null 2>&1; then
    message "Stop timed out. Run './$(basename "$0") ${ROLE} kill'."
    return 1
  fi

  rm -f "${pid_file}"
  message "${ROLE} stopped."
}

kill_app() {
  remove_stale_pid
  if ! is_running; then
    message "${ROLE} is not running."
    return
  fi

  local pid pid_file
  pid="$(read_pid)"
  pid_file="$(pid_file_for)"
  kill -KILL -- "-${pid}" >/dev/null 2>&1 || true
  rm -f "${pid_file}"
  message "${ROLE} was force stopped. pid=${pid}"
}

status_app() {
  remove_stale_pid
  if is_running; then
    message "${ROLE} is running. pid=$(read_pid)"
  else
    message "${ROLE} is not running."
  fi
}

follow_logs() {
  LOG_DIR="${SCRIPT_DIR}/logs"
  if [[ -f "${ENV_FILE}" ]] && command -v "${UV_BIN}" >/dev/null 2>&1; then
    cd "${SCRIPT_DIR}"
    load_uv_settings
    LOG_DIR="$(resolve_log_dir)"
  fi
  local log_file
  log_file="$(log_file_for)"
  mkdir -p "${LOG_DIR}"
  touch "${log_file}"
  tail -n "${LOG_LINES}" -f "${log_file}"
}

if [[ "${1:-}" == "init" ]]; then
  [[ "$#" -eq 1 ]] || { usage >&2; exit 2; }
  init_env
  exit
fi

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || "${1:-}" == "help" ]]; then
  usage
  exit
fi

if [[ "${1:-}" == "lock" || "${1:-}" == "sync" ]]; then
  [[ "$#" -eq 1 ]] || { usage >&2; exit 2; }
  if [[ "$1" == "lock" ]]; then
    run_uv_command lock
  else
    run_uv_command sync --locked
  fi
  exit
fi

if [[ "${1:-}" == "run" ]]; then
  shift
  [[ "$#" -gt 0 ]] || { usage >&2; exit 2; }
  run_uv_command run --locked --env-file "${ENV_FILE}" "$@"
  exit
fi

if [[ "$#" -lt 2 ]]; then
  usage >&2
  exit 2
fi

ROLE="$1"
ACTION="$2"
START_MODE="${3:-}"
case "${ROLE}" in
  web) APP_MODE="pro" ;;
  worker) APP_MODE="worker" ;;
  *) echo "Role must be web or worker: ${ROLE}" >&2; usage >&2; exit 2 ;;
esac

if [[ "${ROLE}" == "worker" && -n "${START_MODE}" ]]; then
  echo "The worker role does not accept a start mode." >&2
  exit 2
fi
if [[ "${ROLE}" == "web" ]]; then
  case "${START_MODE}" in
    ""|pro|dev|debug) ;;
    *) echo "Web mode must be pro, dev, or debug: ${START_MODE}" >&2; exit 2 ;;
  esac
fi

case "${ACTION}" in
  start) start_app ;;
  stop) stop_app ;;
  kill) kill_app ;;
  restart) stop_app; start_app ;;
  status) status_app ;;
  logs) follow_logs ;;
  -h|--help|help) usage ;;
  *) echo "Unknown action: ${ACTION}" >&2; usage >&2; exit 2 ;;
esac
