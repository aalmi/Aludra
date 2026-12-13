pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large stocks view: up to eight quotes with name, high and low of the day, price and change.
// Under the title, only when the last request failed, the time the prices are from.
Item {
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

    Item {
        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Label {
            id: title

            text: root.words.title
            textStyle: Style.fontLargeTitle
        }

        Label {
            id: subtitle

            anchors.top: title.bottom
            visible: text !== ""
            width: parent.width
            wrapMode: Text.WordWrap
            maximumLineCount: root.look.subtitleMaxLines
            elide: Text.ElideRight
            tabularDigits: false
            text: root.words.largeSubtitle(root.stocks.problem, root.stocks.quotes.length > 0, root.stocks.fetchedMs)
            textStyle: Style.fontLargeSubtitle
            color: Style.colorTextSecondary
        }

        RowList {
            anchors.top: subtitle.visible ? subtitle.bottom : title.bottom
            anchors.topMargin: root.look.listTopLarge
            anchors.bottom: parent.bottom
            width: parent.width
            limit: root.look.rowsMostLarge

            Repeater {
                model: root.stocks.quotes.slice(0, root.look.rowsMostLarge)

                Item {
                    id: row

                    required property var modelData

                    implicitHeight: Math.max(names.height, numbers.height) + 2 * root.look.rowPadding + Style.lineWidth

                    Column {
                        id: names

                        // Anchored, not placed: right to left the names stand right.
                        anchors.left: parent.left
                        anchors.right: range.left
                        anchors.rightMargin: root.look.columnGapLarge
                        anchors.verticalCenter: parent.verticalCenter

                        Label {
                            width: parent.width
                            elide: Text.ElideRight
                            text: row.modelData.symbol
                            textStyle: root.look.fontSymbolLarge
                        }

                        Label {
                            width: parent.width
                            elide: Text.ElideRight
                            text: row.modelData.name
                            textStyle: root.look.fontNameLarge
                            color: Style.colorTextSecondary
                        }
                    }

                    Column {
                        id: range

                        visible: !isNaN(row.modelData.high)
                        anchors.right: numbers.left
                        anchors.rightMargin: root.look.columnGapLarge
                        anchors.verticalCenter: parent.verticalCenter

                        Label {
                            anchors.right: parent.right
                            text: root.words.dayHigh(row.modelData.high)
                            textStyle: root.look.fontRange
                            color: Style.colorTextSecondary
                        }

                        Label {
                            anchors.right: parent.right
                            text: root.words.dayLow(row.modelData.low)
                            textStyle: root.look.fontRange
                            color: Style.colorTextSecondary
                        }
                    }

                    Column {
                        id: numbers

                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: root.look.pillLarge.top

                        Label {
                            anchors.right: parent.right
                            text: root.words.price(row.modelData.price, root.stocks.currency)
                            textStyle: root.look.fontPriceLarge
                        }

                        ChangePill {
                            anchors.right: parent.right
                            metrics: root.look.pillLarge
                            text: root.words.change(row.modelData.change)
                            falling: row.modelData.change < 0
                        }
                    }
                }
            }
        }
    }
}
