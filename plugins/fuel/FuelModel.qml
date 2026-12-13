import QtQuick
import Frame

// The one place that knows the shape of the fuel `data` (README.md of this plugin). `data` holds
// all three fuels. Which one is shown and in which order is decided here from the settings, so a
// change of the fuel needs no new fetch.
QtObject {
    id: root

    property var content: null
    property var settings: ({})
    // Name for a station the source does not name.
    property string unnamed: ""
    // The time of the device as the model last read it: when `data` arrived and when the prices
    // ran out. The data part drops old prices only when it runs, and it does not run while the
    // network is down. So the model drops them itself, with the clock of the device.
    property real nowMs: Device.now()
    // How long prices may be shown after they were fetched (`STALE_S` of source.py).
    readonly property real maxAgeMs: 2 * 3600 * 1000
    readonly property int expiryMarginMs: 1000
    // The longest interval a timer takes (2^31 - 1 ms, about 24 days).
    readonly property int longestWaitMs: 2147483647

    // In the order of the columns of a point of the history.
    readonly property list<string> fuelKeys: ["e5", "e10", "diesel"]
    readonly property string fuel: fuelKeys.includes(settings?.fuel) ? settings.fuel : fuelKeys[0]
    readonly property bool byDistance: settings?.sort === "distance"
    readonly property string favouriteId: settings?.favourite?.value ?? ""
    readonly property real givenMs: Number.isInteger(content?.fetched) && content.fetched > 0 ? content.fetched * 1000 : NaN
    // The prices of `data` may still be shown.
    readonly property bool current: nowMs - givenMs < maxAgeMs
    // Result of the last request: "" (fine), "key_rejected", "refused" or "unavailable". Prices
    // that ran out while no request could be made count as "unavailable".
    readonly property string problem: {
        const word = typeof content?.error === "string" ? content.error : "";
        return word === "" && !current && records(content?.stations).length > 0 ? "unavailable" : word;
    }
    // When the prices were fetched, in ms since 1970. NaN if there are none (or they ran out).
    readonly property real fetchedMs: current ? givenMs : NaN
    readonly property real radiusKm: typeof content?.radius_km === "number" ? content.radius_km : NaN
    // {id, name, street, place, distance (km), price (euros, NaN without), open, favourite,
    // selling}: the favourite first, then the open stations that sell the fuel, then the rest.
    readonly property var stations: ordered((current ? records(content?.stations) : []).map(station => entry(station)))
    // What a card offers: stations where the fuel can be bought now, and the favourite.
    readonly property var offered: stations.filter(station => station.favourite || station.selling)
    // The cheapest station where the fuel can be bought now (the nearer of two with one price),
    // whatever the order of the list, null if there is none.
    readonly property var cheapest: byPrice(stations.filter(station => station.selling))[0] ?? null
    // The stations offered next to the cheapest, `most` at most: the favourite first (if it is
    // not the cheapest itself), then the next cheapest where the fuel can be bought now.
    function besides(most: int): var {
        const others = stations.filter(station => station.id !== cheapest?.id);
        const favourite = others.filter(station => station.favourite);
        return favourite.concat(byPrice(others.filter(station => station.selling && !station.favourite))).slice(0, most);
    }

    // The station whose course of the day is drawn: the favourite, else the cheapest, null if
    // nothing has been noted for either.
    readonly property var followed: {
        const noted = stations.filter(station => notes(station.id).length > 0);
        return noted.find(station => station.favourite) ?? byPrice(noted.filter(station => station.selling))[0] ?? null;
    }

    // Reads the clock again when the prices run out, also while no part of the plugin is in view.
    readonly property Timer expiry: Timer {
        onTriggered: root.renew()
    }

    onContentChanged: renew()
    Component.onCompleted: renew()

    // Reads the clock and sets `expiry` for the moment the prices run out.
    function renew() {
        nowMs = Device.now();
        const left = givenMs + maxAgeMs - nowMs;
        expiry.stop();
        if (!(left > 0))
            return;
        // A timer may fire a little early. Then the prices are still there and it is set again.
        expiry.interval = Math.min(left + expiryMarginMs, longestWaitMs);
        expiry.start();
    }

    function byPrice(list: var): var {
        return list.sort((a, b) => a.price - b.price || sortable(a.distance) - sortable(b.distance));
    }

    function entry(station: var): var {
        const price = typeof station[fuel] === "number" ? station[fuel] : NaN;
        const open = station.open === true;
        return {
            "id": station.id ?? "",
            "name": station.brand || station.name || unnamed,
            "street": station.street ?? "",
            "place": station.place ?? "",
            "distance": typeof station.distance_km === "number" ? station.distance_km : NaN,
            "price": price,
            "open": open,
            "favourite": favouriteId !== "" && station.id === favouriteId,
            "selling": open && !isNaN(price)
        };
    }

    function rank(station: var): int {
        if (station.favourite)
            return 0;
        return station.selling ? 1 : 2;
    }

    // A number for sorting. What is not known comes last.
    function sortable(value: real): real {
        return isNaN(value) ? Infinity : value;
    }

    function ordered(list: var): var {
        const key = station => sortable(byDistance ? station.distance : station.price);
        const tie = (a, b) => key(a) === key(b) ? 0 : key(a) - key(b);
        return list.sort((a, b) => rank(a) - rank(b) || tie(a, b) || sortable(a.distance) - sortable(b.distance));
    }

    // The points noted for a station: [time in s, e5, e10, diesel], oldest first.
    function notes(id: string): var {
        // Not `history?.[id]`: qmlformat of Qt 6.8 drops the `?.` in front of a bracket.
        const history = content?.history;
        const points = history !== null && typeof history === "object" ? history[id] : null;
        return Array.isArray(points) ? points.filter(point => Array.isArray(point) && typeof point[0] === "number") : [];
    }

    // The course of the chosen fuel at a station between two moments (ms since 1970) as steps
    // {at, price}: each price holds from `at` until the next step, the last one until `untilMs`
    // (a price noted at `untilMs` itself counts: it is the price of that moment). After a gap
    // (a point without any price: nothing was seen for a while) the course begins anew.
    function course(id: string, fromMs: real, untilMs: real): var {
        const column = fuelKeys.indexOf(fuel) + 1;
        let steps = [];
        let before = NaN;
        for (const point of notes(id)) {
            const at = point[0] * 1000;
            if (at > untilMs)
                continue;
            if (point.slice(1).every(price => price === null)) {
                steps = [];
                before = NaN;
                continue;
            }
            if (typeof point[column] !== "number")
                continue;
            if (at <= fromMs)
                before = point[column];
            else
                steps.push({
                    "at": at,
                    "price": point[column]
                });
        }
        return isNaN(before) ? steps : [
            {
                "at": fromMs,
                "price": before
            }
        ].concat(steps);
    }

    // The course of the followed station over the `spanMs` up to `untilMs`. [] without one.
    function recent(untilMs: real, spanMs: real): var {
        return followed ? course(followed.id, untilMs - spanMs, untilMs) : [];
    }

    // The lowest and the highest price of a course of steps: {low, high}, NaN for both without.
    function range(steps: var): var {
        const prices = steps.map(step => step.price);
        return prices.length > 0 ? {
            "low": Math.min(...prices),
            "high": Math.max(...prices)
        } : {
            "low": NaN,
            "high": NaN
        };
    }

    // What the service sends is not trusted: anything that is not a list counts as an empty one,
    // and entries that are not objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
