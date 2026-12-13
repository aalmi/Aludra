import QtQuick
import Frame

// Section "Allgemein": what the device says about itself, date and time, the country, the
// diagnosis report, restarting and switching off.
SettingsPage {
    id: root

    readonly property var device: host.device
    readonly property var battery: device.battery ?? null
    readonly property var lastStart: device.last_start ?? null
    readonly property string languageName: (host.serviceState.language?.available ?? []).find(entry => entry.code === host.language)?.name ?? host.language
    // The report was asked for from this page. Only then its result is told here.
    property bool reportAsked: false
    readonly property bool reportRunning: running()
    property bool reportSending: false
    // The service has taken the request, but the state shown is older still (the ticket of the
    // one that knows of it, ServiceState.refresh): `device.diagnosis` tells of the report before.
    property int reportKnownFrom: 0
    readonly property bool reportUnknown: host.serviceState.shownTicket < reportKnownFrom
    property string reportProblem: ""
    readonly property string reportNote: {
        if (reportProblem !== "")
            return reportProblem;
        if (!reportAsked)
            return Texts.diagnosisHint;
        if (running())
            return Texts.diagnosisRunning;
        return device.diagnosis === "written" ? Texts.diagnosisWritten : Texts.diagnosisFailed;
    }

    // Read by each binding itself: none of them then sees an older answer of another.
    function running(): bool {
        return reportAsked && (reportSending || reportUnknown || device.diagnosis === "running");
    }

    function writeReport() {
        reportProblem = "";
        reportSending = true;
        reportAsked = true;
        host.client.post("/api/v2/device", {
            "action": "diagnosis"
        }, (problem, answer) => {
            root.reportProblem = problem ?? "";
            if (problem === null)
                root.reportKnownFrom = root.host.serviceState.refresh();
            root.reportSending = false;
        }, root);
    }

    // Asks first. After "yes" the box only says what the device is doing.
    function leave(action: string, question: var, announcement: string) {
        host.ask(question, () => {
            root.host.client.post("/api/v2/device", {
                "action": action
            }, (problem, answer) => {
                if (problem !== null) {
                    root.host.notify(problem);
                } else {
                    root.host.announcementRequested(announcement);
                    root.host.serviceState.leaving = true;
                }
            }, root);
        });
    }

    title: Texts.sectionGeneral

    Tick {
        id: clock

        period: 60000
        active: root.visible
    }

    ListGroup {
        width: parent.width

        ListRow {
            title: Texts.addressInWifi
            value: root.host.address !== "" ? Texts.address(root.host.address) : Texts.notConnected
            tappable: false
        }

        ListRow {
            objectName: "battery"
            present: root.battery !== null
            title: Texts.battery
            value: root.battery === null ? "" : Texts.percent(root.battery.percent, root.battery.charging)
            tappable: false
        }

        ListRow {
            title: Texts.freeSpace
            value: Texts.storage(root.device.storage?.free_mb ?? 0)
            tappable: false
        }

        ListRow {
            objectName: "software"
            present: (root.device.software ?? "") !== ""
            title: Texts.softwareVersion
            value: Texts.softwareDate(root.device.software ?? "")
            tappable: false
        }

        ListRow {
            objectName: "lastStart"
            present: root.lastStart !== null
            title: Texts.lastStart
            subtitle: root.lastStart === null ? "" : Texts.previousEnd(root.lastStart.previous_end)
            value: root.lastStart === null ? "" : Texts.dateAndClock(root.lastStart.at * 1000)
            tappable: false
        }
    }

    ListNote {
        width: parent.width
        text: Texts.addressHint
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "language"
            title: Texts.languageTitle
            value: root.languageName
            chevron: true
            onTapped: root.host.push("LanguagePage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "softwareUpdate"
            title: Texts.softwareUpdate
            value: Texts.updateRowValue(root.device.update ?? null)
            chevron: true
            onTapped: root.host.push("UpdatePage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "pairedDevices"
            title: Texts.pairedDevices
            value: Texts.plainNumber((root.host.serviceState.pairing.devices ?? []).length)
            chevron: true
            onTapped: root.host.push("PairedDevicesPage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "dateTime"
            title: Texts.dateAndTime
            subtitle: root.device.clock_synchronised === true ? Texts.clockAutomatic : ""
            value: Texts.dateAndClock(clock.now)
            chevron: true
            onTapped: root.host.push("DateTimePage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "country"
            title: Texts.countryTitle
            value: root.host.serviceState.context.country_name ?? root.host.country
            chevron: true
            onTapped: root.host.push("CountryPage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "diagnosis"
            title: Texts.writeDiagnosis
            titleColor: Style.colorAccent
            enabled: !root.reportRunning
            onTapped: root.writeReport()
        }
    }

    ListNote {
        objectName: "diagnosisNote"
        width: parent.width
        text: root.reportNote
        failed: root.reportProblem !== "" || (root.reportAsked && !root.running() && root.device.diagnosis !== "written")
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "about"
            title: Texts.about
            chevron: true
            onTapped: root.host.push("AboutPage")
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "restart"
            title: Texts.restart
            titleColor: Style.colorAccent
            onTapped: root.leave("restart", {
                "title": Texts.restartTitle,
                "text": Texts.restartText,
                "confirm": Texts.restart
            }, Texts.restarting)
        }

        ListRow {
            objectName: "shutdown"
            title: Texts.shutdownConfirm
            titleColor: Style.colorDestructive
            onTapped: root.leave("shutdown", {
                "title": Texts.shutdownQuestion,
                "text": Texts.shutdownHint,
                "confirm": Texts.shutdownConfirm
            }, Texts.shuttingDown)
        }
    }
}
