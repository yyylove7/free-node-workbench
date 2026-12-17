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
        self.assertEqual(yaml_text.count("type: masque"), 26)  # 空选也受总数上限
        self.assertIn("AAAABBBB==", yaml_text)


def _fake_public(n, base):
    return [{"type": "vless", "server": f"203.0.113.{base+i}", "port": 443,
             "uuid": "3f6b8f2e-9c4a-4d1b-8e5f-1a2b3c4d5e6f", "network": "tcp",
             "tls": True, "servername": "node.mydomain.org"} for i in range(n)]


def _warp_spec():
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "client"))
    import warp_masque
    return warp_masque.build_spec({"private_key": "FAKE==",
        "endpoint_pub_key": "AAAA", "ipv4": "172.16.0.2"})


class TestPublicExitCountries(unittest.TestCase):
    def _gen(self, countries, consent=True, per_country=50, spec=None):
        from generate_yaml import apply_countries
        spec = apply_countries(spec or _warp_spec(), countries, consent)
        if (spec.get("public_exit") or {}).get("countries"):
            spec["public_exit"]["nodes"] = {
                c: _fake_public(per_country, 10 + 60 * i)
                for i, c in enumerate(spec["public_exit"]["countries"])}
        return generate(spec)

    def test_us_sg_total_exactly_26_embedded(self):
        import yaml
        text, manifest = self._gen("US,SG")
        doc = yaml.safe_load(text)
        self.assertEqual(len(doc["proxies"]), 26)
        self.assertNotIn("proxy-providers", doc)
        self.assertEqual(manifest["node_budget"]["composition"],
                         {"edge": 0, "warp": 6, "exit": 0, "public": {"US": 10, "SG": 10}})
        self.assertIn("WARP 6 + US 10 + SG 10 = 26", manifest["node_budget"]["table"])
        groups = {g["name"]: g for g in doc["proxy-groups"]}
        self.assertEqual(len(groups["公开-US"]["proxies"]), 10)
        for absent in ("公开-JP", "公开-HK"):
            self.assertNotIn(absent, groups)
        public = [p for p in doc["proxies"] if p["name"].startswith(("US-", "SG-"))]
        self.assertTrue(all(p["dialer-proxy"] == "落地入口" for p in public))

    def test_four_countries_still_26_and_own_exit_kept(self):
        spec = copy.deepcopy(SPEC)  # 2 优选入口 + 1 自有出口(链式)
        text, manifest = self._gen("US,SG,JP,HK", spec=spec)
        b = manifest["node_budget"]
        self.assertLessEqual(b["total"], 26)
        self.assertEqual(b["total"], 26)
        self.assertEqual(b["composition"]["exit"], 1)
        self.assertEqual(b["composition"]["public"], {"US": 6, "SG": 6, "JP": 6, "HK": 5})

    def test_short_source_redistributes_and_stays_under(self):
        from generate_yaml import apply_countries
        spec = apply_countries(_warp_spec(), "US,TW", True)
        spec["public_exit"]["nodes"] = {"US": _fake_public(50, 10), "TW": _fake_public(3, 100)}
        _, manifest = generate(spec)
        self.assertEqual(manifest["node_budget"]["composition"]["public"], {"US": 17, "TW": 3})
        self.assertEqual(manifest["node_budget"]["total"], 26)

    def test_empty_select_capped_and_custom_max(self):
        _, manifest = self._gen("")
        self.assertEqual(manifest["node_budget"]["total"], 26)
        spec = _warp_spec(); spec["max_nodes"] = 10
        _, manifest = generate(spec)
        self.assertEqual(manifest["node_budget"]["total"], 10)

    def test_invalid_max_and_missing_selection_rejected(self):
        for bad in (0, 3, 201, "26", True):
            spec = _warp_spec(); spec["max_nodes"] = bad
            with self.assertRaises(SpecError):
                generate(spec)
        from generate_yaml import apply_countries
        with self.assertRaises(SpecError):  # 没精选就生成，必须指去 refresh_public
            generate(apply_countries(_warp_spec(), "US", True))

    def test_invalid_country_and_missing_consent_rejected(self):
        with self.assertRaises(SpecError):
            self._gen("US,XX")
        with self.assertRaises(SpecError):
            self._gen("US", consent=False)

    def test_refresh_parse_clean_fictional(self):
        sys.path.insert(0, str(ROOT / "client"))
        import refresh_public as r
        sample = """proxies:
    - cipher: aes-256-gcm
      name: fake-ss
      password: fake-pw
      port: 19999
      server: 203.0.113.5
      type: ss
      udp: true
    - name: fake-dup
      cipher: aes-256-gcm
      password: fake-pw
      port: 19999
      server: 203.0.113.5
      type: ss
    - name: fake-udp
      password: fake-pw
      port: 443
      server: 203.0.113.6
      type: hysteria2
    - name: fake-ws-no-opts
      network: ws
      port: 443
      server: 203.0.113.7
      type: vless
      uuid: 3f6b8f2e-9c4a-4d1b-8e5f-1a2b3c4d5e6f
    - flow: xtls-rprx-vision
      name: fake-reality
      network: raw
      port: 443
      reality-opts:
        public-key: FAKEKEY
        short-id: ab12
      server: 203.0.113.8
      servername: node.mydomain.org
      tls: true
      type: vless
      uuid: 3f6b8f2e-9c4a-4d1b-8e5f-1a2b3c4d5e6f
proxy-groups:
    - name: ignored
      type: select
"""
        raw = r.parse_clash_proxies(sample)
        self.assertEqual(len(raw), 5)
        clean, stats = r.clean_nodes(raw)
        self.assertEqual(stats, {"raw": 5, "udp_or_unknown": 1, "malformed": 1,
                                 "duplicate": 1, "clean": 2})
        reality = next(n for n in clean if n["type"] == "vless")
        self.assertEqual(reality["reality-opts"]["short-id"], "ab12")
        self.assertEqual(reality["network"], "tcp")
