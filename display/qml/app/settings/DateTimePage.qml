pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Datum und Uhrzeit": the time zone of the frame, and setting the clock by hand, part by part
// (MomentRows). The moment to set goes on with the clock while the page is open, keeping what the
// user changed: "Übernehmen" minutes later would otherwise set the clock back to the minute the
// page was opened in.
SettingsPage {
    id: root

    // The parts of the moment that is being set. Month from 1.
    property var moment: ({})
    property string problem: ""
    property bool busy: false
    readonly property int firstYear: 2025
    readonly property int lastYear: 2099
    readonly property alias applyButton: applyButton
    readonly property string zone: host.device.time_zone ?? ""
    readonly property alias clock: clock
    // The minute of the clock the parts were last brought up to (ms since 1970).
    property double followed: 0

    // The parts of a time (ms since 1970) in the zone of the frame.
    function partsOf(time: double): var {
        const at = new Date(time);
        return {
            "hour": at.getHours(),
            "minute": at.getMinutes(),
            "day": at.getDate(),
            "month": at.getMonth() + 1,
            "year": Math.max(firstYear, Math.min(lastYear, at.getFullYear()))
        };
    }

    // The parts start at the time the clock of the frame shows now, in its zone.
    function start() {
        followed = clock.now;
        moment = partsOf(clock.now);
    }

    // The clock has gone on (or was set by the network): the moment goes on by as much.
    function follow() {
        const passed = clock.now - followed;
        followed = clock.now;
        if (passed === 0 || moment.year === undefined)
            return;
        const shown = new Date(moment.year, moment.month - 1, moment.day, moment.hour, moment.minute);
        moment = partsOf(shown.getTime() + passed);
    }

    function apply() {
        if (busy)
            return;
        busy = true;
        const two = Texts.twoDigits;
        const local = moment.year + "-" + two(moment.month) + "-" + two(moment.day) + "T" + two(moment.hour) + ":" + two(moment.minute);
        host.client.post("/api/v2/clock", {
            "local": local
        }, (problem, answer) => {
            root.busy = false;
            root.problem = problem ?? "";
            if (problem === null)
                root.host.pop();
        }, root);
    }

    title: Texts.dateAndTime
    Component.onCompleted: start()
    onZoneChanged: start() // the same moment reads differently in another zone

    Tick {
        id: clock

        period: 60000
        active: root.visible
        onNowChanged: root.follow()
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "timeZone"
            title: Texts.timeZone
            value: Texts.timeZonePlace(root.host.edits.coreValue("time_zone", root.host.device.time_zone ?? ""))
            chevron: true
            onTapped: root.host.push("TimeZonePage")
        }
    }

    MomentRows {
        width: parent.width
        parts: ["hour", "minute"]
        moment: root.moment
        onStepped: next => root.moment = next
    }

    MomentRows {
        width: parent.width
        parts: ["day", "month", "year"]
        moment: root.moment
        firstYear: root.firstYear
        lastYear: root.lastYear
        onStepped: next => root.moment = next
    }

    ListNote {
        width: parent.width
        text: root.host.wifi.connected === true ? Texts.clockHintWithWifi : Texts.clockHintWithoutWifi
    }

    ListNote {
        objectName: "problem"
        width: parent.width
        text: root.problem
        failed: true
    }

    PageGap {}

    PrimaryButton {
        id: applyButton

        width: parent.width
        text: Texts.apply
        enabled: !root.busy
        onTapped: root.apply()
    }
}
