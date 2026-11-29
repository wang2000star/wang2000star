#!/usr/bin/env python3
"""Generate the SoftwareIndex showcase SVG card for the GitHub profile README.

GitHub serves README SVGs through a strict image proxy: external images and
scripts are stripped, but inline Base64 images are allowed. The app screenshot
is therefore resized, JPEG-compressed and embedded directly into the SVG.

Live numbers (stars, latest release) come from the GitHub REST API. When the
API is unavailable (rate limit / network issue) the script falls back to the
last successfully cached values in profile/software-card-data.json.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "profile" / "software-index.svg"
CACHE = ROOT / "profile" / "software-card-data.json"

REPO = "wang2000star/SoftwareIndex"
SCREENSHOT_URL = (
    "https://raw.githubusercontent.com/wang2000star/SoftwareIndex/main/docs/preview.png"
)

FALLBACK_DATA = {
    "stars": 0,
    "version": "1.0.4",
    "released": "",
    "categories": 13,
}

DEFAULT_HEADERS = {
    "User-Agent": "profile-card-generator",
    "Accept": "application/vnd.github+json",
}


def api_get(path: str) -> dict:
    url = f"https://api.github.com{path}"
    headers = dict(DEFAULT_HEADERS)
    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def load_cache() -> dict:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return {}


def collect_data() -> dict:
    """Merge cached values with fresh API data; never lose previously fetched stats."""
    data = dict(FALLBACK_DATA)
    data.update(load_cache())

    try:
        repo = api_get(f"/repos/{REPO}")
        if isinstance(repo.get("stargazers_count"), int):
            data["stars"] = repo["stargazers_count"]
    except Exception as exc:  # noqa: BLE001 - graceful degradation is the point
        print(f"warn: could not fetch repo stats: {exc}", file=sys.stderr)

    try:
        release = api_get(f"/repos/{REPO}/releases/latest")
        if release.get("tag_name"):
            data["version"] = str(release["tag_name"]).lstrip("v")
        if release.get("published_at"):
            data["released"] = str(release["published_at"])[:10]
    except Exception as exc:  # noqa: BLE001
        print(f"warn: could not fetch latest release: {exc}", file=sys.stderr)

    return data


def load_screenshot(local_path: str | None) -> str | None:
    """Return a Base64 data URI for a resized JPEG, or None if unavailable."""
    from PIL import Image  # imported lazily so the script degrades without Pillow

    payload: bytes | None = None
    if local_path:
        payload = Path(local_path).read_bytes()
    else:
        request = urllib.request.Request(SCREENSHOT_URL, headers=DEFAULT_HEADERS)
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()

    with Image.open(BytesIO(payload)) as image:
        image = image.convert("RGB")
        image.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=78, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def stat_box(x: int, y: int, accent: str, label: str, value: str, w: int = 182, h: int = 72) -> str:
    return f"""
      <g transform="translate({x},{y})">
        <rect width="{w}" height="{h}" rx="10" fill="#111827" stroke="#1f2937"/>
        <rect width="3" height="{h}" rx="1.5" fill="{accent}"/>
        <text x="16" y="24" fill="#8b98ad" font-size="12">{escape(label)}</text>
        <text x="16" y="55" fill="{accent}" font-size="23" font-weight="700">{escape(value)}</text>
      </g>"""


def build(data: dict, image_uri: str | None) -> str:
    now = datetime.now(timezone.utc)
    gen_time = now.astimezone(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")

    if image_uri:
        screenshot = f"""
      <clipPath id="shot"><rect x="30" y="88" width="660" height="410" rx="10"/></clipPath>
      <g clip-path="url(#shot)">
        <image href="{image_uri}" x="30" y="88" width="660" height="410" preserveAspectRatio="xMidYMid slice"/>
      </g>
      <rect x="30.5" y="88.5" width="659" height="409" rx="10" fill="none" stroke="#1f2937"/>"""
    else:
        screenshot = """
      <rect x="30" y="88" width="660" height="410" rx="10" fill="#111827" stroke="#1f2937"/>
      <text x="360" y="293" fill="#8b98ad" font-size="16" text-anchor="middle">截图暂不可用，请稍后重试</text>"""

    stars = f"{data.get('stars', 0):,}"
    version = f"v{data.get('version', '-')}" if data.get("version") else "—"
    released = data.get("released") or "—"
    categories = data.get("categories", 13)

    right = f"""
      <text x="730" y="126" fill="#f4f7fc" font-size="28" font-weight="700">软件索引</text>
      <text x="730" y="152" fill="#8b98ad" font-size="13">SoftwareIndex · 点击卡片打开项目主页 →</text>
      <text x="730" y="180" fill="#c7d0de" font-size="13">自动按用途整理 Windows 已安装软件</text>
      {stat_box(730, 204, "#f7768e", "GitHub Stars", stars)}
      {stat_box(924, 204, "#7aa2f7", "最新版本", version)}
      {stat_box(730, 288, "#9ece6a", "用途分类", f"{categories} 类")}
      {stat_box(924, 288, "#bb9af7", "发布日期", released)}
      <rect x="730" y="382" width="376" height="46" rx="10" fill="#0b1220" stroke="#1f2937"/>
      <text x="746" y="404" fill="#8b98ad" font-size="12">拼音搜索 · 一键启动 · 中英双语</text>
      <text x="746" y="421" fill="#6b7280" font-size="11">数据仅存本机，不联网、不上传 · MIT License</text>"""

    footer = (
        f"每天自动更新 · 生成于北京时间 {gen_time} · "
        "数据来源 GitHub API · 截图来自项目 README"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1152" height="558" viewBox="0 0 1152 558" role="img" aria-labelledby="title desc">
  <title id="title">Software Index · 软件索引</title>
  <desc id="desc">软件索引项目展示卡片：应用界面截图、GitHub Star 数、最新版本、分类数量与发布日期。</desc>
  <defs>
    <linearGradient id="hdr" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#60a5fa"/>
      <stop offset="0.5" stop-color="#a78bfa"/>
      <stop offset="1" stop-color="#2dd4bf"/>
    </linearGradient>
  </defs>
  <rect width="1152" height="558" rx="14" fill="#05070d"/>
  <rect x="0.5" y="0.5" width="1151" height="557" rx="14" fill="none" stroke="#1f2937"/>
  <text x="30" y="46" fill="url(#hdr)" font-size="26" font-weight="700">SOFTWARE INDEX</text>
  <text x="286" y="46" fill="#8b98ad" font-size="14">软件索引 · Windows 软件自动分类与搜索 →</text>
  <line x1="30" y1="66" x2="1122" y2="66" stroke="#1f2937"/>
  {screenshot}
  {right}
  <line x1="30" y1="518" x2="1122" y2="518" stroke="#1f2937"/>
  <text x="30" y="542" fill="#4b5563" font-size="12">{escape(footer)}</text>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", help="local screenshot path (for offline generation)")
    args = parser.parse_args()

    data = collect_data()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        image_uri = load_screenshot(args.image)
    except Exception as exc:  # noqa: BLE001
        print(f"warn: could not load screenshot: {exc}", file=sys.stderr)
        image_uri = None

    OUTPUT.write_text(build(data, image_uri), encoding="utf-8")
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
