import QtQuick
import Frame

// The one place that knows the shape of the news `data` (README.md of this plugin), and which
// item is showing. The position is kept in the session, so that the card and the large view of
// the plugin show the same item.
QtObject {
    id: root

    property var content: null
    property var settings: ({})
    property url files
    property Session session: null
    // The time of the device as the model last read it: when `data` arrived and when the next
    // item ran out. The data part drops old items only when it runs, and it does not run while
    // the network is down. So the model drops them itself, with the clock of the device.
    property real nowMs: Device.now()
    // How long an item may be shown after its source delivered it (`MAX_AGE_S` of source.py).
    readonly property real maxAgeMs: 2 * 3600 * 1000
    readonly property int expiryMarginMs: 1000
    // The longest interval a timer takes (2^31 - 1 ms, about 24 days).
    readonly property int longestWaitMs: 2147483647

    readonly property string defaultCategory: "headlines"
    // Keys of all categories in the order of their buttons.
    readonly property list<string> allCategories: ["headlines", "world", "business", "tech", "sports", "science", "regional"]
    // The categories of the sources the user chose (`data.offered`). All of them for data
    // without that list.
    readonly property list<string> categories: Array.isArray(content?.offered) ? allCategories.filter(key => content.offered.includes(key)) : allCategories
    readonly property string category: categories.includes(settings?.category) ? settings.category : categories.length > 0 ? categories[0] : defaultCategory
    // {kicker, title, text, breaking, source, site, credit, attribution, language, textOnly (a
    // source without pictures), image, imageLarge (addresses or ""), aspect, aspectLarge (width /
    // height of the pictures, 0 if not known)}
    readonly property var items: chosenList().filter(item => fresh(item.fetched)).map(item => ({
                "kicker": item.topline ?? "",
                "title": item.title ?? "",
                "text": item.text ?? "",
                "breaking": item.breaking === true,
                "source": item.source ?? "",
                "site": item.site ?? "",
                "credit": item.credit ?? "",
                "attribution": item.attribution ?? "",
                "language": typeof item.language === "string" ? item.language : "",
                "textOnly": item.text_only === true,
                "image": fileUrl(item.image),
                "imageLarge": fileUrl(item.image_large ?? item.image),
                "aspect": shape(item.image_aspect),
                "aspectLarge": item.image_large ? shape(item.image_large_aspect) : shape(item.image_aspect)
            }))
    readonly property int count: items.length
    readonly property int position: count > 0 ? (session?.values.position ?? 0) % count : 0
    readonly property var item: count > 0 ? items[position] : null
    // Reads the clock again when the next of the items runs out, also while the card is out of
    // view (it would otherwise be brought to the front with old news).
    readonly property Timer expiry: Timer {
        onTriggered: root.renew()
    }

    onContentChanged: renew()
    Component.onCompleted: renew()

    // Reads the clock and sets `expiry` for the next moment an item that is shown runs out.
    function renew() {
        nowMs = Device.now();
        const times = Object.values(content?.fetched ?? {}).map(seconds => time(seconds) + maxAgeMs);
        const next = Math.min(...times.filter(end => end > nowMs));
        expiry.stop();
        if (!isFinite(next))
            return;
        // A timer may fire a little early. Then the item is still there and the timer is set again.
        expiry.interval = Math.min(next - nowMs + expiryMarginMs, longestWaitMs);
        expiry.start();
    }

    // Whether an item fetched then (Unix seconds) may still be shown. An item without a time is
    // not. One from the future (the clock of the device was set back) is.
    function fresh(seconds: var): bool {
        return nowMs - time(seconds) < maxAgeMs;
    }

    // Unix seconds of `data` as ms since 1970. NaN for anything that is no time.
    function time(seconds: var): real {
        return Number.isInteger(seconds) && seconds > 0 ? seconds * 1000 : NaN;
    }

    // The list of the category the settings ask for.
    function chosenList(): var {
        const lists = content?.categories ?? null;
        return records(lists === null || typeof lists !== "object" ? null : lists[category]);
    }

    // Width / height of a picture as `data` gives it, 0 if not known.
    function shape(value: var): real {
        return typeof value === "number" && value > 0 ? value : 0;
    }

    // `data` names pictures as "file:<name>". The service hands them out below `files`.
    function fileUrl(reference: var): string {
        const prefix = "file:";
        return typeof reference === "string" && reference.startsWith(prefix) ? files + reference.slice(prefix.length) : "";
    }

    // Goes `by` items on (or back), false if there is nothing to go to.
    function move(by: int): bool {
        if (count < 2 || session === null)
            return false;
        session.set("position", (position + by + count) % count);
        return true;
    }

    // What the service sends is not trusted: anything that is not a list counts as an empty one,
    // and entries that are not objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
