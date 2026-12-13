#!/bin/sh
# Runs one test job of the display with a service of its own: the mock service, or the real
# service in test mode (real), on the port the tests know. Draws offscreen, or in a headless
# Wayland compositor where shaders really draw (cage, working directory display/). Its token file
# and runtime directory are its own. parallel_tests.py starts it in a network namespace of its own
# (ALUDRA_OWN_NETWORK=1: the loopback of that namespace is set up first), so jobs running side
# by side each have their own service on the same port.
# Runs in the tools container where Qt is not installed.
# Usage: display/tools/isolated.sh <mock|real> <offscreen|cage> command [argument ...]
set -eu

# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
run_where_qt_is "$@"

service=$1
screen=$2
shift 2

if [ "${ALUDRA_OWN_NETWORK:-}" = 1 ]; then
    # A new network namespace has only a loopback, and that one is down (SIOCSIFFLAGS: up, running).
    python3 -c 'import fcntl, socket, struct
fcntl.ioctl(socket.socket(socket.AF_INET, socket.SOCK_DGRAM), 0x8914, struct.pack("16sH14x", b"lo", 0x41))'
fi

job_dir=$(mktemp -d)
token_file="$job_dir/display-token"
# shellcheck disable=SC2329  # called by the trap below
clean_up() {
    stop_mock
    rm -rf "$job_dir"
}
trap clean_up EXIT
test_environment
case "$service" in
    mock) start_mock ;;
    real) start_real_service ;;
    *)
        echo "error: unknown service '$service' (mock or real)" >&2
        exit 1
        ;;
esac
case "$screen" in
    offscreen) QT_QPA_PLATFORM=offscreen "$@" ;;
    cage) in_cage "$repo/display" "$@" ;;
    *)
        echo "error: unknown screen '$screen' (offscreen or cage)" >&2
        exit 1
        ;;
esac
