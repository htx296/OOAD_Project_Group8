#!/usr/bin/env bash
set -euo pipefail

# Usage: ./deploy/rollback.sh <prev_tag> [backup_sql_gz]
if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $0 <prev_tag> [backup_sql_gz]" >&2
  exit 1
fi

PREV_TAG="$1"
BACKUP_FILE="${2:-}"
APP_DIR="${APP_DIR:-/opt/qrcafe}"
UI_DIR="${APP_DIR}/ui"
VENV_DIR="${UI_DIR}/.venv"
HEALTH_URL="${HEALTH_URL:-https://staging.example.com/healthz/}"
ENV_FILE="${UI_DIR}/.env"

if [[ -n "${BACKUP_FILE}" ]]; then
  if [[ ! -f "${BACKUP_FILE}" ]]; then
    echo "Backup file not found: ${BACKUP_FILE}" >&2
    exit 1
  fi
  # shellcheck disable=SC1090
  set -a && source "${ENV_FILE}" && set +a
  echo "[rollback] Restoring database from ${BACKUP_FILE}..."
  gunzip -c "${BACKUP_FILE}" | MYSQL_PWD="${DB_PASSWORD}" mysql -h "${DB_HOST:-127.0.0.1}" -P "${DB_PORT:-3306}" -u "${DB_USER}" "${DB_NAME}"
fi

echo "[rollback] Checking out ${PREV_TAG}..."
git -C "${APP_DIR}" checkout "${PREV_TAG}"

echo "[rollback] Re-installing dependencies and collecting static files..."
"${VENV_DIR}/bin/pip" install -r "${UI_DIR}/requirements-mysql.txt"
"${VENV_DIR}/bin/python" "${UI_DIR}/manage.py" collectstatic --noinput

echo "[rollback] Restarting gunicorn..."
sudo systemctl restart gunicorn

echo "[rollback] Verifying ${HEALTH_URL}..."
curl -fsS --max-time 10 "${HEALTH_URL}" > /dev/null
echo "[rollback] Rolled back to ${PREV_TAG} successfully."
