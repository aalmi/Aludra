import QtQuick
import Frame
import "../tools/shots/Views.js" as Views
import "LayoutProbe.js" as Probe

// Goes through every view of the reference pictures at the size of the harness and looks at what
// is laid out: the parts of the widget bar lie inside it and beside each other, photo area and
// bar share no room, no text leaves its card or lies on another, none is smaller than the
// smallest allowed size, and every touch area is large enough for a finger. The same
// for the views every plugin brings in its own folder (PluginViews): a new plugin is checked
// without being named here.
FrameTestCase {
    id: root

    name: "Layout"

    // The source line of the small news card.
    readonly property real smallestText: 10
    readonly property int stepMs: 350
    readonly property PluginViews pluginViews: PluginViews {}

    function box(item: Item): rect {
        return item.mapToItem(stage, 0, 0, item.width, item.height);
    }

    // The parts of the bar that are to be seen: [{name, item, rect, open}]. A plugin without a
    // card behind it (the clock) is `open`: beside the photo its seconds hang out of its room on
    // purpose, so its texts only have to stay inside the bar.
    function barParts(): var {
        const parts = stage.catalog.entries.map(entry => ({
                    "name": "card of " + entry.id,
                    "item": stage.bar.cell(entry.id),
                    "open": entry.slot === "header"
                })).filter(part => part.item !== null && part.item.visible);
        if (stage.bar.photoCard.visible)
            parts.push({
                "name": "photo card",
                "item": stage.bar.photoCard
            });
        if (stage.bar.stack.visible)
            parts.push({
                "name": "stack",
                "item": stage.bar.stack
            });
        return parts.map(part => Object.assign(part, {
                "rect": box(part.item)
            }));
    }

    // Where the texts of a part have to stay: inside its card. In the stack that is the card in
    // front, not the room of the dots beside it.
    function textBox(part: var): rect {
        if (part.open)
            return box(stage.bar);
        return part.item === stage.bar.stack && stage.bar.stack.frontCard !== null ? box(stage.bar.stack.frontCard) : part.rect;
    }

    function faults(): list<string> {
        const whole = Qt.rect(0, 0, stage.width, stage.height);
        let found = Probe.touchFaults(stage, stage, Style.minimumHitSize);
        if (stage.bar.visible) {
            const parts = barParts();
            found = found.concat(Probe.boxFaults(parts, box(stage.bar)));
            found = found.concat(Probe.boxFaults([
                {
                    "name": "photo area",
                    "rect": box(stage.photos)
                },
                {
                    "name": "bar",
                    "rect": box(stage.bar)
                }
            ], whole));
            for (const part of parts)
                found = found.concat(Probe.textFaults(part.item, stage, textBox(part), smallestText));
        }
        // Of the photos only the layer in front: while two cross-fade, their captions share a place.
        for (const area of [stage.photos.front, stage.detail, stage.notice])
            found = found.concat(Probe.textFaults(area, stage, box(area), smallestText));
        const question = harness.powerDialog;
        if (question.visible) {
            found = found.concat(Probe.boxFaults([
                {
                    "name": "question",
                    "rect": box(question.box)
                }
            ], whole));
            found = found.concat(Probe.textFaults(question, stage, box(question.box), smallestText));
            found = found.concat(Probe.touchFaults(question, stage, Style.minimumHitSize));
        }
        return found;
    }

    function initTestCase() {
        failOnWarning(/.?/);
        pluginViews.load();
        tryVerify(() => pluginViews.views !== null, 10000);
    }

    // Any warning or error QML prints while a view is laid out fails that view: a card left
    // empty by an exception would pass every rule of the layout otherwise.
    function init() {
        failOnWarning(/.?/);
    }

    function test_views_data(): var {
        return Views.VIEWS.map(view => Object.assign({
                "tag": view.name
            }, view));
    }

    function test_files_of_the_plugins_are_usable() {
        compare(pluginViews.faults, []);
        verify(pluginViews.views.length > 0, "the mock found the plugins");
    }

    function test_plugin_views_data(): var {
        return pluginViews.views.map(view => Object.assign({
                "tag": view.tag
            }, Views.ofPlugin(view)));
    }

    // The plugin is really there: listed, its card loaded and in sight, its large view open.
    function test_plugin_views(view: var) {
        test_views(view);
        const entry = stage.catalog.entries.find(entry => entry.id === view.plugin);
        verify(entry !== undefined, "the frame loaded the plugin");
        const inStack = stage.bar.stack.shownIds.includes(view.plugin);
        if (inStack)
            compare(stage.bar.stack.frontId, view.plugin);
        else if (view.open === undefined)
            verify(stage.bar.cell(view.plugin)?.visible ?? false, "its card is in sight");
        compare(stage.openedId, view.open ?? "");
    }

    function test_views(view: var) {
        start(view.scenario);
        stage.openedId = "";
        wait(stepMs);
        Views.arrange(stage, view);
        if (view.open !== undefined)
            tryVerify(() => stage.detail.settled);
        // The large view that was opened is made like the cards. The waits are for what moves.
        made();
        wait(stepMs);
        Views.finish(stage, view);
        harness.powerDialog.phase = view.question ?? "";
        wait(stepMs);
        arranged();
        compare(faults(), []);
    }
}
