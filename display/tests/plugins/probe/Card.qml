import QtQuick
import Frame

// Test plugin: a card that only keeps what the frame hands it, so that tests can look at it.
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
    property var photo: null
    // How often `content` was set. An unchanged state must not set it again.
    property int contentChanges: 0

    signal dwellFinished
    signal detailRequested

    objectName: "probeCard"
    implicitHeight: Style.minimumHitSize
    onContentChanged: contentChanges += 1
}
