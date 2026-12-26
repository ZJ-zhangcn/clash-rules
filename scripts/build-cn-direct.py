#!/usr/bin/env python3
"""Build rules/loon/CN-Direct.lsr from Loyalsoldier clash-rules direct.txt.

Loon has no GEOSITE,cn (only GEOIP,CN), and CN services on overseas anycast IPs
(Alibaba/Tencent) miss GEOIP,CN and fall through to FINAL -> proxy. This list is
the domain-level equivalent of Clash's GEOSITE,cn.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "rules" / "loon" / "CN-Direct.lsr"
SRC = "https://cdn.jsdelivr.net/gh/Loyalsoldier/clash-rules@release/direct.txt"

# Not in Loyalsoldier's direct.txt but hit in real traffic.
EXTRA = [
    "DOMAIN-SUFFIX,qpic.cn",
    "DOMAIN-SUFFIX,qlogo.cn",
    "DOMAIN-SUFFIX,qq.com.cn",
    "DOMAIN-SUFFIX,wechatpay.cn",
]


def convert(text: str) -> list[str]:
    out, seen = [], set()
    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith("- "):
            continue
        item = s[2:].strip().strip("'\"")
        if not item:
            continue
        rule = "DOMAIN-SUFFIX," + item[2:] if item.startswith("+.") else "DOMAIN," + item
        if rule not in seen:
            seen.add(rule)
            out.append(rule)
    for rule in EXTRA:
        if rule not in seen:
            seen.add(rule)
            out.append(rule)
    return out


def main() -> int:
    text = subprocess.run(
        ["curl", "-sS", "--max-time", "120", SRC], capture_output=True, text=True, check=True
    ).stdout
    rules = convert(text)
    if len(rules) < 50000:
        print(f"refusing to write: only {len(rules)} rules parsed", file=sys.stderr)
        return 1
    OUT.write_text("\n".join(rules) + "\n", encoding="utf-8")
    print(f"{len(rules)} rules -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
