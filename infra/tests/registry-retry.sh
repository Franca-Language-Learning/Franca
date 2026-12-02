#!/usr/bin/env bash
# Runs a command again when it fails with a fault on the side of an image registry or a download host (story E18-011):
# toomanyrequests or HTTP 429, a timeout, or a connection reset. A command that fails for another reason is not run
# again, and its exit status is kept. The command's output and errors are printed as one stream.
#
#   infra/tests/registry-retry.sh docker pull "$image"
#
# or, in a bash script, after `source infra/tests/registry-retry.sh`:
#
#   registry_retry docker compose up --detach --build --wait
#
# The waits between tries are 5, 15 and 45 seconds, so a command is tried 4 times at most. REGISTRY_RETRY_DELAYS
# replaces them (the tests use "0 0 0").

# The faults that are retried. A plain "timeout" is not in the list: xcaddy prints "exec (timeout=0s)" for each command
# of the caddy image's build, so a build that fails for another reason would be retried.
REGISTRY_FAULTS='toomanyrequests|too many requests|(status|code|http)[ :=]*429\b|TLS handshake timeout|i/o timeout|Client\.Timeout exceeded|context deadline exceeded|connection reset by peer|connection timed out'

registry_retry() {
    # The options of the calling script are put back on return. errexit is turned off here, so that a failed try does
    # not stop the script, and pipefail does not matter, because the status is read from PIPESTATUS.
    local -
    set +e
    local -a delays
    read -r -a delays <<< "${REGISTRY_RETRY_DELAYS:-5 15 45}"
    local tries=$((${#delays[@]} + 1)) try status fault log
    log="$(mktemp)"
    for ((try = 1; ; try++)); do
        "$@" 2>&1 | tee "$log"
        status=${PIPESTATUS[0]}
        if [[ "$status" -eq 0 ]]; then
            rm -f "$log"
            return 0
        fi
        fault="$(grep -iE -m 1 "$REGISTRY_FAULTS" "$log")"
        if [[ -z "$fault" ]]; then
            rm -f "$log"
            return "$status"
        fi
        if [[ "$try" -ge "$tries" ]]; then
            echo "registry-retry: gave up after $tries tries of $1: $fault" >&2
            rm -f "$log"
            return "$status"
        fi
        echo "registry-retry: $1 failed with a fault on the registry's side ($fault); try $((try + 1)) of $tries in ${delays[try - 1]} seconds" >&2
        sleep "${delays[try - 1]}"
    done
}

# Run as a script, the arguments are the command. Sourced, the function is defined and nothing is run.
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    set -euo pipefail
    registry_retry "$@"
fi
