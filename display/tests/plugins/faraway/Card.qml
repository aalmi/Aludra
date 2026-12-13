import QtQuick
import Frame

// Test plugin made for another part of the world (its `area` lies across the date line): the card
// shows nothing, what counts is its plugin.json.
Card {
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    implicitHeight: Style.minimumHitSize
}
