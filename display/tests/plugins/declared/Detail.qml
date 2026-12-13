import QtQuick

// Test plugin: a large view that shows nothing. It is there so that the card can leave the stack.
Item {
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    objectName: "declaredDetail"
}
