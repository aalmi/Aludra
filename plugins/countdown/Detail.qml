pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large view of the countdown plugin: every entry as a row with its name, its date (an entry
// that counts since a day also the time in years, months and days and in weeks) and how far away
// it is. Below them the round numbers that come next, each with its day. Entries that do not fit
// stand on further pages, which follow the finger sideways (`Pages`).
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

    readonly property CountdownLook look: CountdownLook {}
    readonly property CountdownWords words: CountdownWords {}
    readonly property CountdownModel model: CountdownModel {
        content: root.content
    }
    // How many entries a page holds, the page that is showing, and the position of its first entry.
    readonly property int perPage: Math.max(1, measure.shownCount)
    readonly property int pages: Math.max(1, Math.ceil(model.entries.length / perPage))
    property int chosenPage: 0
    readonly property int page: Math.min(chosenPage, pages - 1)
    readonly property int first: page * perPage

    function turnPage(direction: int): bool {
        const next = page + direction;
        if (next < 0 || next >= pages)
            return false;
        chosenPage = next;
        return true;
    }

    // What the pages show, as text: it changes with another day or other entries, not with every
    // fetch (the service fetches every hour and hands the same entries anew).
    readonly property string shownEntries: JSON.stringify([model.todayMs, model.entries])

    // Another day or other entries begin with the first page again: what is due stands there.
    onShownEntriesChanged: chosenPage = 0

    component EntryRow: CountdownRow {
        required property var modelData

        metrics: root.look.rowLarge
        title: modelData.name
        line: root.words.joined([root.words.entryLine(modelData), modelData.span === null ? "" : root.words.span(modelData.span)])
        longLine: modelData.span === null ? "" : root.words.joined([line, root.words.weeks(modelData.span)])
        value: root.words.distance(modelData)
    }

    Item {
        anchors.fill: parent
        anchors.topMargin: Style.largeViewPaddingTop
        anchors.rightMargin: Style.largeViewPaddingRight
        anchors.bottomMargin: Style.largeViewPaddingBottom
        anchors.leftMargin: Style.largeViewPaddingLeft

        Column {
            id: header

            width: parent.width

            Label {
                text: root.words.title
                textStyle: Style.fontLargeTitle
            }

            Label {
                width: parent.width
                elide: Text.ElideRight
                text: root.words.joined([root.words.longDate(root.model.todayMs), root.words.shownRange(root.first, Math.min(root.perPage, root.model.entries.length - root.first), root.model.entries.length)])
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        // Not to be seen (opacity 0, which draws nothing): finds out how many entries fit on a page.
        RowList {
            id: measure

            // Hidden rows would not be laid out like shown ones (a Column leaves them out).
            opacity: 0
            enabled: false
            anchors.top: entries.top
            anchors.bottom: entries.bottom
            width: parent.width
            minimum: 1

            Repeater {
                model: root.model.entries.slice(0, root.look.rowsMost)

                EntryRow {}
            }
        }

        // Reaches to the edges of the view, so that the pages leave through them.
        Pages {
            id: entries

            anchors.top: header.bottom
            anchors.topMargin: root.look.listTop
            anchors.bottom: coming.top
            x: -Style.largeViewPaddingLeft
            width: parent.width + Style.largeViewPaddingLeft + Style.largeViewPaddingRight
            count: root.pages
            current: root.page
            offset: root.pageOffset

            delegate: Item {
                id: entryPage

                required property int index

                RowList {
                    objectName: "entries"
                    x: Style.largeViewPaddingLeft
                    width: parent.width - Style.largeViewPaddingLeft - Style.largeViewPaddingRight
                    height: parent.height
                    // No row of the next page, even where one more would fit.
                    limit: root.perPage
                    minimum: 1

                    Repeater {
                        model: root.model.entries.slice(entryPage.index * root.perPage, entryPage.index * root.perPage + root.look.rowsMost)

                        EntryRow {}
                    }
                }
            }
        }

        Column {
            id: coming

            anchors.bottom: parent.bottom
            width: parent.width
            visible: root.model.marks.length > 0
            height: visible ? implicitHeight : 0
            topPadding: root.look.marksTop

            Label {
                width: parent.width
                elide: Text.ElideRight
                bottomPadding: root.look.marksTitleBottom
                text: root.words.marksTitle
                textStyle: root.look.fontSection
                color: Style.colorTextSecondary
            }

            RowList {
                width: parent.width
                natural: true
                height: implicitHeight

                Repeater {
                    model: root.model.marks.slice(0, root.look.marksMost)

                    CountdownRow {
                        required property var modelData

                        metrics: root.look.rowMark
                        quietValue: true
                        title: root.words.mark(modelData)
                        value: root.words.joined([root.words.date(modelData.dateMs, true), root.words.ahead(modelData.inDays)])
                    }
                }
            }
        }
    }
}
