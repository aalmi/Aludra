import QtQuick
import Frame
import Frame.Host

// The enabled plugins of the service state with their compiled display parts. Each part is
// compiled on its own and asynchronously. A plugin whose card does not compile is left out with
// one log line, and nothing else is affected. The frame never refers to a plugin by name.
// A display part that does not load, or whose JavaScript blocked the display more than once
// (ScriptWatchdog, also in a display before this one, which may have crashed over it), is switched
// off for this run and reported (`partFailed`). The service then names it in `display_failure`,
// and a plugin named so is not loaded again.
Item {
    id: root

    property ServiceState serviceState
    // Names the plugin whose JavaScript blocked the display (runFor). Null: nobody watches.
    property ScriptWatchdog watchdog: null
    // Usable plugins in the order of the user: {id, name, slot, card, detail (or null), session,
    // run, making}. Replaced only when the list changes. `run(work)` runs work of the frame that
    // runs code of the plugin (new data handed to its part), see runFor. `making(slot, large,
    // making)` says that a part of it is being created, see noteMaking.
    property var entries: []
    // True once every listed plugin has been compiled or left out.
    property bool settled: false

    // Compiled plugins by id: {id, path, card, detail, placement, session, pending}.
    property var records: ({})
    // Records of plugins that went away. The entries handed out may still point to their parts,
    // and a view may still show one while it fades out (the large view), so they are destroyed
    // only a while after the next list is out (publish, releasing).
    property var retired: []
    // Plugins switched off here and not yet named so by the service, how often the JavaScript of
    // each was aborted, and when last (Device.elapsedMs()).
    property var refused: []
    property var strikes: ({})
    property var lastStrikes: ({})
    // Whether the aborts of the displays before this one have been counted (takeEarlier).
    property bool earlierTaken: false
    readonly property int strikesToRefuse: 2
    // A strike longer ago than this is forgotten: two slow moments weeks apart (more to compute
    // than usual) do not switch off a plugin that otherwise behaves.
    property double strikeMemoryMs: 6 * 3600 * 1000
    // The parts being created in the bar and the large area: {slot, path, large}.
    property var makings: []
    // The plugin a loop is put down to that runs while its part is created. Large views first: a
    // card has been created once before under its own name (placementOf). Several of a kind:
    // nobody knows which, so none. It is a suspicion: a loop of another plugin at that very moment
    // counts against it too, if no event of that plugin set it off. Hence two within the time.
    readonly property string creating: {
        const large = makings.filter(making => making.large);
        const suspects = large.length > 0 ? large : makings;
        return suspects.length === 1 ? fileUrl(suspects[0].path) + "/" : "";
    }
    // The listed plugins that are switched on, as the service state names them.
    property var wanted: []
    property string signature: ""
    readonly property list<string> slots: ["header", "fixed", "stack"]

    // A display part does not load ("load") or blocked the display ("blocked").
    signal partFailed(string id, string reason)

    function sync() {
        // Once the service names a refused plugin itself, its word counts: switched off and on
        // again by the user, the plugin gets a new chance.
        const confirmed = serviceState.plugins.filter(plugin => plugin.display_failure).map(plugin => plugin.id);
        if (refused.some(id => confirmed.includes(id))) {
            // Only now: a display that crashes before the service knows is to leave its record.
            for (const plugin of serviceState.plugins.filter(entry => refused.includes(entry.id) && confirmed.includes(entry.id)))
                watchdog?.forget(plugin.path);
            refused = refused.filter(id => !confirmed.includes(id));
        }
        if (!earlierTaken && watchdog !== null && serviceState.plugins.length > 0) {
            earlierTaken = true;
            takeEarlier(watchdog.recorded());
        }
        const enabled = serviceState.plugins.filter(plugin => plugin.enabled === true && typeof plugin.path === "string" && !plugin.display_failure && !refused.includes(plugin.id));
        const next = JSON.stringify(enabled.map(plugin => [plugin.id, plugin.path, plugin.has_detail, plugin.slot, plugin.name]));
        if (next === signature)
            return;
        signature = next;
        settled = false;
        wanted = enabled;
        for (const id in records) {
            if (!enabled.some(plugin => plugin.id === id && plugin.path === records[id].path))
                forget(id);
        }
        for (const plugin of enabled) {
            if (records[plugin.id] === undefined)
                compile(plugin);
        }
        publish();
    }

    function forget(id: string) {
        retired.push(records[id]);
        delete records[id];
    }

    // The compiled parts belong to the catalog (not to the garbage collector) until here.
    function release() {
        for (const record of retired) {
            record.released = true;
            record.session.destroy();
            record.card?.destroy();
            record.detail?.destroy();
        }
        retired = [];
    }

    // Keeps a compiled part for its record. A part that did not compile is of no use, nor one
    // whose record was released while it was being compiled (the plugin went away meanwhile):
    // they are destroyed here, or each would stay as long as the catalog does.
    function keep(record: var, part: Component): bool {
        if (part.status === Component.Ready && !record.released)
            return true;
        part.destroy();
        return false;
    }

    // The address of a local file. A "#", "?" or blank in the path would otherwise end or change it.
    function fileUrl(path: string): string {
        return "file://" + path.split("/").map(encodeURIComponent).join("/");
    }

    function compile(plugin: var) {
        const record = {
            "id": plugin.id,
            "path": plugin.path,
            "card": null,
            "detail": null,
            "placement": "",
            "session": sessionComponent.createObject(root),
            "pending": 1,
            "released": false
        };
        records[plugin.id] = record;
        const card = load(plugin, "Card.qml");
        whenDone(card, () => {
            if (card.status !== Component.Ready) {
                console.warn("plugin " + plugin.id + ": left out (" + card.errorString().trim() + ")");
                root.partFailed(plugin.id, "load");
            }
            if (root.keep(record, card)) {
                record.card = card;
                record.placement = root.placementOf(card, plugin.path);
            }
            root.finish(record);
        });
        if (plugin.has_detail !== true)
            return;
        record.pending += 1;
        const detail = load(plugin, "Detail.qml");
        whenDone(detail, () => {
            if (detail.status !== Component.Ready)
                console.warn("plugin " + plugin.id + ": no large view (" + detail.errorString().trim() + ")");
            if (root.keep(record, detail))
                record.detail = detail;
            root.finish(record);
        });
    }

    // Starts compiling a part of a plugin. It is named "<id>/<file>" among the catalog's objects.
    function load(plugin: var, file: string): Component {
        const part = Qt.createComponent(fileUrl(plugin.path + "/" + file), Component.Asynchronous, root);
        part.objectName = plugin.id + "/" + file;
        return part;
    }

    // Runs `work` (a function). JavaScript it starts in a part of the plugin at `path` is named
    // after the plugin if the watchdog aborts it. Without this, a loop that runs when the frame
    // hands the plugin something would be named after the frame's file.
    function runFor(path: string, work: var) {
        if (watchdog === null)
            work();
        else
            watchdog.runAs(fileUrl(path) + "/", work);
    }

    // `slot` (a PluginSlot) starts creating a part of the plugin at `path`, or is done with it.
    function noteMaking(slot: Item, path: string, large: bool, making: bool) {
        const others = makings.filter(other => other.slot !== slot);
        makings = !making ? others : others.concat([
            {
                "slot": slot,
                "path": path,
                "large": large
            }
        ]);
    }

    // The JavaScript running in `file` was aborted because it blocked the display. A plugin is
    // switched off the second time within `strikeMemoryMs`: once may be a slow moment of the device.
    function noteInterrupted(file: string) {
        const id = Object.keys(records).find(key => lies(file, records[key].path));
        if (id === undefined || !strike(id, Device.elapsedMs()))
            return;
        signature = "";
        sync();
    }

    // Counts what the watchdog wrote down before this display started ({file, agoMs}, oldest
    // first): an abort can crash the display, and the plugin at fault must not do that for ever.
    function takeEarlier(aborts: var) {
        for (const abort of aborts) {
            const plugin = serviceState.plugins.find(entry => typeof entry.path === "string" && lies(abort.file, entry.path));
            if (plugin === undefined)
                continue;
            // Switched off by the user or already named by the service: it starts afresh.
            if (plugin.enabled !== true || plugin.display_failure)
                watchdog.forget(plugin.path);
            else if (!refused.includes(plugin.id))
                strike(plugin.id, Device.elapsedMs() - abort.agoMs);
        }
    }

    function lies(file: string, directory: string): bool {
        return decodeURIComponent(file.replace(/^file:\/\//, "")).startsWith(directory + "/");
    }

    // Counts one abort at `at` (Device.elapsedMs()). True: it was one too many, and the plugin is
    // refused and reported.
    function strike(id: string, at: real): bool {
        const recent = at - (lastStrikes[id] ?? -Infinity) <= strikeMemoryMs;
        lastStrikes[id] = at;
        strikes[id] = (recent ? strikes[id] ?? 0 : 0) + 1;
        if (strikes[id] < strikesToRefuse)
            return false;
        strikes[id] = 0; // switched on again later, it starts afresh
        refused = refused.concat([id]);
        partFailed(id, "blocked");
        return true;
    }

    // Where in the bar a card wants to stand (its optional property `placement`). The card is
    // created once for the question and thrown away. The bar creates its own.
    function placementOf(card: Component, path: string): string {
        let sample = null;
        runFor(path, () => {
            sample = card.createObject(root, {
                "visible": false
            });
        });
        const wanted = sample === null ? "" : member(sample, "placement");
        sample?.destroy();
        return typeof wanted === "string" ? wanted : "";
    }

    // The frame knows nothing about the type of a part, so optional members are looked up by name.
    function member(part: var, name: string): var {
        return part[name];
    }

    function finish(record: var) {
        record.pending -= 1;
        if (record.pending === 0 && records[record.id] === record)
            publish();
    }

    function whenDone(component: Component, action: var) {
        if (component.status !== Component.Loading)
            action();
        else
            component.statusChanged.connect(() => {
                if (component.status !== Component.Loading)
                    action();
            });
    }

    // Hands out the list once every plugin is compiled or left out: the bar is built once, not
    // again for every plugin that gets ready.
    function publish() {
        if (!wanted.every(plugin => records[plugin.id]?.pending === 0))
            return;
        const usable = wanted.filter(plugin => records[plugin.id].card !== null);
        entries = usable.map(plugin => ({
                    "id": plugin.id,
                    "name": typeof plugin.name === "string" ? plugin.name : plugin.id,
                    "slot": slots.includes(records[plugin.id].placement) ? records[plugin.id].placement : "stack",
                    "card": records[plugin.id].card,
                    "detail": records[plugin.id].detail,
                    "session": records[plugin.id].session,
                    "run": work => root.runFor(plugin.path, work),
                    "making": (slot, large, making) => root.noteMaking(slot, plugin.path, large, making)
                }));
        settled = true;
        releasing.restart();
    }

    // Longer than a view that shows a part takes to fade out (the large view: Style.durationShort).
    Timer {
        id: releasing

        interval: Style.durationCalm
        onTriggered: root.release()
    }

    Connections {
        target: root.serviceState

        function onPluginsChanged() {
            root.sync();
        }
    }

    Component {
        id: sessionComponent

        Session {}
    }
}
