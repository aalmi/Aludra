# Tools for building and checking the display: Qt 6 from Debian trixie, the
# same release the device runs. ffmpeg is what the real service scales photos with (the tests of
# the display against that service need it). ccache keeps compiled files between runs (a volume of
# container.sh), so an unchanged source is not compiled again. Used by display/tools/container.sh. Nothing of this
# goes to the device. Base image and package versions are the pinned ones of build/pins.env, the
# same the image of the device is built from.
ARG DEBIAN_IMAGE=debian:trixie
FROM ${DEBIAN_IMAGE}
ARG DEBIAN_SNAPSHOT
RUN if [ -n "${DEBIAN_SNAPSHOT}" ]; then \
        rm -f /etc/apt/sources.list.d/debian.sources \
        && echo "deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/${DEBIAN_SNAPSHOT} trixie main" \
            > /etc/apt/sources.list; \
    fi \
    && apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        cmake ninja-build g++ ccache \
        qt6-base-dev qt6-declarative-dev qt6-declarative-dev-tools qt6-shader-baker \
        qml6-module-qtquick qml6-module-qtquick-window qml6-module-qtquick-shapes \
        qml6-module-qttest qt6-wayland \
        cage wlr-randr libgl1-mesa-dri python3 ffmpeg \
    && rm -rf /var/lib/apt/lists/*
# What the tests of signed updates need (tests/build/test_update_signature.py): RAUC makes and
# checks bundles, OpenSSL the throwaway keys, faketime a wrong clock. A layer of its own, so that
# the one above stays as it was.
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends rauc squashfs-tools openssl faketime \
    && rm -rf /var/lib/apt/lists/*
# The headers of QPlatformScreen: the display switches the panel off with it (src/screen_power.h).
# Only for the build, the device needs nothing more. A layer of its own, as above.
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends qt6-base-private-dev \
    && rm -rf /var/lib/apt/lists/*
