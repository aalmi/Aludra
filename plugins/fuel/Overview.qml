pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The first page of the large view, the one thing to know at a glance: the cheapest price of the
// chosen fuel now, very large, with the station and how far it is, the favourite and the next
// cheapest as tiles, and the course of the last 24 hours at the favourite or the cheapest station
// as a coloured area. Wider than high (landscape): number and tiles on the left, the chart on the
// right over the whole height. Higher than wide: number and tiles side by side on top, the chart
// below over the whole width.
Item {
    id: root

    required property FuelLook look
    required property FuelWords words
    required property FuelModel fuel
    property real nowMs: 0

    readonly property bool wide: width >= height
    readonly property var cheapest: fuel.cheapest
    readonly property var followed: fuel.followed
    readonly property var steps: fuel.recent(nowMs, look.windowMs)
    // The lowest and the highest price of the window, the ends of the scale of colours.
    readonly property var scaleRange: fuel.range(steps)
    readonly property real low: scaleRange.low
    readonly property real high: scaleRange.high
    readonly property real heroWidth: wide ? Math.round(width * look.overviewShare) : width - Math.round(width * look.overviewTilesShare) - look.overviewGap
    readonly property real tilesWidth: wide ? heroWidth : Math.round(width * look.overviewTilesShare)
    // How many tiles fit below the number (landscape). All of them beside it (portrait). Counted
    // a moment after what it depends on has changed (`recount`): as a binding it was entered again
    // while the tiles it shows or hides were still being laid out (a binding loop).
    property int tilesShown: 0

    function countTiles() {
        const room = wide ? height - tiles.y : Infinity;
        let used = 0;
        for (let index = 0; index < tileRepeater.count; index++) {
            const tile = tileRepeater.itemAt(index);
            used += (index > 0 ? look.tileSpacing : 0) + (tile ? tile.implicitHeight : 0);
            if (used > room + 0.5) {
                tilesShown = index;
                return;
            }
        }
        tilesShown = tileRepeater.count;
    }

    function recount() {
        Qt.callLater(countTiles);
    }

    onWideChanged: recount()
    onHeightChanged: recount()
    Component.onCompleted: recount()

    Column {
        id: hero

        // Where reading begins: right in a language written from right to left.
        x: Texts.rightToLeft ? root.width - width : 0
        width: root.heroWidth

        Label {
            width: parent.width
            elide: Text.ElideRight
            text: root.cheapest ? root.words.cheapest(root.fuel.fuel) : root.words.noneOpen(root.fuel.fuel)
            wrapMode: root.cheapest ? Text.NoWrap : Text.WordWrap
            textStyle: root.look.fontHeroLabel
            // In the colour of the cheapest price on the scale of the chart.
            color: root.cheapest && !isNaN(root.low) ? root.look.tone(root.cheapest.price, root.low, root.high) : Style.colorTextSecondary
        }

        FuelPrice {
            objectName: "heroPrice"
            visible: root.cheapest !== null
            x: Texts.rightToLeft ? parent.width - width : 0
            look: root.look
            words: root.words
            value: root.cheapest?.price ?? NaN
            textStyle: root.look.fontHero
            raisedStyle: root.look.fontHeroRaised
        }

        Label {
            visible: root.cheapest !== null
            topPadding: root.look.heroNameTop
            width: parent.width
            elide: Text.ElideRight
            text: root.cheapest ? root.words.nameAndDistance(root.cheapest.name, root.cheapest.distance) : ""
            textStyle: root.look.fontHeroName
        }
    }

    Column {
        id: tiles

        objectName: "tiles"
        x: root.wide !== Texts.rightToLeft ? 0 : root.width - width
        y: root.wide ? hero.height + root.look.tilesTop : root.look.overviewButtonsRoom
        width: root.tilesWidth
        spacing: root.look.tileSpacing
        onYChanged: root.recount()

        Repeater {
            id: tileRepeater

            model: root.fuel.besides(root.look.tilesMost)
            onCountChanged: root.recount()

            StationTile {
                required property var modelData
                required property int index

                visible: index < root.tilesShown
                onImplicitHeightChanged: root.recount()
                width: tiles.width
                look: root.look
                words: root.words
                station: modelData
                stripe: isNaN(root.low) || isNaN(modelData.price) ? Style.colorTransparent : root.look.tone(modelData.price, root.low, root.high)
            }
        }
    }

    Label {
        visible: !chart.visible && root.cheapest !== null
        x: chart.x
        y: chart.y
        width: chart.width
        wrapMode: Text.WordWrap
        text: root.words.noCourse
        textStyle: root.look.fontTileAside
        color: Style.colorTextSecondary
    }

    PriceChart {
        id: chart

        objectName: "chart"
        visible: root.steps.length > 0 && height >= root.look.chartLeast
        // Beside the hero on a wide page, on its left in a language written from right to left.
        readonly property real beside: root.wide ? hero.width + root.look.overviewGap : 0

        x: Texts.rightToLeft ? 0 : beside
        y: root.wide ? 0 : Math.max(hero.height, tiles.y + tiles.height) + root.look.chartTop
        width: root.width - beside
        height: root.height - y
        look: root.look
        words: root.words
        steps: root.steps
        from: root.nowMs - root.look.windowMs
        until: root.nowMs
        caption: root.followed ? root.words.chartCaption(root.followed.name) : ""
    }
}
