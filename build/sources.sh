#!/bin/bash
# Fetches the Debian source package of everything in an image and puts them into one archive next
# to it: the sources of the parts under the GPL, from the same place as the image
# (THIRD-PARTY.md, "Source code"). build.sh runs it for an image to publish (PUBLIC=1).
#
# The source packages come from the same state of the archive as the packages of the image: the
# deb lines of /etc/apt/sources.list (snapshot.debian.org at DEBIAN_SNAPSHOT, build/pins.env)
# become deb-src lines, and apt checks every file against the signed indexes of that state.
#
# Usage: build/sources.sh <packages.txt> <work dir> <archive.tar>
#        build/sources.sh --list <packages.txt>   only print the source packages, name=version
# packages.txt is the list build.sh writes: "package version source name version built-using ...".
# Fetched are the source package of every line and those named in its Built-Using (the kernel
# behind the signed kernel package, code built into a program), each once.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)

# list <packages.txt>: the source packages as name=version, sorted, each once
list() {
    awk '
        /^#/ || NF == 0 { next }
        NF < 5 || $3 != "source" { print "unexpected line: " $0 > "/dev/stderr"; failed = 1; exit 1 }
        {
            print $4 "=" $5
            if (NF == 5) next
            if ($6 != "built-using") { print "unexpected line: " $0 > "/dev/stderr"; failed = 1; exit 1 }
            # Built-Using: "name (= version), name (= version)"
            for (i = 7; i <= NF; i += 3) {
                version = $(i + 2)
                sub(/\),?$/, "", version)
                if ($(i + 1) != "(=" || version == "") {
                    print "unexpected Built-Using: " $0 > "/dev/stderr"; failed = 1; exit 1
                }
                print $i "=" version
            }
        }
        END { exit failed }
    ' "$1" | LC_ALL=C sort -u
}

if [ "${1:-}" = --list ]; then
    list "$2"
    exit 0
fi
[ $# = 3 ] || { echo "usage: build/sources.sh <packages.txt> <work dir> <archive.tar>" >&2; exit 1; }
packages=$1 work=$2 archive=$3

sed -n 's/^deb /deb-src /p' /etc/apt/sources.list > /etc/apt/sources.list.d/aludra-sources.list
[ -s /etc/apt/sources.list.d/aludra-sources.list ] ||
    { echo "ERROR: no deb line in /etc/apt/sources.list to take the sources from"; exit 1; }
apt-get update -qq

rm -rf "$work"
mkdir -p "$work/debian-sources"
list "$packages" > "$work/sources.txt"
cp "$packages" "$work/packages.txt"
# The build instructions of the start files belong to the sources of GRUB (GPL-3.0, section 1).
mkdir -p "$work/grub"
cp "$here/grub.sh" "$work/grub/grub.sh"
cp "$here/../LICENSES/GPL-3.0-or-later.txt" "$work/grub/GPL-3.0-or-later.txt"
cat > "$work/README.txt" <<EOF
Sources of the Debian packages in the Aludra image built together with this archive.

packages.txt         every package of the image with its version and source package
sources.txt          the source packages in debian-sources/, name=version
debian-sources/      each source package as Debian publishes it (.dsc and the archives it names),
                     from snapshot.debian.org at the state $(sed -n 's/^# Debian [a-z]*, snapshot.debian.org //p' "$packages")
grub/grub.sh         how the start files of the image are made with GRUB (GPL-3.0-or-later)

Unpack one with: dpkg-source -x debian-sources/<name>_<version>.dsc
The code of Aludra itself is in the repository of the project, at the tag of this release.
EOF

# --only-source: the names are source packages, not binary packages of the same name. The
# download runs as root: the work directory is not the sandbox user's.
(cd "$work/debian-sources" &&
    xargs apt-get source --download-only --only-source -qq -o APT::Sandbox::User=root \
        < "$work/sources.txt" >/dev/null)

# Every source package has to be there: an archive with a gap would be an incomplete offer.
missing=0
while IFS='=' read -r name version; do
    if [ ! -f "$work/debian-sources/${name}_${version#*:}.dsc" ]; then
        echo "ERROR: the source of $name $version was not fetched"
        missing=1
    fi
done < "$work/sources.txt"
[ "$missing" = 0 ] || exit 1

count=$(wc -l < "$work/sources.txt" | tr -d ' ')
tar --create --file "$archive" --sort=name --mtime="@${SOURCE_DATE_EPOCH:-0}" \
    --owner=0 --group=0 --numeric-owner -C "$work" \
    README.txt packages.txt sources.txt grub debian-sources
rm -rf "$work"
echo "Sources: $archive, $count source packages, $(du -h "$archive" | cut -f1)"
