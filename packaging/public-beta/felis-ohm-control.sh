#!/bin/sh
# Felis OHM Public Beta 0.3.2 – Sailfish OS 5.2.0.23 / aarch64
# Installed as /usr/libexec/felis-ohm-a2dp-fix by the standalone RPM.
set -eu
umask 077

ACTIVE=/usr/lib64/ohm/libohm_accessories.so
PAYLOAD=/usr/share/felis-ohm-a2dp-fix/libohm_accessories.so
STATE_ROOT=/var/lib/felis-ohm-a2dp-fix
STATE_DIR="$STATE_ROOT/1.13.0-1.13.1.jolla"
BACKUP="$STATE_DIR/libohm_accessories.so.original"
EXPECTED_ORIGINAL=a23c26de00dd7eee34d71df79e669e41c79809f4fbc88fa4335fbbc68fda878f
EXPECTED_PATCH=919d91e09354b70db8e2ab770ffb72a6f140c8944d4c52eede0ea049afb439b0

say() { printf '%s\n' "felis-ohm-a2dp-fix: $*" >&2; }
fail() { say "ERROR: $*"; exit 1; }
sha() { sha256sum "$1" | awk '{print $1}'; }
check_regular() { [ -f "$1" ] && [ ! -L "$1" ] || fail "Expected regular file: $1"; }
check_dirs() {
    for dir in "$STATE_ROOT" "$STATE_DIR"; do
        [ ! -L "$dir" ] || fail "Symlink backup directory: $dir"
        if [ -e "$dir" ]; then
            [ -d "$dir" ] || fail "Expected backup directory: $dir"
        fi
    done
}
check_os() {
    [ -r /etc/os-release ] || fail '/etc/os-release is unavailable'
    # Trusted OS-provided shell variables; do not source an arbitrary user file.
    . /etc/os-release
    [ "${ID:-}" = sailfishos ] && [ "${VERSION_ID:-}" = 5.2.0.23 ] || fail "Only Sailfish OS 5.2.0.23 is supported (found ${ID:-unknown} ${VERSION_ID:-unknown})"
    [ "$(uname -m)" = aarch64 ] || fail 'Only aarch64 is supported'
    native=$(rpm -q --queryformat '%{VERSION}-%{RELEASE}' ohm-plugin-accessories 2>/dev/null) || fail 'Original ohm-plugin-accessories package is missing'
    [ "$native" = 1.13.0-1.13.1.jolla ] || fail "Unsupported native OHM package: $native"
}
# Atomic replace on the same filesystem, never leave a half-written active .so.
replace() {
    src=$1
    tmp=$(mktemp "${ACTIVE}.felis.XXXXXXXX") || fail 'Cannot create temporary target file'
    if ! install -o root -g root -m 0755 "$src" "$tmp"; then
        rm -f "$tmp"
        fail 'Cannot stage replacement library'
    fi
    if ! mv -f "$tmp" "$ACTIVE"; then
        rm -f "$tmp"
        fail 'Cannot activate replacement library'
    fi
}
restart() {
    systemctl restart ohmd.service || fail 'ohmd restart failed; inspect journalctl -u ohmd.service'
    systemctl is-active --quiet ohmd.service || fail 'ohmd is not active after restart'
}

case "${1:-}" in
  check-install)
    check_os
    check_dirs
    check_regular "$ACTIVE"
    current=$(sha "$ACTIVE")
    [ "$current" = "$EXPECTED_ORIGINAL" ] || fail 'Original OHM library does not match the known stock SHA256; restore stock library before installing'
    if [ -e "$BACKUP" ] || [ -L "$BACKUP" ]; then
        check_regular "$BACKUP"
        [ "$(sha "$BACKUP")" = "$EXPECTED_ORIGINAL" ] || fail 'An existing original backup does not match expected SHA256'
    fi
    ;;
  activate)
    check_os
    check_dirs
    check_regular "$ACTIVE"
    check_regular "$PAYLOAD"
    [ "$(sha "$PAYLOAD")" = "$EXPECTED_PATCH" ] || fail 'Packaged fixed library SHA256 mismatch'
    current=$(sha "$ACTIVE")
    [ "$current" = "$EXPECTED_ORIGINAL" ] || fail 'Refusing to replace unexpected OHM library'
    install -d -o root -g root -m 0700 "$STATE_ROOT" "$STATE_DIR"
    check_dirs
    if [ -e "$BACKUP" ] || [ -L "$BACKUP" ]; then
        check_regular "$BACKUP"
        [ "$(sha "$BACKUP")" = "$EXPECTED_ORIGINAL" ] || fail 'Existing backup does not match known original'
    else
        tmp=$(mktemp "$STATE_DIR/.backup.XXXXXXXX") || fail 'Cannot create backup temp file'
        if ! install -o root -g root -m 0700 "$ACTIVE" "$tmp"; then
            rm -f "$tmp"
            fail 'Could not save original backup'
        fi
        if [ "$(sha "$tmp")" != "$EXPECTED_ORIGINAL" ]; then
            rm -f "$tmp"
            fail 'Original backup verification failed'
        fi
        mv "$tmp" "$BACKUP"
    fi
    replace "$PAYLOAD"
    if ! systemctl restart ohmd.service || ! systemctl is-active --quiet ohmd.service; then
        say 'OHM activation failed, trying to restore original library'
        replace "$BACKUP"
        systemctl restart ohmd.service || true
        fail 'Patch activation failed; original library restored; RPM may remain installed and should be removed'
    fi
    say "Patch active. Verified original backup retained in $STATE_DIR/"
    ;;
  restore)
    # Never restore an old library over an unsupported system after an OTA.
    check_os
    check_dirs
    check_regular "$ACTIVE"
    check_regular "$BACKUP"
    [ "$(sha "$BACKUP")" = "$EXPECTED_ORIGINAL" ] || fail 'Original backup corrupted; refusing uninstall'
    current=$(sha "$ACTIVE")
    if [ "$current" = "$EXPECTED_ORIGINAL" ]; then
        say 'Original library is already active; leaving it untouched'
    elif [ "$current" = "$EXPECTED_PATCH" ]; then
        replace "$BACKUP"
        say 'Original OHM library restored'
    else
        fail 'Active OHM library was changed by another update or modification; not overwriting it. Inspect before uninstall.'
    fi
    restart
    say "Backup retained in $STATE_DIR/ for additional safety"
    ;;
  *)
    say 'Usage: felis-ohm-control.sh {check-install|activate|restore}'
    exit 2
    ;;
esac
