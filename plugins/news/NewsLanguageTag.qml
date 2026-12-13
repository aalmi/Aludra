import QtQuick
import Frame

// The code of the language of an item ("AR", "DE") when it is not the language of the frame.
// Placed by its parent in the corner at the end of the reading direction.
Rectangle {
    id: root

    // The language of the item (`language` of `data`), "" if not known.
    property string language: ""
    property NewsLook look
    // False hides the code whatever the language (the large view while its buttons show).
    property bool shown: true

    objectName: "languageTag"
    visible: shown && language !== "" && language !== Texts.language
    width: code.implicitWidth + 2 * look.tagPaddingHorizontal
    height: code.height + 2 * look.tagPaddingVertical
    radius: look.tagRadius
    color: Style.colorCardBackground

    Label {
        id: code

        anchors.centerIn: parent
        text: root.language.toUpperCase()
        textStyle: root.look.fontTag
        color: Style.colorTextSecondary
    }
}
