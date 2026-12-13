import QtQuick

// Drives a long-running movement: `value` runs from 0 to 1 in `duration` ms while `running`.
// With `stepMs` above 0 it takes a step that often from a timer, so the display draws one frame
// per step and rests in between. With 0 it steps at the rate of the display. Not from a
// FrameAnimation for the steps: under Wayland a running FrameAnimation makes the display draw
// every frame even when nothing changed (plugins/weather/WeatherClock.qml). Progress is taken
// from a clock that only goes forward (`Device.elapsedMs()`), so the movement keeps its duration
// even when steps come late, and a clock set back or forward does not stop or skip it. Rests
// completely while not running or not visible.
// Measured on the device: the main view with the progress bar at the
// rate of the display about 40 % of one core, the prototype with 20 steps a second 25 %. The steps
// of each movement stand in the style.
Item {
    id: root

    property int duration: 1000
    property bool running: false
    property bool loop: false
    // Time between two steps in ms. 0 steps at the rate of the display.
    property int stepMs: 0
    property real value: 0
    property bool done: false
    readonly property bool moving: running && !done && visible
    property double lastTick: 0
    // Longest pause that still counts as movement. After a longer one the movement just continues.
    readonly property int maxStepMs: 1000

    signal finished

    function restart() {
        value = 0;
        done = false;
    }

    function advance() {
        const now = Device.elapsedMs();
        const next = value + Math.min(maxStepMs, now - lastTick) / duration;
        lastTick = now;
        if (next < 1) {
            value = next;
        } else if (loop) {
            value = next - Math.floor(next);
        } else {
            value = 1;
            done = true;
            finished();
        }
    }

    onMovingChanged: lastTick = Device.elapsedMs()

    Timer {
        interval: Math.max(1, root.stepMs)
        repeat: true
        running: root.moving && root.stepMs > 0
        onTriggered: root.advance()
    }

    FrameAnimation {
        running: root.moving && root.stepMs <= 0
        onTriggered: root.advance()
    }
}
