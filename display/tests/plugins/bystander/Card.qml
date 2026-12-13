import QtQuick
import Frame

// Test plugin: a card that would take the photo that is showing, so that tests can see who gets it.
Card {
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files
    property var photo: null

    objectName: "bystanderCard"
    implicitHeight: Style.minimumHitSize
}
