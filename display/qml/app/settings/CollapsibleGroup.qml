import QtQuick
import Frame

// A group of the settings under a heading that is a button: the heading names the group and how
// many rows it holds, a tap opens or closes it (`toggled`, the page keeps whether it is open and
// does not store it).
Column {
    id: root

    property string title: ""
    // What stands at the end of the heading, before the angle.
    property string count: ""
    property bool open: false
    // How many of its rows are to be shown. None: neither heading nor group is there.
    property int shown: 0
    default property alias rows: group.rows

    signal toggled

    visible: shown > 0

    Item {
        objectName: "heading"
        width: parent.width
        height: Style.settingsGroupSpacing + Math.max(Style.minimumHitSize, name.height)
        Accessible.role: Accessible.Button
        Accessible.name: root.count === "" ? root.title : Texts.groupCount(root.title, root.count)
        Accessible.description: root.open ? Texts.groupOpen : Texts.groupClosed
        Accessible.onPressAction: root.toggled()

        TouchArea {
            anchors.fill: parent
            anchors.topMargin: Style.settingsGroupSpacing
            onTapped: root.toggled()
        }

        Label {
            id: name

            objectName: "title"
            anchors.left: parent.left
            anchors.leftMargin: Style.settingsNoteInset
            anchors.right: end.left
            anchors.rightMargin: Style.settingsRowSpacing
            anchors.verticalCenter: end.verticalCenter
            text: root.title
            textStyle: Style.fontCollapsibleHeading
            tabularDigits: false
            color: Style.colorTextSecondary
            elide: Text.ElideRight
        }

        Row {
            id: end

            anchors.right: parent.right
            anchors.rightMargin: Style.settingsNoteInset
            y: Style.settingsGroupSpacing + (parent.height - Style.settingsGroupSpacing - height) / 2
            spacing: Style.settingsRowSpacing

            Label {
                objectName: "count"
                anchors.verticalCenter: parent.verticalCenter
                visible: root.count !== ""
                text: root.count
                textStyle: Style.fontCollapsibleHeading
                color: Style.colorTextTertiary
            }

            // The angle of a row, pointing down while the group is open.
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                path: Symbols.rowChevron
                mirrored: LayoutMirroring.enabled
                rotation: root.open ? (LayoutMirroring.enabled ? -90 : 90) : 0
                size: Style.settingsChevronHeight
                viewWidth: Style.settingsChevronWidth
                viewHeight: Style.settingsChevronHeight
                color: Style.colorTextTertiary
            }
        }
    }

    ListGroup {
        id: group

        objectName: "group"
        width: parent.width
        gap: 0
        visible: root.open
        lineInset: Style.settingsSeparatorInsetWithTile
    }
}
