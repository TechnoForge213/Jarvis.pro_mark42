import json
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class BrandAssetTests(unittest.TestCase):
    def test_brand_asset_package_exists(self):
        asset_paths = [
            PROJECT_ROOT / "ui" / "public" / "brand" / "jarvis-wordmark.svg",
            PROJECT_ROOT / "ui" / "public" / "brand" / "jarvis-icon.svg",
            PROJECT_ROOT / "ui" / "public" / "brand" / "brand-manifest.json",
            PROJECT_ROOT / "ui" / "src" / "styles" / "brand-tokens.css",
        ]

        for path in asset_paths:
            self.assertTrue(path.exists(), msg=f"Missing brand asset: {path}")

    def test_brand_manifest_references_wordmark_and_icon(self):
        manifest = json.loads(
            (PROJECT_ROOT / "ui" / "public" / "brand" / "brand-manifest.json").read_text(encoding="utf-8")
        )

        self.assertEqual(manifest["assets"]["wordmark"], "/brand/jarvis-wordmark.svg")
        self.assertEqual(manifest["assets"]["icon"], "/brand/jarvis-icon.svg")
        self.assertEqual(manifest["surface"]["default_profile"], "hybrid")

    def test_web_surface_uses_brand_assets_and_tokens(self):
        page = (PROJECT_ROOT / "ui" / "src" / "pages" / "index.jsx").read_text(encoding="utf-8")
        styles = (PROJECT_ROOT / "ui" / "src" / "styles" / "JARVISInterface.module.css").read_text(encoding="utf-8")

        self.assertIn("/brand/jarvis-wordmark.svg", page)
        self.assertIn("/brand/jarvis-icon.svg", page)
        self.assertIn('@import "./brand-tokens.css";', styles)
        self.assertIn("var(--jarvis-copper-500)", styles)


if __name__ == "__main__":
    unittest.main()
