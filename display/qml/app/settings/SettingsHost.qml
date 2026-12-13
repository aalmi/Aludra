import QtQuick
import Frame
import ".."

// What every page of the settings works with: the state of the service, the changes on their
// way, the requests, the descriptions of the plugins, and the wishes a page has to the sheet
// (another page, a hint, a question). The sheet owns one and hands it to its pages.
Item {
    id: root

    property ServiceState serviceState
    // One column (portrait): first the list of the sections, then a section.
    property bool narrow: false
    // True while the sheet is open.
    property bool active: false
    readonly property alias client: client
    readonly property alias edits: edits
    readonly property alias descriptions: descriptions
    readonly property var device: serviceState.device
    readonly property var wifi: device.wifi ?? ({})
    readonly property string language: serviceState.context.language ?? "de"
    readonly property string country: serviceState.context.country ?? ""
    // The address of the frame in the home network, or "".
    readonly property string address: wifi.connected === true ? wifi.address ?? "" : ""

    // `page` is the name of a page file without ".qml". `properties` are set on the page.
    signal pushRequested(page: string, properties: var)
    signal popRequested
    signal sectionRequested(name: string)
    signal noticeRequested(message: string)
    // See ConfirmDialog.ask().
    signal questionRequested(question: var, action: var)
    signal announcementRequested(title: string)

    function push(page: string, properties = {}) {
        pushRequested(page, properties);
    }

    function pop() {
        popRequested();
    }

    function notify(message: string) {
        noticeRequested(message);
    }

    function ask(question: var, action: var) {
        questionRequested(question, action);
    }

    // The text for the language of the frame from {language: text}. Otherwise English, German,
    // or whatever there is.
    function localized(texts: var): string {
        if (texts === undefined || texts === null)
            return "";
        return texts[language] ?? texts.en ?? texts.de ?? Object.values(texts)[0] ?? "";
    }

    // The name of a plugin of the state.
    function pluginName(plugin: var): string {
        return typeof plugin?.name === "string" ? plugin.name : plugin?.id ?? "";
    }

    // What the value of one field says in the row of a list entry: text as typed, number and
    // day in the form of the surface, the name of the chosen option, and for a switch the name
    // of the field while it is on.
    function fieldText(field: var, value: var): string {
        if (field.type === "date")
            return Texts.dateText(value);
        if (field.type === "number")
            return typeof value === "number" ? Texts.number(value, 0) : "";
        if (field.type === "switch")
            return value === true ? localized(field.label) : "";
        if (field.type === "choice")
            return localized((field.options ?? []).find(option => option.value === value)?.label);
        return typeof value === "string" ? value : "";
    }

    // The row of an entry of a `list` setting: its pattern `item` with every "{key}" replaced by
    // what the field says. Separators an empty field leaves at an end are dropped. An entry in
    // which nothing can be read is named by its place (from 1). The page for phone and computer
    // builds the same row (remote/page/js/list_entries.js).
    function entryTitle(spec: var, entry: var, position: int): string {
        const fields = spec.fields ?? [];
        const filled = (spec.item ?? "").replace(/\{([^{}]*)\}/g, (whole, key) => {
            const field = fields.find(candidate => candidate.key === key);
            return field === undefined ? whole : fieldText(field, (entry ?? {})[key]);
        });
        const kept = Array.from(filled);
        while (kept.length > 0 && Texts.entrySeparators.includes(kept[0]))
            kept.shift();
        while (kept.length > 0 && Texts.entrySeparators.includes(kept[kept.length - 1]))
            kept.pop();
        return kept.length > 0 ? kept.join("") : Texts.entryNumber(position);
    }

    SettingsClient {
        id: client

        serviceState: root.serviceState
    }

    Edits {
        id: edits

        serviceState: root.serviceState
        client: client
        onFailed: message => root.notify(message)
    }

    PluginDescriptions {
        id: descriptions

        serviceState: root.serviceState
        client: client
        active: root.active
    }
}
