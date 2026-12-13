import QtQuick
import Frame

// The pages of the chosen section on top of each other: the section itself and the pages the user
// went into from there. Only the top one is to be seen. The ones below stay as they were left
// (also where they were scrolled to), so going back finds them unchanged. A new page moves in,
// the old one disappears at once.
Item {
    id: root

    required property SettingsHost host
    property list<SettingsPage> pages: []
    readonly property SettingsPage current: pages.length > 0 ? pages[pages.length - 1] : null
    readonly property SettingsPage previous: pages.length > 1 ? pages[pages.length - 2] : null
    readonly property int depth: pages.length
    // No page is moving or fading in.
    readonly property bool settled: !fade.running && !move.running
    // Compiled pages by name.
    property var components: ({})

    function create(name: string, properties: var): SettingsPage {
        if (components[name] === undefined)
            components[name] = Qt.createComponent(name + ".qml", Component.PreferSynchronous, root);
        const component = components[name];
        const page = component.status === Component.Ready ? component.createObject(root, Object.assign({
            "host": host
        }, properties)) : null;
        if (page === null)
            console.warn("settings: page " + name + " cannot be shown (" + component.errorString().trim() + ")");
        return page;
    }

    // Starts again with one page (another section). `direction`: 0 fades, 1 and -1 move in from
    // the right and from the left (mirrored from right to left), 2 shows at once.
    function reset(name: string, properties: var, direction: int) {
        const old = Array.from(pages);
        const page = create(name, properties);
        pages = page === null ? [] : [page];
        for (const left of old)
            left.destroy();
        enter(direction);
    }

    function push(name: string, properties: var) {
        // Before the new page is built: it may bring its own field forward.
        InputFocus.field = null;
        const page = create(name, properties);
        if (page === null)
            return;
        if (current !== null)
            current.visible = false;
        pages = pages.concat([page]);
        enter(1);
    }

    function pop() {
        if (pages.length < 2)
            return;
        const gone = current;
        InputFocus.field = null;
        pages = pages.slice(0, -1);
        gone.visible = false;
        gone.destroy();
        current.visible = true;
        enter(-1);
    }

    function clear() {
        const old = Array.from(pages);
        pages = [];
        for (const left of old)
            left.destroy();
    }

    function enter(direction: int) {
        move.stop();
        fade.stop();
        shift.x = 0;
        if (current === null)
            return;
        current.opacity = 1;
        if (direction === 2)
            return;
        fade.duration = direction === 0 ? Style.durationShort : Style.durationCalm;
        fade.restart();
        if (direction === 0)
            return;
        // From the right means from the left in a layout from right to left.
        move.from = direction * (LayoutMirroring.enabled ? -Style.settingsPageOffset : Style.settingsPageOffset);
        move.restart();
    }

    transform: Translate {
        id: shift
    }

    NumberAnimation {
        id: fade

        target: root.current
        property: "opacity"
        from: 0
        to: 1
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }

    NumberAnimation {
        id: move

        target: shift
        property: "x"
        to: 0
        duration: Style.durationCalm
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Style.easingSpring
    }
}
