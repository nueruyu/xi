#!/bin/sh
set -eu
: "${XI_SHELL_KEY:?this shell has no xi guest connection}"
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
        if [ "$help" = false ]; then head -c 98305; fi
    fi
} > "$body"
exec 3< "$body"
rm -f "$body"
trap - EXIT
url="http://127.0.0.1:${XI_GIT_PORT:?}/_xi/$XI_SHELL_KEY/xic"
# Replacing the shell ties the HTTP connection to the xic process lifetime.
if command -v curl >/dev/null 2>&1; then
    exec curl -q --noproxy '*' -sS --fail-with-body --data-binary @- "$url" <&3
fi
exec wget -Y off -O - --post-file=/proc/self/fd/3 "$url"
