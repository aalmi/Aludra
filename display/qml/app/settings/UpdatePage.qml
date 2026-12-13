import QtQuick
import Frame

// "Softwareupdate" below "Allgemein" (docs/updates.md): the
// version, what runs or waits or what came of the last look, when a new version starts, looking
// now, the automatic updates, a bundle on the card and the developer option. Everything is what
// the state says (`device.update`). A device of the old layout takes no
// updates: there the page says so and offers nothing.
SettingsPage {
    id: root

    readonly property var update: host.device.update ?? ({})
    readonly property bool installable: update.installable === true
    readonly property bool busy: (update.busy ?? null) !== null
    // The version a choice of the moment is for: the one that waits, or the one only told of.
    readonly property var offered: update.waiting ?? update.available ?? null
    readonly property bool offering: installable && offered !== null
    readonly property string when: update.waiting?.when ?? ""
    readonly property var card: update.card ?? null
    readonly property var own: update.own ?? null
    readonly property var failures: ["refused", "install_failed", "invalid_channel", "channel_expired", "failed_before"]
    // Seven taps on the version, each within a second of the one before, reveal the choice of the
    // channel (like the developer options of Android).
    readonly property int revealTaps: 7
    readonly property real revealGapMs: 1000
    property int taps: 0
    property real lastTapMs: -Infinity
    readonly property string laterEnds: (update.waiting?.later_until ?? null) === null ? "" : Texts.fullDate(update.waiting.later_until * 1000)

    function tapVersion() {
        const now = Device.elapsedMs();
        taps = now - lastTapMs > revealGapMs ? 1 : taps + 1;
        lastTapMs = now;
        if (taps < revealTaps || update.channel_shown === true)
            return;
        host.client.post("/api/v2/update", {
            "action": "show_channel"
        }, (problem, answer) => root.host.notify(problem ?? Texts.updateChannelShown), root);
    }

    function send(action: string) {
        host.client.post("/api/v2/update", {
            "action": action
        }, (problem, answer) => {
            if (problem !== null)
                root.host.notify(problem);
        }, root);
    }

    // "Jetzt" restarts the frame: asked first, then the box says what the device does.
    function installNow() {
        if (update.waiting === null || update.waiting === undefined) {
            send("now");
            return;
        }
        host.ask({
            "title": Texts.updateNowTitle,
            "text": Texts.updateNowText,
            "confirm": Texts.updateInstall
        }, () => root.host.client.post("/api/v2/update", {
                "action": "now"
            }, (problem, answer) => {
                if (problem !== null) {
                    root.host.notify(problem);
                } else {
                    root.host.announcementRequested(Texts.updateRestarting);
                    root.host.serviceState.leaving = true;
                }
            }, root));
    }

    title: Texts.softwareUpdate

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "version"
            title: Texts.updateVersionName(root.update.version)
            value: Texts.softwareDate(root.host.device.software ?? "")
            tappable: root.installable
            onTapped: root.tapVersion()
        }
    }

    ListNote {
        objectName: "summary"
        width: parent.width
        text: root.installable ? Texts.updateSummary(root.update, root.laterEnds) : Texts.updateOldLayout
        failed: root.installable && !root.busy && !root.offered && root.failures.includes(root.update.check?.result)
    }

    ListNote {
        objectName: "last"
        width: parent.width
        text: root.installable ? Texts.updateLast(root.update.last, Texts.fullDate((root.update.last?.at ?? 0) * 1000)) : ""
        failed: root.update.last?.result === "fell_back"
    }

    ListNote {
        width: parent.width
        heading: true
        text: root.offering ? Texts.updateInstall : ""
    }

    ListGroup {
        objectName: "moment"
        width: parent.width
        gap: 0

        ListRow {
            objectName: "tonight"
            present: root.offering
            title: Texts.updateTonight
            checked: root.when === "tonight"
            onTapped: root.send("tonight")
        }

        ListRow {
            objectName: "now"
            present: root.offering
            title: Texts.updateNow
            checked: root.when === "now"
            onTapped: root.installNow()
        }

        ListRow {
            objectName: "later"
            present: root.offering
            title: Texts.updateLater
            checked: root.when === "later"
            onTapped: root.send("later")
        }
    }

    ListNote {
        width: parent.width
        text: root.offering ? Texts.updateLaterHint : ""
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "look"
            present: root.installable
            title: Texts.updateLookNow
            titleColor: Style.colorAccent
            enabled: !root.busy
            onTapped: root.send("look")
        }

        ListRow {
            objectName: "lastLook"
            present: root.installable && (root.update.check?.at ?? null) !== null
            title: Texts.updateLastLook
            value: Texts.dateAndClock((root.update.check?.at ?? 0) * 1000)
            tappable: false
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "automatic"
            present: root.installable
            title: Texts.updateAutomatic
            value: Texts.updateModes[root.update.automatic] ?? ""
            chevron: true
            onTapped: root.host.push("UpdateChoicePage", {
                "key": "automatic"
            })
        }

        // Hidden at first: once revealed on the frame, with the beta channel and with the
        // developer option (`channel_shown`, kept by the service for the phone page too).
        ListRow {
            objectName: "channel"
            present: root.installable && root.update.channel_shown === true
            title: Texts.updateChannel
            value: Texts.updateChannels[root.update.channel] ?? ""
            chevron: true
            onTapped: root.host.push("UpdateChoicePage", {
                "key": "channel"
            })
        }
    }

    ListNote {
        width: parent.width
        text: root.installable ? Texts.updateAutomaticHint : ""
    }

    UpdateExtras {
        width: parent.width
        page: root
    }
}
