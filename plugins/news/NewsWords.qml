import QtQuick
import Frame

// The words of the news in the language of the frame: one file per language in texts/ (de.json
// is the source). Headlines, sources and the names of photographers are content and stay as the
// source writes them.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string breaking: words.breaking
    readonly property string next: words.next
    // Said by the large view in place of the items while the chosen category has none.
    readonly property string noItems: words.noItems
    // Names of the categories by their key in the settings.
    readonly property var categories: words.categories
    readonly property string listSeparator: words.listSeparator

    function category(key: string): string {
        return categories[key] ?? key;
    }

    // "Foto: Beispielbild"
    function credit(name: string): string {
        return text("credit", {
            "name": name
        });
    }

    // The parts that are not empty, one after the other.
    function listed(parts: var): string {
        return parts.filter(part => part !== "").join(listSeparator);
    }

    // "Beispielnachrichten, Foto: Beispielbild"
    function sourceLine(item: var): string {
        return listed([item.source, item.credit !== "" ? credit(item.credit) : ""]);
    }

    // "Beispielnachrichten (nachrichten.example)": the source with the address it is at home at.
    function sourceWithSite(item: var): string {
        if ((item.site ?? "") === "" || item.source === "")
            return item.source;
        return text("sourceWithSite", {
            "source": item.source,
            "site": item.site
        });
    }

    // "Meldung 1 von 5, Schlagzeilen, Beispielnachrichten (nachrichten.example), Foto: Beispielbild"
    function footerLine(item: var, position: int, count: int, categoryKey: string): string {
        const counted = text("position", {
            "position": position + 1,
            "count": count
        });
        return listed([counted, category(categoryKey), sourceWithSite(item), item.credit !== "" ? credit(item.credit) : ""]);
    }
}
