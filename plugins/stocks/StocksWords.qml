import QtQuick
import Frame

// The words of the stocks and the forms of their numbers in the language of the frame: one file
// per language in texts/ (de.json is the source). Numbers come from `Texts`, the place of the
// currency sign and of the percent sign from the sentences of the language.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    readonly property string loading: words.loading
    // Sentences for what went wrong with the last request, by the key in `data.error`.
    readonly property var problems: words.problems
    // A price in each currency the plugin knows. Any other is shown as US dollars.
    readonly property var prices: words.prices

    // What to say while there is no quote to show.
    function withoutQuotes(problem: string): string {
        return problems[problem] ?? loading;
    }

    // The line under the title of the large view: without quotes the sentence above. Beside
    // quotes only when the last request failed, the time the prices are from ("Stand 10:04 Uhr").
    // Otherwise none.
    function largeSubtitle(problem: string, hasQuotes: bool, fetchedMs: real): string {
        if (!hasQuotes)
            return withoutQuotes(problem);
        if (!(problem in problems) || isNaN(fetchedMs))
            return "";
        return Texts.asOf(fetchedMs);
    }

    // "1.048,60 €"
    function price(value: real, currency: string): string {
        return Texts.format(prices[currency] ?? prices.USD, {
            "value": Texts.number(value, 2)
        });
    }

    // "+3,07 %" or "−0,83 %"
    function change(percentage: real): string {
        return text(percentage < 0 ? "fall" : "rise", {
            "value": Texts.number(percentage, 2)
        });
    }

    // "Hoch 186,53"
    function dayHigh(value: real): string {
        return text("dayHigh", {
            "value": Texts.number(value, 2)
        });
    }

    function dayLow(value: real): string {
        return text("dayLow", {
            "value": Texts.number(value, 2)
        });
    }
}
