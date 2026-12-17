# -*- coding: utf-8 -*-
"""017-E 交付合规（license_manifest/ai_disclosure/响度门禁）mock 单测。"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
MV = os.path.dirname(os.path.dirname(HERE))
if MV not in sys.path:
    sys.path.insert(0, MV)

from contract.delivery import (
    build_ai_disclosure, build_license_manifest, validate_loudness)


class LicenseManifestTest(unittest.TestCase):
    def test_valid_asset(self):
        manifest, errors = build_license_manifest(
            [{"asset_id": "A1", "path": "/Game/A1", "license": "MIT",
              "commercial_ok": True, "source": "vendor"}])
        self.assertEqual(errors, [])
        self.assertEqual(len(manifest["entries"]), 1)
        self.assertTrue(manifest["entries"][0]["commercial_ok"])

    def test_missing_license_blocks(self):
        manifest, errors = build_license_manifest(
            [{"asset_id": "A1", "path": "/Game/A1", "commercial_ok": True}])
        self.assertTrue(any("license" in e for e in errors))

    def test_commercial_not_true_blocks(self):
        manifest, errors = build_license_manifest(
            [{"asset_id": "A1", "path": "/Game/A1", "license": "MIT",
              "commercial_ok": False}])
        self.assertTrue(any("commercial_ok" in e for e in errors))

    def test_vendor_entry_recorded(self):
        manifest, errors = build_license_manifest(
            [], extra_entries=[{"asset_id": "V1", "license": "Apache-2.0",
                                "source": "vendor/Jellyfish",
                                "commercial_ok": True}])
        self.assertEqual(errors, [])
        self.assertEqual(manifest["entries"][0]["asset_id"], "V1")


class AiDisclosureTest(unittest.TestCase):
    def test_disclosure_labels(self):
        d, errors = build_ai_disclosure(
            "E01", [{"segment": "S01", "kind": "voice"}],
            tts_model="CosyVoice")
        self.assertEqual(errors, [])
        self.assertTrue(d["label_implicit"]["AIGenerated"])
        self.assertEqual(d["tts_model"], "CosyVoice")

    def test_unauthorized_voice_blocks(self):
        d, errors = build_ai_disclosure(
            "E01", [{"segment": "S01", "kind": "voice"}],
            voice_authorized=False)
        self.assertTrue(any("书面授权" in e for e in errors))

    def test_segment_kind_required(self):
        _, errors = build_ai_disclosure("E01", [{"segment": "S01"}])
        self.assertTrue(any("kind" in e for e in errors))


class LoudnessTest(unittest.TestCase):
    def test_on_target_passes(self):
        self.assertEqual(validate_loudness(-16.0, -1.5), [])

    def test_off_target_fails(self):
        errors = validate_loudness(-12.0, -1.5)
        self.assertTrue(any("偏离" in e for e in errors))

    def test_peak_over_limit_fails(self):
        errors = validate_loudness(-16.0, 0.0)
        self.assertTrue(any("峰值" in e for e in errors))

    def test_unmeasured_fails(self):
        errors = validate_loudness(None, None)
        self.assertEqual(len(errors), 2)


if __name__ == "__main__":
    unittest.main()
