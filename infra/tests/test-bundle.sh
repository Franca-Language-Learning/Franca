#!/usr/bin/env bash
# Starts the container bundle and checks it (story E01-005). Run from the repository root:
#   infra/tests/test-bundle.sh
# Needs Docker with Compose. The bundle is stopped and its volumes removed at the end.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
# The builds and the start of the bundle pull images and download packages, and are tried again when a registry or a
# download host answers toomanyrequests or times out (story E18-011).
# The helper is checked on its own by shellcheck, which is run without -x and does not follow it here.
# shellcheck source=/dev/null
source infra/tests/registry-retry.sh

export COMPOSE_PROJECT_NAME="franca-test-$$"
export FRANCA_PORT="${FRANCA_PORT:-18080}"
# Secrets for the test: an empty Google client secret (sign-in is then not configured) and a random session secret.
FRANCA_SECRETS_DIR="$(mktemp -d)"
export FRANCA_SECRETS_DIR
: > "$FRANCA_SECRETS_DIR/google_client_secret"
head -c 32 /dev/urandom | base64 > "$FRANCA_SECRETS_DIR/session_secret"
head -c 32 /dev/urandom | base64 > "$FRANCA_SECRETS_DIR/backup_password"
: > "$FRANCA_SECRETS_DIR/tailscale_authkey"  # the tailnet is rehearsed separately, in rehearse_tailnet.py
: > "$FRANCA_SECRETS_DIR/ntfy_topic"  # the monitoring is rehearsed separately, in rehearse_status.py
: > "$FRANCA_SECRETS_DIR/status_push_token"
: > "$FRANCA_SECRETS_DIR/healthchecks_ping_url"  # no heartbeat in this test
# Compose mounts secret files with their own permissions, so the app's user (10001) has to be able to read them.
chmod 0644 "$FRANCA_SECRETS_DIR"/*
compose=(docker compose -f infra/compose.yaml)
failures=0

fail() { echo "FAIL: $*"; failures=$((failures + 1)); }
pass() { echo "ok:   $*"; }
# Builds the image of a service in a profile. The build's log is printed when the build fails, and the retries are
# printed when it succeeds after one.
build_in_profile() {
    local log
    if log="$(registry_retry "${compose[@]}" --profile "$1" build "$2" 2>&1)"; then
        grep '^registry-retry:' <<< "$log" || true
        return 0
    fi
    echo "$log" | tail -40
    return 1
}
tls_container="$COMPOSE_PROJECT_NAME-tls"
standin_pid=""
standin_dir=""
cleanup() {
    "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
    docker rm --force "$tls_container" >/dev/null 2>&1 || true
    if [[ -n "$standin_pid" ]]; then kill "$standin_pid" 2>/dev/null || true; fi
    rm -rf "$FRANCA_SECRETS_DIR" "$standin_dir"
}
trap cleanup EXIT

if ! registry_retry "${compose[@]}" up --detach --build --wait --wait-timeout 120; then
    "${compose[@]}" logs --no-color | tail -80
    echo "The bundle did not start."
    exit 1
fi

base="http://127.0.0.1:$FRANCA_PORT"
if curl -fsS "$base/api/v1/health" | grep -q '"status":"ok"'; then pass "the API answers through Caddy"; else fail "the API does not answer through Caddy"; fi
if curl -fsS "$base/" | grep -q '<div id="root">'; then pass "the client is served"; else fail "the client is not served"; fi
if curl -fsS "$base/some/client/route" | grep -q '<div id="root">'; then pass "client routes fall back to index.html"; else fail "client routes do not fall back to index.html"; fi
# The health check of the caddy image and Gatus read /healthz. Caddy answers it itself, with 200 and an empty body. If
# the client's index.html came back instead, the check would depend on the client files and not on Caddy alone.
healthz_body="$(curl -fsS "$base/healthz")" && healthz_status=0 || healthz_status=$?
if [[ "$healthz_status" -eq 0 && -z "$healthz_body" ]]; then pass "/healthz answers 200 with an empty body"; else fail "/healthz does not answer 200 with an empty body: ${healthz_body:0:80}"; fi
if curl -fsSI "$base/" | grep -qi '^x-content-type-options: nosniff'; then pass "the nosniff security header is sent"; else fail "the nosniff security header is missing"; fi
# The security headers that Caddy sends pass the list that securityheaders.com grades (story E02-004). The site cannot
# reach Franca on the tailnet, so the list is checked here instead (infra/tests/security_headers.py).
for path in / /some/client/route /healthz /api/v1/health /api/v1/me; do
    if headers_result="$(curl -sS -D - -o /dev/null "$base$path" | python3 -I infra/tests/security_headers.py)"; then
        pass "the security headers of $path pass the A-grade list"
    else
        fail "the security headers of $path: $headers_result"
    fi
done
# The answers of the media route have the sandbox policy for media files instead (story E01-026). Without a session the
# app answers 401, and Caddy adds the same headers as it does to a file. A pass also shows that the media policy replaces
# the general one, which depends on the order of the header directives in the Caddyfile.
media_path="/api/v1/media/$(printf '0%.0s' {1..64})?expires=1&signature=x"
if headers_result="$(curl -sS -D - -o /dev/null "$base$media_path" | python3 -I infra/tests/security_headers.py --media)"; then
    pass "the headers of the media route have the sandbox policy"
else
    fail "the headers of the media route: $headers_result"
fi
# grep reads all of the 50 kB file here. With grep -q, grep can stop at the match while curl is still writing, and the
# pipeline then fails under pipefail, because curl cannot finish writing.
if curl -fsS "$base/THIRD-PARTY-LICENSES.txt" | grep '^Package: react$' >/dev/null; then pass "the client's licence notices are served"; else fail "the client's licence notices are not served at /THIRD-PARTY-LICENSES.txt"; fi

if "${compose[@]}" exec -T app python -c "import sqlite3; c = sqlite3.connect('/data/franca.db'); c.execute('SELECT count(*) FROM identity_learner')" ; then
    pass "the database in the app's volume has the schema"
else
    fail "the database in the app's volume has no schema"
fi

if [[ "$(curl -s -o /dev/null -w '%{http_code}' "$base/api/v1/me")" == "401" ]]; then pass "the API refuses /me without a session"; else fail "the API does not refuse /me without a session"; fi
if [[ "$(curl -s -o /dev/null -w '%{http_code}' "$base/api/v1/auth/google/start")" == "503" ]]; then pass "sign-in says it is not configured without a client secret"; else fail "sign-in without a client secret does not answer 503"; fi

# The certificate for the Tailscale name comes from tailscaled, and Caddy never asks a public certificate authority for
# one (infra/tests/caddy_tls.py). The Caddyfile is adapted by the Caddy in the image, with a name like the installer's.
caddy_image="${FRANCA_CADDY_IMAGE:-franca/caddy:${FRANCA_VERSION:-0.1.0-dev}}"
tls_name="franca.tail1234.ts.net"
if adapted="$(docker run --rm -e FRANCA_TAILSCALE_NAME="$tls_name" --entrypoint caddy "$caddy_image" adapt --config /etc/caddy/Caddyfile --adapter caddyfile)" \
    && tls_result="$(python3 -I infra/tests/caddy_tls.py "$tls_name" <<< "$adapted")"; then
    pass "$tls_result"
else
    fail "Caddy's certificate settings: ${tls_result:-the Caddyfile could not be adapted}"
fi

# Caddy serves tailscaled's certificate for the Tailscale name, and when tailscaled has none, the handshake fails with an
# error in Caddy's log and no request to a public certificate authority. Headscale issues no certificates, so a
# stand-in for tailscaled's local API is used here (infra/tests/localapi_standin.py), with a self-signed certificate.
standin_dir="$(mktemp -d)"
chmod 0755 "$standin_dir"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 -subj "/CN=$tls_name" \
    -addext "subjectAltName=DNS:$tls_name" -keyout "$standin_dir/key.pem" -out "$standin_dir/cert.pem" 2>/dev/null
echo "$tls_name" > "$standin_dir/domains"
python3 -I infra/tests/localapi_standin.py "$standin_dir" 2> "$standin_dir/requests.log" &
standin_pid=$!
for _ in $(seq 1 20); do [[ -S "$standin_dir/tailscaled.sock" ]] && break; sleep 0.5; done
tls_port="${FRANCA_TLS_TEST_PORT:-18443}"
docker run --detach --name "$tls_container" -e FRANCA_TAILSCALE_NAME="$tls_name" -e TS_SOCKET=/run/standin/tailscaled.sock \
    -v "$standin_dir:/run/standin:ro" -p "127.0.0.1:$tls_port:8443" "$caddy_image" >/dev/null || fail "Caddy with the stand-in does not start"
# A request over HTTPS with the stand-in's certificate as the only trusted one. Any HTTP answer means that the handshake
# succeeded with that certificate.
https_through_caddy() {
    curl -sS -o /dev/null --max-time 10 --cacert "$standin_dir/cert.pem" --resolve "$tls_name:$tls_port:127.0.0.1" "https://$tls_name:$tls_port/healthz"
}
served=false
for _ in $(seq 1 20); do
    if https_through_caddy >/dev/null 2>&1; then served=true; break; fi
    sleep 0.5
done
if $served; then pass "Caddy serves tailscaled's certificate for the Tailscale name"; else fail "Caddy does not serve tailscaled's certificate for the Tailscale name"; fi
: > "$standin_dir/domains"
if https_through_caddy >/dev/null 2>&1; then
    fail "the handshake on the Tailscale name succeeds while tailscaled has no certificate"
else
    pass "the handshake on the Tailscale name fails while tailscaled has no certificate"
fi
# The two checks of the log pass on an empty log, so they are made only when the log could be read and has lines.
if tls_log="$(docker logs "$tls_container" 2>&1)" && [[ -n "$tls_log" ]]; then
    if grep "failed to get permission for on-demand certificate" <<< "$tls_log" | grep -qF "$tls_name"; then
        pass "Caddy logs an error with the Tailscale name when tailscaled has no certificate"
    else
        fail "Caddy logs no error with the Tailscale name when tailscaled has no certificate"
    fi
    if grep -iE 'acme|letsencrypt|zerossl' <<< "$tls_log"; then
        fail "Caddy's log mentions a public certificate authority (the lines above)"
    else
        pass "Caddy asks no public certificate authority for a certificate"
    fi
else
    fail "Caddy's log could not be read or is empty, so it was not checked for the Tailscale name or a public certificate authority"
fi
if [[ "$failures" -ne 0 ]]; then
    echo "$tls_log" | tail -20
    tail -20 "$standin_dir/requests.log"
fi
docker rm --force "$tls_container" >/dev/null 2>&1 || true

for service in app caddy; do
    id="$("${compose[@]}" ps --quiet "$service")"
    user="$(docker inspect --format '{{.Config.User}}' "$id")"
    readonly_fs="$(docker inspect --format '{{.HostConfig.ReadonlyRootfs}}' "$id")"
    health="$(docker inspect --format '{{.State.Health.Status}}' "$id")"
    caps="$(docker inspect --format '{{.HostConfig.CapDrop}}' "$id")"
    if [[ -n "$user" && "$user" != "root" && "$user" != 0* ]]; then pass "$service runs as user $user"; else fail "$service runs as root"; fi
    if [[ "$readonly_fs" == "true" ]]; then pass "$service has a read-only file system"; else fail "$service has a writable file system"; fi
    if [[ "$health" == "healthy" ]]; then pass "$service is healthy"; else fail "$service health is $health"; fi
    if [[ "$caps" == *ALL* ]]; then pass "$service drops all capabilities"; else fail "$service keeps capabilities: $caps"; fi
    # The log rotation and the resource limits in compose.yaml (infra/tests/test_runtime_limits.py checks the file).
    limits="$(docker inspect --format '{{.HostConfig.LogConfig.Type}} {{index .HostConfig.LogConfig.Config "max-size"}} {{.HostConfig.Memory}} {{.HostConfig.MemorySwap}} {{.HostConfig.NanoCpus}} {{.HostConfig.PidsLimit}}' "$id")"
    read -r log_driver log_size memory swap nano_cpus pids <<< "$limits"
    if [[ "$log_driver" == "local" && "$log_size" == "10m" ]]; then pass "$service has a log of limited size"; else fail "$service log settings: $log_driver $log_size"; fi
    if [[ "$memory" -gt 0 && "$swap" == "$memory" && "$nano_cpus" -gt 0 && "$pids" -gt 0 ]]; then
        pass "$service has memory, CPU and process limits"
    else
        fail "$service limits (memory, memory and swap, CPU, processes): $memory $swap $nano_cpus $pids"
    fi
done
# The health check reads the database, so the app is unhealthy when the database cannot be read.
if "${compose[@]}" exec -T app python -c "import json, urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health'))['status'] == 'ok'"; then
    pass "the app's health check answers ok with the database in its volume"
else
    fail "the app's health check does not answer ok"
fi
# Sign-in with Google comes back with a code and a state in the query string. The app's access log leaves them out.
curl -s -o /dev/null "$base/api/v1/health?code=made-up-code&state=made-up-state" || true
app_log="$("${compose[@]}" logs --no-color app 2>&1)"
if grep -q 'GET /api/v1/health HTTP' <<< "$app_log" && ! grep -q 'made-up' <<< "$app_log"; then
    pass "the app's access log leaves out query strings"
else
    fail "the app's access log has a query string, or no access line"
fi
python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import rehearsal; rehearsal.print_resource_use(sys.argv[2:])' infra/tests "${compose[@]}"

# The updater image (story E01-007) is in the "updates" profile, so it is built and checked on its own here.
if build_in_profile updates updater; then pass "the updater image builds"; else fail "the updater image does not build"; fi
updater_image="franca/updater:${FRANCA_VERSION:-0.1.0-dev}"
if docker run --rm --entrypoint sh "$updater_image" -c 'docker --version && docker compose version && cosign version' >/dev/null 2>&1; then
    pass "the updater image has docker, compose and cosign"
else
    fail "the updater image lacks docker, compose or cosign"
fi
if [[ "$(docker inspect --format '{{.Config.User}}' "$updater_image")" == "10003:10003" ]]; then pass "the updater runs as user 10003"; else fail "the updater does not run as user 10003"; fi

# The backup image (story E01-008) is in the "backups" profile, so it is built and checked on its own here.
if build_in_profile backups backup; then pass "the backup image builds"; else fail "the backup image does not build"; fi
backup_image="franca/backup:${FRANCA_VERSION:-0.1.0-dev}"
if docker run --rm --entrypoint restic "$backup_image" version >/dev/null 2>&1; then pass "the backup image has restic"; else fail "the backup image lacks restic"; fi
if [[ "$(docker inspect --format '{{.Config.User}}' "$backup_image")" == "10001:10001" ]]; then pass "the backup runs as the app's user"; else fail "the backup does not run as user 10001"; fi

# The tailscale image (story E01-009) is in the "tailnet" profile, so it is built and checked on its own here. The
# tailnet itself is rehearsed in rehearse_tailnet.py.
if build_in_profile tailnet tailscale; then pass "the tailscale image builds"; else fail "the tailscale image does not build"; fi
tailscale_image="franca/tailscale:${FRANCA_VERSION:-0.1.0-dev}"
if docker run --rm --entrypoint tailscale "$tailscale_image" version >/dev/null 2>&1; then pass "the tailscale image has tailscale"; else fail "the tailscale image lacks tailscale"; fi
if [[ "$(docker inspect --format '{{.Config.User}}' "$tailscale_image")" == "10004:10004" ]]; then pass "tailscale runs as user 10004"; else fail "tailscale does not run as user 10004"; fi

# The status image (story E01-010) is in the "monitoring" profile, so it is built and checked on its own here. The
# monitoring itself is rehearsed in rehearse_status.py.
if build_in_profile monitoring status; then pass "the status image builds"; else fail "the status image does not build"; fi
status_image="franca/status:${FRANCA_VERSION:-0.1.0-dev}"
if docker run --rm --entrypoint test "$status_image" -x /usr/local/bin/gatus; then pass "the status image has Gatus"; else fail "the status image lacks Gatus"; fi
if [[ "$(docker inspect --format '{{.Config.User}}' "$status_image")" == "10005:10005" ]]; then pass "the status container runs as user 10005"; else fail "the status container does not run as user 10005"; fi

# The licence folder in the images that Franca publishes (docs/verifying-releases.md): Franca's LICENSE, NOTICE and
# README.txt, the same as in the repository, and the lists of the third-party software that was built or copied into
# the image. infra/tests/test_image_licenses.py checks that the images here are the ones in release.yml.
declare -A licence_lists=(
    [app]="python/packages.txt"
    [caddy]="client/THIRD-PARTY-LICENSES.txt caddy/modules.txt alpine/packages.txt"
    [updater]="docker/modules.txt docker-compose/modules.txt cosign/modules.txt"
    [backup]="restic/modules.txt"
    [tailscale]="tailscale/modules.txt alpine/packages.txt"
    [status]="gatus/modules.txt alpine/packages.txt"
)
licences=/usr/share/licenses/franca
declare -A repository_files=([LICENSE]=LICENSE [NOTICE]=NOTICE [README.txt]=infra/images/licence-folder-README.txt)

# Prints the folders named in a list in the licence folder of an image that are missing or have no files. The Go lists
# (modules.txt) name "go <version>" and "<module> <version>", whose folders are go@<version> and <module>@<version>, and
# the Python list (packages.txt) names "<package> <version>: <licence>", whose folder is <package>-<version>.
# The image's sh has no pipefail, so the folder names are read into a variable first: when sed fails or prints
# nothing, the function fails instead of printing no folders.
empty_licence_folders() {
    docker run --rm --entrypoint sh "$1" -c '
        cd "$(dirname "$1")" || exit 1
        case "$1" in
            */modules.txt) folders="$(sed "s/^go /go@/; s/ /@/" modules.txt)" || exit 1 ;;
            */packages.txt) folders="$(sed "s/:.*//; s/ /-/" packages.txt)" || exit 1 ;;
            *) exit 1 ;;
        esac
        [ -n "$folders" ] || exit 1
        printf "%s\n" "$folders" | while read -r folder; do
            [ -n "$(find "$folder" -type f 2>/dev/null | head -n 1)" ] || echo "$folder"
        done' sh "$licences/$2"
}

