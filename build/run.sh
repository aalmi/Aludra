#!/bin/bash
# Builds the system image on this machine (macOS or Linux with Docker): first the display
# (display/tools/build.sh), then the image itself (build/build.sh) in the pinned Debian container
# of build/pins.env. Takes about twenty minutes the first time, less afterwards.
#
# Usage: build/run.sh [stick|test|sealed]
#   stick (default)  the system for a USB stick: out/stick-head.img, written with ./write-stick.sh
#   test             a whole disk image with photo partition for QEMU: out/aludra-test.img
#   sealed           the sealed system and the image to install it from (docs/updates.md):
#                    out/aludra-system.img, out/aludra-install.img (for a VM) and
#                    out/aludra-stick-head.img (written with ./write-stick.sh <disk> sealed)
# Passed on to build/build.sh when set: PUBLIC, ROOT_PW, INSTALL_TRIGGER, DISK_BYTES, KERNEL_EXTRA,
# and for sealed SYSTEM_VERSION and UPDATE_SOURCE (build/sealed.sh, update_settings).
# Also written: out/packages.txt (every Debian package of the image with its version and source),
# with PUBLIC=1 also out/debian-sources.tar (the sources of all of them, build/sources.sh).
#
# The base system is kept between runs in the Docker volume aludra-build. PUBLIC=1 starts
# from an empty one. SOURCE_DATE_EPOCH is the time of the last commit, so that two builds of
# the same commit carry the same dates.
# PUBLIC=1 builds from the last commit, not from the working copy: it needs a clean working copy
# and copies the commit (git archive) to out/public-source, so that nothing of the builder's
# that git does not track (a plugin of one's own, notes, ignored files) gets into the image or
# into the display, which is built there too.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
# shellcheck source=pins.env
. "$here/pins.env"
mode=${1:-stick}
case "$mode" in
    stick | test | sealed) ;;
    *) echo "usage: build/run.sh [stick|test|sealed]" >&2; exit 1 ;;
esac
command -v docker >/dev/null 2>&1 ||
    { echo "error: Docker is needed (https://docs.docker.com/get-docker/)" >&2; exit 2; }

public=${PUBLIC:-0}
if [ "$public" = 1 ]; then
    git -C "$repo" rev-parse --verify --quiet HEAD >/dev/null ||
        { echo "error: PUBLIC=1 builds from a commit: this is not a git checkout" >&2; exit 1; }
    if [ -n "$(git -C "$repo" status --porcelain --untracked-files=all)" ]; then
        echo "error: PUBLIC=1 needs a clean working copy. Commit or put aside what git status shows" >&2
        exit 1
    fi
fi

epoch=$(git -C "$repo" log -1 --format=%ct 2>/dev/null || true)
if [ -z "$epoch" ]; then
    echo "note: not a git checkout, the dates in the image are the time of this build"
    epoch=$(date +%s)
fi

mkdir -p "$repo/out"
source_dir=$repo
if [ "$public" = 1 ]; then
    source_dir=$repo/out/public-source
    rm -rf "$source_dir"
    mkdir -p "$source_dir"
    git -C "$repo" archive HEAD | tar -x -C "$source_dir"
fi
# The display of a public image is built from the archive as well: files git ignores (and
# "git status" therefore does not show) under display/ must not get into it.
"$source_dir/display/tools/build.sh"
set -- --env "MODE=$mode" --env "SOURCE_DATE_EPOCH=$epoch"
for name in PUBLIC ROOT_PW INSTALL_TRIGGER DISK_BYTES KERNEL_EXTRA SYSTEM_VERSION UPDATE_SOURCE; do
    # --env NAME without a value hands the variable over without showing it on the command line
    [ -z "${!name:-}" ] || set -- "$@" --env "$name"
done
exec docker run --rm --privileged --platform linux/amd64 \
    --volume "$source_dir:/src:ro" --volume "$repo/out:/out" --volume aludra-build:/work \
    "$@" "$DEBIAN_IMAGE" bash /src/build/build.sh
