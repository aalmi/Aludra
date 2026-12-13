import QtQuick

// The time of the moving sky. It takes a step every `stepMs` from a timer, so the sky moves at
// about 30 frames per second while the display keeps its own rate for everything else (an
// opening view, a page that turns). Not from a FrameAnimation that skips every second frame:
// tried in the container, a running FrameAnimation made the display draw every frame even when
// nothing had changed (60 instead of 30 frames per second under Wayland). A timer leaves the
// render loop idle between steps. A step may land a display frame early or late. The time of a
// step is taken from the clock, so the speed stays right.
// The movement eases in, and when it plays once (`play()` without `endless`) eases out again and
// stops. The sky then stands as a still picture. Rests completely while not `running`.
// Each step costs a frame of the whole picture. What that costs on the device is still to be
// measured (README.md, "The moving sky").
Item {
    id: root

    property bool running: false
    // Keeps moving (large view) instead of playing for `playMs` from each `play()` (card).
    property bool endless: false
    property int stepMs: 33
    property int playMs: 7000
    property int easeInMs: 1000
    property int easeOutMs: 2000
    // Seconds the sky has moved so far, slowed down while it eases. What moves follows from it.
    property real seconds: 0
    // How lively the sky is: 0 at rest, 1 in full movement.
    property real motion: 0
    // Time of the current play so far. At `playMs` nothing is left to play.
    property real playedMs: playMs
    property double lastStep: 0
    readonly property bool moving: running && visible && (endless || playedMs < playMs)
    // A longer gap between two steps (the display was busy) counts as this long.
    readonly property int longestStepMs: 250

    // Starts to play from the beginning: ease in, and without `endless` out again.
    function play() {
        playedMs = 0;
    }

    function envelope(ms: real): real {
        const rising = Math.min(1, ms / easeInMs);
        const falling = endless ? 1 : Math.max(0, Math.min(1, (playMs - ms) / easeOutMs));
        const share = Math.min(rising, falling);
        return share * share * (3 - 2 * share);
    }

    // Moves the sky on by `ms` of real time.
    function step(ms: real) {
        const waited = Math.min(Math.max(ms, 0), longestStepMs);
        playedMs = Math.min(playedMs + waited, endless ? easeInMs : playMs);
        const next = envelope(playedMs);
        seconds += waited / 1000 * (motion + next) / 2;
        motion = next;
    }

    onMovingChanged: lastStep = Date.now()
    onRunningChanged: {
        if (!running) {
            motion = 0;
            playedMs = playMs;
        }
    }

    Timer {
        interval: root.stepMs
        repeat: true
        running: root.moving
        onTriggered: {
            const now = Date.now();
            root.step(now - root.lastStep);
            root.lastStep = now;
        }
    }
}
