#!/usr/bin/env bash
#
# Uruchamiane na Raspberry Pi. Rozpakowuje wydanie obok poprzednich,
# instaluje zależności, przełącza symlink `current` i restartuje usługę.
# Gdy nowe wydanie nie przejdzie health checku, wraca na poprzednie.
#
#   APP_DIR=/opt/pms bash deploy.sh /sciezka/pms-backend.tar.gz <release>
#
set -euo pipefail

TARBALL=${1:?użycie: deploy.sh <tarball> [release]}
RELEASE=${2:-manual-$(date -u +%Y%m%dT%H%M%SZ)}

APP_DIR=${APP_DIR:-/opt/pms}
SERVICE=${SERVICE:-pms}
HEALTH_URL=${HEALTH_URL:-http://127.0.0.1:8000/health}
HEALTH_TIMEOUT=${HEALTH_TIMEOUT:-30}
KEEP_RELEASES=${KEEP_RELEASES:-5}

VENV="$APP_DIR/venv"
RELEASES="$APP_DIR/releases"
CURRENT="$APP_DIR/current"

log() { printf '==> %s\n' "$*"; }
fail() { printf '!!! %s\n' "$*" >&2; exit 1; }

[ -f "$TARBALL" ] || fail "nie ma takiego archiwum: $TARBALL"

mkdir -p "$RELEASES" "$APP_DIR/data"

# Zapamiętaj, co działa teraz, żeby dało się cofnąć nieudane wdrożenie.
PREVIOUS=""
if [ -L "$CURRENT" ] && [ -e "$CURRENT" ]; then
    PREVIOUS=$(readlink -f "$CURRENT")
fi

TARGET="$RELEASES/$RELEASE"
# Ponowny deploy tego samego SHA - rozpakuj na czysto.
rm -rf "$TARGET"
mkdir -p "$TARGET"
log "rozpakowuję wydanie $RELEASE"
tar -xzf "$TARBALL" -C "$TARGET"

if [ ! -x "$VENV/bin/python" ]; then
    log "tworzę virtualenv w $VENV"
    python3 -m venv "$VENV"
fi

install_deps() {
    log "instaluję zależności wydania $(basename "$1")"
    "$VENV/bin/pip" install --quiet --upgrade -r "$1/requirements.txt"
}

restart_service() {
    log "restartuję $SERVICE"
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

activate() {
    # ln -sfn na istniejącym symlinku podmienia go w miejscu.
    ln -sfn "$1" "$CURRENT"
}

install_deps "$TARGET"

# Usługa czyta ten plik, więc /health raportuje faktycznie działający commit.
printf 'PMS_RELEASE=%s\n' "$RELEASE" > "$APP_DIR/release.env"

activate "$TARGET"
restart_service

if body=$(health_ok); then
    log "zdrowe: $body"
    # Zostaw kilka ostatnich wydań na ręczne cofnięcie.
    find "$RELEASES" -maxdepth 1 -mindepth 1 -type d -printf '%T@ %p\n' \
        | sort -rn | tail -n +$((KEEP_RELEASES + 1)) | cut -d' ' -f2- | xargs -r rm -rf
    log "wdrożono $RELEASE"
    exit 0
fi

log "health check nie przeszedł w ${HEALTH_TIMEOUT}s"
sudo systemctl status "$SERVICE" --no-pager --lines 40 || true

if [ -n "$PREVIOUS" ] && [ -d "$PREVIOUS" ]; then
    log "cofam na $(basename "$PREVIOUS")"
    activate "$PREVIOUS"
    # Poprzednie wydanie mogło mieć inne zależności niż to, które padło.
    install_deps "$PREVIOUS"
    printf 'PMS_RELEASE=%s\n' "rollback-$(basename "$PREVIOUS")" > "$APP_DIR/release.env"
    restart_service
    if health_ok >/dev/null; then
        fail "wdrożenie $RELEASE padło; cofnięto na poprzednie wydanie"
    fi
    fail "wdrożenie $RELEASE padło, a cofnięcie też jest niezdrowe"
fi

fail "wdrożenie $RELEASE padło i nie ma na co cofnąć"
