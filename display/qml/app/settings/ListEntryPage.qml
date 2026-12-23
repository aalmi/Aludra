pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The page of one entry of a `list` setting of a plugin: a part per field in the form of its
// type, and for an entry that exists its place in the list and "Eintrag entfernen". The page
// works on a draft. Nothing is sent until "Sichern" (a new entry: "Hinzufügen"). Then the whole
// list goes to the service, and what it says against it stands below the fields. A list with
// `check` (own feeds) sends a new or changed entry to be checked first: the service fetches its
// address once and answers with the entry as it is stored (with the name of the feed where none
// was typed) or why it cannot be (remote/page/js/pages/list_entry.js).
SettingsPage {
    id: root

    required property string pluginId
    // The setting as `describe` lists it.
    required property var spec
    // The place of the entry in the list, from 0. -1 for an entry that is being added.
    property int index: -1
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property var entries: {
        const stored = plugin === null ? null : host.edits.pluginValue(plugin, spec.key);
        return Array.isArray(stored) ? stored : [];
    }
    property bool adding: false
    // The entry as it was when the page was entered: by this it is found again when the list
    // changes from elsewhere.
    property string original: ""
    // Field -> value as they stand on the page.
    property var draft: ({})
    // Field -> value the entry had when the page was entered. A stored secret address is only a
    // handle: it stands for the address until another one is typed.
    property var stored: ({})
    // Where the entry will stand after "Sichern", from 0.
    property int position: 0
    property string problem: ""
    property bool busy: false
    // The service fetches the address of the entry (a list with `check`).
    property bool checking: false
    // The fields are built once the draft is there. `closing` once the page has asked to be closed.
    property bool ready: false
    property bool closing: false
    readonly property alias saveButton: saveButton

    function setField(key: string, value: var) {
        draft = Object.assign({}, draft, {
            [key]: value
        });
    }

    function leave() {
        closing = true;
        host.pop();
    }

    // The list changed: the entry may stand elsewhere now, or be gone (then the page leads back).
    function follow() {
        if (adding || busy || closing || !ready)
            return;
        const found = JSON.stringify(entries[index]) === original ? index : entries.findIndex(entry => JSON.stringify(entry) === original);
        if (found < 0) {
            leave();
            return;
        }
        if (position === index)
            position = found;
        index = found;
        position = Math.min(position, entries.length - 1);
    }

    // The draft as it is sent: texts without blanks around them.
    function entry(): var {
        const cleaned = {};
        for (const field of spec.fields)
            cleaned[field.key] = typeof draft[field.key] === "string" ? draft[field.key].trim() : draft[field.key];
        return cleaned;
    }

    function save() {
        if (busy)
            return;
        busy = true;
        problem = "";
        const added = entry();
        if (spec.check !== true || JSON.stringify(added) === original) {
            store(added);
            return;
        }
        checking = true;
        host.client.send("POST", "/api/v2/plugins/" + encodeURIComponent(pluginId) + "/check", {
            "key": spec.key,
            "entry": added
        }, (problem, answer) => {
            root.checking = false;
            if (problem === null) {
                root.store(answer.entry);
                return;
            }
            root.busy = false;
            root.problem = problem;
        }, root);
    }

    // Sends the whole list with the entry at its place.
    function store(added: var) {
        // The list may have changed from elsewhere while the service fetched the address.
        if (!adding) {
            const found = entries.findIndex(entry => JSON.stringify(entry) === original);
            if (found < 0) {
                leave();
                return;
            }
            if (position === index)
                position = found;
            index = found;
        }
        const others = entries.filter((other, at) => at !== index);
        const place = adding ? others.length : position;
        host.client.post("/api/v2/plugins/" + encodeURIComponent(pluginId), {
            "settings": {
                [spec.key]: others.slice(0, place).concat([added], others.slice(place))
            }
        }, (problem, answer) => {
            root.busy = false;
            root.problem = problem ?? "";
            if (problem !== null) {
                root.follow();
                return;
            }
            if (root.adding)
                root.host.notify(Texts.entryAdded(root.host.entryTitle(root.spec, added, place + 1)));
            root.leave();
        }, root);
    }

    function remove() {
        // First, so that the page does not follow its own change.
        closing = true;
        host.edits.changePlugin(pluginId, {
            [spec.key]: entries.filter((other, at) => at !== index)
        }, true);
        host.pop();
    }

    // What a field of a new entry starts with: its default. A choice with `follows_language`
    // starts at the language of the frame where it is one of the options (an own feed).
    function startValue(field: var): var {
        const own = field.follows_language === true && (field.options ?? []).some(option => option.value === host.language);
        return own ? host.language : field.default;
    }

    function activateFirstField() {
        for (let at = 0; at < fields.count; at++) {
            const part = fields.itemAt(at) as PluginSetting;
            if (part?.form === "field") {
                part.activateField();
                return;
            }
        }
    }

    onEntriesChanged: follow()
    Component.onCompleted: {
        adding = index < 0 || index >= entries.length;
        const start = {};
        for (const field of spec.fields)
            start[field.key] = adding ? startValue(field) : entries[index][field.key];
        draft = start;
        stored = start;
        original = adding ? "" : JSON.stringify(entries[index]);
        position = adding ? entries.length : index;
        ready = true;
        // A new entry begins with typing.
        if (adding)
            Qt.callLater(activateFirstField);
    }

    Repeater {
        id: fields

        model: root.ready ? root.spec.fields : []

        PluginSetting {
            required property var modelData

            width: parent.width
            host: root.host
            plugin: root.plugin
            spec: modelData
            inPlace: true
            value: root.draft[modelData.key]
            kept: root.adding || modelData.secret !== true ? "" : root.stored[modelData.key]
            onEdited: value => root.setField(modelData.key, value)
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "position"
            present: !root.adding && root.entries.length > 1
            title: Texts.position
            tappable: false
            value: Texts.positionOf(root.position + 1, root.entries.length)
            valueColor: Style.colorTextPrimary
            valueMinWidth: Style.stepperValueMinWidth

            Stepper {
                objectName: "stepper"
                lessGlyph: Texts.glyphUp
                moreGlyph: Texts.glyphDown
                lessEnabled: root.position > 0
                moreEnabled: root.position < root.entries.length - 1
                onStepped: direction => root.position = Math.max(0, Math.min(root.entries.length - 1, root.position + direction))
            }
        }
    }

    ListNote {
        objectName: "checking"
        width: parent.width
        text: root.checking ? Texts.checkingEntry : ""
    }

    ListNote {
        objectName: "problem"
        width: parent.width
        text: root.problem
        failed: true
    }

    PageGap {}

    PrimaryButton {
        id: saveButton

        width: parent.width
        text: root.adding ? Texts.add : Texts.save
        enabled: !root.busy
        onTapped: root.save()
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "remove"
            present: !root.adding
            title: Texts.removeThisEntry
            titleColor: Style.colorDestructive
            onTapped: root.remove()
        }
    }
}
