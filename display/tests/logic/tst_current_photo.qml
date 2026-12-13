import QtQuick
import Frame
import ".."

// The photo that is showing, for plugins: who gets it, what the service is asked and told, and
// that nothing at all happens while no plugin may know it or the stage rests.
Harness {
    id: harness

    FrameTestCase {
        name: "CurrentPhoto"
        harness: harness

        readonly property var allowed: ({
                "data": {},
                "uses": ["current_photo"],
                "allow": {
                    "current_photo": true
                }
            })

        // The display lives on from test to test: a state in which nobody uses the photo lets it
        // forget what it reported to the mock of the test before, and what it was told is cleared.
        function init() {
            start({
                "only": ["clock"]
            });
            // Reports a test before left waiting (the mock did not take them) are out, and the
            // mock starts counting afresh.
            if (harness.actions.reporting || harness.actions.waitingReports.length > 0) {
                tryVerify(() => !harness.actions.reporting && harness.actions.waitingReports.length === 0, 4 * Style.intervalStateSync);
                start({
                    "only": ["clock"]
                });
            }
            // Only the test moves the slideshow on.
            stage.slideshow.paused = true;
            stage.slideshow.index = 0;
            stage.currentPhoto.known = ({});
        }

        function scenario(probe: var, more: var): var {
            return Object.assign({
                "only": ["probe", "bystander"],
                "plugins": {
                    "probe": probe,
                    "bystander": {
                        "data": {}
                    }
                }
            }, more ?? {});
        }

        function card(name: string): var {
            tryVerify(() => findChild(harness, name) !== null);
            return findChild(harness, name);
        }

        function shownId(): string {
            return stage.slideshow.current.id;
        }

        // What the mock was asked and told about photos, as "<path> <id reported>".
        function traffic(): var {
            return calls().map(call => call.path.replace("/api/v2/", "") + (call.body === null ? "" : " " + call.body.photo));
        }

        // Waits until the mock has seen `count` requests about photos, and a moment longer for more.
        function trafficOf(count: int): var {
            let seen = [];
            tryVerify(() => {
                seen = traffic();
                return seen.length >= count;
            }, 5000);
            wait(300);
            return traffic();
        }

        function test_plugin_that_may_know_the_photo_gets_it() {
            start(scenario(allowed));
            const probe = card("probeCard");
            tryVerify(() => probe.photo !== null);
            compare(probe.photo.id, shownId());
            compare(probe.photo.place, "Berlin");
            compare(probe.photo.lon, 13.405);
            compare(probe.photo.lat, 52.52);
            compare(probe.photo.colors.length, 4);
            verify(probe.photo.taken > 0);
            compare(card("bystanderCard").photo, null, "a plugin that does not name it never gets it");
            compare(trafficOf(2).sort(), ["display " + shownId(), "photos/" + shownId()]);
        }

        // Without an answer the photo is asked for again a little later, not only with the next photo.
        function test_photo_is_asked_again_after_no_answer() {
            start(scenario(allowed));
            const probe = card("probeCard");
            tryVerify(() => probe.photo !== null);
            ignoreWarning(/photos: nothing known about the photo that is showing/);
            serviceDown(true);
            stage.slideshow.step(1);
            const second = shownId();
            tryVerify(() => probe.photo === null);
            serviceDown(false);
            tryVerify(() => probe.photo?.id === second, 3 * Style.intervalStateSync);
        }

        // Reports of failed parts are kept for each plugin and sent again until the service has
        // them: one lost on the way is not the end of it.
        function test_failures_of_two_plugins_both_arrive_also_after_no_answer() {
            start(scenario(allowed));
            tryVerify(() => !harness.actions.reporting);
            ignoreWarning(/service: POST \/api\/v2\/display failed/);
            serviceDown(true);
            harness.actions.reportDisplay({
                "failed": {
                    "plugin": "probe",
                    "reason": "blocked"
                }
            });
            harness.actions.reportDisplay({
                "failed": {
                    "plugin": "bystander",
                    "reason": "load"
                }
            });
            tryVerify(() => !harness.actions.reporting, 5000);
            compare(harness.actions.waitingReports.filter(report => report.failed !== undefined).length, 2, "nothing is lost while the service does not answer");
            serviceDown(false);
            tryVerify(() => harness.actions.waitingReports.length === 0 && !harness.actions.reporting, 4 * Style.intervalStateSync);
            const failed = failures(2).map(report => report.failed.plugin);
            compare(failed, ["probe", "bystander"]);
        }

        function test_next_photo_is_reported_and_asked_once() {
            start(scenario(allowed));
            const probe = card("probeCard");
            const first = shownId();
            tryVerify(() => probe.photo?.id === first);
            stage.slideshow.step(1);
            const second = shownId();
            verify(second !== first);
            tryVerify(() => probe.photo?.id === second);
            stage.slideshow.step(-1);
            tryVerify(() => probe.photo?.id === first);
            const seen = trafficOf(5);
            compare(seen.filter(entry => entry.startsWith("display")), ["display " + first, "display " + second, "display " + first]);
            compare(seen.filter(entry => entry.startsWith("photos")).sort(), ["photos/" + first, "photos/" + second], "a photo seen before is not asked again");
        }

        // Reports in quick succession arrive in their order, the last one last: sent side by side
        // they took their own connections and could overtake each other (seen under load: the
        // service was left believing the photo before was showing).
        function test_reports_arrive_in_their_order() {
            start(scenario(allowed));
            tryVerify(() => !harness.actions.reporting);
            harness.actions.reportDisplay({
                "photo": "a"
            });
            harness.actions.reportDisplay({
                "photo": "b"
            });
            harness.actions.reportDisplay({
                "detail": "clock"
            });
            harness.actions.reportDisplay({
                "photo": "c"
            });
            verify(harness.actions.reporting, "one report on its way, the others wait");
            tryVerify(() => !harness.actions.reporting && harness.actions.waitingReports.length === 0);
            const sent = reports(1).slice(-3);
            compare(sent, [
                {
                    "photo": "a"
                },
                {
                    "detail": "clock"
                },
                {
                    "photo": "c"
                }
            ], "b waited and was replaced by c");
        }

        function test_answer_for_a_photo_that_is_no_longer_showing_is_ignored() {
            start(scenario(allowed));
            const probe = card("probeCard");
            tryVerify(() => probe.photo !== null);
            const first = shownId();
            stage.slideshow.step(1);
            const second = shownId();
            tryVerify(() => probe.photo?.id === second);
            // The answer about the first photo arrives after a later question was sent (the mock
            // answers in order, so the later question is stood for by counting one on).
            stage.currentPhoto.ask(first);
            stage.currentPhoto.request += 1;
            // Until the mock has the question, however long it takes, and then for the answer.
            tryVerify(() => calls().some(call => call.path === "/api/v2/photos/" + first), 10000, "the first photo was asked about");
            wait(500);
            compare(probe.photo.id, second);
        }

        // A question whose answer is no longer wanted is given up instead of running on until
        // its time limit. A newer question replaces it.
        function test_a_question_no_longer_wanted_is_given_up() {
            start(scenario(allowed));
            const probe = card("probeCard");
            tryVerify(() => probe.photo !== null);
            const current = stage.currentPhoto;
            current.ask(shownId());
            const first = current.asking;
            verify(first !== null, "the question is kept while it is on its way");
            current.ask(shownId());
            verify(current.asking !== null && current.asking !== first);
            tryCompare(current, "asking", null);
            current.ask(shownId());
            current.giveUp();
            compare(current.asking, null);
            compare(probe.photo.id, shownId());
        }

        function test_without_permission_nothing_is_asked_or_told() {
            start(scenario({
                "data": {},
                "uses": ["current_photo"],
                "allow": {
                    "current_photo": false
                }
            }));
            const probe = card("probeCard");
            stage.slideshow.step(1);
            wait(500);
            compare(probe.photo, null);
            compare(calls(), []);
        }

        function test_without_a_plugin_that_names_it_nothing_is_asked_or_told() {
            start(scenario({
                "data": {}
            }));
            stage.slideshow.step(1);
            wait(500);
            compare(card("probeCard").photo, null);
            compare(calls(), []);
        }

        function test_switched_off_plugin_does_not_count() {
            start(scenario(Object.assign({
                "enabled": false
            }, allowed)));
            stage.slideshow.step(1);
            wait(500);
            compare(calls(), []);
        }

        function test_permission_taken_away_ends_it_at_once() {
            start(scenario(allowed));
            const probe = card("probeCard");
            tryVerify(() => probe.photo !== null);
            trafficOf(2);
            harness.apply(scenario({
                "data": {},
                "uses": ["current_photo"],
                "allow": {
                    "current_photo": false
                }
            }));
            tryVerify(() => harness.settled, 10000);
            tryCompare(card("probeCard"), "photo", null);
            stage.slideshow.step(1);
            wait(500);
            compare(calls(), [], "the scenario began anew: nothing since");
        }

        function test_nothing_while_the_stage_rests() {
            start(scenario(allowed, {
                "state": {
                    "device": {
                        "night": true
                    }
                }
            }));
            verify(harness.night.covering);
            stage.slideshow.step(1);
            wait(500);
            compare(calls(), []);
        }

        function test_no_photos_is_reported_as_no_photo() {
            start(scenario(allowed, {
                "state": {
                    "slideshow": {
                        "photos": {
                            "count": 0,
                            "revision": 9
                        }
                    }
                }
            }));
            const seen = trafficOf(1);
            compare(seen[seen.length - 1], "display null");
            compare(card("probeCard").photo, null);
        }

        function test_photo_is_reported_again_to_a_service_that_came_back() {
            start(scenario(allowed));
            tryVerify(() => harness.serviceState.eventsConnected);
            trafficOf(2);
            ignoreWarning(/service: state not available/);
            harness.apply({
                "down": true
            });
            tryVerify(() => !harness.serviceState.eventsConnected, 5000);
            start(scenario(allowed));
            tryVerify(() => harness.serviceState.eventsConnected, 10000);
            compare(trafficOf(1), ["display " + shownId()], "told again, and nothing asked again");
        }

        function test_failed_report_is_quiet() {
            ignoreWarning(/service: POST \/api\/v2\/display failed/);
            start(scenario(allowed, {
                "refuse": ["/api/v2/display"]
            }));
            const probe = card("probeCard");
            tryVerify(() => probe.photo !== null);
            wait(300);
            compare(stage.notice.text, "", "the user is told nothing");
        }
    }
}
