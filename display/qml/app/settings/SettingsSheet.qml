import QtQuick
import Frame
import ".."

// The settings: a sheet over the whole picture. Wide (landscape):
// the list of the sections as a sidebar and the chosen section next to it. Narrow (portrait):
// first the list, then the section. Which of the two is decided here, from the shape of the
// sheet itself. The keyboard stands at the bottom and makes everything above it lower.
Item {
    id: root

    property ServiceState serviceState
    // Set by the owner: whether the sheet is wanted. It moves in and out by itself.
    property bool shown: false
    readonly property bool narrow: height > width
    // True while the sheet hides everything behind it. A sheet that is moving out hides nothing.
    readonly property bool covering: shown && !opening.running
    // Name of the section that is showing. "" = the list of the sections (narrow layout).
    property string section: ""
    property string lastSection: "photos"
    readonly property real usableHeight: height - (keyboard.shown ? keyboard.height : 0)
    readonly property alias host: host
    readonly property alias sections: sections
    readonly property alias stack: stack
    readonly property alias keyboard: keyboard
    readonly property alias dialog: dialog
    readonly property alias notice: notice
    readonly property alias header: header
    readonly property alias detail: detail
    // How far list and section are shifted while they move in (narrow layout).
    readonly property real listOffset: listShift.x
    readonly property real detailOffset: detailShift.x

    // When the service was last asked to keep the screen on (Device.elapsedMs()).
    property double keptAwakeAt: -Infinity
    // How often at most the service is asked to keep the screen on.
    property int keepAwakeEvery: Style.nightWakeRepeat

    signal closeRequested

    // Whoever changes settings during the night rest shall not end up in the dark: every touch
    // keeps the screen on for another while. Outside the night rest the service ignores it.
    function keepAwake() {
        const now = Device.elapsedMs();
        if (now - keptAwakeAt < keepAwakeEvery)
            return;
        keptAwakeAt = now;
        // The user asked for nothing, so there is nothing to tell. A failure is in the log.
        host.client.post("/api/v2/device", {
            "action": "wake"
        }, (problem, answer) => {});
    }

    // `direction` as PageStack.reset().
    function select(name: string, direction: int) {
        const entry = sections.section(name);
        if (entry === null)
            return;
        InputFocus.field = null;
        section = name;
        lastSection = name;
        stack.reset(entry.page, {}, direction);
    }

    function choose(name: string) {
        if (!narrow) {
            select(name, 0);
            return;
        }
        // The whole section moves in, header and all.
        select(name, 2);
        moveIn(detail, detailShift, Style.settingsPageOffset);
    }

    // Narrow layout: `part` (the list or the section) moves in as a whole from `offset` (the other
    // way in a layout from right to left). Both share one movement: one still running for the
    // other part is brought to its end first, or that part would stay where it stood, shifted and
    // half transparent.
    function moveIn(part: Item, shift: Translate, offset: real) {
        slide.complete();
        appear.complete();
        slide.target = shift;
        slide.from = LayoutMirroring.enabled ? -offset : offset;
        slide.restart();
        appear.target = part;
        appear.restart();
    }

    function back() {
        if (stack.depth > 1) {
            stack.pop();
            return;
        }
        if (!narrow)
            return;
        InputFocus.field = null;
        section = "";
        stack.clear();
        moveIn(sections, listShift, -Style.settingsPageOffset);
    }

    function begin() {
        closing.stop();
        visible = true;
        if (narrow) {
            section = "";
            stack.clear();
        } else {
            select(lastSection, 2);
        }
        opening.restart();
    }

    function end() {
        opening.stop();
        InputFocus.field = null;
        dialog.close();
        closing.restart();
    }

    visible: false
    onShownChanged: shown ? begin() : end()
    // The picture was turned while the sheet is open: the wide layout always shows a section.
    onNarrowChanged: {
        if (shown && !narrow && section === "")
            select(lastSection, 2);
    }

    transform: Translate {
        id: rise
    }

    Connections {
        target: Device
        enabled: root.shown && root.serviceState.device.night_rest?.enabled === true

        function onTouched() {
            root.keepAwake();
        }
    }

    ParallelAnimation {
        id: opening

        NumberAnimation {
            target: root
            property: "opacity"
            from: 0
            to: 1
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }

        NumberAnimation {
            target: rise
            property: "y"
            from: Style.settingsOpenOffset
            to: 0
            duration: Style.durationCalm
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Style.easingSpring
        }
    }

    SequentialAnimation {
        id: closing

        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                to: 0
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }

            NumberAnimation {
                target: rise
                property: "y"
                to: Style.settingsCloseOffset
                duration: Style.durationShort
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Style.easingSpring
            }
        }

        ScriptAction {
            script: {
                root.visible = false;
                root.stack.clear();
            }
        }
    }

    // Narrow layout: list and section move as a whole when one replaces the other.
    NumberAnimation {
        id: slide

        property: "x"
        to: 0
        duration: Style.durationCalm
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }

    NumberAnimation {
        id: appear

        property: "opacity"
        from: 0
        to: 1
        duration: Style.durationCalm
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }

    SettingsHost {
        id: host

        serviceState: root.serviceState
        narrow: root.narrow
        active: root.shown
        onPushRequested: (page, properties) => stack.push(page, properties)
        onPopRequested: root.back()
        onSectionRequested: name => root.choose(name)
        onNoticeRequested: message => notice.show(message)
        onQuestionRequested: (question, action) => dialog.ask(question, action)
        onAnnouncementRequested: title => dialog.announce(title)
    }

    Rectangle {
        anchors.fill: parent
        color: Style.colorBackground

        // Nothing behind the sheet is touched through it.
        MouseArea {
            anchors.fill: parent
        }
    }

    SectionList {
        id: sections

        anchors.left: parent.left
        width: root.narrow ? root.width : Style.settingsSidebarWidth
        height: root.usableHeight
        visible: !root.narrow || root.section === ""
        host: host
        current: root.section
        onChosen: name => root.choose(name)
        onCloseRequested: root.closeRequested()
        transform: Translate {
            id: listShift
        }
    }

    Rectangle {
        anchors.left: parent.left
        anchors.leftMargin: Style.settingsSidebarWidth
        width: Style.hairline
        height: root.usableHeight
        visible: !root.narrow
        color: Style.colorSidebarLine
    }

    Item {
        id: detail

        anchors.left: parent.left
        anchors.leftMargin: root.narrow ? 0 : Style.settingsSidebarWidth + Style.hairline
        width: root.width - anchors.leftMargin
        height: root.usableHeight
        visible: root.section !== ""
        transform: Translate {
            id: detailShift
        }

        SettingsHeader {
            id: header

            width: parent.width
            title: stack.current?.title ?? ""
            // Wide: only pages below a section lead back. Narrow: every page does.
            backTitle: stack.depth > 1 ? stack.previous?.title ?? "" : root.narrow ? Texts.settings : ""
            onBackRequested: root.back()
            onCloseRequested: root.closeRequested()
        }

        PageStack {
            id: stack

            anchors.top: header.bottom
            anchors.bottom: parent.bottom
            width: parent.width
            host: host
        }
    }

    Keyboard {
        id: keyboard

        anchors.bottom: parent.bottom
        width: parent.width
    }

    Notice {
        id: notice

        anchors.fill: parent
    }

    SheetDialog {
        id: dialog

        anchors.fill: parent
    }
}
