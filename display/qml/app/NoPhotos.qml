import QtQuick
import Frame

// The words on the large area while there is no photo to show.
Column {
    id: root

    spacing: Style.emptySpacing

    Label {
        width: root.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: Texts.noPhotosTitle
        textStyle: Style.fontEmptyTitle
    }

    Label {
        width: root.width
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        text: Texts.noPhotosText
        textStyle: Style.fontEmptyText
        color: Style.colorTextSecondary
    }
}
