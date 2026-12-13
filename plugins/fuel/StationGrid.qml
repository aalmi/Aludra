pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The stations of one page of the large view, from `first` on, as tiles in two columns: name,
// distance or closed, price. Every tile keeps the room of a name in two lines, so the rows line
// up and how many fit (`fits`) does not depend on the stations.
Item {
    id: root

    required property FuelLook look
    required property FuelWords words
    property var stations: []
    property int first: 0
    // The ends of the scale of colours of the stripes (NaN: no stripes).
    property real low: NaN
    property real high: NaN

    readonly property int columns: Math.max(1, look.gridColumns)
    readonly property real tileWidth: (width - (columns - 1) * look.gridSpacing) / columns
    readonly property real tileHeight: probe.implicitHeight
    readonly property int rows: Math.max(1, Math.floor((height + look.gridSpacing + 0.5) / (tileHeight + look.gridSpacing)))
    readonly property int fits: Math.min(look.gridMostPerPage, rows * columns)

    // A tile without a station, only for its height.
    StationTile {
        id: probe

        visible: false
        width: root.tileWidth
        look: root.look
        words: root.words
        twoLines: true
    }

    Repeater {
        model: root.stations.slice(root.first, root.first + root.fits)

        StationTile {
            required property var modelData
            required property int index

            // The first tile stands where reading begins: right in a language written from
            // right to left.
            readonly property real leftEdge: (index % root.columns) * (root.tileWidth + root.look.gridSpacing)

            x: Texts.rightToLeft ? root.width - leftEdge - width : leftEdge
            y: Math.floor(index / root.columns) * (root.tileHeight + root.look.gridSpacing)
            width: root.tileWidth
            height: root.tileHeight
            look: root.look
            words: root.words
            station: modelData
            twoLines: true
            stripe: isNaN(root.low) || isNaN(modelData.price) ? Style.colorTransparent : root.look.tone(modelData.price, root.low, root.high)
        }
    }
}
