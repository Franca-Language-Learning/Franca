# The private network (container "tailscale"), story E01-009. Built from the repository root:
#   docker build -f infra/images/tailscale.Dockerfile .
# The base image is named by tag and digest, and Renovate updates both. A tag without a digest is reported by
# tools/check_pins.py, and the pipeline fails.
#
# This is Tailscale's image with a non-root user added. The folders Tailscale writes to are made for that user, and
# port 443 is forwarded to Caddy (serve.json). Tailscale runs with userspace networking, which needs no capabilities
# and no /dev/net/tun.

# The published binaries of Tailscale 1.104.7 have compress 1.20.0, which has a known vulnerability (GO-2026-6865).
# They are built here from the same release with compress 1.20.2, with the build tags and version stamps of Tailscale's
# own image (build_docker.sh). Remove this stage and the COPY below when a Tailscale release has compress 1.20.2.
FROM golang:1.27.4-trixie@sha256:430985542100b871e108ccc00e8dcc5eef08ca14ee5825e98ebf563d8ffec4ee AS tailscale
ENV CGO_ENABLED=0 GOFLAGS=-trimpath
# The tag is checked against its commit, so a moved tag is noticed.
RUN git clone --quiet --depth 1 --branch v1.104.7 https://github.com/tailscale/tailscale /src/tailscale \
    && cd /src/tailscale \
    && test "$(git rev-parse HEAD)" = cbc74fe48ef1b1649f69a4d9a602319427e25102 \
    && go get github.com/klauspost/compress@v1.20.2 \
    && go build -tags ts_kube,ts_package_container -o /out/ \
        -ldflags "-s -w -X tailscale.com/version.shortStamp=1.104.7 \
            -X tailscale.com/version.longStamp=1.104.7-tcbc74fe48 \
            -X tailscale.com/version.gitCommitStamp=cbc74fe48ef1b1649f69a4d9a602319427e25102" \
        ./cmd/tailscale ./cmd/tailscaled ./cmd/containerboot
COPY tools/collect-go-licenses.sh /usr/local/bin/collect-go-licenses
COPY tools/go-licence-statements.txt /usr/local/share/franca/
RUN collect-go-licenses /licenses/tailscale /out/tailscale /src/tailscale \
    && collect-go-licenses /licenses/tailscale /out/tailscaled /src/tailscale \
    && collect-go-licenses /licenses/tailscale /out/containerboot /src/tailscale

FROM tailscale/tailscale:v1.104.7@sha256:72c1e19e0aedca96b8533bbb0b4368564410ff20b17e53b804eb6c1f04a31be4
COPY --from=tailscale /out/tailscale /out/tailscaled /out/containerboot /usr/local/bin/
# The licence folder, /usr/share/licenses/franca/ (docs/verifying-releases.md), with Franca's files and the licence
# files of the third-party software in this image.
COPY LICENSE NOTICE /usr/share/licenses/franca/
COPY infra/images/licence-folder-README.txt /usr/share/licenses/franca/README.txt
COPY --from=tailscale /licenses/ /usr/share/licenses/franca/
# Security fixes from Alpine that came out after the base image was built are installed here.
RUN apk upgrade --no-cache
# The list of the Alpine packages in the image with their licences (tools/collect-alpine-licenses.sh). The step is
# after the last apk command, so the list matches the image.
RUN --mount=type=bind,source=tools/collect-alpine-licenses.sh,target=/tmp/collect-alpine-licenses.sh \
    sh /tmp/collect-alpine-licenses.sh /usr/share/licenses/franca/alpine
RUN addgroup -g 10004 -S tailscale && adduser -u 10004 -S -G tailscale -H tailscale \
    && install -d -o tailscale -g tailscale /var/lib/tailscale /var/run/tailscale
COPY infra/tailscale/serve.json /etc/franca/serve.json
COPY infra/tailscale/entrypoint.sh /usr/local/bin/franca-tailscale
ENV TS_SERVE_CONFIG=/etc/franca/serve.json
# The address of the release page with the source of the GPL and LGPL packages in this image
# (docs/verifying-releases.md, "Source of the GPL and LGPL packages").
ARG FRANCA_VERSION=0.1.0-dev
RUN mkdir -p /usr/share/licenses/franca \
    && printf 'The source of the GPL and LGPL packages in this image is attached to the Franca release %s:\nhttps://github.com/Franca-Language-Learning/Franca/releases/tag/%s\n' \
        "$FRANCA_VERSION" "$FRANCA_VERSION" > /usr/share/licenses/franca/SOURCE.txt
USER 10004:10004
# The container counts as healthy once the node is signed in to the tailnet.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD ["sh", "-c", "tailscale status --peers=false --json | grep -q '\"BackendState\": \"Running\"'"]
ENTRYPOINT ["/usr/local/bin/franca-tailscale"]
