pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The page of one plugin, generated from the state and its description (`describe`): the head with
// the main button, what its description says about it or its state where something is missing or
// broken, where it runs, the place of the frame if the plugin uses it, what the user allows the
// plugin, and one part per setting. A plugin with a missing setting, and one that is on although
// it does not run here, can be removed at the end.
SettingsPage {
    id: root

    required property string pluginId
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property var description: host.descriptions.described(pluginId)
    readonly property Edits edits: host.edits
    readonly property bool on: plugin !== null && edits.pluginEnabled(plugin)
    readonly property bool away: plugin?.availability === "elsewhere"
    // Settings, place and permissions only where the plugin is on and runs: elsewhere it would
    // stay without data (the service keeps what was set).
    readonly property bool usable: on && !away
    readonly property string status: plugin?.status ?? ""
    // The part at fault of a plugin with the status "error" ("description", "data", "display").
    readonly property string fault: plugin?.fault ?? ""
    readonly property bool troubled: status === "error" || (on && status === "setup")
    readonly property var place: host.serviceState.context.place ?? null
    // What stands below the head: the state if something is wrong, otherwise the summary.
    readonly property string note: {
        if (status === "error")
            return Texts.pluginFaults[fault === "display" ? plugin.display_failure : fault] ?? Texts.widgetFaultyHint;
        if (troubled)
            return plugin.message ?? Texts.pluginNeedsSetup(title);
        if (description === null)
            return host.descriptions.problem(pluginId) === "" ? "" : Texts.widgetNotDescribed;
        return host.localized(description.summary);
    }
    // The settings change rarely. The rows are built anew only when they do.
    readonly property StableList specs: StableList {
        source: root.usable && root.description !== null ? root.description.settings : []
    }

    // What the user can allow the plugin, in the order of the page. The state lists those it names.
    readonly property list<string> permissionOrder: ["photos", "current_photo", "attention", "slideshow"]
    readonly property StableList permissions: StableList {
        source: root.usable ? root.permissionOrder.filter(name => name in (root.plugin.allow ?? {})) : []
    }

    // Set up, but the settings could not be had: their sentence stands below the head.
    readonly property bool undescribed: on && status === "setup" && description === null && host.descriptions.problem(pluginId) !== ""

    // "Jetzt einrichten": the settings come up to the top of the page, as far as it scrolls.
    // Without the description the page asks for it once more.
    function showSettings() {
        const first = settingsList.itemAt(0);
        if (first === null) {
            host.descriptions.retry(pluginId);
            return;
        }
        const top = first.mapToItem(contentItem, 0, 0).y - Style.settingsGroupSpacing;
        contentY = Math.max(0, Math.min(contentHeight - height, top));
    }

    title: host.pluginName(plugin)

    PluginHead {
        id: head

        width: parent.width
        host: root.host
        pluginId: root.pluginId
        onSetUpRequested: root.showSettings()
    }

    ListNote {
        objectName: "note"
        width: parent.width
        text: root.note
        failed: root.troubled || root.description === null
    }

    ListNote {
        objectName: "notDescribed"
        width: parent.width
        text: root.undescribed ? Texts.widgetNotDescribed : ""
        failed: true
    }

    // A condition of its use (`notice`), read before the plugin is switched on and while it is.
    ListNote {
        objectName: "notice"
        width: parent.width
        text: root.description === null ? "" : root.host.localized(root.description.notice ?? {})
    }

    WhereItRuns {
        objectName: "whereItRuns"
        width: parent.width
        host: root.host
        plugin: root.plugin
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "framePlace"
            present: root.usable && (root.description?.uses ?? []).includes("place")
            title: Texts.framePlace
            value: root.place?.name ?? Texts.notSet
            chevron: true
            onTapped: root.host.push("SearchPage", {
                "title": Texts.framePlace
            })
        }
    }

    ListNote {
        width: parent.width
        text: root.usable && (root.description?.uses ?? []).includes("place") ? Texts.framePlaceHint : ""
    }

    ListNote {
        objectName: "allowHeading"
        width: parent.width
        heading: true
        text: root.permissions.value.length > 0 ? Texts.pluginMay : ""
    }

    ListGroup {
        width: parent.width
        gap: 0

        Repeater {
            model: root.permissions.value

            SwitchRow {
                required property string modelData

                objectName: "allow:" + modelData
                title: Texts.permissionTitles[modelData]
                subtitle: Texts.permissionHints[modelData]
                on: root.edits.pluginAllowed(root.plugin, modelData)
                onTapped: root.edits.allowPlugin(root.pluginId, modelData, !on)
            }
        }
    }

    Repeater {
        id: settingsList

        model: root.specs.value

        PluginSetting {
            required property var modelData

            width: parent.width
            host: root.host
            plugin: root.plugin
            spec: modelData
        }
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "removePlugin"
            present: root.on && (root.status === "setup" || root.away)
            title: Texts.widgetActions.remove
            titleColor: Style.colorDestructive
            onTapped: root.edits.enablePlugin(root.pluginId, false)
        }
    }
}
