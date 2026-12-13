import QtQuick
import Frame

// A price per litre the way filling stations write it: "1,65" with the third decimal raised.
// Without a price (NaN) a dash.
Item {
    id: root

    required property FuelLook look
    required property FuelWords words
    // Euros per litre.
    property real value: NaN
    property var textStyle: look.fontTilePrice
    property var raisedStyle: look.fontTilePriceRaised
    property color color: Style.colorTextPrimary

    // Digits run from left to right in every language, the raised one last.
    LayoutMirroring.enabled: false
    LayoutMirroring.childrenInherit: true
    implicitWidth: main.implicitWidth + (raised.text === "" ? 0 : look.raisedGap + raised.implicitWidth)
    implicitHeight: main.implicitHeight
    width: implicitWidth
    height: implicitHeight

    Label {
        id: main

        text: root.words.priceMain(root.value)
        textStyle: root.textStyle
        color: root.color
    }

    Label {
        id: raised

        x: main.implicitWidth + root.look.raisedGap
        // The tops of the digits of both sizes on one line.
        y: Style.baseline(root.textStyle) - Style.baseline(root.raisedStyle) - root.look.capHeight * (root.textStyle.size - root.raisedStyle.size)
        text: root.words.priceRaised(root.value)
        textStyle: root.raisedStyle
        color: root.color
    }
}
