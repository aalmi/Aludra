"""write-stick.sh with what came before the photo volume was named ALUDRA.

A stick the script wrote before keeps its photos and its name FOTOS (the device reads both
names). A head built before the rename is refused: its system looks only for FOTOS.
"""

from __future__ import annotations

from tests.build import gpt
from tests.build.test_write_stick import BUILT_FOR, GIB, STICK_BYTES, WriteStickCase


class OldStickTest(WriteStickCase):
    """A stick written before the rename: its volume FOTOS stays with its photos and its name."""

    def renamed_volume(self, part: str) -> None:
        """Give the photo volume of the stick the name it had before the rename."""
        described = self.disks / part
        text = described.read_text().replace("Volume Name: ALUDRA", "Volume Name: FOTOS")
        described.write_text(text)
        self.calls.write_text("")

    def test_fotos_keeps_its_photos_and_its_name(self) -> None:
        for words, part in (((), "disk9s3"), (("sealed",), "disk9s5")):
            self.write(*words)
            self.renamed_volume(part)
            (self.volume / "foto.jpg").write_text("a photo")
            status = self.write(*words)
            table = gpt.read(self.stick) if status == 0 else None
            erased = any("eraseVolume" in call for call in self.recorded())
            self.check(
                f"{words}: FOTOS of an earlier run is kept with its photos",
                status == 0 and not erased and "foto.jpg" in self.files(),
                (self.output, self.recorded()),
            )
            self.check(
                f"{words}: the new table names the partition ALUDRA",
                table is not None and table.partitions[-1][0] == "ALUDRA",
                table,
            )
            self.check(
                f"{words}: the messages name the volume as it is called",
                "The photo volume FOTOS stays" in self.output
                and "The volume FOTOS is in the Finder" in self.output,
                self.output,
            )
            (self.volume / "foto.jpg").unlink()

    def test_fotos_is_disarmed(self) -> None:
        self.write("install")
        self.renamed_volume("disk9s3")
        status = self.write()
        self.check(
            "a kept FOTOS without install: no trigger",
            status == 0 and self.files() == [],
            (status, self.files()),
        )
        status = self.write("install")
        self.check(
            "with install: the trigger lies on FOTOS",
            status == 0 and self.files() == ["aludra-install.txt"],
            (status, self.files()),
        )
        self.renamed_volume("disk9s3")
        self.stand_in("shasum", "#!/bin/sh\necho $$\n")  # what is read back differs
        status = self.write()
        self.check(
            "a run that stops halfway: the trigger on FOTOS is gone all the same",
            status != 0 and self.files() == [],
            (self.files(), self.output),
        )

    def test_fotos_somewhere_else_becomes_aludra(self) -> None:
        self.write()
        self.renamed_volume("disk9s3")
        self.make_stick(STICK_BYTES + GIB)  # same name, other size: the volume would end elsewhere
        status = self.write()
        self.check(
            "a volume FOTOS at another place is formatted as ALUDRA",
            status == 0 and "diskutil eraseVolume ExFAT ALUDRA disk9s3" in self.recorded(),
            self.recorded(),
        )


class OldHeadTest(WriteStickCase):
    """Only a head whose photo partition is named exactly ALUDRA is written."""

    def test_heads_of_other_names(self) -> None:
        head = self.project / "out/stick-head.img"
        gpt.stick_head(head, BUILT_FOR, gpt.renamed(gpt.LAYOUT, "FOTOS"))
        status = self.write()
        self.check(
            "a head built before the rename: stops before anything is written, build it again",
            status != 0 and self.untouched() and "build it again" in self.output,
            self.output,
        )
        gpt.stick_head(head, BUILT_FOR, gpt.renamed(gpt.LAYOUT, "ALUDRAX"))
        status = self.write()
        self.check(
            "a head whose photo partition is ALUDRAX: stops, the whole name counts",
            status != 0 and self.untouched() and "is not ALUDRA" in self.output,
            self.output,
        )
