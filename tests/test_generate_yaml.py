import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "client"))
from generate_yaml import SpecError, credential_hash, generate  # noqa: E402

SPEC = json.loads((ROOT / "examples" / "example.spec.json").read_text(encoding="utf-8"))


class GenerateYamlTest(unittest.TestCase):
    def test_ipv6_exit_without_local_ipv6_keeps_only_chained(self):
        text, manifest = generate(copy.deepcopy(SPEC))  # ipv6: false
        self.assertIn("free-us-exit-链式", manifest["nodes"])
        self.assertNotIn("free-us-exit", manifest["nodes"])
        self.assertTrue(manifest["dropped"], "剔除必须留痕，不许静默丢节点")
        self.assertIn("dialer-proxy", text)

    def test_ipv6_exit_with_local_ipv6_keeps_both(self):
        spec = copy.deepcopy(SPEC)
        spec["ipv6"] = True
        _, manifest = generate(spec)
        self.assertIn("free-us-exit", manifest["nodes"])
        self.assertIn("free-us-exit-链式", manifest["nodes"])

    def test_chained_credentials_identical_to_source(self):
        _, manifest = generate(copy.deepcopy(SPEC))
        source = next(n for n in SPEC["nodes"] if n["name"] == "free-us-exit")
        self.assertEqual(manifest["nodes"]["free-us-exit-链式"]["credential_sha256_16"],
                         credential_hash(source))

    def test_auto_sorted_by_bandwidth_not_latency(self):
        text, _ = generate(copy.deepcopy(SPEC))
        auto_block = text.split('"AUTO"')[1].split('"AI出口"')[0]
        self.assertLess(auto_block.index("edge-移动-01"), auto_block.index("edge-移动-02"))
        self.assertIn("type: fallback", text)

    def test_groups_and_rules_present(self):
        text, _ = generate(copy.deepcopy(SPEC))
        for token in ('"AI出口"', '"Apple出口"', '"PROXY"', '"前置中转"',
                      "DOMAIN-SUFFIX,claude.ai,AI出口",
                      "DOMAIN-SUFFIX,apple.com,Apple出口",
                      "GEOIP,CN,DIRECT", "MATCH,PROXY",
                      "192.168.0.0/16,DIRECT"):
            self.assertIn(token, text)

    def test_placeholder_rejected(self):
        spec = copy.deepcopy(SPEC)
        spec["nodes"][0]["uuid"] = "CHANGE_ME"
        with self.assertRaises(SpecError):
            generate(spec)

    def test_duplicate_name_rejected(self):
        spec = copy.deepcopy(SPEC)
        spec["nodes"][1]["name"] = spec["nodes"][0]["name"]
        with self.assertRaises(SpecError):
            generate(spec)

    def test_trojan_ws_entry_preserved(self):
        # edgetunnel 入口真实形态：trojan + ws + ech，字段不许丢
        spec = copy.deepcopy(SPEC)
        spec["nodes"][0] = {
            "name": "edge-trojan", "type": "trojan", "role": "entry",
            "server": "203.0.113.20", "port": 443, "password": "secret-x",
            "sni": "node.mydomain.org", "ws_path": "/?ed=2560",
            "ws_host": "node.mydomain.org", "skip_cert_verify": True,
            "ech_query_server_name": "cloudflare-ech.com", "bandwidth_mbps": 50,
        }
        text, _ = generate(spec)
        for token in ("network: ws", "ws-opts:", "ech-opts:",
                      "skip-cert-verify: true"):
            self.assertIn(token, text)

    def test_yaml_parses_and_references_resolve(self):
        import yaml
        text, _ = generate(copy.deepcopy(SPEC))
        doc = yaml.safe_load(text)
        proxies = {p["name"] for p in doc["proxies"]}
        groups = {g["name"] for g in doc["proxy-groups"]}
        for group in doc["proxy-groups"]:
            for member in group["proxies"]:
                self.assertTrue(member in proxies or member in groups,
                                f"{group['name']} 引用了不存在的 {member}")


if __name__ == "__main__":
    unittest.main()


class TestMasque(unittest.TestCase):
    def test_warp_masque_expansion(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "client"))
        import warp_masque
        cfg = {
            "private_key": "FAKEPRIVATE==",
            "endpoint_pub_key": "-----BEGIN PUBLIC KEY-----\nAAAA\nBBBB==\n-----END PUBLIC KEY-----\n",
            "ipv4": "172.16.0.2",
            "ipv6": "2606:4700:110::1",
        }
        spec = warp_masque.build_spec(cfg)
        self.assertEqual(len(spec["nodes"]), 28)
        yaml_text, _ = generate(spec)
        self.assertEqual(yaml_text.count("type: masque"), 28)
        self.assertIn("AAAABBBB==", yaml_text)


class TestPublicExitCountries(unittest.TestCase):
    def _gen(self, countries, consent=True):
        from generate_yaml import apply_countries
        spec = apply_countries(copy.deepcopy(SPEC), countries, consent)
        return generate(spec)

    def test_multi_select_only_chosen_countries(self):
        import yaml
        text, manifest = self._gen("US,SG")
        doc = yaml.safe_load(text)
        self.assertEqual(sorted(doc["proxy-providers"]), ["public-sg", "public-us"])
        groups = {g["name"]: g for g in doc["proxy-groups"]}
        self.assertIn("公开-US", groups); self.assertIn("公开-SG", groups)
        for absent in ("公开-JP", "公开-HK", "公开-TW", "公开-KR"):
            self.assertNotIn(absent, groups)
        self.assertEqual(groups["落地入口"]["proxies"][0], "入口-优选")
        self.assertIn("DIRECT", groups["落地入口"]["proxies"])
        self.assertEqual(doc["proxy-providers"]["public-us"]["override"]["dialer-proxy"], "落地入口")
        self.assertEqual(manifest["public_exit"]["countries"], ["US", "SG"])

    def test_single_select(self):
        text, _ = self._gen("jp")
        self.assertIn("public-jp:", text); self.assertNotIn("public-us:", text)

    def test_empty_select_is_warp_only(self):
        spec = copy.deepcopy(SPEC)
        spec["public_exit"] = {"enabled": True, "consent": True, "countries": ["US"]}
        from generate_yaml import apply_countries
        text, manifest = generate(apply_countries(spec, "", False))
        self.assertNotIn("proxy-providers:", text)
        self.assertEqual(manifest["public_exit"]["countries"], [])

    def test_invalid_country_and_missing_consent_rejected(self):
        with self.assertRaises(SpecError):
            self._gen("US,XX")
        with self.assertRaises(SpecError):
            self._gen("US", consent=False)
