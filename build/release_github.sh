#!/bin/bash
# Helper steps of the release, called by .github/workflows/release.yml and security-updates.yml.
#
# Keeps non-trivial shell logic out of the workflow YAML so shellcheck and tests cover it.
# Subcommands:
#   fetch-channels <dir>
#   upload-channels <dir> [file...]
#   released-packages <dir>
#   sign-in-container <system> <roothash> <version> <factory-keys> <out-bundle>
#   verify-channel-bundle <factory-keys> <bundle-url>
#   check-released-line <new-tag> <main-commit>
#   publish-release <tag> <version> <notes> <bundle> <install-img> <packages> <sources> <pins>
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/.." && pwd)
# shellcheck source=pins.env
. "$here/pins.env"
CHANNELS_TAG=channels
MAX_ASSET_BYTES=2147483648

fail() {
    echo "release_github: $*" >&2
    exit 1
}

fetch_channels() {
    local dir=$1
    mkdir -p "$dir"
    if gh release view "$CHANNELS_TAG" >/dev/null 2>&1; then
        gh release download "$CHANNELS_TAG" --dir "$dir" --clobber
    else
        echo "note: release '$CHANNELS_TAG' does not exist yet (first release)"
    fi
}

upload_channels() {
    local dir=$1 wanted=" ${*:2} "
    local files=() name
    # One after the other, the state first: with it a stop holds, wherever the rest breaks off,
    # and the same run started again does what is missing.
    for name in channel-state.json stopped-packages.txt stable.json beta.json packages.txt; do
        # Named files only, if any are named: an upload takes the old file away first.
        [[ $wanted = "  " || $wanted = *" $name "* ]] || continue
        [ ! -f "$dir/$name" ] || files+=("$dir/$name")
    done
    [ ${#files[@]} -gt 0 ] || fail "no channel files to upload in $dir"
    if ! gh release view "$CHANNELS_TAG" >/dev/null 2>&1; then
        gh release create "$CHANNELS_TAG" --prerelease \
            --title "Update-Kanaele" \
            --notes "Maschinenlesbare Kanalzeiger (stable.json, beta.json) fuer Aludra."
    fi
    for name in "${files[@]}"; do
        gh release upload "$CHANNELS_TAG" --clobber "$name"
    done
}

# After a stop: packages.txt is again the list of the release beta.json names, taken from its
# assets. The daily run compares that list with the Debian security archive.
released_packages() {
    local dir=$1 tag
    tag=$(python3 -c 'import json, sys
print(json.load(open(sys.argv[1]))["url"].split("/")[-2])' "$dir/beta.json")
    gh release download "$tag" --pattern packages.txt --dir "$dir" --clobber
    [ -s "$dir/packages.txt" ] || fail "the release $tag holds no packages.txt"
}

sign_in_container() {
    local system=$1 roothash=$2 version=$3 factory_keys=$4 out_bundle=$5
    [ -n "${UPDATE_SIGNING_CERT:-}" ] || fail "UPDATE_SIGNING_CERT is not set"
    [ -n "${UPDATE_SIGNING_KEY:-}" ] || fail "UPDATE_SIGNING_KEY is not set"
    local work out_dir out_name
    work=$(mktemp -d)
    trap 'rm -rf "$work"' RETURN
    (
        umask 077
        printf '%s\n' "$UPDATE_SIGNING_CERT" > "$work/signing.pem"
        printf '%s\n' "$UPDATE_SIGNING_KEY" > "$work/signing.key"
    )
    out_dir=$(cd "$(dirname "$out_bundle")" && pwd)
    out_name=$(basename "$out_bundle")
    docker run --rm --platform linux/amd64 \
        --env "DEBIAN_SNAPSHOT=$DEBIAN_SNAPSHOT" \
        --volume "$repo:/src:ro" --volume "$work:/keys:ro" \
        --volume "$(cd "$(dirname "$system")" && pwd):/in:ro" \
        --volume "$(cd "$factory_keys" && pwd):/factory:ro" \
        --volume "$out_dir:/out" "$DEBIAN_IMAGE" bash -c '
set -euo pipefail
rm -f /etc/apt/sources.list.d/debian.sources
echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/$DEBIAN_SNAPSHOT trixie main" \
    > /etc/apt/sources.list
apt-get update -qq
apt-get install -y -qq --no-install-recommends rauc squashfs-tools openssl >/dev/null
bash /src/build/release_bundle.sh "/in/$1" "/in/$2" "$3" /factory /keys/signing.pem /keys/signing.key "/out/$4"
' sign "$(basename "$system")" "$(basename "$roothash")" "$version" "$out_name"
}

verify_channel_bundle() {
    local factory_keys=$1 bundle_url=$2
    docker run --rm --platform linux/amd64 \
        --env "DEBIAN_SNAPSHOT=$DEBIAN_SNAPSHOT" \
        --volume "$repo:/src:ro" --volume "$(cd "$factory_keys" && pwd):/factory:ro" \
        "$DEBIAN_IMAGE" bash -c '
set -euo pipefail
rm -f /etc/apt/sources.list.d/debian.sources
echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/$DEBIAN_SNAPSHOT trixie main" \
    > /etc/apt/sources.list
apt-get update -qq
apt-get install -y -qq --no-install-recommends rauc ca-certificates openssl >/dev/null
PUBLIC=1 bash /src/build/check-update-keys.sh /factory
cat /factory/*.pem > /tmp/keyring.pem
cat > /tmp/rauc.conf <<EOF
[system]
compatible=aludra-baytrail
bootloader=noop
[keyring]
path=/tmp/keyring.pem
check-crl=true
check-purpose=codesign
EOF
rauc --conf=/tmp/rauc.conf info --output-format=json "$1" >/dev/null
' verify "$bundle_url"
}

check_asset_limit() {
    local file size
    for file in "$@"; do
        [ -f "$file" ] || fail "release asset missing: $file"
        size=$(wc -c < "$file" | tr -d ' ')
        [ "$size" -lt "$MAX_ASSET_BYTES" ] || fail "$file is $size bytes (>= 2 GiB GitHub limit)"
    done
}

# A security update is built from the branch `released`: the code of the last release and the
# repairs its build needs. Refuses to build when that branch holds another release than the one
# the new tag continues, or other workflow files than main (GitHub then refuses the release).
check_released_line() {
    local tag=$1 main=$2 wanted found
    wanted=${tag%-sec*}
    [ "$wanted" != "$tag" ] || fail "$tag is not the tag of a security update"
    found=$(git -C "$repo" describe --tags --match 'v[0-9]*' --exclude '*-sec*' --abbrev=0 HEAD) ||
        fail "the branch released holds no release"
    [ "$found" = "$wanted" ] ||
        fail "the branch released holds $found, the update continues $wanted (docs/updates.md)"
    git -C "$repo" diff --quiet "$main" HEAD -- .github/workflows ||
        fail "the workflow files of released and main differ (docs/updates.md)"
    echo "released: $found and these commits since:"
    git -C "$repo" log --oneline "$found..HEAD"
}

publish_release() {
    local tag=$1 version=$2 notes=$3 bundle=$4 install_img=$5 packages=$6 sources=$7 pins=$8
    local stage asset_ver install_xz
    stage=$(mktemp -d)
    trap 'rm -rf "$stage"' RETURN
    asset_ver=${version//\~/-}
    asset_ver=${asset_ver//+/\-}
    install_xz="$stage/aludra-install-${asset_ver}.img.xz"
    xz --compress --threads=0 --stdout "$install_img" > "$install_xz"
    cp "$bundle" "$stage/$(basename "$bundle")"
    cp "$packages" "$stage/packages.txt"
    cp "$sources" "$stage/debian-sources.tar"
    cp "$pins" "$stage/pins.env"
    check_asset_limit "$stage/$(basename "$bundle")" "$install_xz" \
        "$stage/packages.txt" "$stage/debian-sources.tar" "$stage/pins.env"
    (cd "$stage" && sha256sum "$(basename "$bundle")" "$(basename "$install_xz")" \
        packages.txt debian-sources.tar pins.env > SHA256SUMS)
    local target_args=()
    [ -z "${RELEASE_TARGET:-}" ] || target_args=(--target "$RELEASE_TARGET")
    gh release create "$tag" "${target_args[@]}" --title "Aludra $version" \
        --notes-file "$notes" "$stage"/*
}

cmd=${1:-}
shift || true
case "$cmd" in
    fetch-channels) [ $# = 1 ] || fail "fetch-channels <dir>"; fetch_channels "$1" ;;
    upload-channels) [ $# -ge 1 ] || fail "upload-channels <dir> [file...]"; upload_channels "$@" ;;
    released-packages) [ $# = 1 ] || fail "released-packages <dir>"; released_packages "$1" ;;
    sign-in-container) [ $# = 5 ] || fail "sign-in-container <sys> <hash> <ver> <keys> <out>"; sign_in_container "$@" ;;
    verify-channel-bundle) [ $# = 2 ] || fail "verify-channel-bundle <keys> <url>"; verify_channel_bundle "$@" ;;
    check-released-line) [ $# = 2 ] || fail "check-released-line <new-tag> <main-commit>"; check_released_line "$@" ;;
    publish-release) [ $# = 8 ] || fail "publish-release <tag> <ver> <notes> <bundle> <img> <pkg> <src> <pins>"; publish_release "$@" ;;
    *) fail "unknown command: ${cmd:-<none>}" ;;
esac
