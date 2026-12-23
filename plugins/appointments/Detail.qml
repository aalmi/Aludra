pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Large view of the calendar plugin: the appointments of the next weeks by day, each with its
// time, its place and (with several calendars) the calendar it is from. What does not fit stands
// on further pages, which follow the finger sideways (`Pages`). At the bottom stands which
// calendar cannot be read or is not shown in full.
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

    readonly property AppointmentsLook look: AppointmentsLook {}
    readonly property AppointmentsWords words: AppointmentsWords {}
    readonly property AppointmentsModel model: AppointmentsModel {
        content: root.content
        colors: root.look.colors
        now: tick.now
        status: root.status
    }
    // The first appointment of every page.
    readonly property var starts: {
        const found = [0];
        for (let next = ruler.fitting(0, sheets.height); next > 0 && next < model.appointments.length; next += ruler.fitting(next, sheets.height))
            found.push(next);
        return found;
    }
    readonly property int pages: starts.length
    readonly property var notes: model.troubled.map(calendar => words.trouble(calendar)).concat(model.cut ? [words.cut(model.appointments.length)] : [])
    property int chosenPage: 0
    readonly property int page: Math.min(chosenPage, pages - 1)
    // What the pages show, as text: it changes with other appointments, not with every fetch.
    readonly property string shownAppointments: JSON.stringify([model.today, model.appointments])

    function turnPage(direction: int): bool {
        const next = page + direction;
        if (next < 0 || next >= pages)
            return false;
        chosenPage = next;
        return true;
    }

    function countOn(page: int): int {
        return (starts[page + 1] ?? model.appointments.length) - (starts[page] ?? model.appointments.length);
    }

    function subtitle(): string {
        const range = words.shownRange(starts[page], countOn(page), model.appointments.length);
        return [Texts.longDateWithYear(model.today), range].filter(part => part !== "").join(words.separator);
    }

    onShownAppointmentsChanged: chosenPage = 0

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    // Shows nothing: works out what fits on a page.
    AppointmentList {
        id: ruler

        visible: false
        look: root.look
        words: root.words
        model: root.model
        metrics: root.look.rowLarge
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
                text: root.subtitle()
                textStyle: Style.fontLargeSubtitle
                color: Style.colorTextSecondary
            }
        }

        Label {
            visible: root.model.appointments.length === 0 && root.model.silent === null
            anchors.top: header.bottom
            anchors.topMargin: root.look.listTop
            width: parent.width
            wrapMode: Text.Wrap
            text: root.words.empty(root.model.delivered, root.model.certain)
            textStyle: Style.fontLargeSubtitle
            color: Style.colorTextSecondary
        }

        // Reaches to the edges of the view, so that the pages leave through them.
        Pages {
            id: sheets

            anchors.top: header.bottom
            anchors.topMargin: root.look.listTop
            anchors.bottom: noteColumn.top
            x: -Style.largeViewPaddingLeft
            width: parent.width + Style.largeViewPaddingLeft + Style.largeViewPaddingRight
            count: root.pages
            current: root.page
            offset: root.pageOffset

            delegate: Item {
                id: sheet

                required property int index

                AppointmentList {
                    objectName: "list"
                    look: root.look
                    words: root.words
                    model: root.model
                    metrics: root.look.rowLarge
                    first: root.starts[sheet.index] ?? 0
                    count: root.countOn(sheet.index)
                    x: Style.largeViewPaddingLeft
                    width: parent.width - Style.largeViewPaddingLeft - Style.largeViewPaddingRight
                    height: implicitHeight
                }
            }
        }

        Column {
            id: noteColumn

            objectName: "notes"
            anchors.bottom: parent.bottom
            width: parent.width
            visible: root.notes.length > 0
            height: visible ? implicitHeight : 0
            topPadding: root.look.notesTop

            Repeater {
                model: root.notes

                Label {
                    required property string modelData

                    width: parent?.width ?? 0
                    wrapMode: Text.Wrap
                    text: modelData
                    textStyle: root.look.fontNote
                    color: Style.colorTextSecondary
                }
            }
        }
    }
}
