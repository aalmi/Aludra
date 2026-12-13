import QtQuick
import Frame

// A price named in the chart: an optional word before it ("Hoch", after it in a language
// written from right to left, the chart itself does not mirror), the price the way filling
// stations write it, and, where a line runs behind it, a backing in the colour of the surface
// so that the line does not cross the digits.
Item {
    id: root

    required property FuelLook look
    required property FuelWords words
    property string prefix: ""
    // Euros per litre.
    property real value: NaN
    property var textStyle: look.fontChartMark
    property var raisedStyle: look.fontChartMarkRaised
    property color color: Style.colorTextSecondary
    property color backing: Style.colorTransparent

    readonly property real wordWidth: prefix !== "" ? word.implicitWidth + look.markWordGap : 0

    implicitWidth: wordWidth + price.width
    implicitHeight: price.height
    width: implicitWidth
    height: implicitHeight

    Rectangle {
        anchors.fill: parent
        anchors.margins: -root.look.markBacking
        color: root.backing
    }

    Label {
        id: word

        visible: root.prefix !== ""
        x: Texts.rightToLeft ? price.width + root.look.markWordGap : 0
        text: root.prefix
        textStyle: root.textStyle
        color: root.color
    }

    FuelPrice {
        id: price

        look: root.look
        words: root.words
        x: Texts.rightToLeft ? 0 : root.wordWidth
        value: root.value
        textStyle: root.textStyle
        raisedStyle: root.raisedStyle
        color: root.color
    }
}
