#!/usr/bin/env bash
#
# Runs on the Raspberry Pi. Installs a wheel into the service virtualenv,
# restarts the unit, and rolls back to the previous wheel if the new build
# fails its health check.
#
#   APP_DIR=/opt/pkm bash deploy.sh /path/to/pkm-0.1.0-py3-none-any.whl <release>
#
set -euo pipefail

WHEEL=${1:?usage: deploy.sh <wheel> [release]}
RELEASE=${2:-unknown}

APP_DIR=${APP_DIR:-/opt/pkm}
SERVICE=${SERVICE:-pkm}
HEALTH_URL=${HEALTH_URL:-http://127.0.0.1:8000/health}
HEALTH_TIMEOUT=${HEALTH_TIMEOUT:-30}

VENV="$APP_DIR/venv"
WHEEL_STORE="$APP_DIR/wheels"
CURRENT_LINK="$WHEEL_STORE/current.whl"

log() { printf '==> %s\n' "$*"; }
fail() { printf '!!! %s\n' "$*" >&2; exit 1; }

[ -f "$WHEEL" ] || fail "wheel not found: $WHEEL"

mkdir -p "$WHEEL_STORE" "$APP_DIR/data"

# Remember what is running now so a failed rollout can be undone.
PREVIOUS=""
if [ -L "$CURRENT_LINK" ] && [ -e "$CURRENT_LINK" ]; then
    PREVIOUS=$(readlink -f "$CURRENT_LINK")
fi

STAGED="$WHEEL_STORE/$(basename "$WHEEL")"
if [ "$(readlink -f "$WHEEL")" != "$(readlink -f "$STAGED" 2>/dev/null || echo)" ]; then
    cp -f "$WHEEL" "$STAGED"
fi

if [ ! -x "$VENV/bin/python" ]; then
    log "creating virtualenv at $VENV"
    python3 -m venv "$VENV"
fi

install_wheel() {
    log "installing $(basename "$1")"
    "$VENV/bin/pip" install --quiet --upgrade --force-reinstall "$1"
}

restart_service() {
    log "restarting $SERVICE"
    sudo systemctl restart "$SERVICE"
}

health_ok() {
    local deadline=$((SECONDS + HEALTH_TIMEOUT))
    while [ "$SECONDS" -lt "$deadline" ]; do
        if body=$(curl -fsS --max-time 5 "$HEALTH_URL" 2>/dev/null); then
            case "$body" in
                *'"status":"ok"'*) printf '%s' "$body"; return 0 ;;
            esac
        fi
        sleep 1
    done
    return 1
}

install_wheel "$STAGED"

# The unit reads this, so /health reports which commit is live.
printf 'PKM_RELEASE=%s\n' "$RELEASE" > "$APP_DIR/release.env"

restart_service

if body=$(health_ok); then
    log "healthy: $body"
    ln -sfn "$STAGED" "$CURRENT_LINK"
    # Keep the five most recent wheels for manual rollback.
    find "$WHEEL_STORE" -maxdepth 1 -name '*.whl' -printf '%T@ %p\n' \
        | sort -rn | tail -n +6 | cut -d' ' -f2- | xargs -r rm -f
    log "deployed $RELEASE"
    exit 0
fi

log "health check failed after ${HEALTH_TIMEOUT}s"
sudo systemctl status "$SERVICE" --no-pager --lines 40 || true

if [ -n "$PREVIOUS" ] && [ -f "$PREVIOUS" ]; then
    log "rolling back to $(basename "$PREVIOUS")"
    install_wheel "$PREVIOUS"
    printf 'PKM_RELEASE=%s\n' "rollback-$(basename "$PREVIOUS")" > "$APP_DIR/release.env"
    restart_service
    if health_ok >/dev/null; then
        fail "deploy of $RELEASE failed; rolled back to the previous build"
    fi
    fail "deploy of $RELEASE failed and the rollback is also unhealthy"
fi

fail "deploy of $RELEASE failed and there is no previous build to roll back to"
