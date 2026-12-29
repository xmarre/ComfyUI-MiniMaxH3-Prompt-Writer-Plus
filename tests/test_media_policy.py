import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops

from backend.media import (
    MediaError,
    materialize_workflow_image,
    normalize_workflow_materialization_plan,
    validate_reference_durations,
)


def clip(kind: str, duration: float) -> dict:
    return {"mode": "Reference", "type": kind, "duration": duration}


class ReferenceDurationTests(unittest.TestCase):
    def test_nominal_fifteen_second_metadata_is_accepted(self):
        validate_reference_durations([], clip("video", 15.08))

    def test_each_clip_has_its_own_limit(self):
        existing = [clip("audio", 10.0), clip("audio", 12.0)]
        validate_reference_durations(existing, clip("audio", 14.0))

    def test_genuinely_long_clip_is_rejected(self):
        with self.assertRaises(MediaError) as raised:
            validate_reference_durations([], clip("video", 15.11))
        self.assertEqual(raised.exception.code, "UNSUPPORTED_DURATION")


class WorkflowMaterializationTests(unittest.TestCase):
    @staticmethod
    def plan(**overrides):
        value = {
            "kind": "image_scale_to_total_pixels_x",
            "version": 1,
            "node_class": "ImageScaleToTotalPixelsX",
            "contract_sha": "79e831097bb7a76ade3a28359300e62332086c42",
            "megapixels": 0.70,
            "multiple_of": 32,
            "resize_mode": "crop",
            "upscale_method": "lanczos",
        }
        value.update(overrides)
        return value

    def test_reviewed_lanczos_crop_matches_scale_x_geometry_and_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.png"
            target = root / "materialized.png"
            image = Image.new("RGB", (640, 480))
            pixels = image.load()
            for y in range(image.height):
                for x in range(image.width):
                    pixels[x, y] = (x % 256, y % 256, (x + y) % 256)
            image.save(source)

            result = materialize_workflow_image(source, target, self.plan())
            self.assertEqual((result["width"], result["height"]), (960, 704))

            expected = image.resize((960, 720), Image.Resampling.LANCZOS).crop((0, 8, 960, 712))
            with Image.open(target) as actual:
                self.assertEqual(actual.size, (960, 704))
                self.assertIsNone(ImageChops.difference(actual.convert("RGB"), expected).getbbox())

    def test_reviewed_plan_is_strictly_pinned_and_non_lanczos_methods_fail_closed(self):
        normalized = normalize_workflow_materialization_plan(self.plan(resize_mode="pad"))
        self.assertEqual(normalized["contract_sha"], "79e831097bb7a76ade3a28359300e62332086c42")
        with self.assertRaises(MediaError) as raised:
            normalize_workflow_materialization_plan(self.plan(contract_sha="changed"))
        self.assertEqual(raised.exception.code, "WORKFLOW_MATERIALIZATION_CONTRACT_DRIFT")
        with self.assertRaises(MediaError) as raised:
            normalize_workflow_materialization_plan(self.plan(upscale_method="bicubic"))
        self.assertEqual(raised.exception.code, "WORKFLOW_MATERIALIZATION_UNSUPPORTED")

    @staticmethod
    def router_plan(**overrides):
        return {
            "kind": "image_conveyor_media_resolution",
            "version": 1,
            "node_class": "ImageConveyorMediaResolution",
            "contract_sha": "e59e2e7142f2b4185662664555f7f69119dcba0d",
            "megapixels": 0.7,
            "limit_to_source": True,
            **overrides,
        }

    def materialize(self, image, plan):
        with tempfile.TemporaryDirectory() as directory:
            source, target = Path(directory) / "source.png", Path(directory) / "target.png"
            image.save(source)
            materialize_workflow_image(source, target, plan)
            with Image.open(target) as opened:
                return opened.convert("RGB")

    def test_media_resolution_keeps_native_pixels_or_uses_the_scaler(self):
        def noise(*size):
            return Image.effect_noise(size, 90).convert("RGB")

        small, large, tiny = noise(650, 490), noise(1600, 1200), noise(300, 20)
        cases = [
            (small, {}, small.crop((5, 5, 645, 485))),
            (tiny, {}, tiny),
            (large, {}, self.materialize(large, self.plan())),
            (small, {"limit_to_source": False}, self.materialize(small, self.plan())),
        ]
        for image, overrides, expected in cases:
            with self.subTest(size=image.size, **overrides):
                actual = self.materialize(image, self.router_plan(**overrides))
                self.assertEqual(actual.size, expected.size)
                self.assertIsNone(ImageChops.difference(actual, expected).getbbox())

    def test_media_resolution_plan_is_pinned(self):
        for overrides, code in (
            ({"contract_sha": "changed"}, "WORKFLOW_MATERIALIZATION_CONTRACT_DRIFT"),
            ({"megapixels": 0.05}, "INVALID_WORKFLOW_MATERIALIZATION"),
            ({"megapixels": float("nan")}, "INVALID_WORKFLOW_MATERIALIZATION"),
            ({"megapixels": True}, "INVALID_WORKFLOW_MATERIALIZATION"),
            ({"limit_to_source": 1}, "INVALID_WORKFLOW_MATERIALIZATION"),
            ({"extra": 1}, "INVALID_WORKFLOW_MATERIALIZATION"),
        ):
            with self.subTest(**overrides), self.assertRaises(MediaError) as raised:
                normalize_workflow_materialization_plan(self.router_plan(**overrides))
            self.assertEqual(raised.exception.code, code)


if __name__ == "__main__":
    unittest.main()
