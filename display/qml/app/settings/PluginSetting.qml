pragma ComponentBehavior: Bound
import QtQuick
import Frame

// One setting of a plugin as its description declares it (docs/plugins.md),
// shown in the form that fits its type:
//   switch                    a row with a switch
//   number                    a row with the number and a stepper
//   choice                    two options: a row with both next to each other. Up to eight: a
//                             list with a check mark. More: a row that leads to such a list
//   text, secret              a row that leads to a page with a field
//   url (only a field)        a field for a web address, in place
//   place, search (one hit)   a row that leads to a search page
//   search (several hits)     the chosen entries, each with "Entfernen", and "Hinzufügen"
//   date                      a row that leads to a page with the day part by part
//   list                      a row per entry that leads to the page of the entry, and "Hinzufügen"
// The fields of a list entry are settings as well (ListEntryPage). There a part works `inPlace`:
// its value is the one of the entry, a change is only reported, and text and day are set on the
// spot (a field in the row, the day part by part) instead of on a page of their own.
Column {
    id: root

    required property SettingsHost host
    // The plugin as the state lists it, and the setting as `describe` lists it.
    required property var plugin
    required property var spec
    readonly property Edits edits: host.edits
    readonly property string key: spec.key
    readonly property string label: host.localized(spec.label)
    property bool inPlace: false
    // The handle of a stored secret address (`secret`). It never comes back itself: the field stays
    // empty and says so, and left empty it keeps the stored one.
    property string kept: ""
    property var value: edits.pluginValue(plugin, key)
    readonly property var options: (spec.options ?? []).map(option => ({
                "value": option.value,
                "label": root.host.localized(option.label)
            }))
    readonly property int segmentLimit: 2
    // An address of a feed may be longer than a text (ADDRESS_MAX, service/frame_service/plugins/addresses.py).
    readonly property int urlLimit: 500
    readonly property int listLimit: 8
    readonly property string form: {
        if (spec.type === "switch" || spec.type === "number")
            return spec.type;
        if (spec.type === "choice")
            return options.length <= segmentLimit ? "segment" : options.length <= listLimit || inPlace ? "list" : "link";
        if (spec.type === "list")
            return "records";
        if (inPlace && ["text", "url", "date"].includes(spec.type))
            return spec.type === "date" ? "day" : "field";
        return spec.type === "search" && spec.max !== null ? "entries" : "link";
    }
    // The forms that stand under their name as a heading instead of carrying it in a row.
    readonly property bool headed: ["list", "entries", "records", "day"].includes(form)
    readonly property StableList entries: StableList {
        source: root.form === "entries" && Array.isArray(root.value) ? root.value : []
    }
    readonly property StableList records: StableList {
        source: root.form === "records" && Array.isArray(root.value) ? root.value : []
    }
    readonly property string page: ({
            "choice": "ChoicePage",
            "text": "TextEntryPage",
            "secret": "TextEntryPage",
            "place": "SearchPage",
            "search": "SearchPage",
            "date": "DatePage"
        })[spec.type] ?? ""
    // What stands at the end of a row that leads to another page.
    readonly property string linkValue: {
        if (spec.type === "secret")
            return value === true ? Texts.stored : Texts.missing;
        if (spec.type === "choice")
            return options.find(option => option.value === root.value)?.label ?? "";
        if (spec.type === "place")
            return value?.name ?? Texts.notSet;
        if (spec.type === "search")
            return value?.label || value?.value || Texts.notChosen;
        if (spec.type === "date")
            return Texts.dateText(value) || Texts.notSet;
        if (typeof value === "number")
            return Number.isInteger(value) ? Texts.plainNumber(value) : Texts.number(value, 1);
        return value === "" || value === undefined ? Texts.notSet : String(value);
    }

    // The value was changed in a part that works `inPlace`.
    signal edited(value: var)

    function set(value: var) {
        if (inPlace)
            edited(value);
        else
            edits.changePlugin(plugin.id, {
                [key]: value
            });
    }

    function step(direction: int) {
        const next = Math.max(spec.min ?? -Infinity, Math.min(spec.max ?? Infinity, value + direction));
        if (next !== value)
            set(next);
    }

    function open() {
        host.push(page, {
            "pluginId": plugin.id,
            "spec": spec,
            "title": label
        });
    }

    // The page of one entry of a list. -1 adds one.
    function openEntry(index: int) {
        host.push("ListEntryPage", {
            "pluginId": plugin.id,
            "spec": spec,
            "index": index,
            "title": index < 0 ? Texts.newEntry : host.entryTitle(spec, value[index], index + 1)
        });
    }

    // Brings the keyboard to the field of a text that is typed in place.
    function activateField() {
        (typed.item as FieldRow)?.field.activate();
    }

    objectName: "setting:" + key
    Component.onCompleted: {
        // A day that is set in place always shows one: a day never set starts at today.
        if (form === "day" && Texts.dateParts(value) === null)
            set(Texts.dateValue(day.dayFrom("", spec.year !== false)));
    }

    ListNote {
        objectName: "heading"
        width: parent.width
        heading: true
        text: root.headed ? root.label : ""
    }

    ListGroup {
        width: parent.width
        gap: root.headed ? 0 : Style.settingsGroupSpacing

        Loader {
            id: typed

            active: root.form === "field"
            sourceComponent: FieldRow {
                objectName: "field"
                field.placeholder: root.kept === "" ? root.label : Texts.stored
                field.maximumLength: root.spec.type === "url" ? root.urlLimit : 200
                field.address: root.spec.type === "url"
                field.onEdited: root.set(field.text.trim() === "" && root.kept !== "" ? root.kept : field.text)
                Component.onCompleted: field.text = typeof root.value === "string" && root.value !== root.kept ? root.value : ""
            }
        }

        ListRow {
            objectName: "row"
            present: !root.headed && root.form !== "field"
            title: root.label
            value: root.form === "link" ? root.linkValue : root.form === "number" ? Texts.number(root.value ?? 0, 0) : ""
            valueColor: root.form === "number" ? Style.colorTextPrimary : Style.colorTextSecondary
            valueMinWidth: root.form === "number" ? Style.stepperValueMinWidth : 0
            chevron: root.form === "link"
            tappable: root.form === "link" || root.form === "switch"
            onTapped: root.form === "switch" ? root.set(root.value !== true) : root.open()

            Toggle {
                visible: root.form === "switch"
                checked: root.value === true
            }

            Stepper {
                objectName: "stepper"
                visible: root.form === "number"
                onStepped: direction => root.step(direction)
            }

            SegmentedControl {
                objectName: "segments"
                visible: root.form === "segment"
                options: root.form === "segment" ? root.options : []
                value: root.value
                onChosen: value => root.set(value)
            }
        }

        Repeater {
            model: root.form === "list" ? root.options : []

            ListRow {
                required property var modelData

                objectName: "option:" + modelData.value
                title: modelData.label
                checked: modelData.value === root.value
                onTapped: root.set(modelData.value)
            }
        }

        Repeater {
            model: root.entries.value

            ListRow {
                id: entry

                required property var modelData

                objectName: "entry:" + modelData.value
                // The label names the hit. The value is an id, shown only where it says something.
                title: modelData.label || modelData.value
                subtitle: root.spec.show_value === true ? modelData.value : ""
                tappable: false

                TextButton {
                    objectName: "remove"
                    text: Texts.remove
                    textStyle: Style.fontSettingsRemove
                    color: Style.colorDestructive
                    padding: 0
                    onTapped: root.set(root.value.filter(hit => hit.value !== entry.modelData.value))
                }
            }
        }

        Repeater {
            model: root.records.value

            ListRow {
                required property var modelData
                required property int index

                objectName: "item:" + index
                title: root.host.entryTitle(root.spec, modelData, index + 1)
                chevron: true
                onTapped: root.openEntry(index)
            }
        }

        ListRow {
            objectName: "add"
            present: root.form === "entries" || root.form === "records"
            enabled: root.entries.value.length + root.records.value.length < (root.spec.max ?? 0)
            title: Texts.add
            titleColor: Style.colorAccent
            onTapped: root.form === "records" ? root.openEntry(-1) : root.open()
        }
    }

    MomentRows {
        id: day

        objectName: "dayRows"
        width: parent.width
        gap: 0
        parts: root.form !== "day" ? [] : root.spec.year === false ? ["day", "month"] : ["day", "month", "year"]
        moment: root.form === "day" ? dayFrom(root.value, root.spec.year !== false) : ({})
        onStepped: next => root.set(Texts.dateValue(next))
    }

    ListNote {
        width: parent.width
        text: root.host.localized(root.spec.hint)
    }

    ListNote {
        objectName: "kept"
        width: parent.width
        text: root.kept === "" ? "" : Texts.secretStoredHint
    }

    ListNote {
        objectName: "reveals"
        width: parent.width
        text: root.spec.reveals === true ? Texts.secretRevealed : ""
    }
}
