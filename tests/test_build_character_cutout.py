from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

from scripts import build_character_cutout as module


class BuildCharacterCutoutTests(unittest.TestCase):
    def test_compose_cutout_keeps_background_rgb_neutral(self) -> None:
        cutout = Image.new("RGBA", (20, 30), (0, 0, 0, 0))
        draw = ImageDraw.Draw(cutout)
        draw.rectangle((5, 3, 14, 28), fill=(120, 20, 10, 255))

        final = module.compose_cutout(cutout)

        self.assertEqual(final.mode, "RGBA")
        self.assertEqual(final.getpixel((0, 0)), (*module.BACKGROUND, 0))
        self.assertEqual(final.getpixel((8, 10)), (120, 20, 10, 255))
        cutout.close()
        final.close()

    def test_cutout_file_writes_png_and_mask_with_injected_remover(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            image = Image.new("RGB", (20, 30), (157, 156, 150))
            ImageDraw.Draw(image).rectangle((5, 3, 14, 28), fill=(120, 20, 10))
            image.save(source)
            image.close()

            def fake_remove(value: Image.Image, **_):
                result = value.convert("RGBA")
                mask = Image.new("L", value.size, 0)
                ImageDraw.Draw(mask).rectangle((5, 3, 14, 28), fill=255)
                result.putalpha(mask)
                return result

            output = root / "output.png"
            mask_output = root / "mask.png"
            module.cutout_file(
                source,
                output,
                mask_output,
                remove_fn=fake_remove,
                session=object(),
            )

            with Image.open(output) as result, Image.open(mask_output) as mask:
                self.assertEqual(result.mode, "RGBA")
                self.assertEqual(result.getpixel((0, 0))[3], 0)
                self.assertEqual(mask.mode, "L")
                self.assertEqual(mask.getpixel((10, 10)), 255)

    def test_output_size_is_736_by_1312(self) -> None:
        self.assertEqual(module.OUTPUT_SIZE, (736, 1312))


if __name__ == "__main__":
    unittest.main()
