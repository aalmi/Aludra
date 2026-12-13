import QtQuick
import Frame

// The words of the waste collection in the language of the frame (texts/<language>.json, German
// the source). The names of the kinds of waste come from the source and are not translated.
Words {
    folder: Qt.resolvedUrl("texts")

    readonly property string title: words.title
    // A collection the source gives no name for.
    readonly property string unnamedKind: words.unnamedKind
    // While no date lies ahead: no data has come yet, or the data the source delivered holds no
    // date ahead (none at all, or all have passed until the next fetch).
    readonly property string loading: words.loading
    readonly property string noDates: words.noDates

    // The sentence while no date lies ahead. `delivered`: the source has delivered dates data.
    function withoutDates(delivered: bool): string {
        return delivered ? noDates : loading;
    }

    // "Beispielweg, Musterstadt". One of them alone where the other is missing.
    function address(street: string, place: string): string {
        if (street === "" || place === "")
            return street + place;
        return text("address", {
            "street": street,
            "place": place
        });
    }
}
