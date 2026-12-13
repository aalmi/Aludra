import QtQuick
import Frame

// A station as a tile: its name on top (with the star of the favourite), below it on the left how
// far it is or that it is closed, on the right its price. A name too long for one line is set
// smaller in two, and only then cut off. A closed station is pale. `compact` is the tile of the
// small card. `twoLines` keeps the room of two lines of a name, so that tiles side by side
// line up. `stripe` marks the tile in the colour of its price.
Rectangle {
    id: root

    required property FuelLook look
    required property FuelWords words
    property var station: null
    property bool compact: false
    property bool twoLines: false
    property bool shortAside: false
    // The colour of the price on the scale of the chart, as a stripe at the left edge. None when
    // transparent.
    property color stripe: Style.colorTransparent

    readonly property var nameStyle: compact ? look.fontCardTileName : look.fontTileName
    readonly property real paddingHorizontal: compact ? look.cardTilePaddingHorizontal : look.tilePaddingHorizontal
    readonly property real paddingVertical: compact ? look.cardTilePaddingVertical : look.tilePaddingVertical
    readonly property real nameWidth: width - 2 * paddingHorizontal - (star.visible ? star.width + look.starGap : 0)
    // Whether the name needs the smaller type in two lines (never in the small card).
    readonly property bool small: !compact && probe.implicitWidth > nameWidth
    readonly property real twoLineHeight: 2 * look.fontTileNameSmall.size * look.fontTileNameSmall.lineHeight
    readonly property real nameHeight: twoLines && !compact ? Math.max(name.height, twoLineHeight) : name.height

    implicitHeight: 2 * paddingVertical + nameHeight + look.tileGap + price.height
    radius: compact ? look.cardTileRadius : look.tileRadius
    color: look.colorTile
    opacity: station === null || station.open ? 1 : look.closedOpacity

    // The left edge of a part `left` from the left of the tile, from the right in a language
    // written from right to left: the tile mirrors as a whole.
    function along(left: real, partWidth: real): real {
        return Texts.rightToLeft ? width - left - partWidth : left;
    }

    // The name in the usual type, only measured.
    Label {
        id: probe

        visible: false
        text: name.text
        textStyle: root.nameStyle
    }

    StarMark {
        id: star

        visible: root.station?.favourite ?? false
        x: root.along(root.paddingHorizontal, width)
        anchors.verticalCenter: name.verticalCenter
        size: root.look.starSmall
    }

    Label {
        id: name

        x: root.along(root.paddingHorizontal + (star.visible ? star.width + root.look.starGap : 0), width)
        y: root.paddingVertical + (root.nameHeight - height) / 2
        width: root.nameWidth
        wrapMode: root.small ? Text.Wrap : Text.NoWrap
        maximumLineCount: root.small ? 2 : 1
        elide: Text.ElideRight
        text: root.station?.name ?? ""
        textStyle: root.small ? root.look.fontTileNameSmall : root.nameStyle
    }

    // The full words where they fit ("2,9 km · geschlossen"), else only "geschlossen", else "zu",
    // else none (the narrow card).
    Label {
        id: fullAside

        visible: false
        text: root.station ? root.words.aside(root.station.distance, root.station.open, root.shortAside) : ""
        textStyle: aside.textStyle
    }

    Label {
        id: closedAside

        visible: false
        text: root.words.aside(NaN, false, root.shortAside)
        textStyle: aside.textStyle
    }

    Label {
        id: aside

        readonly property string brief: root.station ? root.words.aside(root.station.distance, root.station.open, true) : ""

        visible: implicitWidth <= width
        x: root.along(root.paddingHorizontal, width)
        y: price.y + Style.baseline(price.textStyle) - Style.baseline(textStyle)
        width: root.width - 2 * root.paddingHorizontal - price.width - root.look.starGap
        elide: Text.ElideRight
        text: fullAside.implicitWidth <= width ? fullAside.text : root.station?.open ?? true ? brief : closedAside.implicitWidth <= width ? closedAside.text : brief
        textStyle: root.compact ? root.look.fontCardTileAside : root.look.fontTileAside
        color: Style.colorTextSecondary
    }

    Rectangle {
        objectName: "stripe"
        visible: root.stripe.a > 0
        x: root.along(root.compact ? root.look.cardTileStripeInset : root.look.tileStripeInset, width)
        y: root.paddingVertical
        width: root.look.tileStripeWidth
        height: root.height - 2 * root.paddingVertical
        radius: width / 2
        color: root.stripe
    }

    FuelPrice {
        id: price

        x: root.along(root.width - root.paddingHorizontal - width, width)
        y: root.paddingVertical + root.nameHeight + root.look.tileGap
        look: root.look
        words: root.words
        value: root.station?.price ?? NaN
        textStyle: root.compact ? root.look.fontCardTilePrice : root.look.fontTilePrice
        raisedStyle: root.compact ? root.look.fontCardTilePriceRaised : root.look.fontTilePriceRaised
    }
}
