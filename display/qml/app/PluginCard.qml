import QtQuick
import Frame

// The card of one plugin in the widget bar: the plugin's own card while it has something to
// show, otherwise the one state card of the frame (loading, set-up missing, disturbed), which
// looks the same for every plugin. Reports a tap and dims while pressed.
Item {
    id: root

    property var entry: null
    property ServiceState serviceState
    property ServiceActions actions
    property bool active: false
    // Whether a tap may open the large view.
    readonly property bool opens: slot.available && (entry?.detail ?? null) !== null
    // A card whose part did not load, or has nothing to show, is left out.
    readonly property bool shown: !slot.failed && !slot.partEmpty
    // The plugin's own card has been created.
    readonly property bool loaded: slot.loaded
    readonly property bool ownDwell: slot.ownDwell
    // The card has something that should not wait (and may say so).
    readonly property bool urgent: shown && slot.urgent
    readonly property int pages: slot.pages
    readonly property int page: slot.page
    readonly property bool pagesCircular: slot.pagesCircular
    // How far the stack has moved the pages of the card away from the one that is showing.
    property real pageOffset: 0
    // Size the card asks for along the bar, and the least it can do with.
    readonly property real wantedSize: slot.showsPart ? slot.partSize : hintSize(Style.arrangement.hintCardSize)
    readonly property real minimumSize: slot.showsPart ? slot.partMinimumSize : hintSize(Style.arrangement.hintCardMinSize)
    readonly property string stateText: {
        const message = slot.plugin?.message ?? "";
        if (message !== "")
            return message;
        if (slot.status === "setup")
            return Texts.pluginNeedsSetup(entry?.name ?? "");
        return slot.status === "error" ? Texts.pluginUnavailable(entry?.name ?? "") : Texts.pluginLoading(entry?.name ?? "");
    }
    property alias face: face

    signal dwellFinished
    signal detailRequested

    function turnPage(direction: int): bool {
        return slot.turnPage(direction);
    }

    // The size of the card with the sentence: the arrangement names it, or the sentence decides.
    function hintSize(named: real): real {
        return named > 0 ? named : hint.implicitHeight;
    }

    Item {
        id: face

        anchors.fill: parent

        PluginSlot {
            id: slot

            anchors.fill: parent
            entry: root.entry
            part: root.entry?.card ?? null
            serviceState: root.serviceState
            actions: root.actions
            active: root.active
            pageOffset: root.pageOffset
            onDwellFinished: root.dwellFinished()
            onDetailRequested: root.detailRequested()
        }

        Card {
            id: hint

            anchors.fill: parent
            visible: !slot.showsPart
            implicitHeight: hintText.height + 2 * Style.cardPaddingVertical

            Label {
                id: hintText

                x: Style.cardPaddingHorizontal
                y: Style.cardPaddingVertical
                width: parent.width - 2 * Style.cardPaddingHorizontal
                // A word longer than a narrow card is wide is broken rather than left hanging out.
                wrapMode: Text.Wrap
                text: root.stateText
                textStyle: Style.fontCardHint
                color: Style.colorTextSecondary
            }
        }
    }
}
