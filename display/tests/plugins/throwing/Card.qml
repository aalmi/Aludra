import QtQuick
import Frame

// Deliberately broken at run time for display/tools/warning-check.sh: as soon as it has content,
// the binding of its only text throws a TypeError (`missing` does not exist), so the card stays
// empty, and still keeps every rule of the layout. Only the warning tells that it is broken.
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

    implicitHeight: Style.minimumHitSize

    Label {
        text: root.content === null ? "" : root.content.missing.deeper
        textStyle: Style.fontCardLabel
    }
}
