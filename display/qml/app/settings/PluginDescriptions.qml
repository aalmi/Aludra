import QtQuick
import ".."

// The descriptions of the plugins (`GET /api/v2/plugins/<id>/describe`), from which the settings
// pages of the plugins are generated. Asked for while `active` (the settings are open), once per
// plugin, version and status (a description can depend on what the plugin has fetched). A plugin
// whose description cannot be had is listed with the reason.
Item {
    id: root

    property ServiceState serviceState
    property SettingsClient client
    property bool active: false
    // id -> description as the service sends it, or {"problem": sentence}.
    property var byId: ({})
    // id -> what was asked for, so that nothing is asked twice.
    property var asked: ({})

    function described(id: string): var {
        const found = byId[id];
        return found !== undefined && found.problem === undefined ? found : null;
    }

    function problem(id: string): string {
        return byId[id]?.problem ?? "";
    }

    // Asks for the description of one plugin once more ("Jetzt einrichten" without settings).
    function retry(id: string) {
        delete asked[id];
        sync();
    }

    function sync() {
        if (!active)
            return;
        for (const plugin of serviceState.plugins) {
            const wanted = plugin.version + "|" + plugin.status;
            if (asked[plugin.id] === wanted)
                continue;
            asked[plugin.id] = wanted;
            fetch(plugin.id, wanted);
        }
    }

    function fetch(id: string, wanted: string) {
        client.get("/api/v2/plugins/" + encodeURIComponent(id) + "/describe", (problem, answer) => {
            if (root.asked[id] !== wanted)
                return;
            // Asked again when the settings are opened the next time.
            if (problem !== null)
                delete root.asked[id];
            root.byId = Object.assign({}, root.byId, {
                [id]: problem === null ? answer : {
                    "problem": problem
                }
            });
        });
    }

    onActiveChanged: sync()

    Connections {
        target: root.serviceState

        function onPluginsChanged() {
            root.sync();
        }
    }
}
