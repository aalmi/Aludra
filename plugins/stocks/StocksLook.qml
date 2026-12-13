import QtQuick
import Frame

// Design values of the stocks.
QtObject {
    readonly property var fontSymbol: Style.font(16, 600, -0.2)
    readonly property var fontName: Style.font(12, 400)
    readonly property var fontPrice: Style.font(15, 500)
    readonly property var fontPriceNarrow: Style.font(14.5, 500)
    readonly property var fontChange: Style.font(12.5, 600)
    readonly property var fontSymbolLarge: Style.font(22, 600, -0.4)
    readonly property var fontNameLarge: Style.font(14, 400)
    readonly property var fontPriceLarge: Style.font(22, 500)
    readonly property var fontChangeLarge: Style.font(14, 600)
    readonly property var fontRange: Style.font(13, 400)

    readonly property real cardPaddingVertical: 6
    readonly property real cardPaddingHorizontal: 15
    readonly property real rowPadding: 6
    readonly property real columnGap: 10
    // Up to this width of its rows the card is narrow: symbol, price and pill one below the
    // other, without the name.
    readonly property real narrowUpTo: 180
    // The pill with the change: least width, distance from the price, padding and radius.
    readonly property var pillSmall: ({
            "font": fontChange,
            "minWidth": 66,
            "top": 2,
            "paddingVertical": 1,
            "paddingHorizontal": 6,
            "radius": 6
        })
    // In the narrow card the pill stands below the price and is only as wide as its text.
    readonly property var pillNarrow: ({
            "font": fontChange,
            "minWidth": 0,
            "top": 3,
            "paddingVertical": 1,
            "paddingHorizontal": 6,
            "radius": 6
        })
    readonly property var pillLarge: ({
            "font": fontChangeLarge,
            "minWidth": 84,
            "top": 2,
            "paddingVertical": 2,
            "paddingHorizontal": 8,
            "radius": 7
        })
    // Rows a card can ever show at once. More quotes follow on the next page.
    readonly property int rowsMostSmall: 8
    readonly property real listTopLarge: 10
    // The line under the title of the large view wraps to two lines at most (19.4).
    readonly property int subtitleMaxLines: 2
    readonly property real columnGapLarge: 18
    readonly property int rowsMostLarge: 8
}
