import QtQuick
import Frame

// Whether the control buttons are showing. They appear only after a tap and go away by
// themselves. Every use keeps them a little longer.
Item {
    id: root

    property bool shown: false

    function show() {
        shown = true;
        hide.restart();
    }

    function dismiss() {
        shown = false;
        hide.stop();
    }

    function toggle() {
        if (shown)
            dismiss();
        else
            show();
    }

    // A control was used: stay for the full time again.
    function extend() {
        if (shown)
            hide.restart();
    }

    Timer {
        id: hide

        interval: Style.timeoutControls
        onTriggered: root.shown = false
    }
}