for image in app caddy updater backup tailscale status; do
    ref="franca/$image:${FRANCA_VERSION:-0.1.0-dev}"
    for file in LICENSE NOTICE README.txt; do
        if docker run --rm --entrypoint cat "$ref" "$licences/$file" | cmp -s - "${repository_files[$file]}"; then
            pass "the $image image has Franca's $file in $licences"
        else
            fail "the $image image lacks Franca's $file in $licences, or it differs from the repository's"
        fi
    done
    # SOURCE.txt has the address of the release page with the source of the GPL and LGPL packages. The version in it
    # is the FRANCA_VERSION build argument, which the release workflow gives to each image.
    release_pages="https://github.com/Franca-Language-Learning/Franca/releases/tag/"
    if docker run --rm --entrypoint cat "$ref" "$licences/SOURCE.txt" | grep -qF "$release_pages"; then
        pass "the $image image's $licences/SOURCE.txt has the address of its release page"
    else
        fail "the $image image lacks $licences/SOURCE.txt with an address under $release_pages"
    fi
    for list in ${licence_lists[$image]}; do
        if ! docker run --rm --entrypoint test "$ref" -s "$licences/$list"; then
            fail "the $image image lacks $licences/$list"
            continue
        fi
        pass "the $image image has $licences/$list"
        if [[ "$list" == */modules.txt || ( "$image" == app && "$list" == python/packages.txt ) ]]; then
            if empty="$(empty_licence_folders "$ref" "$list")" && [[ -z "$empty" ]]; then
                pass "the entries in the $image image's $list have licence folders with files"
            else
                fail "these entries in the $image image's $list have no licence folder with files: ${empty:-the list could not be read}"
            fi
        fi
    done
    # The listing is for reviewers, who can see in the job log what is in the licence folders of the images.
    echo "::group::Files in $licences in the $image image"
    docker run --rm --entrypoint sh "$ref" -c "cd $licences && find . -type f | sort" || echo "The folder could not be listed."
    if [[ " ${licence_lists[$image]} " == *" alpine/packages.txt "* ]]; then
        docker run --rm --entrypoint cat "$ref" "$licences/alpine/packages.txt" || true
    fi
    echo "::endgroup::"
done

# The docker command in the updater image is built from docker/cli in module mode, so its own module and its vendored
# modules are in the list. A list with the Go standard library alone would mean that its modules were not read.
docker_modules="$(docker run --rm --entrypoint cat "$updater_image" "$licences/docker/modules.txt" 2>/dev/null || true)"
if grep -q '^github.com/docker/cli ' <<< "$docker_modules" && [[ "$(grep -c . <<< "$docker_modules")" -gt 20 ]]; then
    pass "the updater image's docker/modules.txt lists github.com/docker/cli and $(grep -c . <<< "$docker_modules") modules"
else
    fail "the updater image's docker/modules.txt does not list github.com/docker/cli and more than 20 modules"
fi

if [[ "$failures" -ne 0 ]]; then
    "${compose[@]}" logs --no-color | tail -50
    echo "$failures check(s) failed."
    exit 1
fi
echo "All bundle checks passed."
