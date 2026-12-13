import QtQuick
import Frame

// Deliberately misbehaving at run time: it compiles, then fails while it is set up and in a
// binding. The frame must keep everything else working.
Card {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files
    // Fails as soon as there is content: `missing` does not exist.
    readonly property string broken: content === null ? "" : content.missing.deeper

    Component.onCompleted: {
        throw new Error("the crashing test plugin fails on purpose");
    }
}
