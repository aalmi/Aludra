#!/bin/sh
# Shared by the scripts in this directory (sourced, not run).

tools=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$tools/../.." && pwd)
qt_bin=/usr/lib/qt6/bin
qt_version=6.8
mock_port=18042
# The token of the display: the real service of the tests writes it here, the mock ignores it.
token_file="$repo/display/build/display-token"

# Continues only where the Qt 6 tools of Debian trixie are installed. Anywhere else the calling
# script is started again inside the tools container (arguments: those of the script). With
# CONTAINER_NETWORKS set, the container may make network namespaces (container.sh --networks).
run_where_qt_is() {
    if [ -x "$qt_bin/qmllint" ] && command -v cmake >/dev/null 2>&1 \
        && "$qt_bin/qtpaths" --qt-version 2>/dev/null | grep -q "^$qt_version\."; then
        return 0
    fi
    exec "$tools/container.sh" ${CONTAINER_PLATFORM:+--platform "$CONTAINER_PLATFORM"} \
        ${CONTAINER_NETWORKS:+--networks} "/work/display/tools/$(basename "$0")" "$@"
}

# Configures and builds the programs into display/build/<machine>. Prints nothing unless it fails.
# Only what changed is compiled again: ninja keeps the build directory, ccache (where installed,
# as in the tools container) what was compiled in another build directory or working copy.
# A build from nothing: remove display/build and the volume of ccache (see container.sh).
build_programs() {
    build_dir="$repo/display/build/$(uname -m)"
    mkdir -p "$build_dir"
    launcher="-DCMAKE_CXX_COMPILER_LAUNCHER="
    if command -v ccache >/dev/null 2>&1; then
        launcher="-DCMAKE_CXX_COMPILER_LAUNCHER=ccache"
    fi
    if ! cmake -S "$repo/display" -B "$build_dir" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DALUDRA_WARNINGS_AS_ERRORS=ON $launcher >"$build_dir.log" 2>&1 \
        || ! cmake --build "$build_dir" >>"$build_dir.log" 2>&1; then
        cat "$build_dir.log" >&2
        return 1
    fi
}

# Says which of the given QML files qmlformat would change. Fails if there is one.
unformatted() {
    found=0
    for file in "$@"; do
        if ! "$qt_bin/qmlformat" "$file" | cmp -s - "$file"; then
            echo "$file: not formatted (run $qt_bin/qmlformat -i on it)"
            found=1
        fi
    done
    return "$found"
}

# Runs qmllint over the given files, with the modules a display part and its tests may import:
# Frame, FrameTest and, written by the build, Frame.Host.
lint_qml() {
    "$qt_bin/qmllint" -I "$repo/display/qml" -I "$repo/display/tests" -I "$build_dir/qmltypes" "$@"
}

# port_answers: does something answer on the port of the mock service already?
port_answers() {
    python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$mock_port/', timeout=2)" \
        2>/dev/null
}

# Starts the mock service and waits until it answers. stop_mock ends it again. A service left on
# the port by an earlier run would answer in its place, with its own state: that stops the check.
start_mock() {
    if port_answers; then
        echo "error: port $mock_port answers already (a mock left by an earlier run?)" >&2
        return 1
    fi
    (cd "$repo" && exec python3 -B -m display.tests.mock_service --port "$mock_port" >/dev/null) &
    mock_pid=$!
    tries=0
    until python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$mock_port/mock/calls')" 2>/dev/null; do
        tries=$((tries + 1))
        if [ "$tries" -gt 50 ] || ! kill -0 "$mock_pid" 2>/dev/null; then
            echo "error: the mock service did not start (is port $mock_port in use?)" >&2
            return 1
        fi
        sleep 0.1
    done
}

stop_mock() {
    if [ -n "${mock_pid:-}" ]; then
        kill "$mock_pid" 2>/dev/null || true
        wait "$mock_pid" 2>/dev/null || true
        mock_pid=""
    fi
}

# Starts the real service in test mode with mock sources on the same port (the mock service must
# not run then). stop_mock ends it as well.
start_real_service() {
    if port_answers; then
        echo "error: port $mock_port answers already (a service left by an earlier run?)" >&2
        return 1
    fi
    ready_file=$(mktemp)
    (cd "$repo" && exec python3 -B -m display.tests.real_service --port "$mock_port" \
        --token-file "$token_file" >"$ready_file" 2>&1) &
    mock_pid=$!
    tries=0
    until grep -q '^ready$' "$ready_file"; do
        tries=$((tries + 1))
        if [ "$tries" -gt 600 ] || ! kill -0 "$mock_pid" 2>/dev/null; then
            echo "error: the real service did not start:" >&2
            cat "$ready_file" >&2
            rm -f "$ready_file"
            return 1
        fi
        sleep 0.1
    done
    rm -f "$ready_file"
}

# Environment of the test program: where it finds QML, fonts and plugins, and the mock service.
test_environment() {
    export ALUDRA_SERVICE="http://127.0.0.1:$mock_port"
    export ALUDRA_QML="$repo/display/qml"
    export ALUDRA_FONTS="$repo/rootfs/usr/local/share/aludra/fonts"
    export ALUDRA_PLUGIN_DIRS="$repo/plugins:$repo/display/tests/plugins"
    export ALUDRA_TESTS="$repo/display/tests:$repo/display/tools/shots"
    export ALUDRA_TOKEN_FILE="$token_file"
    mkdir -p "$(dirname "$token_file")"
    [ -f "$token_file" ] || printf 'mock\n' >"$token_file"
    export TZ=Europe/Berlin
    export QT_QUICK_CONTROLS_STYLE=Basic
    # Compiled QML is not written next to the sources.
    export QML_DISABLE_DISK_CACHE=1
}

# Runs a command inside a headless Wayland compositor, where shaders really draw (software GL).
# The screen is 1280 x 800 unless ALUDRA_SCREEN names another size (800x1280 for portrait).
# Usage: in_cage <working directory> command [argument ...]
in_cage() {
    cage_dir=$1
    shift
    XDG_RUNTIME_DIR=$(mktemp -d)
    export XDG_RUNTIME_DIR
    status_file="$XDG_RUNTIME_DIR/status"
    echo 1 >"$status_file"
    # cage ends when its only client ends. The status of the client is handed out through a file.
    (
        cd "$cage_dir"
        export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
        export QT_QPA_PLATFORM=wayland QT_WAYLAND_DISABLE_WINDOWDECORATION=1
        # shellcheck disable=SC2016  # expanded by the shell inside cage, not here
        cage -- sh -c 'wlr-randr --output HEADLESS-1 --custom-mode "$1"; shift; "$@"; echo $? >"$0"' \
            "$status_file" "${ALUDRA_SCREEN:-1280x800}" "$@"
    ) 2>"$XDG_RUNTIME_DIR/cage.log" || cat "$XDG_RUNTIME_DIR/cage.log" >&2
    cage_status=$(cat "$status_file")
    rm -rf "$XDG_RUNTIME_DIR"
    return "$cage_status"
}
