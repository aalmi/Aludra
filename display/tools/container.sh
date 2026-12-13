#!/bin/sh
# Runs a command inside the tools container (Debian trixie with Qt 6, see Dockerfile) with the
# project mounted at /work. The image is built on first use and reused afterwards. Of the
# caller's environment the container gets ALUDRA_SCREEN (size of the screen of the checks that
# draw, see lib.sh) and ALUDRA_REFERENCE (compare.sh) if they are set. Compiled files are kept between runs in the volume
# aludra-display-ccache (ccache: the project lies at /work in every container, so a working
# copy finds what another one compiled). `docker volume rm aludra-display-ccache` empties it.
# With --namespaces the container may create network and mount namespaces, as the service
# does on the device to confine the data parts of plugins (service/tests/test_plugin_confinement.py).
# With --networks it may create network namespaces and set up their loopback: each test job of
# check.sh runs in one of its own, with its own service on the same port (parallel_tests.py).
# Usage: display/tools/container.sh [--platform linux/amd64] [--namespaces] [--networks]
#            command [argument ...]
set -eu

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)

platform=""
if [ "${1:-}" = "--platform" ]; then
    platform=$2
    shift 2
fi
namespaces=""
if [ "${1:-}" = "--namespaces" ]; then
    namespaces="--cap-add SYS_ADMIN --security-opt seccomp=unconfined --security-opt apparmor=unconfined"
    shift
fi
if [ "${1:-}" = "--networks" ]; then
    namespaces="$namespaces --cap-add SYS_ADMIN --cap-add NET_ADMIN"
    shift
fi

# 2 is the exit status ./check understands as "a needed program is missing".
if ! command -v docker >/dev/null 2>&1; then
    echo "error: Qt 6 is not installed here and neither is Docker." >&2
    echo "Install Docker (https://docs.docker.com/get-docker/). The display is built and" >&2
    echo "checked in a Debian trixie container, the release the device runs." >&2
    exit 2
fi
if ! docker info >/dev/null 2>&1; then
    echo "error: Docker is installed but not running. Start it and try again." >&2
    exit 2
fi

# Base image and Debian snapshot are the pinned ones the device image is built from.
# shellcheck source=../../build/pins.env
. "$repo/build/pins.env"
tag="aludra-display-tools:$(printf '%s' "${platform:-native}" | tr '/' '-')"
set -- --volume "$repo:/work" --workdir /work --env TZ=Europe/Berlin --env LANG=C.UTF-8 \
    --volume aludra-display-ccache:/ccache --env CCACHE_DIR=/ccache \
    ${ALUDRA_SCREEN:+--env "ALUDRA_SCREEN=$ALUDRA_SCREEN"} \
    ${ALUDRA_REFERENCE:+--env "ALUDRA_REFERENCE=$ALUDRA_REFERENCE"} "$tag" "$@"
pins="--build-arg DEBIAN_IMAGE=$DEBIAN_IMAGE --build-arg DEBIAN_SNAPSHOT=$DEBIAN_SNAPSHOT"
if [ -n "$platform" ]; then
    # shellcheck disable=SC2086 # pins is a list of options without spaces in them
    docker build --quiet $pins --platform "$platform" --tag "$tag" "$here" >/dev/null
    set -- --platform "$platform" "$@"
else
    # shellcheck disable=SC2086 # as above
    docker build --quiet $pins --tag "$tag" "$here" >/dev/null
fi
# shellcheck disable=SC2086  # $namespaces is a list of options, empty or fixed above
exec docker run --rm --init $namespaces "$@"
