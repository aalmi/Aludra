pragma ComponentBehavior: Bound
import QtQuick

// The pages of a large view or of a card side by side, for a plugin that has several (`pages`,
// `page`, `pageOffset`): draws the page that is showing and, while the frame
// moves the pages, the one beside it, `gap` apart (a card: `Style.photoSwipeGap`). `delegate` draws one page and gets its number as `required property int
// index`. The pages next to the current one are made ahead of time, one after the other without
// holding up the display, and stay hidden: a swipe only moves what is already there. Pages further
// away do not exist. Three places hold the pages in turn (page i in place i mod 3), so turning
// makes one page anew and another number of pages makes none. With `circular` the first page stands
// beside the last. Clips at its edges, so pages leave through them.
Item {
    id: root

    property int count: 1
    property int current: 0
    // How far the pages stand away from `current`, in pages (+ = towards the next).
    property real offset: 0
    // Room between two pages in layout points. The frame moves the pages of a large view by their
    // width, those of a card by their width and `Style.photoSwipeGap`.
    property real gap: 0
    property Component delegate: null
    // The pages are a circle: beside the last one stands the first (a card, `pagesCircular`).
    property bool circular: false
    readonly property bool round: circular && count > 1
    // Which page stands where: `ring` counts on with every turn, also round the circle, so that a
    // turn across its end moves the places like any other. `current` is the page that stands there.
    property var place: ({
            "ring": 0,
            "current": 0
        })
    property bool ready: false
    // Places for pages: the current one and one on each side.
    readonly property int places: 3

    // Takes the turn `current` made: one on or back in a circle, the same way as the pages moved.
    function follow() {
        let ring = current;
        if (round) {
            const on = ((current - place.current) % count + count) % count;
            const back = on === count - 1 && (count > 2 || offset < 0);
            ring = place.ring + (back ? -1 : on);
        }
        place = {
            "ring": ring,
            "current": current
        };
    }

    clip: true
    onCurrentChanged: follow()
    Component.onCompleted: {
        follow();
        ready = true;
    }

    Repeater {
        model: root.places

        Item {
            id: slot

            required property int index
            // Where this place stands in the row: of `ring` and the two beside it the one that
            // leaves `index` when divided by 3.
            readonly property int spot: {
                const first = root.place.ring - 1;
                return first + ((index - first) % root.places + root.places) % root.places;
            }
            // The page this place holds. -1 for none.
            readonly property int number: {
                const found = root.place.current + spot - root.place.ring;
                if (!root.ready || root.delegate === null)
                    return -1;
                if (root.round)
                    return (found % root.count + root.count) % root.count;
                return found >= 0 && found < root.count ? found : -1;
            }
            readonly property real shift: number >= 0 ? spot - root.place.ring - root.offset : 0
            property Item page: null
            property var incubator: null

            function make() {
                if (page !== null || incubator !== null)
                    return;
                const wanted = number;
                const now = spot === root.place.ring ? Qt.Synchronous : Qt.Asynchronous;
                const made = root.delegate.incubateObject(slot, {
                    "index": number,
                    "width": slot.width,
                    "height": slot.height
                }, now);
                incubator = made;
                if (made.status === Component.Ready) {
                    take(made);
                    return;
                }
                made.onStatusChanged = status => {
                    if (status === Component.Ready && incubator === made)
                        take(made);
                    else if (status === Component.Ready)
                        made.object.destroy();
                    else if (status === Component.Error)
                        console.warn("page " + wanted + " could not be made");
                };
            }

            function take(made: var) {
                incubator = null;
                page = made.object;
                page.width = Qt.binding(() => slot.width);
                page.height = Qt.binding(() => slot.height);
            }

            // A page that is still being made is finished first, so that it can be destroyed.
            function drop() {
                const pending = incubator;
                incubator = null;
                if (pending !== null) {
                    pending.forceCompletion();
                    pending.object?.destroy();
                }
                page?.destroy();
                page = null;
            }

            x: shift * (root.width + root.gap)
            width: root.width
            height: root.height
            visible: page !== null && Math.abs(shift) < 1
            onNumberChanged: {
                drop();
                if (number >= 0)
                    make();
            }
            Component.onCompleted: {
                if (number >= 0)
                    make();
            }
            Component.onDestruction: drop()
        }
    }
}
