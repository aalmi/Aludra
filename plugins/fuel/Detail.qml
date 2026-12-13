pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large view of the fuel prices, in pages one swipes through sideways: first the overview
// (Overview: the cheapest price now, the next stations as tiles, the course of the last 24
// hours), then all stations as tiles (StationGrid), as many pages as they need. Below every
// page where the prices are from and when, and the source. After a tap (`controls`) the three
// fuels as a segmented control. The bottom stays free for the dots of the pages that the frame
// draws.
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
    // Set by the frame: whether the control buttons are showing.
    property bool controls: false
    // Set by the frame: how far the pages are moved away from the one that is showing.
    property real pageOffset: 0

    readonly property FuelLook look: FuelLook {}
    readonly property FuelWords words: FuelWords {}
    readonly property FuelModel fuel: FuelModel {
        content: root.content
        settings: root.settings
        unnamed: root.words.unnamed
    }
    // The page showing: 0 the overview, from 1 on the stations.
    property int page: 0
    readonly property int perPage: grid.fits
    readonly property int pages: fuel.stations.length > 0 ? 1 + Math.ceil(fuel.stations.length / perPage) : 1
    // The ends of the scale of colours: the lowest and highest price of the last 24 hours.
    readonly property var recent: fuel.recent(tick.now, look.windowMs)
    readonly property var scaleRange: fuel.range(recent)
    readonly property real low: scaleRange.low
    readonly property real high: scaleRange.high
    // Position of the first station on the page that is showing.
    readonly property int first: Math.max(0, page - 1) * perPage

    // Asks the frame to change settings of this plugin (here: the fuel).
    signal settingsChangeRequested(changes: var)

    function turnPage(direction: int): bool {
        const next = page + direction;
        if (next < 0 || next >= pages)
            return false;
        page = next;
        return true;
    }

    onPagesChanged: page = Math.min(page, pages - 1)

    // New prices, another fuel or another order begin with the overview again.
    Connections {
        target: root.fuel

        function onStationsChanged() {
            root.page = 0;
        }
    }

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    Item {
        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        // The band of the bottom padding holds the dots of the pages, which the frame draws.
        anchors.bottomMargin: Style.pageDotsBand
        anchors.leftMargin: Style.largeViewPaddingLeft

        Label {
            visible: root.fuel.stations.length === 0
            width: parent.width
            wrapMode: Text.WordWrap
            text: root.words.withoutStations(root.fuel.problem, !isNaN(root.fuel.fetchedMs))
            textStyle: Style.fontLargeSubtitle
            color: Style.colorTextSecondary
        }

        // Only measured: how many stations a page of tiles holds, the same on every page.
        StationGrid {
            id: grid

            visible: false
            y: heading.height + root.look.gridTop
            width: parent.width
            height: sheets.height - y
            look: root.look
            words: root.words
        }

        // Only measured: the height of the heading of a page of tiles.
        PageHeading {
            id: heading

            visible: false
            width: parent.width
            words: root.words
        }

        // The pages reach to the edges of the view, so that they leave through them.
        Pages {
            id: sheets

            visible: root.fuel.stations.length > 0
            // The view keeps its padding mirrored in a language written from right to left.
            x: -(Texts.rightToLeft ? Style.largeViewPaddingRight : Style.largeViewPaddingLeft)
            width: parent.width + Style.largeViewPaddingLeft + Style.largeViewPaddingRight
            anchors.top: parent.top
            anchors.bottom: footer.top
            anchors.bottomMargin: root.look.footerTop
            count: root.pages
            current: root.page
            offset: root.pageOffset

            delegate: Item {
                id: sheet

                required property int index
                readonly property int firstHere: Math.max(0, index - 1) * root.perPage

                Overview {
                    objectName: "overview"
                    visible: sheet.index === 0
                    x: -sheets.x
                    width: parent.width - Style.largeViewPaddingLeft - Style.largeViewPaddingRight
                    height: parent.height
                    look: root.look
                    words: root.words
                    fuel: root.fuel
                    nowMs: tick.now
                }

                PageHeading {
                    id: sheetHeading

                    visible: sheet.index > 0
                    x: -sheets.x
                    width: parent.width - Style.largeViewPaddingLeft - Style.largeViewPaddingRight
                    words: root.words
                    count: root.fuel.stations.length
                    detail: root.words.gridSubtitle(root.fuel.fuel, root.fuel.byDistance, sheet.firstHere, Math.min(root.perPage, root.fuel.stations.length - sheet.firstHere), root.fuel.stations.length)
                }

                StationGrid {
                    objectName: "stations"
                    visible: sheet.index > 0
                    x: -sheets.x
                    y: sheetHeading.height + root.look.gridTop
                    width: parent.width - Style.largeViewPaddingLeft - Style.largeViewPaddingRight
                    height: parent.height - y
                    look: root.look
                    words: root.words
                    stations: root.fuel.stations
                    first: sheet.firstHere
                    low: root.low
                    high: root.high
                }
            }
        }

        Item {
            id: footer

            anchors.bottom: parent.bottom
            width: parent.width
            height: root.look.footerHeight

            Column {
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                // The whole width for naming the source. The buttons take their room only while shown.
                width: parent.width - (fuels.visible ? root.look.footerGap + fuels.width : 0)

                Label {
                    width: parent.width
                    elide: Text.ElideRight
                    text: root.words.where(root.context?.place?.name ?? "", root.fuel.radiusKm, root.fuel.fetchedMs)
                    textStyle: root.look.fontFooter
                    color: Style.colorTextSecondary
                }

                Credit {
                    width: parent.width
                    text: root.words.credit
                }
            }

            // Buttons of the view itself. Like all controls they are only there after a tap.
            Revealed {
                id: fuels

                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                width: choice.width
                height: choice.height
                shown: root.controls

                SegmentedControl {
                    id: choice

                    objectName: "fuelChoice"
                    options: root.fuel.fuelKeys.map(key => ({
                                "value": key,
                                "label": root.words.fuelShort(key)
                            }))
                    value: root.fuel.fuel
                    onChosen: value => {
                        if (value !== root.fuel.fuel)
                            root.settingsChangeRequested({
                                "fuel": value
                            });
                    }
                }
            }
        }
    }
}
