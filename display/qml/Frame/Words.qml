import QtQuick
import Frame.Host

// The words of a plugin in the language of the frame: one file per language in a folder of the
// plugin (texts/de.json, texts/en.json ...), each a JSON object with the same names. A plugin
// derives its text object from this one, names the folder and reads its words from `words`:
//
//     Words {
//         folder: Qt.resolvedUrl("texts")
//         readonly property string title: words.title
//         function inDays(days: int): string { return counted("inDays", days) }
//     }
//
// A language the plugin does not bring is shown in English, else in German. Sentences with
// values are whole sentences with placeholders ("{name}"), numbers that decide the form are
// plural forms ({"one": ..., "other": ...}). Dates and numbers come from `Texts`.
QtObject {
    property url folder
    // The language everything exists in: German, for a plugin without it English.
    readonly property var sourceWords: {
        for (const language of [Texts.sourceLanguage, "en"]) {
            if (WordFile.exists(folder + "/" + language + ".json"))
                return WordFile.read(folder + "/" + language + ".json");
        }
        return {};
    }
    readonly property var englishWords: Texts.wordsOf(folder, "en", sourceWords)
    // German stays German: English only fills what another language lacks.
    readonly property var words: Texts.language === Texts.sourceLanguage ? sourceWords : Texts.wordsOf(folder, Texts.language, englishWords)

    // "Noch {days} Tage" with {"days": 3}. See Texts.format.
    function text(name: string, values: var): string {
        return Texts.format(words[name] ?? "", values ?? {});
    }

    // The plural form of `name` that fits `count`, with {count} and the values filled in.
    function counted(name: string, count: real, values: var): string {
        return Texts.counted(words[name] ?? {}, count, values);
    }
}
