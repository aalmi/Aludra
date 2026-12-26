import QtQuick
import Frame

// Deliberately never finished: a binding of an object inside it does not end while Qt creates the
// view piece by piece. No event of this file is being handled then, and the frame hands it
// nothing yet: the watchdog has to be told whose part is being created (PluginSlot.noteMaking).
Item {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    function spin(): string {
        let turns = 0;
        while (turns >= 0)
            turns = (turns + 1) % 1000;
        return "";
    }

    objectName: "stuckDetail"

    Label {
        text: root.spin()
    }
}
