import QtQuick
import Frame

// Small card of the guests plugin: a Wi-Fi sign, „Gäste-WLAN" and the name of the network. It
// stays quiet: the code itself and, if wanted, the password stand in the large view only. A
// narrow card (the bar of the portrait layout) leaves the sign out and lets the name take more
// lines. A low one leaves the hint out.
Card {
    id: root

    // What the frame hands every display part (docs/plugins.md). It sets them, never the plugin.
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property GuestsLook look: GuestsLook {}
    readonly property GuestsWords words: GuestsWords {}
    readonly property GuestsModel model: GuestsModel {
        content: root.content
        settings: root.settings
    }
    readonly property real contentWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property bool narrow: contentWidth <= look.narrowWidth
    readonly property bool withHint: height >= look.heightWithHint
    // What a card outside the stack would ask for. In the stack the frame decides.
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth

    Column {
        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth
        visible: root.model.name !== ""

        Item {
            width: parent.width
            height: heading.height

            Icon {
                id: sign

                objectName: "sign"
                // A narrow card needs its width for the words.
                visible: !root.narrow
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                path: Symbols.tileWifi
                size: root.look.iconSize
                strokeWidth: root.look.iconStroke
                color: Style.colorTextSecondary
            }

            Label {
                id: heading

                anchors.left: sign.visible ? sign.right : parent.left
                anchors.leftMargin: sign.visible ? root.look.iconGap : 0
                anchors.right: parent.right
                elide: Text.ElideRight
                text: root.words.title
                textStyle: Style.fontCardLabel
                color: Style.colorTextSecondary
            }
        }

        Item {
            width: parent.width
            height: root.look.nameTop
        }

        Label {
            width: parent.width
            // A narrow card has the room below: the name may take more lines there.
            wrapMode: root.narrow ? Text.Wrap : Text.NoWrap
            maximumLineCount: root.narrow ? root.look.nameMaxLinesNarrow : root.look.nameMaxLines
            elide: Text.ElideRight
            tabularDigits: false
            text: root.model.name
            textStyle: root.look.fontName
        }

        Item {
            visible: root.withHint
            width: parent.width
            height: root.look.cardHintTop
        }

        Label {
            visible: root.withHint
            width: parent.width
            wrapMode: Text.Wrap
            tabularDigits: false
            text: root.words.cardHint
            textStyle: root.look.fontCardHint
            color: Style.colorTextSecondary
        }
    }
}
