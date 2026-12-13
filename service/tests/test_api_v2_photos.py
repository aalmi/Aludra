"""API version 2, the photos: list, pictures, one photo and pinning."""

from __future__ import annotations

import re

from service.tests.api_support import ApiCase
from tests.lib.jpeg import jpeg_size

HEX_COLOUR = re.compile(r"#[0-9a-f]{6}")


class PhotoTest(ApiCase):
    """Photo list, images by id and pinning."""

    def test_list_and_images(self) -> None:
        status, answer, _ = self.get("/api/v2/photos")
        self.assertEqual(status, 200)
        self.assertEqual((answer["total"], answer["offset"], len(answer["photos"])), (4, 0, 4))
        first = answer["photos"][0]
        self.assertEqual(set(first), {"id", "taken", "day", "place", "width", "height", "source"})
        self.assertEqual((first["width"], first["height"], first["source"]), (2400, 1600, "card"))
        self.assertEqual((first["taken"], first["day"], first["place"]), (None, None, None))
        page = self.get("/api/v2/photos?offset=1&limit=2")[1]
        ids = [p["id"] for p in page["photos"]]
        self.assertEqual(ids, [p["id"] for p in answer["photos"][1:3]])
        edges = {}
        for size in ("full", "card", "thumb"):
            status, headers, data = self.raw_get(f"/api/v2/photos/{first['id']}/image?size={size}")
            self.assertEqual((status, headers["Content-Type"]), (200, "image/jpeg"))
            edges[size] = max(jpeg_size(data))
        self.assertEqual(edges, {"full": 1600, "card": 640, "thumb": 320})
        self.assertEqual(self.raw_get(f"/api/v2/photos/{first['id']}/image")[0], 200)
        self.assertEqual(self.raw_get(f"/api/v2/photos/{first['id']}/image?size=huge")[0], 404)
        self.assertEqual(self.raw_get(f"/api/v2/photos/{'0' * 24}/image")[0], 404)

    def test_one_photo_with_its_main_colours(self) -> None:
        listed = self.get("/api/v2/photos")[1]["photos"][0]
        status, photo, _ = self.get(f"/api/v2/photos/{listed['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(set(photo), {"id", "taken", "place", "lat", "lon", "colors"})
        self.assertEqual((photo["id"], photo["taken"], photo["place"]), (listed["id"], None, None))
        self.assertEqual((photo["lat"], photo["lon"]), (None, None))
        self.assertTrue(1 <= len(photo["colors"]) <= 4, photo["colors"])
        self.assertTrue(all(HEX_COLOUR.fullmatch(colour) for colour in photo["colors"]))
        self.assertEqual(self.get(f"/api/v2/photos/{listed['id'][:16]}")[1], photo, "path key")
        status, answer, _ = self.get(f"/api/v2/photos/{'0' * 24}")
        self.assertEqual((status, answer["error"]["code"]), (404, "unknown_photo"))

    def test_pinning(self) -> None:
        photos = self.get("/api/v2/photos")[1]["photos"]
        status, state = self.post("/api/v2/slideshow", {"pinned": photos[2]["id"]})
        self.assertEqual((status, state["slideshow"]["pinned"]), (200, photos[2]["id"]))
        status, answer = self.post("/api/v2/slideshow", {"pinned": "f" * 24})
        self.assertEqual((status, answer["error"]["code"]), (404, "unknown_photo"))
        status, answer = self.post("/api/v2/slideshow", {"pined": None})
        self.assertEqual((status, answer["error"]["code"]), (400, "bad_request"))
        self.assertEqual(self.state()["slideshow"]["pinned"], photos[2]["id"], "still pinned")
        status, state = self.post("/api/v2/slideshow", {"pinned": None})
        self.assertEqual((status, state["slideshow"]["pinned"]), (200, None))
