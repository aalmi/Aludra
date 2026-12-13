#!/bin/bash
# The dracut module of the sealed system (build/initrd.sh): the data area is mounted in the start
# image, before systemd of the system starts and reads the machine ID (aludra-early-data).

check() {
    return 255 # only when asked for (aludra.conf names it)
}

depends() {
    echo systemd
}

# moddir, initdir, systemdsystemunitdir and SYSTEMCTL are set by dracut.
# shellcheck disable=SC2154
install() {
    inst_multiple e2fsck mount umount sed grep cat mv sync sleep mkdir chmod
    inst_script "$moddir/aludra-early-data" /usr/bin/aludra-early-data
    # Executable whatever the checkout made of the file
    chmod 755 "$initdir/usr/bin/aludra-early-data"
    inst_simple "$moddir/aludra-early-data.service" "$systemdsystemunitdir/aludra-early-data.service"
    $SYSTEMCTL -q --root "$initdir" add-wants initrd.target aludra-early-data.service
}
