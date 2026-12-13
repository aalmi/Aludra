pragma Singleton
import QtQuick

// The visible texts of the frame in its language, and the forms of dates and numbers (TextsForms).
// The texts lie in one file per language (texts/<language>.json). The properties here name
// them, so that a name that does not exist is found by qmllint. The texts of the settings are
// the base (TextsSettings). Plugins keep their own words in their own files (Words) and use the
// forms from here.
TextsSettings {
    readonly property string photos: words.photos
    readonly property string noPhotosTitle: words.noPhotosTitle
    readonly property string noPhotosText: words.noPhotosText
    readonly property string pin: words.pin
    readonly property string pinned: words.pinned
    readonly property string serviceUnreachable: words.serviceUnreachable
    readonly property string actionFailed: words.actionFailed
    readonly property string batteryWeakCharger: words.batteryWeakCharger
    readonly property string batteryShutdown: words.batteryShutdown
    readonly property string cancel: words.cancel
    readonly property string shutdownQuestion: words.shutdownQuestion
    readonly property string shutdownHint: words.shutdownHint
    readonly property string shutdownConfirm: words.shutdownConfirm
    readonly property string shuttingDown: words.shuttingDown
    readonly property string pairingTitle: words.pairingTitle
    readonly property string pairingHint: words.pairingHint
    // A narrow space between the groups of digits of a code. No text.
    readonly property string thinSpace: "\u2009"
    readonly property string today: words.today
    readonly property string tomorrow: words.tomorrow
    readonly property string minus: words.minus
    readonly property list<string> pluginErrors: ["setup", "faulty_plugin", "entry_refused"]

    // What a screen reader says of the settings symbol of a large view.
    function widgetSettings(name: string): string {
        return format(words.widgetSettings, {
            "name": name
        });
    }

    // What a screen reader says of the symbol of a widget in the dock.
    function showWidget(name: string): string {
        return format(words.showWidget, {
            "name": name
        });
    }

    function pluginLoading(name: string): string {
        return format(words.pluginLoading, {
            "name": name
        });
    }

    function pluginNeedsSetup(name: string): string {
        return format(words.pluginNeedsSetup, {
            "name": name
        });
    }

    function pluginUnavailable(name: string): string {
        return format(words.pluginUnavailable, {
            "name": name
        });
    }

    // The sentence to a warning of the battery (device.battery.warning). "" for none or one
    // this display does not know yet.
    function batteryNotice(warning: var, percent: var): string {
        if (warning === "low")
            return format(words.batteryLow, {
                "percent": Number(percent)
            });
        if (warning === "weak_charger")
            return batteryWeakCharger;
        return warning === "shutdown" ? batteryShutdown : "";
    }

    // "Gültig noch 1:45" for the seconds a code is valid still.
    function validFor(seconds: int): string {
        return format(words.validFor, {
            "time": digits(Math.floor(seconds / 60) + ":" + twoDigits(seconds % 60))
        });
    }

    // The sentence to an error the service answered with (`error.code` and the values beside
    // it). "" for a code this display has no sentence for. The German `message`
    // is only a note for people reading the API, except where a plugin speaks: its sentences
    // come in the language of the frame already (`setup`, `faulty_plugin`, `entry_refused`).
    function errorText(error: var): string {
        const code = error?.code ?? "";
        if (pluginErrors.includes(code))
            return typeof error.message === "string" ? error.message : "";
        const sentence = words.errors[code];
        return typeof sentence === "string" ? format(sentence, error) : "";
    }

    // The sentence to a request that failed with `status` (0: no answer at all) and `error` from
    // the service: its own sentence to the code, otherwise one by the status.
    function requestProblem(status: int, error: var): string {
        const own = errorText(error);
        const general = {
            "0": errorUnreachable,
            "403": errorRefused,
            "413": errorTooLarge,
            "507": errorStorageFull
        };
        const serviceFault = 500;
        return own || general[status] || (status >= serviceFault ? errorInService : actionFailed);
    }

    // The question before a change of country, from what the service says the change would do
    // (`GET /api/v2/countries/<code>/effect`): the widgets it switches off and those it brings back.
    function countryChangeFor(effect: var): string {
        const names = list => Array.isArray(list) ? list.map(plugin => String(plugin?.name ?? plugin?.id)) : [];
        const off = names(effect?.would_pause);
        const back = names(effect?.would_return);
        return countryChangeText(listed(off), off.length, listed(back), back.length);
    }

    // The service could not say what a change of country would do: nothing changed, and why
    // (`sentence`, the one to `error`, or for a country it does not know one of its own).
    function countryNotChanged(sentence: string, error: var): string {
        return notSavedBecause(error?.code === "not_found" ? countryUnknown : sentence);
    }
}
