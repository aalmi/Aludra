import QtQuick
import Frame

// Test plugin that declares everything a plugin can declare beyond its settings (the place of the
// frame, permissions, a secret it makes visible, licences). Its card can report itself: its data say so (`urgent`), or a
// test sets the property.
Card {
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files
    property bool urgent: content?.urgent === true

    objectName: "declaredCard"
    implicitHeight: Style.minimumHitSize
}
