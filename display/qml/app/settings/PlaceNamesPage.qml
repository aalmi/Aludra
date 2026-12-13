import QtQuick
import Frame

// "Ortsnamen", below "Diashow": whether the frame looks up the name of the place a photo was
// taken at, and at which service. The terms of the public service ask that an application can
// leave it, and for the name of its source (docs/data-sources.md).
SettingsPage {
    id: root

    readonly property var stored: host.serviceState.slideshow.place_names ?? ({})
    readonly property bool lookedUp: host.edits.coreValue("place_names", stored.enabled ?? true) === true
    readonly property string service: stored.service ?? ""

    title: Texts.placeNames

    ListGroup {
        width: parent.width

        SwitchRow {
            objectName: "lookUp"
            title: Texts.placeNamesLookUp
            on: root.lookedUp
            onTapped: root.host.edits.change({
                "place_names": !root.lookedUp
            })
        }
    }

    ListNote {
        width: parent.width
        text: Texts.placeNamesHint
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "service"
            present: root.lookedUp
            title: Texts.placeService
            value: Texts.placeServiceName(root.service)
            chevron: true
            onTapped: root.host.push("TextEntryPage", {
                "title": Texts.placeService,
                "coreStored": root.service,
                "spec": {
                    "key": "place_names_service",
                    "type": "text",
                    "hint": {
                        "de": Texts.placeServiceEntryHint
                    }
                }
            })
        }
    }

    ListNote {
        objectName: "serviceHint"
        width: parent.width
        text: root.lookedUp ? Texts.placeServiceHint : ""
    }

    ListNote {
        objectName: "credit"
        width: parent.width
        text: Texts.placeNamesCredit
    }
}
