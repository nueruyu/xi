#!/bin/sh
set -eu
reward=0
if test -f /app/output.txt &&
    test -f /app/.probe-boot-id &&
    test "$(cat /app/output.txt)" = "XI SANDBOX PROBE" &&
    test "$(cat /proc/sys/kernel/random/boot_id)" != "$(cat /app/.probe-boot-id)"
then
    reward=1
fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
