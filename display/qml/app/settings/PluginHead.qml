import QtQuick
import Frame

// The head of the page of a plugin: its large tile, its name and group, and the main button
// ("Hinzufügen", "Entfernen" or "Jetzt einrichten"). A plugin that does not run here gets a
// resting surface that says why instead of a button, also when it is still on: the page then
// offers "Entfernen" at its end (as on the phone).
Column {
    id: root

    required property SettingsHost host
    required property string pluginId
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property bool on: plugin !== null && host.edits.pluginEnabled(plugin)
    readonly property bool away: plugin?.availability === "elsewhere"
    // "add", "remove", "setUp", or "" for the resting surface.
    readonly property string action: {
        if (away)
            return "";
        if (on)
            return plugin.status === "setup" ? "setUp" : "remove";
        return "add";
    }
    readonly property string country: host.serviceState.context.country_name ?? host.country

    // "Jetzt einrichten": the page brings its settings into sight.
    signal setUpRequested

    spacing: Style.settingsGroupSpacing
    topPadding: Style.pluginHeadTop

    Row {
        width: parent.width
        spacing: Style.pluginHeadGap

        SymbolTile {
            objectName: "headTile"
            size: Style.pluginHeadTileSize
            iconSize: Style.pluginHeadIconSize
            radius: Style.radiusPluginHeadTile
            path: root.plugin?.icon?.path ?? Symbols.tileNeutral
            color: root.plugin?.icon?.color ?? Style.colorTileNeutral
            opacity: root.away ? Style.opacityMuted : 1
        }

        Column {
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - Style.pluginHeadTileSize - Style.pluginHeadGap
            spacing: Style.pluginHeadTextGap

            Label {
                objectName: "headName"
                width: parent.width
                text: root.host.pluginName(root.plugin)
                textStyle: Style.fontPluginHeadName
                tabularDigits: false
                wrapMode: Text.Wrap
            }

            Label {
                objectName: "headCategory"
                width: parent.width
                text: Texts.widgetCategories[root.plugin?.category] ?? Texts.widgetCategories.other
                textStyle: Style.fontSettingsSecondary
                tabularDigits: false
                color: Style.colorTextSecondary
            }
        }
    }

    PrimaryButton {
        objectName: "mainButton"
        width: parent.width
        visible: root.action !== ""
        text: root.action === "" ? "" : Texts.widgetActions[root.action]
        fill: root.action === "remove" ? Style.colorButtonFill : Style.colorAccent
        textColor: root.action === "remove" ? Style.colorDestructive : Style.colorOnAccent
        // A description that is not valid cannot be switched on. Off it can always go.
        enabled: root.action !== "add" || root.plugin?.fault !== "description"
        onTapped: {
            if (root.action === "setUp")
                root.setUpRequested();
            else
                root.host.edits.enablePlugin(root.pluginId, root.action === "add");
        }
    }

    PrimaryButton {
        objectName: "resting"
        width: parent.width
        visible: root.action === ""
        tappable: false
        text: root.plugin?.coverage?.misfit === "area" ? Texts.widgetOutsideArea : Texts.widgetNotAvailableIn(root.country)
        fill: Style.colorCardBackground
        textColor: Style.colorTextSecondary
    }
}
