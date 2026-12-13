import QtQuick
import FrameTest
import Frame as Frame
import ".."

// The stocks: German forms of the numbers, the mapping of `data`, and the pages of the card.
Item {
    id: root

    // When the prices were fetched, Unix seconds. The clock stands ten minutes later.
    readonly property int fetchedS: 1782288000
    readonly property real runsOutMs: (fetchedS + 7200) * 1000
    readonly property var example: ({
            "quotes": ["NRDL", "HAFN", "ALPQ", "KRNK", "LMNA"].map((symbol, position) => ({
                        "symbol": symbol,
                        "name": "Beispiel " + symbol,
                        "price_usd": 100 + position,
                        "change_usd": 1,
                        "change_percent": position % 2 === 0 ? 3.07 : -0.83,
                        "high_usd": 110,
                        "low_usd": null,
                        "previous_close_usd": 99
                    })),
            "usd_to_eur": 0.5,
            "fetched": {
                "quotes": 1782288000,
                "rate": 1782280000
            },
            "error": null
        })

    width: 600
    height: 400

    StocksWords {
        id: words
    }

    // The same words from a folder of the test: German and a few Spanish ones.
    StocksWords {
        id: sampleWords

        folder: Qt.resolvedUrl("words-sample")
    }

    StocksLook {
        id: look
    }

    StocksModel {
        id: model

        content: root.example
    }

    Card {
        id: card

        width: 255
        height: 170
        content: root.example
    }

    Detail {
        id: detail

        x: 270
        width: 330
        height: 400
        content: root.example
    }

    Card {
        id: narrowCard

        y: 175
        width: 145
        height: 220
        content: root.example
    }

    PluginTestCase {
        name: "Stocks"

        // Sets the clock of the device and lets every model read it.
        function standClock(ms: real) {
            Frame.Device.frozenNowMs = ms;
            for (const stocks of [model, card.stocks, detail.stocks, narrowCard.stocks])
                stocks.renew();
        }

        function init() {
            failOnWarning(/.?/);
            standClock((root.fetchedS + 600) * 1000);
        }

        function cleanupTestCase() {
            Frame.Device.frozenNowMs = NaN;
        }

        // The data part drops old prices only when it runs, which it does not without a network.
        function test_prices_run_out_two_hours_after_they_were_fetched() {
            standClock(root.runsOutMs - 1000);
            compare(model.quotes.length, 5);
            standClock(root.runsOutMs);
            compare(model.quotes.length, 0);
            compare(model.problem, "unavailable", "not to be taken for loading");
            verify(textBoxes(card).some(label => label.item.text === "Die Kurse sind gerade nicht abrufbar."));
            const timed = JSON.parse(JSON.stringify(root.example));
            timed.quotes[3].fetched = root.fetchedS + 3600;
            model.content = timed;
            compare(model.quotes.map(quote => quote.symbol), ["KRNK"], "each price by its own time");
            compare(model.fetchedMs, (root.fetchedS + 3600) * 1000);
            compare(model.problem, "");
            model.content = root.example;
        }

        function test_a_clock_set_back_keeps_the_prices() {
            standClock((root.fetchedS - 86400) * 1000);
            compare(model.quotes.length, 5);
        }

        function test_the_prices_go_when_they_run_out_while_nothing_new_comes() {
            standClock(root.runsOutMs - 200);
            verify(card.stocks.expiry.running);
            Frame.Device.frozenNowMs = root.runsOutMs;
            tryVerify(() => card.stocks.quotes.length === 0, 3000);
            verify(!card.stocks.expiry.running, "nothing left to run out");
        }

        function test_no_prices_for_the_chosen_shares_is_no_loading() {
            card.content = {
                "quotes": [],
                "usd_to_eur": null,
                "fetched": {
                    "quotes": root.fetchedS,
                    "rate": null
                },
                "error": "no_quotes"
            };
            verify(textBoxes(card).some(label => label.item.text === "Für die gewählten Aktien gibt es keine Kurse."));
            compare(textFaults(card), []);
            card.content = root.example;
        }

        function test_a_shorter_list_begins_with_the_first_page() {
            card.first = 4;
            const shorter = JSON.parse(JSON.stringify(root.example));
            shorter.quotes = shorter.quotes.slice(0, 2);
            card.content = shorter;
            verify(textBoxes(card).some(label => label.item.text === "NRDL"), "no empty page");
            card.active = true;
            card.active = false;
            card.active = true;
            compare(card.first, 0, "from the page that is shown on");
            card.active = false;
            card.content = root.example;
            card.first = 0;
            card.visited = false;
        }

        function test_numbers() {
            compare(words.price(1048.6, "EUR"), "1.048,60 €");
            compare(words.price(62.07, "USD"), "62,07 $");
            compare(words.price(5, "XXX"), "5,00 $");
            compare(words.change(3.07), "+3,07 %");
            compare(words.change(-0.83), "−0,83 %");
            compare(words.change(0), "+0,00 %");
            compare(words.dayHigh(186.53), "Hoch 186,53");
        }

        function test_words_follow_the_language_of_the_frame() {
            compare([sampleWords.title, sampleWords.dayHigh(186.53)], ["Aktien", "Hoch 186,53"]);
            Frame.Texts.language = "es";
            compare([sampleWords.title, sampleWords.dayHigh(186.53)], ["Acciones", "Máximo 186,53"]);
            compare(sampleWords.price(62.07, "USD"), "62,07 US$", "the number in the form of Spain");
            compare(sampleWords.price(62.07, "EUR"), "62,07 €", "a text the language lacks stays German");
            Frame.Texts.language = "it";
            compare(sampleWords.title, "Aktien", "a language without a file is shown in English, else German");
            Frame.Texts.language = Frame.Texts.sourceLanguage;
        }

        function test_numbers_take_the_digits_of_the_language() {
            Frame.Texts.language = "ar";
            const arabic = Frame.Texts.meta.numbering === "arab";
            const shown = words.change(3.07);
            Frame.Texts.language = Frame.Texts.sourceLanguage;
            if (!arabic)
                skip("the frame has no Arabic texts yet (display/qml/Frame/texts/ar.json)");
            verify(shown.includes("٣"), shown);
        }

        function test_mapping() {
            compare(model.quotes.length, 5);
            compare(model.quotes[1].symbol, "HAFN");
            compare(model.quotes[1].change, -0.83);
            compare(model.currency, "EUR", "euros are the default");
            compare(model.quotes[1].price, 50.5, "dollars times the rate");
            compare(model.quotes[0].high, 55);
            verify(isNaN(model.quotes[0].low));
        }

        function test_dollars_when_asked_for_or_while_the_rate_is_unknown() {
            model.settings = {
                "currency": "usd"
            };
            compare(model.currency, "USD");
            compare(model.quotes[1].price, 101);
            model.settings = {};
            const withoutRate = JSON.parse(JSON.stringify(root.example));
            withoutRate.usd_to_eur = null;
            model.content = withoutRate;
            compare(model.currency, "USD");
            compare(model.quotes[1].price, 101);
            model.content = root.example;
        }

        function test_sentence_while_there_is_no_quote() {
            compare(words.withoutQuotes(""), "Die Kurse werden geladen …");
            compare(words.withoutQuotes("key_rejected"), "Der Zugangsschlüssel wird nicht angenommen.");
            compare(words.withoutQuotes("rate_limited"), "Zu viele Abfragen, bitte später erneut.");
            compare(words.withoutQuotes("unavailable"), "Die Kurse sind gerade nicht abrufbar.");
        }

        function test_large_view_says_when_the_prices_are_from_only_after_a_failure() {
            const at = new Date(2026, 5, 24, 10, 4).getTime();
            compare(words.largeSubtitle("", true, at), "");
            compare(words.largeSubtitle("unavailable", true, at), "Stand 10:04 Uhr");
            compare(words.largeSubtitle("key_rejected", true, NaN), "", "no time, no line");
            compare(words.largeSubtitle("odd", true, at), "", "an unknown word is no sentence");
            compare(words.largeSubtitle("rate_limited", false, at), "Zu viele Abfragen, bitte später erneut.");
            compare(words.largeSubtitle("", false, NaN), "Die Kurse werden geladen …");
        }

        function test_failure_beside_quotes_shows_under_the_title() {
            const texts = () => textBoxes(detail).map(label => label.item.text);
            verify(!texts().some(text => text.startsWith("Stand ")));
            const failing = JSON.parse(JSON.stringify(root.example));
            failing.error = "unavailable";
            detail.content = failing;
            verify(texts().some(text => text.startsWith("Stand ") && text.endsWith(" Uhr")));
            verify(!texts().includes("Die Kurse sind gerade nicht abrufbar."));
            verify(texts().includes("NRDL"), "the prices stay");
            compare(textFaults(detail), []);
            compare(model.fetchedMs, 1782288000 * 1000);
            detail.content = root.example;
        }

        function test_every_visit_shows_the_next_page() {
            card.active = true;
            wait(50);
            compare(card.first, 0, "the first visit shows the first page");
            const perPage = 2;
            for (const expected of [perPage, 2 * perPage, 0]) {
                card.active = false;
                card.active = true;
                compare(card.first, expected);
            }
            card.active = false;
        }

        function test_missing_or_wrong_data_fails_nothing() {
            for (const content of [null,
                {},
                {
                    "quotes": "x"
                },
                {
                    "quotes": [null, 3,
                        {}
                    ]
                }
            ])
                card.content = content;
            card.content = root.example;
        }

        function test_narrow_card_stacks_symbol_price_and_change_and_leaves_the_name_out() {
            verify(narrowCard.narrow);
            verify(!card.narrow);
            const labels = textBoxes(narrowCard);
            const texts = labels.map(label => label.item.text);
            verify(texts.includes("NRDL"));
            verify(!texts.includes("Beispiel NRDL"));
            verify(textBoxes(card).some(label => label.item.text === "Beispiel NRDL"));
            const symbol = labels.find(label => label.item.text === "NRDL");
            const price = labels.find(label => label.item.text === "50,00 €");
            const change = labels.find(label => label.item.text === "+3,07 %");
            compare(price.rect.x, symbol.rect.x, "the price stands at the left");
            verify(price.rect.y >= symbol.rect.y + symbol.rect.height - 0.01);
            verify(change.rect.y >= price.rect.y + price.rect.height);
            compare(textFaults(narrowCard), []);
        }

        function test_narrow_begins_at_an_inner_width_of_180() {
            narrowCard.width = 180 + 2 * look.cardPaddingHorizontal;
            verify(narrowCard.narrow);
            narrowCard.width += 1;
            verify(!narrowCard.narrow);
            narrowCard.width = 145;
        }

        function test_narrow_pill_is_as_wide_as_its_text() {
            compare(look.pillNarrow.minWidth, 0);
            const change = textBoxes(narrowCard).find(label => label.item.text === "+3,07 %");
            fuzzyCompare(change.item.parent.width, change.item.implicitWidth + 2 * look.pillNarrow.paddingHorizontal, 0.01);
        }
    }
}
