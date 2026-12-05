#!/bin/sh
set -eu
: "${XI_SHELL_KEY:?this shell has no xi guest connection}"
# Keep this byte limit in sync with MAX_PATCH_BYTES in the host workbench.
readonly MAX_PATCH_BYTES=$((96 * 1024))
readonly BRIDGE_ROUTE_PREFIX='/_xi'
umask 077
body=$(mktemp)
trap 'rm -f "$body"' EXIT
# Byte lengths preserve quoting, empty arguments and embedded newlines.
export LC_ALL=C
{
    printf '%s\n' "$#"
    for arg do printf '%s:%s' "${#arg}" "$arg"; done
    if [ "${1:-}" = apply-patch ]; then
        help=false
        for arg do case $arg in -h|--help) help=true;; esac; done
        if [ "$help" = false ]; then head -c "$((MAX_PATCH_BYTES + 1))"; fi
    fi
} > "$body"
exec 3< "$body"
rm -f "$body"
trap - EXIT
url="http://127.0.0.1:${XI_GIT_PORT:?}$BRIDGE_ROUTE_PREFIX/$XI_SHELL_KEY/xic"
# Replacing the shell ties the HTTP connection to the xic process lifetime.
if command -v curl >/dev/null 2>&1; then
    exec curl -q --noproxy '*' -sS --fail-with-body --data-binary @- "$url" <&3
fi
exec wget -Y off -O - --post-file=/proc/self/fd/3 "$url"
