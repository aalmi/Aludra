pragma ComponentBehavior: Bound
import QtQuick
import Frame

// "Sprache" below "Allgemein": the languages of the frame, each named in its own words, with a
// check mark on the one in use. A tap is kept at once.
// The whole frame and the page for phone and computer speak it from the next state on.
SettingsPage {
    id: root

    readonly property var languages: host.serviceState.language?.available ?? []
    readonly property string chosen: host.edits.coreValue("language", host.language)

    title: Texts.languageTitle

    ListGroup {
        width: parent.width

        Repeater {
            model: root.languages

            ListRow {
                required property var modelData

                objectName: "language:" + modelData.code
                title: modelData.name
                checked: modelData.code === root.chosen
                onTapped: root.host.edits.change({
                    "language": modelData.code
                }, true)
            }
        }
    }

    ListNote {
        width: parent.width
        text: Texts.languageHint
    }
}
