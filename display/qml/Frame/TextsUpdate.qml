import QtQuick

// The visible texts of the software updates: the page "Softwareupdate" below "Allgemein", the
// question about a new version and the hints over the photo.
// The page for phone and computer has the same in remote/page/js/texts/<language>.json.
// Base of TextsCountry and so of the singleton Texts.
TextsForms {
    readonly property string softwareUpdate: words.softwareUpdate
    readonly property string updateLookNow: words.updateLookNow
    readonly property string updateLastLook: words.updateLastLook
    readonly property string updateAutomatic: words.updateAutomatic
    readonly property string updateChannel: words.updateChannel
    readonly property string updateInstall: words.updateInstall
    readonly property string updateTonight: words.updateTonight
    readonly property string updateNow: words.updateNow
    readonly property string updateLater: words.updateLater
    readonly property string updateCard: words.updateCard
    readonly property string updateFromCard: words.updateFromCard
    readonly property string updateCardHint: words.updateCardHint
    readonly property string updateOwn: words.updateOwn
    readonly property string updateOwnSource: words.updateOwnSource
    readonly property string updateOwnKeys: words.updateOwnKeys
    readonly property string updateOwnHint: words.updateOwnHint
    readonly property string updateOldLayout: words.updateOldLayout
    readonly property string updateAutomaticHint: words.updateAutomaticHint
    readonly property string updateLaterHint: words.updateLaterHint
    readonly property string updateChannelShown: words.updateChannelShown
    readonly property string updateNowTitle: words.updateNowTitle
    readonly property string updateNowText: words.updateNowText
    readonly property string updateQuestionTitle: words.updateQuestionTitle
    readonly property string updateQuestionTonight: words.updateQuestionTonight
    readonly property string updateQuestionNow: words.updateQuestionNow
    readonly property string updateRestarting: words.updateRestarting
    readonly property var updateModes: words.updateModes
    readonly property var updateChannels: words.updateChannels
    // What came of the last look (`device.update.check.result`), where it needs no version.
    readonly property var updateResults: words.updateResults

    // The value of the row "Softwareupdate" under "Allgemein".
    function updateRowValue(update: var): string {
        if (update?.waiting)
            return words.updateRowReady;
        if (update?.available)
            return words.updateRowAvailable;
        return typeof update?.version === "string" ? update.version : "";
    }

    function updateVersionName(version: var): string {
        if (typeof version !== "string" || version === "")
            return words.product;
        return format(words.productVersion, {
            "version": version
        });
    }

    // What runs: a look, or a download from the source or from the card.
    function updateBusy(busy: var): string {
        if (busy.what === "looking")
            return words.updateLooking;
        return format(busy.source === "card" ? words.updateLoadingFromCard : words.updateLoading, {
            "name": updateVersionName(busy.version)
        });
    }

    // The sentence at the top of the page: what runs, what waits, or what came of the last look.
    // `until`: the day "later" ends, as text.
    function updateSummary(update: var, until: string): string {
        if ((update?.busy ?? null) !== null)
            return updateBusy(update.busy);
        if (update?.waiting)
            return twoSentences(format(words.updateLoaded, {
                "name": updateVersionName(update.waiting.version)
            }), updateWhen(update.waiting.when, until));
        if (update?.available)
            return format(update.available.security ? words.updateAvailableSecurity : words.updateAvailable, {
                "name": updateVersionName(update.available.version)
            });
        const check = update?.check ?? null;
        if (check === null)
            return words.updateNeverLooked;
        if (check.result === "failed_before")
            return format(words.updateFailedBefore, {
                "version": check.version
            });
        return updateResults[check.result] ?? words.actionFailed;
    }

    function updateWhen(when: string, until: string): string {
        if (when === "now")
            return words.updateWhenNow;
        if (when !== "later")
            return words.updateWhenTonight;
        return until === "" ? words.updateWhenLater : format(words.updateWhenLaterFrom, {
            "date": until
        });
    }

    // What became of the last update after its start, '' for nothing to tell.
    function updateLast(last: var, dateText: string): string {
        if (!last)
            return "";
        const told = last.result === "updated" ? words.updateLastUpdated : last.result === "fell_back" ? words.updateFellBack : words.updateNotStarted;
        return format(told, {
            "version": last.version,
            "date": dateText
        });
    }

    function updateQuestionText(question: var): string {
        return format(question?.ready ? words.updateQuestionReady : words.updateQuestionAvailable, {
            "name": updateVersionName(question?.version)
        });
    }

    // The lasting hint over the photo after an update, after falling back, or for a card.
    function updateHint(hint: var): string {
        const told = {
            "updated": words.updateHintUpdated,
            "fell_back": words.updateFellBack,
            "card": words.updateHintCard
        }[hint?.kind ?? ""];
        return told === undefined ? "" : format(told, {
            "version": hint.version ?? "",
            "name": updateVersionName(hint.version)
        });
    }

    // What the row of the card says about the bundle on it.
    function updateCardState(card: var): string {
        if (card?.result === null || card?.result === undefined)
            return words.updateCardChecking;
        const found = words.updateCardStates[card.result] ?? "";
        return card.version ? format(words.updateCardVersion, {
            "version": card.version,
            "state": found
        }) : found;
    }
}
