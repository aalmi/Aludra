import QtQuick

// The forms of dates, times and numbers in the language and country of the frame. Names of
// months and days, the time of day, digits and separators come from the locale. The order of a
// date comes from the texts of the language (`formats`, with the letters of Qt: d, ddd, dddd,
// MMMM, yyyy). Nothing is put together by hand. Base of the singleton Texts.
TextsLanguage {
    readonly property var formats: words.formats
    readonly property int msPerDay: 86400000
    // A year with a 29th of February, for a day that names none.
    readonly property int leapYear: 2000
    readonly property list<string> months: Array.from({
        "length": 12
    }, (unused, index) => locale.standaloneMonthName(index, Locale.LongFormat))

    // "07", for values a machine reads (a time of day in a setting). `shownTwoDigits` for the eye.
    function twoDigits(value: int): string {
        return String(value).padStart(2, "0");
    }

    function shownTwoDigits(value: int): string {
        return digits(twoDigits(value));
    }

    function dated(ms: real, pattern: string): string {
        return new Date(ms).toLocaleDateString(locale, pattern);
    }

    // How a time of day is written, in the letters of Qt ("HH:mm", "h:mm AP"): as the country
    // counts the hours, unless the language always counts 24 of them (`meta.clock` "24", Arabic).
    // Every time of day of the frame is formed by it.
    readonly property string clockPattern: {
        const usual = locale.timeFormat(Locale.ShortFormat);
        return meta.clock === "24" ? withoutDayPeriod(usual).replace(/h/g, "H") : usual;
    }
    readonly property bool twelveHours: /a/i.test(clockPattern)

    function withoutDayPeriod(pattern: string): string {
        return pattern.replace(/\s*a+p*\s*/i, "");
    }

    // "10:09", with the half of the day where the country counts twelve hours ("10:09 AM").
    function clockTime(ms: real): string {
        return new Date(ms).toLocaleTimeString(locale, clockPattern);
    }

    // The same without the half of the day ("10:09"), and that half alone ("AM", "" where the
    // country counts 24 hours): for a clock that sets them apart. The half is taken from the
    // whole time: without it in the pattern, Qt counts the hours to 23.
    function clockDigits(ms: real): string {
        return twelveHours ? clockTime(ms).replace(dayPeriod(ms), "").trim() : clockTime(ms);
    }

    function dayPeriod(ms: real): string {
        return twelveHours ? new Date(ms).toLocaleTimeString(locale, "AP") : "";
    }

    // A full hour, the one `ms` lies in: "23 Uhr", "23:00", "23 h", "11 PM" where the country
    // counts twelve hours. For the columns of a forecast and for rough times ("gegen 4 Uhr").
    function hourOfDay(ms: real): string {
        const hour = new Date(ms);
        hour.setMinutes(0, 0, 0);
        if (twelveHours)
            return hour.toLocaleTimeString(locale, clockPattern.replace(/[:.]m+/, ""));
        return format(words.hourOfDay, {
            "hour": hour.getHours(),
            "time": clockTime(hour.getTime())
        });
    }

    // "36"
    function clockSeconds(ms: real): string {
        return shownTwoDigits(new Date(ms).getSeconds());
    }

    // "23:00 Uhr" for the time of day "23:00" as a setting stores it.
    function timeOfDay(time: string): string {
        const parts = time.split(":").map(Number);
        return timeOfDayAt(new Date(leapYear, 0, 1, parts[0], parts[1]).getTime());
    }

    function timeOfDayAt(ms: real): string {
        return format(words.timeOfDay, {
            "time": clockTime(ms)
        });
    }

    // "24. Juni"
    function dayMonth(ms: real): string {
        return dated(ms, formats.dayMonth);
    }

    // "Mittwoch, 24. Juni"
    function longDate(ms: real): string {
        return dated(ms, formats.longDate);
    }

    // "Mittwoch, 25. November 2026"
    function longDateWithYear(ms: real): string {
        return dated(ms, formats.longDateWithYear);
    }

    // "3. Mai 2025"
    function fullDate(ms: real): string {
        return dated(ms, formats.fullDate);
    }

    // "24.06.2026"
    function numericDate(ms: real): string {
        return dated(ms, formats.numericDate);
    }

    // "24.06.2026, 10:09 Uhr"
    function dateAndClock(ms: real): string {
        return format(words.dateAndClock, {
            "date": numericDate(ms),
            "time": timeOfDayAt(ms)
        });
    }

    // "Stand 10:04 Uhr": when what is shown was fetched.
    function asOf(ms: real): string {
        return format(words.asOf, {
            "time": timeOfDayAt(ms)
        });
    }

    // The parts of a day as a `date` setting stores it: "2027-12-24" gives {year, month, day},
    // "12-24" (a day without a year) {month, day}. Null for anything else, also for "" (not set).
    function dateParts(value: var): var {
        const found = /^(?:(\d{4})-)?(\d{2})-(\d{2})$/.exec(typeof value === "string" ? value : "");
        if (found === null)
            return null;
        const parts = {
            "month": Number(found[2]),
            "day": Number(found[3])
        };
        if (found[1] !== undefined)
            parts.year = Number(found[1]);
        return parts;
    }

    // The other way round: {year, month, day} gives "2027-12-24", {month, day} gives "12-24".
    function dateValue(parts: var): string {
        return (parts.year === undefined ? "" : parts.year + "-") + twoDigits(parts.month) + "-" + twoDigits(parts.day);
    }

    // "24. Dezember 2027" for "2027-12-24", "24. Dezember" for "12-24", "" for a day not set.
    function dateText(value: var): string {
        const parts = dateParts(value);
        if (parts === null)
            return "";
        const day = new Date(parts.year ?? leapYear, parts.month - 1, parts.day).getTime();
        return parts.year === undefined ? dayMonth(day) : fullDate(day);
    }

    // The build stamp "2026-06-01" as "01.06.2026". Anything else as it is.
    function softwareDate(stamp: string): string {
        const parts = /^\d{4}-\d\d-\d\d$/.test(stamp) ? dateParts(stamp) : null;
        return parts === null ? stamp : numericDate(new Date(parts.year, parts.month - 1, parts.day).getTime());
    }

    // "Mi": from the language file (`formats.weekdaysShort`, Sunday first), as short as a column
    // of days needs it. The locale writes some of them out in full (Arabic).
    function weekdayShort(ms: real): string {
        return formats.weekdaysShort[new Date(ms).getDay()];
    }

    // Whole days from the day of `nowMs` to the day of `ms`. 0 = the same day.
    function daysAhead(ms: real, nowMs: real): int {
        const day = new Date(ms);
        const now = new Date(nowMs);
        const from = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
        return Math.round((Date.UTC(day.getFullYear(), day.getMonth(), day.getDate()) - from) / msPerDay);
    }

    // "Fr, 26. Juni"
    function weekdayAndDay(ms: real): string {
        return format(words.weekdayAndDay, {
            "weekday": weekdayShort(ms),
            "date": dayMonth(ms)
        });
    }

    // "Heute", "Morgen" or "Fr, 26. Juni"
    function relativeDay(ms: real, nowMs: real): string {
        const ahead = daysAhead(ms, nowMs);
        if (ahead === 0)
            return words.today;
        return ahead === 1 ? words.tomorrow : weekdayAndDay(ms);
    }

    // "1.048,60". Negative numbers with the minus sign of the language, unless they round to
    // zero ("0,00", not "−0,00").
    function number(value: real, decimals: int): string {
        const amount = Math.abs(value);
        const shown = amount.toLocaleString(locale, "f", decimals);
        return (value < 0 && Number(amount.toFixed(decimals)) !== 0 ? words.minus : "") + shown;
    }

    // A whole number without marks between the thousands ("2026", "٢٠٢٦").
    function plainNumber(value: int): string {
        return digits(String(value));
    }

    // "5,2 GB" above 1024 MB, otherwise "812 MB"
    function storage(megabytes: int): string {
        if (megabytes > 1024)
            return format(words.gigabytes, {
                "value": number(megabytes / 1024, 1)
            });
        return format(words.megabytes, {
            "value": megabytes
        });
    }

    // "10 Sekunden", "1 Minute", "5 Minuten", "1 Stunde". The word follows the rounded number.
    function duration(seconds: int): string {
        if (seconds < 60)
            return counted(words.durationSeconds, seconds, null);
        const minutes = Math.round(seconds / 60);
        if (minutes < 60)
            return counted(words.durationMinutes, minutes, null);
        return counted(words.durationHours, Math.round(seconds / 3600), null);
    }

    function degrees(angle: int): string {
        return format(words.degrees, {
            "value": angle
        });
    }

    function percent(value: int, charging: bool): string {
        return format(charging ? words.percent : words.percentNotCharging, {
            "value": value
        });
    }
}
