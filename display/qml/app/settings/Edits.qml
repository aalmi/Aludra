import QtQuick
import Frame
import ".."

// What the user changed and the service does not show yet. A change is visible at once (the
// controls read through `coreValue` and the like), is sent a moment later together with the
// other changes of that moment, and is forgotten when the service has answered: then its state
// says the same, or the change failed and the old value is back.
Item {
    id: root

    property ServiceState serviceState
    property SettingsClient client
    // Core settings on their way: key of `POST /api/v2/settings` -> value.
    property var core: ({})
    // Plugins on their way: id -> {enabled, settings: {key: value}, allow: {permission: bool}}
    // (each part optional).
    property var plugins: ({})
    // Number of the latest change of each target. An answer forgets only what was not changed again.
    property var stamps: ({})
    // Number of the change each target was last sent with: what is on its way is not sent again.
    property var sentStamps: ({})
    // The targets with a request on its way: target -> whether a newer change waits for its answer.
    property var onWay: ({})
    property int counter: 0

    // A change was not stored. `message` says so to the user.
    signal failed(message: string)

    function coreValue(key: string, stored: var): var {
        return core[key] ?? stored;
    }

    function pluginEnabled(plugin: var): bool {
        return plugins[plugin.id]?.enabled ?? plugin.enabled === true;
    }

    function pluginValue(plugin: var, key: string): var {
        const changed = plugins[plugin.id]?.settings ?? {};
        return key in changed ? changed[key] : plugin.settings[key];
    }

    // Whether the user lets the plugin have or do what the permission names.
    function pluginAllowed(plugin: var, name: string): bool {
        const changed = plugins[plugin.id]?.allow ?? {};
        return (name in changed ? changed : plugin.allow ?? {})[name] === true;
    }

    // Changes core settings. `now` sends without the usual pause (turning the screen, which
    // is to be seen at once).
    function change(changes: var, now = false) {
        core = Object.assign({}, core, changes);
        mark("");
        plan(now);
    }

    function enablePlugin(id: string, enabled: bool) {
        mergePlugin(id, {
            "enabled": enabled
        });
    }

    function changePlugin(id: string, settings: var, now = false) {
        mergePlugin(id, {
            "settings": Object.assign({}, plugins[id]?.settings ?? {}, settings)
        }, now);
    }

    function allowPlugin(id: string, name: string, allowed: bool) {
        mergePlugin(id, {
            "allow": Object.assign({}, plugins[id]?.allow ?? {}, {
                [name]: allowed
            })
        });
    }

    function mergePlugin(id: string, part: var, now = false) {
        plugins = Object.assign({}, plugins, {
            [id]: Object.assign({}, plugins[id] ?? {}, part)
        });
        mark(id);
        plan(now);
    }

    function mark(target: string) {
        counter += 1;
        stamps[target] = counter;
    }

    function plan(now: bool) {
        if (now) {
            delay.stop();
            flush();
        } else {
            delay.restart();
        }
    }

    function flush() {
        for (const target of ["", ...Object.keys(plugins)])
            sendOne(target);
    }

    // Sends what is changed of one target, unless exactly that is on its way already. While a
    // request of the target is on its way the change waits for its answer: the service works
    // on every request by itself, so of two on their way the later one may be carried out
    // first, and the older change would stand.
    function sendOne(target: string) {
        const body = target === "" ? core : plugins[target];
        const stamp = stamps[target];
        if (body === undefined || Object.keys(body).length === 0 || sentStamps[target] === stamp)
            return;
        if (target in onWay) {
            onWay[target] = true;
            return;
        }
        onWay[target] = false;
        sentStamps[target] = stamp;
        client.post(target === "" ? "/api/v2/settings" : "/api/v2/plugins/" + encodeURIComponent(target), body, (problem, answer) => {
            const held = root.onWay[target];
            delete root.onWay[target];
            if (root.stamps[target] === stamp)
                root.forget(target);
            if (problem !== null)
                root.failed(Texts.notSavedBecause(problem));
            if (held)
                root.sendOne(target);
        });
    }

    function forget(target: string) {
        if (target === "") {
            core = {};
            return;
        }
        const rest = Object.assign({}, plugins);
        delete rest[target];
        plugins = rest;
    }

    Timer {
        id: delay

        interval: Style.delaySaveSettings
        onTriggered: root.flush()
    }
}
