pragma Singleton
import QtQuick
import Frame.Host

// Facts about the running display that components need but that are not design values.
QtObject {
    // Screen pixels per layout point.
    property real pixelScale: 1
    // False on the software renderer, where ShaderEffect draws nothing.
    property bool shadersAvailable: true
    // The picture is higher than wide. Set by the stage from the area it gets after the turn. The
    // one place where landscape or portrait is decided. Design values follow through
    // `Style.arrangement`.
    property bool portrait: false
    // Checks and reference pictures stop the clock at this time (ms since 1970). NaN in operation.
    property real frozenNowMs: NaN
    // Checks stand the clock for durations at this value (see elapsedMs()), so that a gesture
    // takes exactly as long as the check says however busy the machine is. NaN in operation.
    property real frozenElapsedMs: NaN

    // A finger came down somewhere on a touch area (frame or plugin). The frame keeps the controls
    // showing while they are in use.
    signal touched

    // The current time in ms since 1970. The display runs on the device and uses its clock and zone.
    // For the time of day only: it jumps when the clock is set.
    function now(): real {
        return isNaN(frozenNowMs) ? Date.now() : frozenNowMs;
    }

    // Milliseconds on a clock that only goes forward, for durations (how long ago, how long
    // still): unlike `now()` it does not jump when the clock is set by hand or by the network.
    // Its zero is the start of the display, so a moment that never happened is -Infinity.
    function elapsedMs(): real {
        return isNaN(frozenElapsedMs) ? MonotonicClock.elapsedMs() : frozenElapsedMs;
    }
}
