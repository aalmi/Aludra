import QtQuick
import Frame.Host

// The language of the frame: its texts from one file per language (texts/<language>.json), and
// what a sentence needs that names a value: placeholders, plural forms, the digits of the
// language and the mixing of writing directions. The
// German file is the source: a text another language lacks is taken from it. Base of the
// singleton Texts.
QtObject {
    // Set by the app from the state (`context.language`, `context.country`).
    property string language: sourceLanguage
    property string country: "DE"
    readonly property string sourceLanguage: "de"
    readonly property url folder: Qt.resolvedUrl("texts")
    readonly property var sourceWords: WordFile.read(folder + "/" + sourceLanguage + ".json")
    readonly property var words: wordsOf(folder, language, sourceWords)
    // `direction` (ltr, rtl), `numbering` (latn, arab), `plural` (the family of the plural
    // forms) and `clock` (country, 24), as service/frame_service/languages.json has them.
    readonly property var meta: words.meta ?? ({})
    readonly property bool rightToLeft: meta.direction === "rtl"
    // The forms of the language in the country of the frame, in the country Qt takes for the
    // language where it does not know the pair. A language with digits of its own keeps them in
    // every country.
    readonly property var locale: {
        const usual = Qt.locale(language);
        const wanted = Qt.locale(language + "_" + country);
        const fits = wanted.name.startsWith(language) && (meta.numbering !== "arab" || wanted.zeroDigit === arabicDigits[0]);
        return fits ? wanted : usual;
    }
    readonly property string arabicDigits: "٠١٢٣٤٥٦٧٨٩"
    // First strong isolate and its end: what stands between them keeps its own direction and
    // does not reorder what stands around it.
    readonly property string isolateStart: "\u2068"
    readonly property string isolateEnd: "\u2069"
    readonly property var leftToRightText: /[A-Za-z0-9\u00c0-\u024f]/
    readonly property var rightToLeftText: /[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]/

    // The texts of a language from a folder of files, on top of those of the source language:
    // what the language lacks stays in the source language. Plugins read theirs with it (Words).
    function wordsOf(directory: url, wanted: string, source: var): var {
        const file = directory + "/" + wanted + ".json";
        if (wanted === sourceLanguage || !WordFile.exists(file))
            return source;
        return merged(source, WordFile.read(file));
    }

    function merged(base: var, over: var): var {
        const result = Object.assign({}, base);
        for (const key in over) {
            const both = isMap(base[key]) && isMap(over[key]);
            result[key] = both ? merged(base[key], over[key]) : over[key];
        }
        return result;
    }

    function isMap(value: var): bool {
        return typeof value === "object" && value !== null && !Array.isArray(value);
    }

    // "Verbinde mit {network} …" with {"network": "Heimnetz"}: every {name} is replaced by its
    // value. A number gets the digits of the language, a text keeps its own direction.
    function format(template: string, values: var): string {
        return template.replace(/\{(\w+)\}/g, (whole, name) => {
            const value = values[name];
            if (value === undefined)
                return whole;
            return typeof value === "number" ? digits(String(value)) : isolated(String(value));
        });
    }

    // Two sentences one after the other, as the language writes them. Values that are whole
    // sentences of this language are not isolated.
    function twoSentences(first: string, second: string): string {
        // By functions: a "$" in a sentence (a name in it) stays as it is.
        return words.twoSentences.replace("{first}", () => first).replace("{second}", () => second);
    }

    // The form of {"one": "1 Foto", "other": "{count} Fotos"} that fits a number, filled in.
    function counted(forms: var, count: real, values: var): string {
        const form = forms[pluralForm(count)] ?? forms.other ?? "";
        return format(form, Object.assign({
            "count": count
        }, values ?? {}));
    }

    // The plural category of a number in this language (Unicode CLDR): zero, one, two, few,
    // many or other.
    function pluralForm(count: real): string {
        const amount = Math.abs(count);
        if (meta.plural === "one_below_two")
            return amount < 2 ? "one" : "other";
        if (meta.plural !== "arabic" || !Number.isInteger(amount))
            return amount === 1 ? "one" : "other";
        if (amount <= 2)
            return ["zero", "one", "two"][amount];
        const rest = amount % 100;
        return rest >= 3 && rest <= 10 ? "few" : rest >= 11 ? "many" : "other";
    }

    // Whether the word for `count` says the number by itself, so that no figure stands beside it:
    // the forms one and two of Arabic name exactly one and two (يوم, يومان) and take no number.
    function wordSaysCount(count: real): bool {
        const form = pluralForm(count);
        return meta.plural === "arabic" && (form === "one" || form === "two");
    }

    // "2026" as "٢٠٢٦" where the language writes its own digits.
    function digits(text: string): string {
        if (meta.numbering !== "arab")
            return text;
        return text.replace(/[0-9]/g, digit => arabicDigits[Number(digit)]);
    }

    // Text as a search compares it: lower case, without accents and without the vowel signs,
    // the Quranic marks and the stretching of Arabic, so that "Müll", "MÜLL" and "mull" find the
    // same (as the page for phone and computer does).
    function searchable(text: string): string {
        return text.normalize("NFD").replace(/[\u0300-\u036f\u0610-\u061a\u0640\u064b-\u065f\u0670]/g, "").toLowerCase();
    }

    // A value inside a sentence: wrapped so that a Latin name in an Arabic sentence (or the
    // other way round) neither turns the sentence around nor is torn apart by it.
    function isolated(text: string): string {
        const foreign = rightToLeft ? leftToRightText : rightToLeftText;
        return foreign.test(text) ? isolateStart + text + isolateEnd : text;
    }
}
