import QtQuick
import Frame

// Design values of the fuel prices. Its large number follows the temperature of the
// weather, its tiles the tiles of the weather (14, `#767680` 24 %), its chart the
// building blocks of the frame (ChartAxes, ChartArea, ChartPin).
QtObject {
    readonly property color colorTile: Style.colorCardBackground
    // The colour of a price says where it stands between the lowest (0, cheap) and the highest
    // (1, dear) price of the last 24 hours: the area behind the chart, the line, the bubble of
    // now, the word above the large price and the stripe of a tile. Green stays long, so that
    // cheap hours read as cheap. Red only near the highest price.
    readonly property var priceScale: [
        {
            "at": 0,
            "color": Style.colorPositive
        },
        {
            "at": 0.65,
            "color": Qt.color("#ffd60a")
        },
        {
            "at": 0.85,
            "color": Qt.color("#ff9f0a")
        },
        {
            "at": 1,
            "color": Style.colorDestructive
        }
    ]
    // How strong the area is at the height of the highest price. One value, so that the chart
    // can be made calmer for the night. At the lowest price a little less, at the bottom little.
    readonly property real areaStrength: 0.42
    readonly property real areaStrengthLow: 0.85
    readonly property real areaStrengthBottom: 0.12

    // The station on top of the large view, and the words around it.
    readonly property var fontHero: Style.font(84, 250, -3.5, 1)
    readonly property var fontHeroRaised: Style.font(38, 300)
    readonly property var fontHeroLabel: Style.font(15, 600)
    readonly property var fontHeroName: Style.font(20, 600, -0.3)
    readonly property var fontFooter: Style.font(12, 400)

    // A tile of a station: the name in one line, or smaller in two where one is not enough.
    readonly property var fontTileName: Style.font(15, 600, -0.1, 1.25)
    readonly property var fontTileNameSmall: Style.font(13, 600, 0, 1.25)
    readonly property var fontTilePrice: Style.font(22, 500, -0.4, 1.25)
    readonly property var fontTilePriceRaised: Style.font(13, 500)
    readonly property var fontTileAside: Style.font(13, 500, 0, 1.25)
    // The same in the small card.
    readonly property var fontCardTileName: Style.font(12.5, 600, 0, 1.25)
    readonly property var fontCardTilePrice: Style.font(16, 600, -0.2, 1.25)
    readonly property var fontCardTilePriceRaised: Style.font(10.5, 600)
    readonly property var fontCardTileAside: Style.font(12, 500, 0, 1.25)

    // The station on top of the small card.
    readonly property var fontCardHero: Style.font(34, 300, -1, 1.05)
    readonly property var fontCardHeroRaised: Style.font(17, 400)
    readonly property var fontCardHeroName: Style.font(15, 600)
    readonly property var fontCardHeroAside: Style.font(12.5, 500)

    // The chart: hours, the names of the highest and the lowest price, what it shows.
    readonly property var fontChartHour: Style.font(15, 500)
    readonly property var fontChartMark: Style.font(14, 500)
    readonly property var fontChartMarkRaised: Style.font(10, 500)
    readonly property var fontChartPinRaised: Style.font(11, 700)
    readonly property var fontChartCaption: Style.font(13, 500)

    // Height of a capital letter of the typeface relative to its size. The raised digit of a
    // price hangs from the top of the digits before it.
    readonly property real capHeight: 0.727
    readonly property real raisedGap: 1
    readonly property real starSmall: 11
    readonly property real starGap: 4
    readonly property real closedOpacity: 0.45

    // The stripe in the colour of the price at the left edge of a tile.
    readonly property real tileStripeWidth: 3
    readonly property real tileStripeInset: 5
    readonly property real cardTileStripeInset: 4
    readonly property real tileRadius: 14
    readonly property real tilePaddingHorizontal: 14
    readonly property real tilePaddingVertical: 8
    readonly property real tileGap: 2
    readonly property real tileSpacing: 8
    readonly property real cardTileRadius: 12
    readonly property real cardTilePaddingHorizontal: 12
    readonly property real cardTilePaddingVertical: 6

    // The small card. Up to this width of the content its tiles stand below each other and the
    // name of the station on top below its price.
    readonly property real cardPaddingVertical: 10
    readonly property real cardPaddingHorizontal: 15
    readonly property real cardWidth: 255
    readonly property real cardMinWidth: 130
    readonly property real narrowWidth: 180
    readonly property real cardHeroTop: 2
    readonly property real cardHeroGap: 10
    readonly property real cardTilesTop: 8
    readonly property int cardTilesMost: 4

    // The overview: share of the width for the number and the tiles beside the chart (landscape),
    // or for the tiles beside the number (portrait). Room the frame's buttons need at the top
    // right, which the tiles keep free in portrait.
    readonly property real overviewShare: 0.43
    readonly property real overviewTilesShare: 0.5
    readonly property real overviewGap: 20
    readonly property real overviewButtonsRoom: 34
    readonly property real heroNameTop: 4
    readonly property real tilesTop: 14
    readonly property int tilesMost: 3

    readonly property real chartTop: 18
    // Room above the highest price for the bubble of now, and below the lowest for its name.
    readonly property real chartRoomAbove: 60
    readonly property real chartRoomBelow: 26
    readonly property real chartMinSpan: 0.04
    readonly property real chartLeast: 140
    readonly property real chartCaptionTop: 4
    readonly property real markGap: 6
    readonly property real markWordGap: 4
    readonly property real markBacking: 3
    readonly property int windowMs: 86400000
    // The hours named below the chart: every six hours, none closer than this to the start (its
    // name would be pushed off its place). Near the end "Jetzt" wins (ChartAxes).
    readonly property int chartHourStep: 6
    readonly property real chartHourClearance: 56
    readonly property int clockStepMs: 60000

    // The pages with all stations: two columns of tiles.
    readonly property real gridSpacing: 10
    readonly property real gridTop: 12
    readonly property int gridColumns: 2
    readonly property int gridMostPerPage: 16

    readonly property real footerTop: 8
    readonly property real footerHeight: 44
    readonly property real footerGap: 14

    // The colour at a share between cheap (0) and dear (1) on `priceScale`.
    function toneAt(share: real): color {
        const part = Math.max(0, Math.min(1, share));
        for (let i = 1; i < priceScale.length; i++) {
            if (part <= priceScale[i].at) {
                const blend = (part - priceScale[i - 1].at) / (priceScale[i].at - priceScale[i - 1].at);
                const a = priceScale[i - 1].color;
                const b = priceScale[i].color;
                return Qt.rgba(a.r + (b.r - a.r) * blend, a.g + (b.g - a.g) * blend, a.b + (b.b - a.b) * blend, 1);
            }
        }
        return priceScale[priceScale.length - 1].color;
    }

    // The colour of `price` between `low` and `high` (green where they are equal).
    function tone(price: real, low: real, high: real): color {
        return toneAt(high > low ? (price - low) / (high - low) : 0);
    }
}
