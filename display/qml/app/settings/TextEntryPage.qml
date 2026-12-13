import QtQuick
import Frame

// The page for a `text` or `secret` setting of a plugin: a field and "Sichern". The value is
// sent when asked for, and what the service says against it stands below the field. A secret is
// never shown. The page only says whether one is stored and, if the plugin makes it visible in
// what it shows (`reveals`), that it does. A stored secret can be removed after a question
// ("Entfernen"). Without `pluginId` it is a text setting of the frame itself, whose value the
// opener hands over (`coreStored`).
SettingsPage {
    id: root

    property string pluginId: ""
    property string coreStored: ""
    // The setting as `describe` lists it.
    required property var spec
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property bool secret: spec.type === "secret"
    readonly property var stored: pluginId === "" ? coreStored : plugin?.settings[spec.key]
    property string problem: ""
    property bool busy: false
    readonly property alias field: row.field
    readonly property alias saveButton: saveButton

    function save() {
        if (busy)
            return;
        const text = field.text.trim();
        // An empty field on a secret page changes nothing: the stored value stays, as the page
        // says ("Zum Ändern einen neuen eintragen"). Sent, it would delete it.
        if (secret && text === "") {
            host.pop();
            return;
        }
        busy = true;
        problem = "";
        const value = {
            [spec.key]: text
        };
        host.client.post(pluginId === "" ? "/api/v2/settings" : "/api/v2/plugins/" + encodeURIComponent(pluginId), pluginId === "" ? value : {
            "settings": value
        }, (problem, answer) => {
            root.busy = false;
            root.problem = problem ?? "";
            if (problem !== null)
                return;
            if (root.secret)
                root.host.notify(Texts.secretStored);
            root.host.pop();
        }, root);
    }

    function askRemove() {
        host.ask({
            "title": Texts.removeSecretTitle,
            "text": Texts.removeSecretText,
            "confirm": Texts.remove
        }, () => root.remove());
    }

    // "" deletes the secret in the service. The row then says "Fehlt".
    function remove() {
        host.edits.changePlugin(pluginId, {
            [spec.key]: ""
        }, true);
        host.pop();
    }

    Component.onCompleted: {
        if (!secret && typeof stored === "string")
            field.text = stored;
        field.activate();
    }

    ListGroup {
        width: parent.width

        FieldRow {
            id: row

            field.placeholder: root.title
            field.secret: root.secret
            field.actionLabel: Texts.save
            field.onSubmitted: root.save()
        }
    }

    ListNote {
        objectName: "problem"
        width: parent.width
        text: root.problem
        failed: true
    }

    ListNote {
        width: parent.width
        text: root.secret && root.stored === true ? Texts.secretStoredHint : ""
    }

    ListNote {
        width: parent.width
        text: root.host.localized(root.spec.hint)
    }

    ListNote {
        objectName: "reveals"
        width: parent.width
        text: root.spec.reveals === true ? Texts.secretRevealed : ""
    }

    PageGap {}

    PrimaryButton {
        id: saveButton

        width: parent.width
        text: Texts.save
        enabled: !root.busy
        onTapped: root.save()
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "remove"
            present: root.secret && root.pluginId !== "" && root.stored === true
            title: Texts.remove
            titleColor: Style.colorDestructive
            onTapped: root.askRemove()
        }
    }
}
