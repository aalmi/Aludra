import QtQuick
import Frame

// Holds one display part of one plugin (its card or its large view), loaded on its own, and hands
// it what the contract names (docs/plugins.md): content, settings, context,
// status, message, active, session, files, controls, inRow, pageOffset and photo. A part is
// loaded only while the plugin has something to show (status `ok` or `stale`). A part that fails
// to load leaves the slot empty and marks it `failed`. Nothing else is affected.
// Everything that changes while the part lives reaches it through `run`: a handler of the part
// that never ends (onActiveChanged, onContentChanged, turnPage ...) is then counted against its
// plugin, whatever in the frame set it off.
Item {
    id: root

    // Entry of the PluginCatalog and the part to show (its `card` or `detail` component).
    property var entry: null
    property Component part: null
    property ServiceState serviceState
    property ServiceActions actions
    // Whether the part is in view. A part that is not rests completely.
    property bool active: false
    // Whether the control buttons are showing (large view).
    property bool controls: false
    // What the service says about the plugin. Replaced only when it changed.
    property var plugin: null
    readonly property string status: plugin?.status ?? "empty"
    readonly property bool showsPart: status === "ok" || status === "stale"
    readonly property bool loaded: loader.status === Loader.Ready
    // The part is handed what the contract names (follows `loaded`, set through `run`).
    property bool handed: false
    readonly property bool failed: loader.status === Loader.Error
    // The entry whose part is being created (noteMaking). Null: none.
    property var makingFor: null
    property bool makingLarge: false
    // The part says that it has nothing to show right now (optional property `empty`).
    readonly property bool partEmpty: loaded && member("empty") === true
    readonly property bool available: entry !== null && showsPart && !failed && !partEmpty
    // The part says by itself when it has been shown long enough (signal `dwellFinished`).
    readonly property bool ownDwell: loaded && typeof member("dwellFinished") === "function"
    // The card reports itself (optional property `urgent`). Counts only for a plugin that names
    // `attention` under `uses` and is allowed it by the user.
    readonly property bool urgent: loaded && member("urgent") === true && (plugin?.uses ?? []).includes("attention") && plugin?.allow?.attention === true
    // Number of pages the part can turn (function `turnPage`). 1 = nothing to turn.
    readonly property int pages: loaded && typeof member("turnPage") === "function" ? member("pages") ?? 1 : 1
    // The page that is showing (property `page`), and how far the frame has moved the pages away
    // from it (handed to the optional property `pageOffset`).
    readonly property int page: pages > 1 ? member("page") ?? 0 : 0
    property real pageOffset: 0
    // The pages of the part are a circle (optional property `pagesCircular`).
    readonly property bool pagesCircular: loaded && member("pagesCircular") === true
    // Size the part asks for along the bar (its implicit height, or its implicit width where the
    // cards stand side by side), and the least it can do with (`minimumHeight`, `minimumWidth`).
    readonly property real partSize: !loaded ? 0 : inRow ? (loader.item as Item)?.implicitWidth ?? 0 : (loader.item as Item)?.implicitHeight ?? 0
    readonly property real partMinimumSize: loaded ? member(inRow ? "minimumWidth" : "minimumHeight") ?? partSize : 0
    // The cards of the bar stand side by side.
    readonly property bool inRow: Style.arrangement.barBelow

    // Whether the part has the optional properties `controls` and `inRow`. Looked up once when
    // it has loaded.
    property bool takesControls: false
    property bool takesInRow: false
    property bool takesPageOffset: false
    // The optional property `photo`: the photo that is showing, for a plugin that names
    // `current_photo` under `uses` and is allowed to know it. Nobody else ever gets it.
    property bool takesPhoto: false
    readonly property bool seesPhoto: (plugin?.uses ?? []).includes("current_photo") && plugin?.allow?.current_photo === true
    readonly property var photo: seesPhoto ? serviceState.shownPhoto : null
    readonly property var context: plugin?.context ?? serviceState?.context ?? ({})
    // What the part is handed of the above: each follows its source inside `run` (give).
    property bool givenActive: false
    property bool givenControls: false
    property bool givenInRow: false
    property real givenPageOffset: 0
    property var givenPhoto: null
    property var givenContext: ({})

    signal dwellFinished
    signal detailRequested

    // The frame knows nothing about the type of a part, so optional members are looked up by name.
    function member(name: string): var {
        return loader.item === null ? undefined : loader.item[name];
    }

    function turnPage(direction: int): bool {
        let turned = false;
        if (pages > 1)
            run(() => {
                turned = root.member("turnPage")(direction) === true;
            });
        return turned;
    }

    // Runs `work`, which runs code of the part (what the part is handed sets off its handlers):
    // JavaScript of the part that blocks the display is then named after its plugin
    // (PluginCatalog.runFor).
    function run(work: var) {
        if (typeof entry?.run === "function")
            entry.run(work);
        else
            work();
    }

    // Tells the catalog whose part is being created here: a loop in it is then put down to its
    // plugin, though Qt creates it piece by piece on its own (PluginCatalog.creating).
    function noteMaking() {
        const next = loader.status === Loader.Loading ? entry : null;
        const large = next !== null && part === next.detail;
        if (next === makingFor && large === makingLarge)
            return;
        if (typeof makingFor?.making === "function")
            makingFor.making(root, false, false);
        makingFor = next;
        makingLarge = large;
        if (typeof next?.making === "function")
            next.making(root, large, true);
    }

    // Takes over a value that changed outside. Its binding below hands it to the part at once.
    function give(name: string, value: var) {
        run(() => {
            root[name] = value;
        });
    }

    function refresh() {
        const next = entry === null || serviceState === null ? null : serviceState.plugin(entry.id);
        if (next !== plugin)
            run(() => {
                root.plugin = next;
            });
    }

    // Whichever of the two is set first: the state of the plugin is looked up once both are there.
    onEntryChanged: {
        refresh();
        noteMaking();
    }
    // Another part of the same kind can follow while the one before is still being created.
    onPartChanged: noteMaking()
    onServiceStateChanged: refresh()
    onActiveChanged: give("givenActive", active)
    onControlsChanged: give("givenControls", controls)
    onInRowChanged: give("givenInRow", inRow)
    onPageOffsetChanged: give("givenPageOffset", pageOffset)
    onPhotoChanged: give("givenPhoto", photo)
    onContextChanged: give("givenContext", context)
    onLoadedChanged: run(() => {
        root.givenActive = root.active;
        root.givenControls = root.controls;
        root.givenInRow = root.inRow;
        root.givenPageOffset = root.pageOffset;
        root.givenPhoto = root.photo;
        root.givenContext = root.context;
        root.takesControls = root.loaded && root.member("controls") !== undefined;
        root.takesInRow = root.loaded && root.member("inRow") !== undefined;
        root.takesPageOffset = root.loaded && root.member("pageOffset") !== undefined;
        root.takesPhoto = root.loaded && root.member("photo") !== undefined;
        root.handed = root.loaded;
    })
    Component.onCompleted: refresh()
    Component.onDestruction: {
        if (typeof makingFor?.making === "function")
            makingFor.making(root, false, false);
    }
    onFailedChanged: {
        if (failed)
            console.warn("plugin " + (entry?.id ?? "?") + ": display part switched off (it did not load)");
    }

    Connections {
        target: root.serviceState

        function onPluginsChanged() {
            root.refresh();
        }
    }

    Loader {
        id: loader

        anchors.fill: parent
        asynchronous: true
        active: root.entry !== null && root.showsPart
        sourceComponent: root.part
        onStatusChanged: root.noteMaking()
    }

    Binding {
        target: loader.item
        property: "content"
        value: root.plugin?.data ?? null
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "settings"
        value: root.plugin?.settings ?? ({})
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "context"
        value: root.givenContext
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "status"
        value: root.status
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "message"
        value: root.plugin?.message ?? ""
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "active"
        value: root.givenActive
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "controls"
        value: root.givenControls
        when: root.takesControls
    }

    Binding {
        target: loader.item
        property: "inRow"
        value: root.givenInRow
        when: root.takesInRow
    }

    Binding {
        target: loader.item
        property: "pageOffset"
        value: root.givenPageOffset
        when: root.takesPageOffset
    }

    Binding {
        target: loader.item
        property: "photo"
        value: root.givenPhoto
        when: root.takesPhoto
    }

    Binding {
        target: loader.item
        property: "session"
        value: root.entry?.session ?? null
        when: root.handed
    }

    Binding {
        target: loader.item
        property: "files"
        value: root.entry === null ? "" : root.serviceState.service + "/api/v2/plugins/" + root.entry.id + "/files/"
        when: root.handed
    }

    Connections {
        target: loader.item
        ignoreUnknownSignals: true

        function onDwellFinished() {
            root.dwellFinished();
        }

        function onDetailRequested() {
            root.detailRequested();
        }

        function onSettingsChangeRequested(changes) {
            if (root.entry !== null && root.actions !== null)
                root.actions.changePluginSettings(root.entry.id, changes);
        }
    }
}
