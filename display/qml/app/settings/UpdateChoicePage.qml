pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Automatische Updates" or "Kanal" below "Softwareupdate": the options with a check mark. A tap
// is sent at once (`POST /api/v2/update/settings`), and the check mark follows the state.
SettingsPage {
    id: root

    // "automatic" or "channel"
    required property string key
    readonly property var options: key === "automatic" ? Texts.updateModes : Texts.updateChannels
    readonly property string chosen: (host.device.update ?? {})[key] ?? ""

    function choose(value: string) {
        host.client.post("/api/v2/update/settings", {
            [key]: value
        }, (problem, answer) => {
            if (problem !== null)
                root.host.notify(problem);
        }, root);
    }

    title: key === "automatic" ? Texts.updateAutomatic : Texts.updateChannel

    ListGroup {
        width: parent.width

        Repeater {
            model: Object.keys(root.options)

            ListRow {
                required property string modelData

                objectName: "option:" + modelData
                title: root.options[modelData]
                checked: modelData === root.chosen
                onTapped: root.choose(modelData)
            }
        }
    }

    ListNote {
        width: parent.width
        text: root.key === "automatic" ? Texts.updateAutomaticHint : ""
    }
}
