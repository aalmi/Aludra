import QtQuick
import Frame

// The heading of a page of tiles: "Alle 24 Tankstellen", below it the fuel, the order and which
// of them the page shows.
Column {
    id: root

    required property FuelWords words
    property int count: 0
    property string detail: ""

    Label {
        width: parent.width
        elide: Text.ElideRight
        text: root.words.allStations(root.count)
        textStyle: Style.fontLargeTitle
    }

    Label {
        width: parent.width
        elide: Text.ElideRight
        text: root.detail
        textStyle: Style.fontLargeSubtitle
        color: Style.colorTextSecondary
    }
}
