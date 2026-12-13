import QtQuick
import Frame

// One row of the widget page: symbol tile, name, the sentence about the plugin, its tag and its
// pill. A tap on the row opens the page of the plugin. The pill "Hinzufügen" switches it on, the
// others open the page too. A row for another country (`away`) is dimmed but can be tapped.
ListRow {
    id: root

    required property string pluginId
    required property SettingsHost host
    required property WidgetFilter filter
    property bool away: false
    readonly property var plugin: host.serviceState.plugin(pluginId)
    readonly property string stand: plugin === null ? "" : filter.stand(plugin)

    function open() {
        host.push("PluginPage", {
            "pluginId": pluginId
        });
    }

    objectName: "plugin:" + pluginId
    present: plugin !== null && root.filter.hits[pluginId] === true
    title: host.pluginName(plugin)
    subtitle: plugin?.summary ?? ""
    tag: plugin === null ? "" : filter.tag(plugin)
    symbol: plugin?.icon?.path ?? Symbols.tileNeutral
    symbolColor: plugin?.icon?.color ?? Style.colorTileNeutral
    symbolOpacity: away ? Style.opacityMuted : 1
    titleColor: away ? Style.colorTextSecondary : Style.colorTextPrimary
    onTapped: open()

    Pill {
        objectName: "pill"
        kind: root.stand
        name: root.title
        onTapped: {
            if (root.stand === "add")
                root.host.edits.enablePlugin(root.pluginId, true);
            else
                root.open();
        }
    }
}
