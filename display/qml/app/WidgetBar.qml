pragma ComponentBehavior: Bound
import QtQuick
import Frame

// The bar with the widgets: a column beside the photo, or a strip below it where the picture is
// higher than wide (`Style.arrangement`). Its parts follow each other along the bar: plugins
// without a card of their own background (slot `header`, the clock), the photo card while a
// large view is open, the plugins with a card of their own (slot `fixed`), and the stack, which
// takes what is left.
Item {
    id: root

    // Entries of the PluginCatalog.
    property var entries: []
    property ServiceState serviceState
    property ServiceActions actions
    property Slideshow slideshow
    property Controls controls
    // Plugin that is shown large right now. Its card is missing here.
    property string detailId: ""
    // The bar stands on the left side of the photo.
    property bool leftSide: false
    readonly property Arrangement shape: Style.arrangement
    // The parts stand side by side, otherwise one below the other.
    readonly property bool row: shape.barBelow
    // Side by side in a layout from right to left the parts run from the right. Beside the photo
    // the side of the bar is a place on the screen (the setting), not a direction of reading.
    readonly property bool runsBack: row && LayoutMirroring.enabled
    readonly property var headers: entries.filter(entry => entry.slot === "header")
    readonly property var fixed: entries.filter(entry => entry.slot === "fixed")
    readonly property var stacked: entries.filter(entry => entry.slot === "stack")
    // Clock, photo card, cards with a place of their own and stack would all have to share the
    // bar: where the arrangement says so, those cards lie in the stack for that time.
    readonly property bool crowded: shape.crowdedBarStacksCards && detailId !== "" && headers.length > 0 && fixed.some(entry => entry.id !== detailId) && stacked.some(entry => entry.id !== detailId)
    readonly property real paddingStart: headers.length > 0 ? shape.barPaddingStart : shape.barPaddingStartWithoutHeader

    // The fixed cards shrink to their smallest form because the stack would get too little room.
    property bool compact: false
    readonly property alias stack: stack
    readonly property alias photoCard: photoPart

    signal opened(id: string)
    signal photosRequested

    // The cards outside the stack that are to be seen, in their order along the bar.
    function presentCells(): list<Item> {
        const cells = [];
        for (const slots of [headerSlots, fixedSlots]) {
            for (let i = 0; i < slots.count; i++) {
                if ((slots.itemAt(i) as BarCell)?.present)
                    cells.push(slots.itemAt(i));
            }
        }
        return cells;
    }

    // Hands out the room along the bar. Every card gets the size it asks for. If that leaves the
    // stack too little, the cards with a place of their own shrink to their smallest form.
    // Without a stack the room left over goes to the photo card or to the last of those cards.
    function measure() {
        const cells = presentCells();
        const photo = detailId !== "";
        const parts = cells.length + (photo ? 1 : 0) + (stack.present ? 1 : 0);
        const wanted = cells.reduce((sum, cell) => sum + (cell as BarCell).wantedSize, photo ? Style.photoCardSize : 0);
        const free = content.run - wanted - shape.barSpacing * Math.max(0, parts - 1);
        compact = stack.present && free < shape.stackMinSize;
        place(cells, photo, stack.present ? 0 : free);
    }

    function place(cells: list<Item>, photo: bool, spare: real) {
        const own = cells.filter(cell => (cell as BarCell).yields);
        const last = own.length > 0 ? own[own.length - 1] : null;
        const ordered = cells.filter(cell => !(cell as BarCell).yields).concat(photo ? [photoPart] : [], own);
        let offset = 0;
        for (const item of ordered) {
            const part = item as BarPart;
            const cell = item as BarCell;
            if (cell === null)
                part.size = Math.max(Style.photoCardMinSize, Style.photoCardSize + spare);
            else if (!cell.yields)
                part.size = cell.wantedSize;
            else if (compact)
                part.size = cell.minimumSize;
            else
                part.size = cell === last && !photo ? Math.max(cell.minimumSize, cell.wantedSize + spare) : cell.wantedSize;
            part.offset = offset;
            offset += part.size + shape.barSpacing;
        }
        stackPart.offset = offset;
        stackPart.size = Math.max(0, content.run - offset);
    }

    // The card of a plugin outside the stack, or null.
    function cell(id: string): Item {
        for (const slots of [headerSlots, fixedSlots]) {
            for (let i = 0; i < slots.count; i++) {
                if ((slots.itemAt(i) as BarCell)?.modelData.id === id)
                    return slots.itemAt(i);
            }
        }
        return null;
    }

    function measureLater() {
        Qt.callLater(measure);
    }

    onDetailIdChanged: measureLater()
    onRowChanged: measureLater()

    // One part of the bar: `offset` and `size` say where it lies along the bar. Across it fills
    // the bar.
    component BarPart: Item {
        property real offset: 0
        property real size: 0

        x: root.runsBack ? content.width - offset - size : root.row ? offset : 0
        y: root.row ? 0 : offset
        width: root.row ? size : content.width
        height: root.row ? content.height : size
    }

    // One plugin card of the bar with its touch handling.
    component BarCell: BarPart {
        id: cell

        required property var modelData
        required property int index
        // A card with a background of its own gives way while its plugin is shown large.
        property bool yields: true
        readonly property bool present: card.shown && !(yields && modelData.id === root.detailId)
        readonly property real wantedSize: card.wantedSize
        readonly property real minimumSize: card.minimumSize
        readonly property bool opens: card.opens
        readonly property string stateText: card.stateText
        readonly property Item face: card.face

        visible: present
        onPresentChanged: root.measureLater()
        onWantedSizeChanged: root.measureLater()
        onMinimumSizeChanged: root.measureLater()

        TouchArea {
            anchors.fill: parent
            dimTarget: card.face
            onTapped: {
                if (card.opens)
                    root.opened(cell.modelData.id);
            }
        }

        PluginCard {
            id: card

            anchors.fill: parent
            entry: cell.modelData
            serviceState: root.serviceState
            actions: root.actions
            active: cell.visible
            onDetailRequested: {
                if (card.opens)
                    root.opened(cell.modelData.id);
            }
        }
    }

    Item {
        id: content

        readonly property real inner: root.shape.barPaddingInner
        readonly property real outer: root.shape.barPaddingOuter
        // Room along the bar.
        readonly property real run: root.row ? width : height

        x: root.runsBack ? root.shape.barPaddingEnd : root.row ? root.paddingStart : root.leftSide ? outer : inner
        y: root.row ? inner : root.paddingStart
        width: root.width - (root.row ? root.paddingStart + root.shape.barPaddingEnd : inner + outer)
        height: root.height - (root.row ? inner + outer : root.paddingStart + root.shape.barPaddingEnd)
        onRunChanged: root.measureLater()

        Repeater {
            id: headerSlots

            model: root.headers
            onCountChanged: root.measureLater()

            BarCell {
                yields: false
            }
        }

        BarPart {
            id: photoPart

            visible: root.detailId !== ""

            PhotoCard {
                anchors.fill: parent
                slideshow: root.slideshow
                onTapped: root.photosRequested()
            }
        }

        Repeater {
            id: fixedSlots

            model: root.crowded ? [] : root.fixed
            onCountChanged: root.measureLater()

            BarCell {}
        }

        BarPart {
            id: stackPart

            visible: stack.present

            CardStack {
                id: stack

                anchors.fill: parent
                entries: root.stacked
                guests: root.crowded ? root.fixed : []
                serviceState: root.serviceState
                actions: root.actions
                excludedId: root.detailId
                dotsLeft: root.row ? root.runsBack : root.leftSide
                onPresentChanged: root.measureLater()
                onOpened: id => root.opened(id)
            }
        }
    }
}
