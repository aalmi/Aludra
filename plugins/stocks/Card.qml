pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small stocks card: as many quotes as fit, with price and change of the day. Every time the
// card comes into view it shows the next page of the quotes. A narrow card puts symbol, price
// and change one below the other and leaves the name out.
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

    readonly property StocksLook look: StocksLook {}
    readonly property StocksWords words: StocksWords {}
    readonly property StocksModel stocks: StocksModel {
        content: root.content
        settings: root.settings
    }
    // Position of the first quote on the page that is showing. The first page again when the
    // list got shorter than that (a share left the settings, prices ran out).
    property int first: 0
    readonly property int shownFirst: first < stocks.quotes.length ? first : 0
    property bool visited: false
    readonly property bool narrow: list.width <= look.narrowUpTo

    onActiveChanged: {
        if (!active)
            return;
        if (visited) {
            const next = shownFirst + Math.max(1, list.shownCount);
            first = next >= stocks.quotes.length ? 0 : next;
        }
        visited = true;
    }

    Label {
        visible: root.stocks.quotes.length === 0
        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.width - 2 * Style.cardPaddingHorizontal
        // A word longer than a narrow card is wide is broken rather than left hanging out.
        wrapMode: Text.Wrap
        text: root.words.withoutQuotes(root.stocks.problem)
        textStyle: Style.fontCardHint
        color: Style.colorTextSecondary
    }

    RowList {
        id: list

        x: root.look.cardPaddingHorizontal
        y: root.look.cardPaddingVertical
        width: root.width - 2 * root.look.cardPaddingHorizontal
        height: root.height - 2 * root.look.cardPaddingVertical
        minimum: 1

        Repeater {
            model: root.stocks.quotes.slice(root.shownFirst, root.shownFirst + root.look.rowsMostSmall)

            Item {
                id: row

                required property var modelData

                // Symbol and name on the left, price and change on the right. Narrow: all in one column.
                readonly property real blockHeight: root.narrow ? names.height + numbers.height : Math.max(names.height, numbers.height)

                implicitHeight: blockHeight + 2 * root.look.rowPadding + Style.lineWidth

                Column {
                    id: names

                    // A language written from right to left puts the names right and the
                    // numbers left.
                    anchors.left: parent.left
                    y: (parent.height - (root.narrow ? row.blockHeight : height)) / 2
                    width: root.narrow ? parent.width : parent.width - numbers.width - root.look.columnGap

                    Label {
                        width: parent.width
                        elide: Text.ElideRight
                        text: row.modelData.symbol
                        textStyle: root.look.fontSymbol
                    }

                    Label {
                        visible: !root.narrow
                        width: parent.width
                        elide: Text.ElideRight
                        text: row.modelData.name
                        textStyle: root.look.fontName
                        color: Style.colorTextSecondary
                    }
                }

                Column {
                    id: numbers

                    readonly property var pill: root.narrow ? root.look.pillNarrow : root.look.pillSmall

                    // Narrow at the start of the line, else at its end. Placed rather than
                    // anchored, as anchors to both sides in turn would stretch the column.
                    x: root.narrow !== Texts.rightToLeft ? 0 : parent.width - width
                    y: root.narrow ? names.y + names.height : (parent.height - height) / 2
                    spacing: pill.top

                    Label {
                        x: root.narrow !== Texts.rightToLeft ? 0 : parent.width - width
                        text: root.words.price(row.modelData.price, root.stocks.currency)
                        textStyle: root.narrow ? root.look.fontPriceNarrow : root.look.fontPrice
                    }

                    ChangePill {
                        x: root.narrow !== Texts.rightToLeft ? 0 : parent.width - width
                        metrics: numbers.pill
                        text: root.words.change(row.modelData.change)
                        falling: row.modelData.change < 0
                    }
                }
            }
        }
    }
}
