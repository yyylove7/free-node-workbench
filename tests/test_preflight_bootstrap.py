import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.parent / "client"))
import bootstrap_warp
import preflight


def check(host, dns=True, tls=True):
    return preflight.Check(host, dns, tls, "test")


class PreflightTests(unittest.TestCase):
    def checks(self, github=True, cloudflare=True, dns=True):
        return {
            "github": check("github.com", dns, github),
            "github_api": check("api.github.com", dns, github),
            "github_release_assets": check("release-assets.githubusercontent.com", dns, github),
            "cloudflare_warp_api": check("api.cloudflareclient.com", dns, cloudflare),
        }

    def test_chat_sandbox_is_offline_not_github_outage(self):
        status, _ = preflight.classify(self.checks(False, False, False))
        self.assertEqual(status, "OFFLINE_SANDBOX")

    def test_classifications(self):
        self.assertEqual(preflight.classify(self.checks())[0], "READY")
        self.assertEqual(preflight.classify(self.checks(False, True))[0], "GITHUB_UNREACHABLE")
        self.assertEqual(preflight.classify(self.checks(True, False))[0], "CLOUDFLARE_UNREACHABLE")


class BootstrapTests(unittest.TestCase):
    def test_platform_and_asset_selection(self):
        self.assertEqual(bootstrap_warp.platform_key("Windows", "AMD64"), ("windows", "amd64"))
        self.assertEqual(bootstrap_warp.platform_key("Darwin", "arm64"), ("darwin", "arm64"))
        release = {"assets": [
            {"name": "usque_5.0.0_linux_amd64.zip"},
            {"name": "usque_5.0.0_windows_amd64.zip"},
        ]}
        self.assertTrue(bootstrap_warp.select_asset(release, "windows", "amd64")["name"].endswith("windows_amd64.zip"))

    def test_extract_only_usque(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); archive = root / "usque.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("usque.exe", b"fake")
                z.writestr("README.md", b"ignore")
            self.assertEqual(bootstrap_warp.extract_usque(archive, root).read_bytes(), b"fake")

    def test_bad_digest_is_deleted(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, _=None): return b""
            status = 200
            headers = type('H', (), {'get_content_type': lambda self: 'application/zip', 'get': lambda self,k,d=None:d})()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "usque.zip"
            asset = {"browser_download_url": "https://example.invalid/usque.zip", "digest": "sha256:" + "0" * 64}
            with patch.object(bootstrap_warp.urllib.request, "urlopen", return_value=Response()):
                with self.assertRaises(RuntimeError):
                    bootstrap_warp.download_verified(asset, dest)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_suffix(".zip.part").exists())


if __name__ == "__main__":
    unittest.main()
