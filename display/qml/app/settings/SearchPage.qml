pragma ComponentBehavior: Bound
import QtQuick
import Frame

// A search with its hits, for three things: the place of the frame (no `pluginId`), a `place`
// setting of a plugin, and a `search` setting of a plugin (its data part searches). It searches
// by itself a moment after the last key and at once on "Suchen". Choosing a hit stores it and
// leads back. For a setting with several hits the chosen one is added to the list. A single hit
// of a plugin can be taken back again ("Auswahl aufheben"). A setting with `browse` asks at once
// with an empty text and shows the suggestions of the data part. A hit's `note` is its second line.
SettingsPage {
    id: root

    property string pluginId: ""
    // The setting as `describe` lists it. Null for the place of the frame.
    property var spec: null
    readonly property var plugin: pluginId === "" ? null : host.serviceState.plugin(pluginId)
    readonly property bool forPlace: spec === null || spec.type === "place"
    readonly property bool several: !forPlace && spec.max !== null
    readonly property bool browses: !forPlace && spec.browse === true
    readonly property var current: {
        if (spec === null)
            return host.serviceState.context.place ?? null;
        return plugin === null ? null : host.edits.pluginValue(plugin, spec.key);
    }
    // A plugin's single choice can be emptied again. The place of the frame is only replaced.
    readonly property bool clearable: spec !== null && !several && current !== null
    readonly property int minimumLength: 2
    // The service keeps coordinates with four decimals, a search delivers more:
    // a place is the stored one if it is no further from it than that rounding. The page for
    // phone and computer decides the same way (remote/page/js/pages/search.js).
    readonly property real coordinateStep: 0.0001
    // Hits as rows: {title, subtitle, chosen, value (what is stored)}.
    property var hits: []
    // "hint", "waiting", "empty", "failed" or "hits"
    property string phase: "hint"
    property string problem: ""
    property int requestNumber: 0
    readonly property alias searchField: searchField

    function path(text: string): string {
        const query = encodeURIComponent(text);
        if (forPlace)
            return "/api/v2/places?q=" + query;
        return "/api/v2/plugins/" + encodeURIComponent(pluginId) + "/search?key=" + encodeURIComponent(spec.key) + "&q=" + query;
    }

    function isChosen(value: var): bool {
        if (forPlace)
            return current?.name === value.name && Math.abs(current.lat - value.lat) < coordinateStep && Math.abs(current.lon - value.lon) < coordinateStep;
        const chosen = several ? current ?? [] : current === null ? [] : [current];
        return chosen.some(hit => hit.value === value.value);
    }

    function asRow(found: var): var {
        const value = forPlace ? {
            "name": found.name,
            "lat": found.lat,
            "lon": found.lon
        } : {
            "value": found.value,
            "label": found.label
        };
        return {
            "title": forPlace ? found.name : found.label || found.value,
            // A list (of shares) is made of the values themselves. A single hit is known by its name.
            // What the data part says about a hit comes first.
            "subtitle": forPlace ? found.region : found.note || (several && found.label && found.label !== found.value ? found.value : ""),
            "chosen": isChosen(value),
            "value": value
        };
    }

    // `byHand`: the user asked for it, so a text that is too short is told.
    function search(byHand: bool) {
        const text = searchField.text.trim();
        pause.stop();
        busyPause.stop();
        // The search before is of no use any more: its answer would be left out.
        host.client.forget(root);
        requestNumber += 1;
        // An empty text asks for the suggestions of a setting that makes some.
        if (text.length < minimumLength && !(text === "" && browses)) {
            hits = [];
            problem = byHand ? Texts.searchTooShort : "";
            phase = byHand ? "empty" : "hint";
            return;
        }
        if (phase !== "hits" || byHand)
            phase = "waiting";
        ask(text, true);
    }

    // The service searches at most twice at a time. The searches given up here may still be
    // running there. Busy, it is asked once more after a pause (`retry`) before that is told:
    // no fault of the device, it only searches already.
    function ask(text: string, retry: bool) {
        const number = requestNumber;
        host.client.get(path(text), (problem, answer) => {
            if (number !== root.requestNumber)
                return;
            const busy = answer?.error?.code === "busy";
            if (retry && busy) {
                busyPause.text = text;
                busyPause.restart();
                return;
            }
            root.show(busy ? Texts.searchBusy : problem, answer);
        }, root);
    }

    function show(problem: var, answer: var) {
        const found = problem === null && Array.isArray(answer?.results) ? answer.results : [];
        hits = found.map(entry => asRow(entry));
        if (problem !== null) {
            root.problem = problem;
            phase = "failed";
        } else if (found.length === 0) {
            root.problem = forPlace ? Texts.placeNotFound : Texts.nothingFound;
            phase = "empty";
        } else {
            phase = "hits";
        }
    }

    function choose(row: var) {
        if (spec === null) {
            host.edits.change({
                "place": row.value
            }, true);
        } else {
            const kept = several ? (current ?? []).filter(hit => hit.value !== row.value.value) : [];
            host.edits.changePlugin(pluginId, {
                [spec.key]: several ? kept.concat([row.value]) : row.value
            }, true);
        }
        if (several)
            host.notify(Texts.entryAdded(row.title));
        host.pop();
    }

    function clear() {
        host.edits.changePlugin(pluginId, {
            [spec.key]: null
        }, true);
        host.pop();
    }

    Component.onCompleted: {
        searchField.field.activate();
        if (browses)
            search(false);
    }

    Timer {
        id: pause

        interval: Style.delaySearch
        onTriggered: root.search(false)
    }

    Timer {
        id: busyPause

        property string text: ""

        interval: Style.delaySearchBusy
        onTriggered: root.ask(text, false)
    }

    SearchField {
        id: searchField

        width: parent.width
        placeholder: root.forPlace ? Texts.placeSearchPlaceholder : root.title
        onEdited: pause.restart()
        onSearchRequested: root.search(true)
    }

    StatusBox {
        objectName: "status"
        width: parent.width
        waiting: root.phase === "waiting"
        failed: root.phase === "failed"
        text: {
            if (root.phase === "hint")
                return root.forPlace ? Texts.placeSearchHint : Texts.searchHint;
            if (root.phase === "waiting")
                return Texts.searching;
            return root.phase === "hits" ? "" : root.problem;
        }
    }

    ListGroup {
        objectName: "hits"
        width: parent.width

        Repeater {
            model: root.phase === "hits" ? root.hits : []

            ListRow {
                required property var modelData
                required property int index

                objectName: "hit:" + index
                title: modelData.title
                subtitle: modelData.subtitle
                checked: modelData.chosen
                onTapped: root.choose(modelData)
            }
        }
    }

    // The terms of the place search ask for the name of its source next to its hits
    // (docs/data-sources.md).
    ListNote {
        objectName: "credit"
        width: parent.width
        text: root.forPlace && root.phase === "hits" ? Texts.placeSearchCredit : ""
    }

    ListGroup {
        width: parent.width

        ListRow {
            objectName: "clear"
            present: root.clearable
            title: Texts.clearChoice
            titleColor: Style.colorDestructive
            onTapped: root.clear()
        }
    }
}
