pragma ComponentBehavior: Bound
import QtQuick

// The one kind of list: rows below each other with a line above every row but the first. Each row
// (any item, usually from a Repeater) names its natural height as `implicitHeight`.
// In a card the rows share the height of the list: it shows as many as fit and gives each the same
// share of the height that is left. Rows that do not fit are not shown. With `natural` (the groups
// of the settings) every row has its natural height, the list is as high as its rows, and a row
// of height 0 is left out.
Item {
    id: root

    default property alias rows: holder.data
    // Most rows to show. -1 = as many as fit.
    property int limit: -1
    // Rows shown even if they do not fit (the first row of a card must never be missing).
    property int minimum: 0
    property bool separated: true
    property bool natural: false
    property color lineColor: Style.colorCardLine
    property real lineThickness: Style.lineWidth
    // The lines begin this far from the left edge (the right one in a layout from right to left).
    property real lineInset: 0
    // Number of rows that are shown.
    property int shownCount: 0
    // Where the lines between the rows lie.
    property list<real> lines: []
    property list<Item> watched: []

    function candidates(): list<Item> {
        const items = [];
        for (const child of holder.children) {
            if (!(child instanceof Repeater))
                items.push(child);
        }
        return items;
    }

    function fitting(items: list<Item>): int {
        let used = 0;
        let count = 0;
        for (const item of items) {
            const full = limit >= 0 && count >= limit;
            if (full || (used + item.implicitHeight > height + 0.5 && count >= minimum))
                break;
            used += item.implicitHeight;
            count += 1;
        }
        return count;
    }

    // A list knows nothing about the type of its rows, so what a row may offer besides its
    // height is looked up by name: `unlined` (no line above and below it), and `firstInList` and
    // `lastInList`, which the list sets.
    function member(row: var, name: string): var {
        return row[name];
    }

    function tell(row: var, name: string, value: bool) {
        if (row[name] !== undefined)
            row[name] = value;
    }

    function arrange() {
        const items = candidates();
        watch(items);
        if (natural)
            arrangeNatural(items);
        else
            arrangeShared(items);
    }

    function arrangeShared(items: list<Item>) {
        const count = fitting(items);
        const natural = items.slice(0, count).reduce((sum, item) => sum + item.implicitHeight, 0);
        const share = count > 0 ? Math.max(0, height - natural) / count : 0;
        const tops = [];
        let top = 0;
        items.forEach((item, index) => {
            item.visible = index < count;
            if (index >= count)
                return;
            item.y = top;
            item.width = width;
            item.height = item.implicitHeight + share;
            if (index > 0)
                tops.push(top);
            top += item.height;
        });
        shownCount = count;
        lines = tops;
    }

    function arrangeNatural(items: list<Item>) {
        const shown = items.filter(item => item.implicitHeight > 0);
        const tops = [];
        let top = 0;
        items.forEach(item => item.visible = item.implicitHeight > 0);
        shown.forEach((item, index) => {
            item.y = top;
            item.width = width;
            item.height = item.implicitHeight;
            const unlined = member(item, "unlined") === true || (index > 0 && member(shown[index - 1], "unlined") === true);
            if (index > 0 && !unlined)
                tops.push(top);
            tell(item, "firstInList", index === 0);
            tell(item, "lastInList", index === shown.length - 1);
            top += item.height;
        });
        implicitHeight = top;
        shownCount = shown.length;
        lines = tops;
    }

    function arrangeLater() {
        Qt.callLater(arrange);
    }

    // Follows the natural height of every row. A row is connected once.
    function watch(items: list<Item>) {
        for (const item of items) {
            if (watched.includes(item))
                continue;
            item.implicitHeightChanged.connect(arrangeLater);
            member(item, "unlinedChanged")?.connect(arrangeLater);
        }
        watched = items;
    }

    onWidthChanged: arrangeLater()
    onHeightChanged: arrangeLater()
    onLimitChanged: arrangeLater()

    Item {
        id: holder

        anchors.fill: parent
        onChildrenChanged: root.arrangeLater()
    }

    Repeater {
        model: root.separated ? root.lines : []

        Separator {
            required property real modelData

            x: root.LayoutMirroring.enabled ? 0 : root.lineInset
            y: modelData
            width: root.width - root.lineInset
            height: root.lineThickness
            color: root.lineColor
        }
    }
}
