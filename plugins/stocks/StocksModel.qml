import QtQuick
import Frame

// The one place that knows the shape of the stocks `data` (README.md of this plugin). `data` is
// in US dollars. Amounts are converted here when the settings ask for euros and the rate is known.
QtObject {
    id: root

    property var content: null
    property var settings: ({})
    // The time of the device as the model last read it: when `data` arrived and when the next
    // price ran out. The data part drops old prices only when it runs, and it does not run while
    // the network is down. So the model drops them itself, with the clock of the device.
    property real nowMs: Device.now()
    // How long a price may be shown after it was fetched (`MAX_AGE_S` of source.py).
    readonly property real maxAgeMs: 2 * 3600 * 1000
    readonly property int expiryMarginMs: 1000
    // The longest interval a timer takes (2^31 - 1 ms, about 24 days).
    readonly property int longestWaitMs: 2147483647

    readonly property real rate: typeof content?.usd_to_eur === "number" ? content.usd_to_eur : NaN
    readonly property bool euros: settings?.currency !== "usd" && !isNaN(rate)
    readonly property string currency: euros ? "EUR" : "USD"
    // When the quotes were fetched (all of them, for data without the time of each price).
    readonly property real quotesMs: time(content?.fetched?.quotes)
    // The quotes of `data` with the time of each in ms. Those that ran out are left out.
    readonly property var current: records(content?.quotes).map(quote => ({
                "quote": quote,
                "atMs": isNaN(time(quote.fetched)) ? quotesMs : time(quote.fetched)
            })).filter(entry => nowMs - entry.atMs < maxAgeMs)
    // Result of the last request: "" (fine), "key_rejected", "rate_limited", "unavailable" or
    // "no_quotes". Prices that ran out while no request could be made count as "unavailable".
    readonly property string problem: {
        const word = typeof content?.error === "string" ? content.error : "";
        return word === "" && current.length === 0 && records(content?.quotes).length > 0 ? "unavailable" : word;
    }
    // When the oldest of the prices that are shown was fetched, in milliseconds. NaN if not known.
    readonly property real fetchedMs: current.length > 0 ? Math.min(...current.map(entry => entry.atMs)) : NaN
    // {symbol, name, price, change (percent), high and low of the day (NaN if unknown)}
    readonly property var quotes: current.map(entry => entry.quote).map(quote => ({
                "symbol": quote.symbol ?? "",
                "name": quote.name ?? "",
                "price": amount(quote.price_usd),
                "change": quote.change_percent ?? 0,
                "high": amount(quote.high_usd),
                "low": amount(quote.low_usd)
            }))
    // Reads the clock again when the next of the prices runs out, also while no part of the
    // plugin is in view.
    readonly property Timer expiry: Timer {
        onTriggered: root.renew()
    }

    onContentChanged: renew()
    Component.onCompleted: renew()

    // Reads the clock and sets `expiry` for the next moment a price that is shown runs out.
    function renew() {
        nowMs = Device.now();
        // `current` is not there yet when the first content arrives while the model is made.
        const next = Math.min(...(current ?? []).map(entry => entry.atMs + maxAgeMs));
        expiry.stop();
        if (!isFinite(next))
            return;
        // A timer may fire a little early. Then the price is still there and the timer is set again.
        expiry.interval = Math.min(next - nowMs + expiryMarginMs, longestWaitMs);
        expiry.start();
    }

    // An amount of `data` in the currency that is shown. NaN if it is not known.
    function amount(dollars: var): real {
        if (typeof dollars !== "number")
            return NaN;
        return euros ? dollars * rate : dollars;
    }

    // Unix seconds of `data` as ms since 1970. NaN for anything that is no time.
    function time(seconds: var): real {
        return Number.isInteger(seconds) && seconds > 0 ? seconds * 1000 : NaN;
    }

    // What the service sends is not trusted: anything that is not a list counts as an empty one,
    // and entries that are not objects are left out.
    function records(value: var): var {
        return Array.isArray(value) ? value.filter(entry => entry !== null && typeof entry === "object") : [];
    }
}
