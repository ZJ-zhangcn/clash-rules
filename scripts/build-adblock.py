#!/usr/bin/env python3
"""生成通用去广告规则集（Clash + Loon 两份，同源同内容）。

上游（公开维护，非本仓库原创）：
  anti-AD       https://anti-ad.net/surge2.txt
  blackmatrix7  https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Loon/Advertising/Advertising_Domain.list

产物取两源**并集**，只做去重、格式转换、脏数据过滤和业务域白名单：
  rules/clash/Customer-AdBlock-Full.yaml   Clash/Stash domain 规则集（behavior: domain）
  rules/loon/Customer-AdBlock-Full.lsr     Loon 规则集（不带策略，订阅行写 REJECT）

用法：python3 scripts/build-adblock.py
"""
import argparse
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "antiad": "https://anti-ad.net/surge2.txt",
    "bm7": "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Loon/Advertising/Advertising_Domain.list",
}

# 只放行「必需的业务主机」，不放大根域。
# 写成 `qq.com`、`baidu.com` 这种整根会把 gdt.qq.com（广点通）一起放行，广告照样出。
ALLOW = {
    "942645.xyz", "zhangjiner.com",
    "weixin.qq.com", "mp.weixin.qq.com", "open.weixin.qq.com", "wx.qq.com",
    "res.wx.qq.com", "long.weixin.qq.com", "szminorshort.weixin.qq.com",
    "im.qq.com", "qqmail.com", "mail.qq.com", "smtp.qq.com",
    "openapi.alipay.com", "render.alipay.com", "gw.alipayobjects.com",
    "h5.m.taobao.com", "gw.api.taobao.com", "g.alicdn.com", "img.alicdn.com",
    "api.m.jd.com", "img14.360buyimg.com",
    "pay.pinduoduo.com", "mobile.yangkeduo.com",
    # 云闪付：tysdk 是 App 启动必经 SDK 主机，被 REJECT 会直接无网络（2026-12-26 实测）。
    # 只放行这一个主机，不放 95516.com 根域（ads.95516.com 仍拦）。
    "tysdk.95516.com",
    "apimobile.meituan.com", "p0.meituan.net",
    "api.bilibili.com", "i0.hdslb.com", "upos-sz-mirrorcos.bilivideo.com",
    "aweme.snssdk.com", "api5-normal-c-lf.amemv.com",
    "www.baidu.com", "map.baidu.com",
    "www.zhihu.com", "api.zhihu.com",
    "www.xiaohongshu.com", "edith.xiaohongshu.com",
    "apple.com", "icloud.com", "mzstatic.com", "gstatic.com", "googleapis.com",
    "github.com", "githubusercontent.com", "jsdelivr.net", "npmjs.com", "pypi.org",
    "microsoft.com", "windowsupdate.com", "msftconnecttest.com",
}


def fetch(url: str, cache: Path) -> str:
    cache.mkdir(parents=True, exist_ok=True)
    p = cache / re.sub(r"[^\w.-]", "_", url)[-120:]
    if p.exists() and p.stat().st_size > 1024:
        return p.read_text(encoding="utf-8", errors="replace")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 build-adblock"})
    with urllib.request.urlopen(req, timeout=120) as r:
        text = r.read().decode("utf-8", errors="replace")
    p.write_text(text, encoding="utf-8")
    return text


def dot_domains(text: str) -> set:
    """解析点前缀 DOMAIN-SET，返回纯域名集合。

    上游混了裸 IPv4（`.103.21.91.144`）和脏 TLD（`mg.5pk`），DOMAIN-SUFFIX 拦 IP 无效，
    这类数据会让客户端解析报错，直接丢掉。
    """
    out = set()
    for line in text.splitlines():
        s = line.strip().lower()
        if not s or s.startswith(("#", "!", "//")):
            continue
        s = s[1:] if s.startswith(".") else s
        s = s.rstrip(".")
        if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", s):
            continue
        if not re.fullmatch(r"([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+([a-z]{2,}|xn--[a-z0-9-]+)", s):
            continue
        out.add(s)
    return out


def allowed(domain: str) -> bool:
    return any(domain == a or domain.endswith("." + a) for a in ALLOW)


def version_of(texts: dict) -> str:
    v = {}
    for k, t in texts.items():
        m = re.search(r"#\s*(?:UPDATED|VER)[:=]\s*(\S+)", t)
        if m:
            v[k] = m.group(1)
    return " / ".join(f"{k}={x}" for k, x in v.items()) or "unknown"


def write_clash(path: Path, domains, header: list) -> int:
    """Stash/Mihomo domain 类型规则集（behavior: domain），条目为 +.domain。"""
    lines = [f"  # {h}" for h in header] + [f'  - "+.{d}"' for d in sorted(domains)]
    path.write_text("payload:\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return len(domains)


def write_loon(path: Path, domains, header: list) -> int:
    """Loon 规则集不带策略，策略由订阅行末尾的 `,REJECT` 指定。"""
    lines = [f"# {h}" for h in header] + [f"DOMAIN-SUFFIX,{d}" for d in sorted(domains)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(domains)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/build-adblock"))
    args = ap.parse_args()

    texts = {k: fetch(u, Path(args.cache)) for k, u in SOURCES.items()}
    anti, bm = dot_domains(texts["antiad"]), dot_domains(texts["bm7"])
    if len(anti) < 10000 or len(bm) < 10000:
        print(f"FAIL 上游解析异常 anti={len(anti)} bm={len(bm)}")
        return 1

    domains = {d for d in (anti | bm) if not allowed(d)}
    # 白名单必须真的没被拦，否则装上当天坏支付/聊天
    for a in ALLOW:
        assert not any(d == a or d.endswith("." + a) for d in domains), f"白名单被拦: {a}"

    ver = version_of(texts)
    header = [
        "通用去广告（anti-AD ∪ blackmatrix7 并集，覆盖优先）",
        f"生成：scripts/build-adblock.py，勿手改。上游版本：{ver}",
        f"规则数：{len(domains)}",
        "已知上限：自有域名下的广告位拦不掉；开屏素材有缓存，先清缓存再测。",
    ]
    n1 = write_clash(ROOT / "rules/clash/Customer-AdBlock-Full.yaml", domains, header)
    n2 = write_loon(ROOT / "rules/loon/Customer-AdBlock-Full.lsr", domains, header)
    assert n1 == n2
    print(f"clash={n1} loon={n2} 上游 anti={len(anti)} bm={len(bm)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
