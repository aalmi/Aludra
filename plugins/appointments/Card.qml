pragma ComponentBehavior: Bound
import QtQuick
import Frame

// Small card of the calendar plugin: the next appointments by day, as many as fit. A line at the
// bottom says how many of today found no room and which calendar cannot be read. Without an
// appointment a sentence stands instead.
Card {
    id: root

    // What the frame hands every display part (docs/plugins.md). It sets them, never the plugin.
    property var content: null
    property var settings: ({})
    property var context: ({})
    property string status: ""
    property string message: ""
    property bool active: false
    property QtObject session: null
    property url files

    readonly property AppointmentsLook look: AppointmentsLook {}
    readonly property AppointmentsWords words: AppointmentsWords {}
    readonly property AppointmentsModel model: AppointmentsModel {
        content: root.content
        colors: root.look.colors
        now: tick.now
        status: root.status
    }
    readonly property real contentWidth: width - 2 * Style.cardPaddingHorizontal
    readonly property real contentHeight: height - 2 * Style.cardPaddingVertical
    readonly property real footHeight: look.footTop + look.fontFoot.size * look.fontFoot.lineHeight
    readonly property bool narrow: contentWidth <= look.narrowWidth
    // How many fit with nothing below them, and with the line at the bottom.
    readonly property int most: list.fitting(0, contentHeight)
    readonly property bool footed: model.silent !== null || most < model.todayCount
    readonly property int shown: footed ? list.fitting(0, contentHeight - footHeight) : most
    // What a card outside the stack would ask for. In the stack the frame decides.
    readonly property real minimumWidth: look.cardMinWidth

    implicitWidth: look.cardWidth

    Tick {
        id: tick

        period: root.look.clockStepMs
        active: root.active
    }

    AppointmentList {
        id: list

        objectName: "list"
        look: root.look
        words: root.words
        model: root.model
        metrics: root.look.rowCard
        stacked: root.narrow
        count: root.shown
        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth
        height: implicitHeight
    }

    Label {
        id: title

        visible: root.model.appointments.length === 0
        x: Style.cardPaddingHorizontal
        y: Style.cardPaddingVertical
        width: root.contentWidth
        elide: Text.ElideRight
        text: root.words.title
        textStyle: Style.fontCardLabel
        color: Style.colorTextSecondary
    }

    Label {
        visible: title.visible && root.model.silent === null
        x: Style.cardPaddingHorizontal
        anchors.top: title.bottom
        anchors.topMargin: root.look.hintTop
        width: root.contentWidth
        wrapMode: Text.Wrap
        text: root.words.empty(root.model.delivered, root.model.certain)
        textStyle: Style.fontCardHint
        color: Style.colorTextSecondary
    }

    Label {
        objectName: "foot"
        visible: root.footed
        x: Style.cardPaddingHorizontal
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Style.cardPaddingVertical
        width: root.contentWidth
        elide: Text.ElideRight
        text: root.words.foot(root.model.todayCount - root.shown, root.model.silent?.name ?? "")
        textStyle: root.look.fontFoot
        color: Style.colorTextSecondary
    }
}
