pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small card of the fuel prices, in the manner of the large view: the fuel, the first station
// large (the favourite, else the cheapest open one) with name and distance, and below it the next
// ones as small tiles, two side by side, as many as fit. A narrow card (the bar of the portrait
// layout) sets the name below the price and the tiles below each other. A stripe on each tile
// shows its price on the scale of colours of the large view.
Card {
    id: root

    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property FuelLook look: FuelLook {}
    readonly property FuelWords words: FuelWords {}
    readonly property FuelModel fuel: FuelModel {
        content: root.content
        settings: root.settings
        unnamed: root.words.unnamed
    }
    // The course of the last 24 hours up to the prices: its lowest and highest price are the ends
    // of the scale of colours of the stripes, as in the large view.
    readonly property var recent: fuel.recent(fuel.fetchedMs, look.windowMs)
    readonly property var scaleRange: fuel.range(recent)
    readonly property real low: scaleRange.low
    readonly property real high: scaleRange.high
    readonly property real contentWidth: width - 2 * look.cardPaddingHorizontal
    readonly property bool narrow: contentWidth <= look.narrowWidth
    readonly property var lead: fuel.offered.length > 0 ? fuel.offered[0] : null
    readonly property int columns: narrow ? 1 : 2
    readonly property real tileWidth: (contentWidth - (columns - 1) * look.tileSpacing) / columns
    readonly property real tileHeight: probe.implicitHeight
    readonly property real headHeight: look.cardPaddingVertical + title.height + look.cardHeroTop + hero.height
    // Rows of tiles that fit below the station on top.
    readonly property int tileRows: Math.max(0, Math.floor((height - headHeight - look.cardTilesTop - look.cardPaddingVertical + look.tileSpacing + 0.5) / (tileHeight + look.tileSpacing)))
    // The least a card is of use with: the fuel and the station on top.
    readonly property real minimumHeight: headHeight + look.cardPaddingVertical
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth
    implicitHeight: headHeight + look.cardTilesTop + tileHeight + look.cardPaddingVertical

    Label {
        id: title

        x: root.look.cardPaddingHorizontal
        y: root.look.cardPaddingVertical
        width: root.contentWidth
        elide: Text.ElideRight
        text: root.words.fuel(root.fuel.fuel)
        textStyle: Style.fontCardLabel
        color: Style.colorTextSecondary
    }

    Label {
        visible: root.lead === null
        x: root.look.cardPaddingHorizontal
        anchors.top: title.bottom
        anchors.topMargin: root.look.cardHeroTop
        width: root.contentWidth
        // A word longer than a narrow card is wide is broken rather than left hanging out.
        wrapMode: Text.Wrap
        text: root.words.withoutStations(root.fuel.problem, !isNaN(root.fuel.fetchedMs))
        textStyle: Style.fontCardHint
        color: Style.colorTextSecondary
    }

    Item {
        id: hero

        visible: root.lead !== null
        x: root.look.cardPaddingHorizontal
        anchors.top: title.bottom
        anchors.topMargin: root.look.cardHeroTop
        width: root.contentWidth
        height: root.narrow ? price.height + place.height : Math.max(price.height, place.height)

        FuelPrice {
            id: price

            objectName: "cardPrice"
            look: root.look
            words: root.words
            x: Texts.rightToLeft ? parent.width - width : 0
            y: root.narrow ? 0 : (parent.height - height) / 2
            value: root.lead?.price ?? NaN
            textStyle: root.look.fontCardHero
            raisedStyle: root.look.fontCardHeroRaised
            color: root.lead?.selling ? Style.colorTextPrimary : Style.colorTextSecondary
        }

        Column {
            id: place

            // Beside the price. In a language written from right to left on its left.
            readonly property real beside: root.narrow ? 0 : price.width + root.look.cardHeroGap

            x: Texts.rightToLeft ? 0 : beside
            y: root.narrow ? price.height : (parent.height - height) / 2
            width: parent.width - beside

            Item {
                width: parent.width
                height: name.height

                StarMark {
                    id: star

                    visible: root.lead?.favourite ?? false
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    size: root.look.starSmall
                }

                Label {
                    id: name

                    readonly property real starRoom: star.visible ? star.width + root.look.starGap : 0

                    leftPadding: Texts.rightToLeft ? 0 : starRoom
                    rightPadding: Texts.rightToLeft ? starRoom : 0
                    width: parent.width
                    elide: Text.ElideRight
                    text: root.lead?.name ?? ""
                    textStyle: root.look.fontCardHeroName
                }
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.lead ? root.words.aside(root.lead.distance, root.lead.open, root.narrow) : ""
                textStyle: root.look.fontCardHeroAside
                color: Style.colorTextSecondary
            }
        }
    }

    // A tile without a station, only for its height.
    StationTile {
        id: probe

        visible: false
        width: root.tileWidth
        look: root.look
        words: root.words
        compact: true
    }

    Repeater {
        model: root.fuel.offered.slice(1, 1 + Math.min(root.look.cardTilesMost, root.tileRows * root.columns))

        StationTile {
            required property var modelData
            required property int index

            readonly property real leftEdge: root.look.cardPaddingHorizontal + (index % root.columns) * (root.tileWidth + root.look.tileSpacing)

            x: Texts.rightToLeft ? root.width - leftEdge - width : leftEdge
            y: root.headHeight + root.look.cardTilesTop + Math.floor(index / root.columns) * (root.tileHeight + root.look.tileSpacing)
            width: root.tileWidth
            look: root.look
            words: root.words
            station: modelData
            compact: true
            shortAside: root.narrow
            stripe: isNaN(root.low) || isNaN(modelData.price) ? Style.colorTransparent : root.look.tone(modelData.price, root.low, root.high)
        }
    }
}
