import QtQuick
import Frame

// Harmless. The large view of this plugin is what never gets finished (Detail.qml).
Card {
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    objectName: "stuckCard"
    implicitHeight: Style.minimumHitSize
}
