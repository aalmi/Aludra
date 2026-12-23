import QtQuick

// The visible texts of the settings sheet, the question boxes and the keyboard.
// Base of the singleton Texts, on top
// of the texts of the widget page (TextsWidgets).
TextsWidgets {
    readonly property string settings: words.settings
    readonly property string done: words.done
    readonly property string back: words.back
    readonly property string save: words.save
    readonly property string search: words.search
    readonly property string remove: words.remove
    readonly property string add: words.add
    readonly property string on: words.on
    readonly property string off: words.off

    readonly property string sectionPhotos: words.sectionPhotos
    readonly property string sectionSlideshow: words.sectionSlideshow
    readonly property string sectionDisplay: words.sectionDisplay
    readonly property string sectionWidgets: words.sectionWidgets
    readonly property string sectionWifi: words.sectionWifi
    readonly property string sectionGeneral: words.sectionGeneral

    readonly property string addPhotos: words.addPhotos
    readonly property string onlyWithWifi: words.onlyWithWifi
    readonly property string setUpWifi: words.setUpWifi
    readonly property string addPhotosHint: words.addPhotosHint
    readonly property string addPhotosHintWithoutWifi: words.addPhotosHintWithoutWifi
    readonly property string inTheSlideshow: words.inTheSlideshow
    readonly property string photosTotal: words.photosTotal
    readonly property string photosInDevice: words.photosInDevice
    readonly property string photosOnCard: words.photosOnCard
    readonly property string photosOnStick: words.photosOnStick
    readonly property string notPluggedIn: words.notPluggedIn
    readonly property string freeSpaceInDevice: words.freeSpaceInDevice

    readonly property string durationPerPhoto: words.durationPerPhoto
    readonly property string durationShortest: words.durationShortest
    readonly property string durationLongest: words.durationLongest
    readonly property string shuffle: words.shuffle
    readonly property string crossfade: words.crossfade
    readonly property string fullscreen: words.fullscreen
    readonly property string fullscreenZoom: words.fullscreenZoom
    readonly property string fullscreenClock: words.fullscreenClock
    readonly property string fullscreenHint: words.fullscreenHint
    readonly property string fullscreenSchedule: words.fullscreenSchedule
    readonly property string fullscreenScheduleHint: words.fullscreenScheduleHint
    readonly property string fillScreen: words.fillScreen
    readonly property string fillScreenHint: words.fillScreenHint
    readonly property string caption: words.caption
    readonly property string captionHint: words.captionHint
    readonly property string placeNames: words.placeNames
    readonly property string placeNamesLookUp: words.placeNamesLookUp
    readonly property string placeNamesHint: words.placeNamesHint
    readonly property string placeNamesQuestion: words.placeNamesQuestion
    readonly property string placeNamesQuestionText: words.placeNamesQuestionText
    readonly property string placeNamesAllow: words.placeNamesAllow
    readonly property string placeNamesDeny: words.placeNamesDeny
    readonly property string placeService: words.placeService
    readonly property string placeServicePublic: words.placeServicePublic
    readonly property string placeServiceHint: words.placeServiceHint
    readonly property string placeServiceEntryHint: words.placeServiceEntryHint
    readonly property string placeNamesCredit: words.placeNamesCredit

    readonly property string brightness: words.brightness
    readonly property string nightRest: words.nightRest
    readonly property string nightFrom: words.nightFrom
    readonly property string nightUntil: words.nightUntil
    readonly property string nightHint: words.nightHint
    readonly property string rotateScreen: words.rotateScreen
    readonly property string rotateHint: words.rotateHint

    readonly property string arrangement: words.arrangement
    readonly property string barSide: words.barSide
    readonly property string left: words.left
    readonly property string right: words.right
    readonly property string mainArea: words.mainArea
    readonly property string order: words.order
    readonly property string orderHint: words.orderHint
    readonly property string arrangementHint: words.arrangementHint
    readonly property string arrangementHintBelow: words.arrangementHintBelow
    readonly property string mainAreaHint: words.mainAreaHint
    readonly property string widgetFaultyHint: words.widgetFaultyHint
    // Why a plugin has the status `error`, by the part at fault (`fault` of the state, for the
    // display part `display_failure`). Only a description that is not valid cannot be tried again.
    readonly property var pluginFaults: words.pluginFaults
    readonly property string widgetNotDescribed: words.widgetNotDescribed
    readonly property string framePlace: words.framePlace
    readonly property string framePlaceHint: words.framePlaceHint
    readonly property string notSet: words.notSet
    readonly property string notChosen: words.notChosen
    readonly property string clearChoice: words.clearChoice
    readonly property string stored: words.stored
    readonly property string missing: words.missing
    readonly property string removeDate: words.removeDate
    readonly property string newEntry: words.newEntry
    readonly property string removeThisEntry: words.removeThisEntry
    readonly property string position: words.position
    // What may stand between the fields in the row of a list entry. Left over at an end of the
    // row by an empty field, it is dropped.
    readonly property string entrySeparators: words.entrySeparators
    readonly property string secretStoredHint: words.secretStoredHint
    readonly property string secretStored: words.secretStored
    readonly property string secretRevealed: words.secretRevealed
    readonly property string removeSecretTitle: words.removeSecretTitle
    readonly property string removeSecretText: words.removeSecretText
    readonly property string pluginMay: words.pluginMay
    readonly property var permissionTitles: words.permissionTitles
    readonly property var permissionHints: words.permissionHints
    readonly property string glyphUp: words.glyphUp
    readonly property string glyphDown: words.glyphDown
    readonly property string glyphLess: words.glyphLess
    readonly property string glyphMore: words.glyphMore

    readonly property string searchHint: words.searchHint
    readonly property string placeSearchPlaceholder: words.placeSearchPlaceholder
    readonly property string placeSearchHint: words.placeSearchHint
    readonly property string placeNotFound: words.placeNotFound
    readonly property string placeSearchCredit: words.placeSearchCredit
    readonly property string searchTooShort: words.searchTooShort
    readonly property string searching: words.searching
    readonly property string checkingEntry: words.checkingEntry
    readonly property string nothingFound: words.nothingFound
    readonly property string searchBusy: words.searchBusy

    readonly property string notConnected: words.notConnected

    // The name a service for place names is shown under: the public one, or the host of another.
    // The place of a time zone as the database names it: "America/Argentina/Buenos_Aires" ->
    // "Buenos Aires".
    function timeZonePlace(zone: string): string {
        return zone.split("/").pop().replace(/_/g, " ");
    }

    function placeServiceName(address: string): string {
        return address === "" ? placeServicePublic : address.replace(/^https:\/\//, "").split("/")[0];
    }
    readonly property string wifiNotSetUp: words.wifiNotSetUp
    readonly property string wifiNotPresent: words.wifiNotPresent
    readonly property string networks: words.networks
    readonly property string openNetwork: words.openNetwork
    readonly property string scanAgain: words.scanAgain
    readonly property string forgetWifi: words.forgetWifi
    readonly property string password: words.password
    readonly property string connect: words.connect
    readonly property string noWifiAdapter: words.noWifiAdapter
    readonly property string noNetworks: words.noNetworks
    readonly property string noOtherNetworks: words.noOtherNetworks
    readonly property string passwordMissing: words.passwordMissing
    readonly property string connectFailed: words.connectFailed
    readonly property string wifiRemoved: words.wifiRemoved
    readonly property string knownNetwork: words.knownNetwork
    readonly property string knownNetworks: words.knownNetworks
    readonly property string noKnownNetworks: words.noKnownNetworks
    readonly property string connected: words.connected
    readonly property string forgetNetwork: words.forgetNetwork
    readonly property string forgetNetworkTitle: words.forgetNetworkTitle

    readonly property string pairedDevices: words.pairedDevices
    readonly property string pairedDevicesHint: words.pairedDevicesHint
    readonly property string pairWithCode: words.pairWithCode
    readonly property string pairingLinkHint: words.pairingLinkHint
    readonly property string pairingLinkNoAddress: words.pairingLinkNoAddress
    readonly property string pairingLinkExpired: words.pairingLinkExpired
    readonly property string pairingLinkAgain: words.pairingLinkAgain
    readonly property string noPairedDevices: words.noPairedDevices
    readonly property string removeDevice: words.removeDevice
    readonly property string removeDeviceTitle: words.removeDeviceTitle
    readonly property var deviceKinds: words.deviceKinds

    readonly property string languageTitle: words.languageTitle
    readonly property string languageHint: words.languageHint
    readonly property string languageQuestionTitle: words.languageQuestionTitle
    readonly property string languageQuestionText: words.languageQuestionText

    readonly property string addressInWifi: words.addressInWifi
    readonly property string battery: words.battery
    readonly property string freeSpace: words.freeSpace
    readonly property string softwareVersion: words.softwareVersion
    readonly property string about: words.about
    readonly property string aboutLoading: words.aboutLoading
    readonly property string addressHint: words.addressHint
    readonly property string dateAndTime: words.dateAndTime
    readonly property string clockAutomatic: words.clockAutomatic
    readonly property string writeDiagnosis: words.writeDiagnosis
    readonly property string diagnosisHint: words.diagnosisHint
    readonly property string diagnosisRunning: words.diagnosisRunning
    readonly property string diagnosisWritten: words.diagnosisWritten
    readonly property string diagnosisFailed: words.diagnosisFailed
    readonly property string restart: words.restart
    readonly property string hour: words.hour
    readonly property string minute: words.minute
    readonly property string day: words.day
    readonly property string month: words.month
    readonly property string year: words.year
    readonly property string apply: words.apply
    readonly property string clockHintWithWifi: words.clockHintWithWifi
    readonly property string clockHintWithoutWifi: words.clockHintWithoutWifi
    readonly property string timeZone: words.timeZone
    // The regions of the time zone database (`Europe/Berlin`: region `Europe`).
    readonly property var timeZoneRegions: words.timeZoneRegions

    readonly property string restartTitle: words.restartTitle
    readonly property string restartText: words.restartText
    readonly property string restarting: words.restarting
    readonly property string forgetWifiTitle: words.forgetWifiTitle
    readonly property string forget: words.forget

    readonly property string notSaved: words.notSaved
    readonly property string errorUnreachable: words.errorUnreachable
    readonly property string errorRefused: words.errorRefused
    readonly property string errorTooLarge: words.errorTooLarge
    readonly property string errorStorageFull: words.errorStorageFull
    readonly property string errorInService: words.errorInService

    // The character keys of the keyboard by layer, row by row. ⇧ and ⌫ stand for shift and
    // backspace.
    readonly property var keyboardRows: words.keyboardRows
    // What a held key offers: "eéèêë" is the key e with its variants (KeyboardLayout.variantsOf).
    // A list, so that a language replaces those of German instead of adding to them.
    readonly property var keyboardVariants: words.keyboardVariants
    readonly property string keySpace: words.keySpace
    readonly property string keySymbols: words.keySymbols
    readonly property string keyLetters: words.keyLetters
    // The key between the letters of the language and the Latin ones (only where it has its own).
    readonly property string keyOwn: words.keyOwn
    readonly property string keyLatin: words.keyLatin
    readonly property string keyShift: words.keyShift
    readonly property string keyBackspace: words.keyBackspace
    readonly property string passwordDot: words.passwordDot

    function photoCount(count: int): string {
        return counted(words.photoCount, count, null);
    }

    function address(ip: string): string {
        return "http://" + ip;
    }

    function connecting(network: string): string {
        return format(words.connecting, {
            "network": network
        });
    }

    function forgetWifiText(network: string): string {
        return format(words.forgetWifiText, {
            "network": network
        });
    }

    function forgetNetworkText(network: string): string {
        return format(words.forgetNetworkText, {
            "network": network
        });
    }

    function networkForgotten(network: string): string {
        return format(words.networkForgotten, {
            "network": network
        });
    }

    function deviceKind(kind: string): string {
        return deviceKinds[kind] ?? deviceKinds.other;
    }

    // The sentence about a device of a kind from {kind: sentence}, of "other" for one not named.
    function aboutDevice(sentences: var, kind: string): string {
        return sentences[kind] ?? sentences.other;
    }

    function pairedOn(date: string): string {
        return format(words.pairedOn, {
            "date": date
        });
    }

    function removeDeviceText(kind: string): string {
        return aboutDevice(words.removeDeviceTexts, kind);
    }

    function deviceRemoved(kind: string): string {
        return aboutDevice(words.devicesRemoved, kind);
    }

    function devicePaired(kind: string): string {
        return aboutDevice(words.devicesPaired, kind);
    }

    function notSavedBecause(reason: string): string {
        return twoSentences(notSaved, reason);
    }

    function entryAdded(name: string): string {
        return format(words.entryAdded, {
            "name": name
        });
    }

    // The row of a list entry in which nothing can be read.
    function entryNumber(position: int): string {
        return format(words.entryNumber, {
            "position": position
        });
    }

    // "2 von 5"
    function positionOf(position: int, count: int): string {
        return format(words.positionOf, {
            "position": position,
            "count": count
        });
    }

    // Einstellungen -> Allgemein: when the device last started and how the run before ended
    // (device.last_start of the state). The same words as on the page for phone and computer.
    readonly property string lastStart: words.lastStart
    readonly property var previousEnds: words.previousEnds

    function previousEnd(end: string): string {
        return previousEnds[end] ?? "";
    }
}
