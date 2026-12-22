#!/usr/bin/env bash
set -euo pipefail

# Usage: ./deploy/deploy.sh <git_tag>
if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <git_tag>" >&2
  exit 1
fi

TARGET_TAG="$1"
APP_DIR="${APP_DIR:-/opt/qrcafe}"
UI_DIR="${APP_DIR}/ui"
VENV_DIR="${UI_DIR}/.venv"
BACKUP_DIR="${APP_DIR}/backups"
HEALTH_URL="${HEALTH_URL:-https://staging.example.com/healthz/}"
ENV_FILE="${UI_DIR}/.env"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}" >&2
  exit 1
fi

# shellcheck disable=SC1090
set -a && source "${ENV_FILE}" && set +a

PREV_TAG="$(git -C "${APP_DIR}" describe --tags --exact-match 2>/dev/null || git -C "${APP_DIR}" rev-parse --short HEAD)"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
mkdir -p "${BACKUP_DIR}"

BACKUP_FILE="${BACKUP_DIR}/db_${TIMESTAMP}.sql.gz"

echo "[deploy] Backing up MySQL database..."
MYSQL_PWD="${DB_PASSWORD}" mysqldump -h "${DB_HOST:-127.0.0.1}" -P "${DB_PORT:-3306}" -u "${DB_USER}" "${DB_NAME}" \
  | gzip > "${BACKUP_FILE}"

echo "[deploy] Checking out ${TARGET_TAG} (previous: ${PREV_TAG})..."
git -C "${APP_DIR}" fetch --tags
git -C "${APP_DIR}" checkout "${TARGET_TAG}"

echo "[deploy] Installing dependencies..."
"${VENV_DIR}/bin/pip" install -r "${UI_DIR}/requirements-mysql.txt"

echo "[deploy] Running migrations and collectstatic..."
"${VENV_DIR}/bin/python" "${UI_DIR}/manage.py" migrate --noinput
"${VENV_DIR}/bin/python" "${UI_DIR}/manage.py" collectstatic --noinput

# Uploaded item pictures: written by gunicorn, read by nginx. Not in Git, so it is kept between releases.
mkdir -p "${UI_DIR}/media/menu"

echo "[deploy] Restarting gunicorn..."
sudo systemctl restart gunicorn

echo "[deploy] Verifying ${HEALTH_URL}..."
if ! curl -fsS --max-time 10 --retry 5 --retry-delay 1 --retry-all-errors "${HEALTH_URL}" > /dev/null; then
  echo "[deploy] Health check failed! Triggering rollback to ${PREV_TAG} with backup ${BACKUP_FILE}..." >&2
  "${APP_DIR}/deploy/rollback.sh" "${PREV_TAG}" "${BACKUP_FILE}"
  exit 1
fi

# Background jobs (run_jobs). The unit is copied on every deploy, so a change to it is picked up.
# A failure here does not roll back: the web app is healthy, and restoring the backup would lose new orders.
if [[ -f "${APP_DIR}/deploy/qrcafe-jobs.service" ]]; then
  echo "[deploy] Installing and restarting qrcafe-jobs..."
  if ! { sudo install -m 644 "${APP_DIR}/deploy/qrcafe-jobs.service" /etc/systemd/system/qrcafe-jobs.service \
      && sudo systemctl daemon-reload \
      && sudo systemctl enable qrcafe-jobs \
      && sudo systemctl restart qrcafe-jobs \
      && sleep 3 \
      && systemctl is-active --quiet qrcafe-jobs; }; then
    echo "[deploy] ${TARGET_TAG} is serving, but qrcafe-jobs is NOT running: unpaid orders will not expire." >&2
    echo "[deploy] Check: journalctl -u qrcafe-jobs -n 50" >&2
    exit 1
  fi
fi

echo "[deploy] Deployed ${TARGET_TAG} successfully."
