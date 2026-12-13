import QtQuick
import Frame

// The card of an item without picture (a source whose terms allow no pictures): glass as the
// cards of weather and stocks, the text block at the bottom as on the photo card, a fine line
// above it. A headline in another language than the frame's carries its code in the corner at
// the end of the reading direction.
Item {
    id: root

    // An item of `NewsModel.items`.
    property var item: null
    property NewsLook look
    // The text fades up when the item changes by itself (`storyOpacity` of the card).
    property real textOpacity: 1
    // The narrow card of portrait gives the headline more lines.
    readonly property bool tall: height > width

    Card {
        anchors.fill: parent
    }

    NewsLanguageTag {
        opacity: root.textOpacity
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.rightMargin: root.look.textPaddingSide
        anchors.topMargin: root.look.tagInset
        language: root.item?.language ?? ""
        look: root.look
    }

    Column {
        opacity: root.textOpacity
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: root.look.textPaddingSide
        anchors.rightMargin: root.look.textPaddingSide
        anchors.bottomMargin: root.look.textPaddingBottom

        Rectangle {
            width: parent.width
            height: root.look.ruleHeight
            color: Style.colorCardLine
        }

        Item {
            width: parent.width
            height: root.look.ruleBelow
        }

        Label {
            width: parent.width
            elide: Text.ElideRight
            text: root.item?.kicker ?? ""
            visible: text !== ""
            textStyle: root.look.fontKicker
            color: root.look.colorKicker
        }

        Item {
            width: parent.width
            height: root.look.headlineTop
        }

        Label {
            id: headline

            tabularDigits: false
            width: parent.width
            wrapMode: Text.Wrap
            maximumLineCount: root.tall ? root.look.textHeadlineLinesTall : root.look.textHeadlineLines
            elide: Text.ElideRight
            text: root.item?.title ?? ""
            textStyle: headline.arabic ? root.look.fontHeadlineArabic : root.look.fontHeadline
        }

        Item {
            width: parent.width
            height: root.look.sourceTop
        }

        Label {
            width: parent.width
            elide: Text.ElideRight
            text: root.item?.source ?? ""
            textStyle: root.look.fontSource
            color: root.look.colorSource
        }
    }
}
