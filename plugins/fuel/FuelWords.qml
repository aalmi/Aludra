import QtQuick
import Frame

// The words of the fuel prices and the forms of their numbers in the language of the frame: one
// file per language in texts/ (de.json is the source). Numbers and times come from `Texts`,
// sentences with values are whole sentences with placeholders.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property var fuels: words.fuels
    readonly property var fuelsShort: words.fuelsShort
    readonly property string unnamed: words.unnamed
    readonly property string closed: words.closed
    readonly property string closedShort: words.closedShort
    readonly property string noPrice: words.noPrice
    readonly property string separator: words.separator
    readonly property string chartNow: words.chartNow
    readonly property string chartHigh: words.chartHigh
    readonly property string chartLow: words.chartLow
    readonly property string noCourse: words.noCourse
    readonly property var orders: words.orders
    // The licence of the source asks for its name (README.md of this plugin).
    readonly property string credit: words.credit
    // Sentences for what went wrong with the last request, by the key in `data.error`.
    readonly property var problems: words.problems
    readonly property string loading: words.loading
    readonly property string nothingNearby: words.nothingNearby

    // What to say while there is no station to show.
    function withoutStations(problem: string, fetched: bool): string {
        return problems[problem] ?? (fetched ? nothingNearby : loading);
    }

    function fuel(key: string): string {
        return fuels[key] ?? "";
    }

    function fuelShort(key: string): string {
        return fuelsShort[key] ?? "";
    }

    // Thousandths of a euro. Prices at German pumps end in a raised third decimal.
    function thousandths(euros: real): int {
        return Math.round(euros * 1000);
    }

    // "1,65" of 1.659 (the digits before the raised one). "–" without a price.
    function priceMain(euros: real): string {
        return isNaN(euros) ? noPrice : Texts.number(Math.floor(thousandths(euros) / 10) / 100, 2);
    }

    // "9" of 1.659. "" without a price.
    function priceRaised(euros: real): string {
        return isNaN(euros) ? "" : Texts.plainNumber(thousandths(euros) % 10);
    }

    // "0,8 km", from ten kilometres on "12 km"
    function distance(km: real): string {
        return text("distance", {
            "value": Texts.number(km, km < 10 ? 1 : 0)
        });
    }

    // "1,4 km", "1,4 km · geschlossen", "geschlossen", or "zu" where room is short
    function aside(km: real, open: bool, brief: bool): string {
        if (!open && brief)
            return closedShort;
        if (isNaN(km))
            return open ? "" : closed;
        return open ? distance(km) : text("distanceClosed", {
            "distance": distance(km)
        });
    }

    // "Spreetank · 1,4 km"
    function nameAndDistance(name: string, km: real): string {
        return isNaN(km) ? name : text("nameAndDistance", {
            "name": name,
            "distance": distance(km)
        });
    }

    // "Super E5, am günstigsten"
    function cheapest(fuelKey: string): string {
        return text("cheapest", {
            "fuel": fuel(fuelKey)
        });
    }

    // "Gerade hat keine Tankstelle mit Super E5 geöffnet."
    function noneOpen(fuelKey: string): string {
        return text("noneOpen", {
            "fuel": fuel(fuelKey)
        });
    }

    // "Berlin · 5 km · Stand 10:04 Uhr". A part that is not known is left out.
    function where(place: string, radiusKm: real, fetchedMs: real): string {
        const parts = [place, isNaN(radiusKm) ? "" : text("distance", {
                "value": Texts.number(radiusKm, 0)
            }), isNaN(fetchedMs) ? "" : Texts.asOf(fetchedMs)];
        return parts.filter(part => part !== "").join(separator);
    }

    // "Spreetank, letzte 24 Stunden"
    function chartCaption(name: string): string {
        return text("chartCaption", {
            "name": name
        });
    }

    // "18 Uhr", "18:00", "6 PM" for a full hour, given in ms since 1970.
    function chartHour(ms: real): string {
        return Texts.hourOfDay(ms);
    }

    // "Alle 24 Tankstellen", "Eine Tankstelle"
    function allStations(count: int): string {
        return counted("allStations", count, null);
    }

    // "Super E5 · nach Preis · 1–8 von 24"
    function gridSubtitle(fuelKey: string, byDistance: bool, first: int, shown: int, count: int): string {
        const parts = [fuel(fuelKey), orders[byDistance ? "distance" : "price"], shownRange(first, shown, count)];
        return parts.filter(part => part !== "").join(separator);
    }

    // "1–5 von 23", or "" while everything fits one page
    function shownRange(first: int, shown: int, count: int): string {
        return shown >= count ? "" : text("shownRange", {
            "first": first + 1,
            "last": first + shown,
            "count": count
        });
    }
}
