#!/bin/bash
# Copies the system files of the project (rootfs/) into the image root.
# Called by build.sh. A script of its own so that tests can run it against a fake image root.
#
# Usage: rootfs.sh <project directory> <root directory of the image>
#
# build.sh reuses the image root between runs. Copied over it, a file deleted from rootfs/
# since the last run would stay in the image. The image therefore lists the files the last
# run placed (MANIFEST, one path per line, relative to the root). They are removed first,
# then the current ones are copied and listed. Directories stay: an empty one does no harm,
# and many of them belong to Debian as well. On the device the list tells which files the
# image brought.
set -euo pipefail
# Folders made here are read by the whole system: never as private as the umask of the builder.
umask 022

SOURCE=${1:?usage: rootfs.sh <project directory> <image root>}
ROOT=${2:?usage: rootfs.sh <project directory> <image root>}
MANIFEST=usr/local/share/aludra/rootfs-files

# The paths of the files and links below a directory, relative to it, sorted. Files a Mac
# leaves in folders (.DS_Store) are not part of it.
listed() {
    (cd "$1" && find . \( -type f -o -type l \) ! -name .DS_Store | sed 's|^\./||' | LC_ALL=C sort)
}

remove_previous() {
    [ -f "$ROOT/$MANIFEST" ] || return 0
    while IFS= read -r path; do
        case "/$path/" in
            //|*/../*|*/./*|//*) echo "ERROR: $MANIFEST names '$path'" >&2; exit 1 ;;
        esac
        rm -f "$ROOT/$path"
    done < "$ROOT/$MANIFEST"
}

files=$(listed "$SOURCE/rootfs")
remove_previous
cp -R "$SOURCE/rootfs/." "$ROOT/"
(cd "$SOURCE/rootfs" && find . -name .DS_Store) | while IFS= read -r path; do rm -f "$ROOT/$path"; done
# cp keeps the modes of the checkout, which follow the umask it was made with: with 077 the units,
# rules and scripts would be root's alone and the display could not read its fonts. Files become
# readable for everyone (executable where they are for their owner), folders open. Links are left.
(cd "$SOURCE/rootfs" && find . -mindepth 1 \( -type f -o -type d \) ! -name .DS_Store) | while IFS= read -r path; do
    if [ -d "$ROOT/$path" ]; then chmod go+rx "$ROOT/$path"; else chmod u+rw,go=rX "$ROOT/$path"; fi
done
mkdir -p "$(dirname "$ROOT/$MANIFEST")"
printf '%s\n' "$files" > "$ROOT/$MANIFEST.new"
mv "$ROOT/$MANIFEST.new" "$ROOT/$MANIFEST"
echo "System files in the image: $(printf '%s\n' "$files" | wc -l | tr -d ' ')"
