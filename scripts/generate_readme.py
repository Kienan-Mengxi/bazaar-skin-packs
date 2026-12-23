#!/usr/bin/env python3
"""Generate README.md gallery for Kienan-Mengxi/bazaar-skin-packs from catalog.json."""

from __future__ import annotations

import argparse
import html
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

MANAGER_REPO = "Kienan-Mengxi/bazaar-skin-manager-lite"
PAGES_URL = "https://kienan-mengxi.github.io/bazaar-skin-packs/"
QQ_GROUP_NUMBER = "1139572470"
BACKUP_NETDISK_URL = "https://pan.quark.cn/s/f546f6fae84e"
BACKUP_NETDISK_CODE = "KZKp"


def _format_mb(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def _badge_url(label: str, color: str, style: str = "flat-square") -> str:
    # shields.io single-segment badge: '-' -> '--', '_' -> '__', ' ' -> '_'
    escaped = label.replace("-", "--").replace("_", "__").replace(" ", "_")
    encoded = urllib.parse.quote(escaped, safe="")
    return f"https://img.shields.io/badge/{encoded}-{color}?style={style}"


def _fetch_asset_downloads(repo: str) -> dict[str, int]:
    """Fetch cumulative download counts per asset across all GitHub Releases."""
    counts: dict[str, int] = defaultdict(int)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "bazaar-skin-packs-readme-generator",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    page = 1
    while True:
        url = f"https://api.github.com/repos/{repo}/releases?per_page=100&page={page}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as resp:
                releases = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            print(f"[warn] Failed to fetch GitHub release download counts: {exc}", file=sys.stderr)
            break
        if not isinstance(releases, list) or not releases:
            break
        for rel in releases:
            for asset in rel.get("assets") or []:
                name = str(asset.get("name") or "").strip()
                if name:
                    counts[name] += int(asset.get("download_count") or 0)
        if len(releases) < 100:
            break
        page += 1
    return dict(counts)


def _detect_new_slugs(repo_root: Path, catalog: dict[str, Any]) -> set[str]:
    """Detect packs newly added in the current release_tag.

    Priority:
    1. Explicit `added_in` field on pack entries matching current `release_tag`.
    2. Git history diff against the most recent commit whose catalog.json had a
       different `release_tag`.
    """
    release_tag = str(catalog.get("release_tag") or "").strip()
    packs = catalog.get("packs") or []

    explicit = {
        str(p.get("slug") or "")
        for p in packs
        if str(p.get("added_in") or "").strip() == release_tag and p.get("slug")
    }
    if explicit:
        return explicit

    if not release_tag:
        return set()

    try:
        log_out = subprocess.check_output(
            ["git", "-C", str(repo_root), "log", "--format=%H", "--", "catalog.json"],
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except Exception:
        return set()

    commits = [line.strip() for line in log_out.splitlines() if line.strip()]
    for commit in commits:
        try:
            raw = subprocess.check_output(
                ["git", "-C", str(repo_root), "show", f"{commit}:catalog.json"],
                stderr=subprocess.DEVNULL,
            ).decode("utf-8")
            prev = json.loads(raw)
        except Exception:
            continue
        prev_tag = str(prev.get("release_tag") or "").strip()
        if prev_tag and prev_tag != release_tag:
            prev_slugs = {str(p.get("slug") or "") for p in (prev.get("packs") or [])}
            cur_slugs = {str(p.get("slug") or "") for p in packs}
            return {s for s in (cur_slugs - prev_slugs) if s}

    return set()


def _render_card(
    pack: dict[str, Any],
    *,
    is_new: bool,
    col_width: int,
    download_count: int | None = None,
) -> str:
    operator = html.escape(str(pack.get("operator") or pack.get("name") or ""))
    subtitle = html.escape(str(pack.get("skin_subtitle") or ""))
    alt_text = html.escape(str(pack.get("name") or operator))
    thumb_rel = html.escape(str(pack.get("thumb_rel") or ""))
    download_url = html.escape(str(pack.get("download_url") or ""), quote=True)
    size_text = _format_mb(int(pack.get("size") or 0))
    dl_badge = _badge_url(f"⬇ {size_text}", "2ea44f")

    title_prefix = "🆕 " if is_new else ""
    subtitle_line = f"      <sub>{subtitle}</sub><br />\n" if subtitle else ""

    count_html = ""
    if download_count is not None:
        count_badge = _badge_url(f"📥 {download_count}", "4c566a")
        count_html = (
            f' <img src="{count_badge}" alt="累计下载 {download_count} 次"'
            f' title="累计下载 {download_count} 次" />'
        )

    return (
        f'    <td align="center" width="{col_width}%">\n'
        f'      <a href="{download_url}">\n'
        f'        <img src="{thumb_rel}" width="160" alt="{alt_text}" />\n'
        f"      </a><br />\n"
        f"      <b>{title_prefix}{operator}</b><br />\n"
        f"{subtitle_line}"
        f'      <a href="{download_url}"><img src="{dl_badge}" alt="下载 {alt_text}" /></a>{count_html}\n'
        f"    </td>"
    )


def _render_grid(
    packs: list[dict[str, Any]],
    *,
    is_new: bool,
    cols: int,
    downloads_by_asset: dict[str, int] | None = None,
) -> str:
    if not packs:
        return ""
    col_width = 100 // cols
    rows: list[str] = ["<table>"]
    for i in range(0, len(packs), cols):
        chunk = packs[i : i + cols]
        rows.append("  <tr>")
        for pack in chunk:
            asset_name = str(pack.get("asset_name") or "").strip()
            dl_count = (
                downloads_by_asset.get(asset_name, 0)
                if downloads_by_asset is not None and downloads_by_asset
                else None
            )
            rows.append(_render_card(pack, is_new=is_new, col_width=col_width, download_count=dl_count))
        for _ in range(cols - len(chunk)):
            rows.append(f'    <td width="{col_width}%"></td>')
        rows.append("  </tr>")
    rows.append("</table>")
    return "\n".join(rows)


def generate_readme(repo_root: Path, *, cols: int = 4, fetch_downloads: bool = True) -> str:
    catalog_path = repo_root / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

    repo = str(catalog.get("repo") or "Kienan-Mengxi/bazaar-skin-packs").strip()
    release_tag = str(catalog.get("release_tag") or "latest").strip()
    updated_utc = str(catalog.get("updated_at_utc") or "").strip()
    updated_date = updated_utc[:10] if len(updated_utc) >= 10 else updated_utc
    packs: list[dict[str, Any]] = list(catalog.get("packs") or [])
    downloads_by_asset = _fetch_asset_downloads(repo) if fetch_downloads else {}

    total_count = len(packs)
    e2_count = sum(1 for p in packs if "精二" in str(p.get("skin_subtitle") or ""))
    costume_count = total_count - e2_count
    pvp_count = sum(1 for p in packs if p.get("has_pvp_anim"))

    new_slugs = _detect_new_slugs(repo_root, catalog)
    new_packs = [p for p in packs if str(p.get("slug") or "") in new_slugs]
    archive_packs = [p for p in packs if str(p.get("slug") or "") not in new_slugs]

    total_downloads = sum(downloads_by_asset.values()) if downloads_by_asset else 0
    if total_downloads > 0:
        dl_value = urllib.parse.quote(f"{total_downloads:,}", safe="")
        downloads_badge = (
            f"https://img.shields.io/badge/{urllib.parse.quote('累计下载')}"
            f"-{dl_value}_{urllib.parse.quote('次')}-2ea44f?style=flat-square"
        )
        downloads_alt = f"累计下载 {total_downloads:,} 次"
    else:
        downloads_badge = (
            f"https://img.shields.io/github/downloads/{repo}/total"
            f"?style=flat-square&color=2ea44f&label={urllib.parse.quote('累计下载')}"
        )
        downloads_alt = "Downloads"

    count_badge = f"https://img.shields.io/badge/{urllib.parse.quote('收录皮肤')}-{total_count}_{urllib.parse.quote('套')}-e85d9e?style=flat-square"
    spine_badge = f"https://img.shields.io/badge/Spine-4.2_{urllib.parse.quote('全动态')}-f0883e?style=flat-square"
    qq_badge = f"https://img.shields.io/badge/{urllib.parse.quote('QQ交流群')}-{QQ_GROUP_NUMBER}-12B7F5?style=flat-square&logo=tencentqq&logoColor=white"
    btn_manager = f"https://img.shields.io/badge/{urllib.parse.quote('🚀_下载皮肤管理器_(推荐一键安装)')}-2ea44f?style=for-the-badge"
    btn_pages = f"https://img.shields.io/badge/{urllib.parse.quote('🌐_网页版皮肤图鉴_(支持搜索筛选)')}-2f81f7?style=for-the-badge"
    btn_releases = f"https://img.shields.io/badge/{urllib.parse.quote('📦_查看全部_Release_资源')}-6f42c1?style=for-the-badge"
    btn_netdisk = f"https://img.shields.io/badge/{urllib.parse.quote(f'☁️_备用夸克网盘_(提取码_{BACKUP_NETDISK_CODE})')}-0078D6?style=for-the-badge"

    nav_links = []
    if new_packs:
        nav_links.append(f'<a href="#new-arrivals">🆕 本期上新 ({len(new_packs)})</a>')
    if archive_packs:
        nav_links.append(f'<a href="#archive-packs">📚 往期收录 ({len(archive_packs)})</a>')
    elif not new_packs:
        nav_links.append(f'<a href="#all-packs">🖼️ 全部皮肤 ({total_count})</a>')
    nav_links.extend(
        [
            '<a href="#usage">🚀 使用方式</a>',
            '<a href="#feedback">💬 反馈与许愿</a>',
            '<a href="#disclaimer">📜 免责声明</a>',
        ]
    )

    sections: list[str] = [
        "<!-- 此文件由 scripts/generate_readme.py 根据 catalog.json 自动生成，请勿手工修改 -->",
        "",
        '<div align="center">',
        "",
        "# 🎨 大巴扎 Mod 在线皮肤库",
        "",
        "### Bazaar Skin Packs Catalog",
        "",
        f"[大巴扎 Mod 皮肤管理器](https://github.com/{MANAGER_REPO}) 官方配套免费动态皮肤库  ",
        "**Spine 4.2 全动态立绘 · 局内 3D 破框动态头像 · 全套日配语音 · 5 场景实机锚点标定**",
        "",
        "<p>",
        f'  <a href="https://github.com/{repo}/releases/latest">',
        f'    <img src="https://img.shields.io/github/v/release/{repo}?style=flat-square&color=6f42c1&label={urllib.parse.quote("当前图鉴版本")}" alt="Latest Release" />',
        "  </a>",
        f'  <img src="{count_badge}" alt="收录皮肤 {total_count} 套" />',
        f'  <a href="https://github.com/{repo}/releases">',
        f'    <img src="{downloads_badge}" alt="{downloads_alt}" />',
        "  </a>",
        f'  <img src="{spine_badge}" alt="Spine 4.2 全动态" />',
        '  <a href="#feedback">',
        f'    <img src="{qq_badge}" alt="QQ 交流群 {QQ_GROUP_NUMBER}" />',
        "  </a>",
        "</p>",
        "",
        "<p>",
        f'  <a href="https://github.com/{MANAGER_REPO}/releases/latest">',
        f'    <img src="{btn_manager}" alt="下载皮肤管理器" />',
        "  </a>",
        "  &nbsp;",
        f'  <a href="{PAGES_URL}">',
        f'    <img src="{btn_pages}" alt="打开网页版皮肤图鉴" />',
        "  </a>",
        "  &nbsp;",
        f'  <a href="https://github.com/{repo}/releases/latest">',
        f'    <img src="{btn_releases}" alt="查看全部 Release 资源" />',
        "  </a>",
        "  &nbsp;",
        f'  <a href="{BACKUP_NETDISK_URL}">',
        f'    <img src="{btn_netdisk}" alt="备用夸克网盘下载" />',
        "  </a>",
        "</p>",
        "",
        "<p>",
        "  " + " ·\n  ".join(nav_links),
        "</p>",
        "",
        "</div>",
        "",
        '<a id="usage"></a>',
        "",
        "> [!TIP]",
        f"> **推荐一键安装**：无需在此页面逐个手动下载！直接打开 **[大巴扎 Mod 皮肤管理器](https://github.com/{MANAGER_REPO})**，点击顶部 **「在线皮肤库」** 即可享受**国内多节点加速**、SHA-256 自动校验、排队批量下载与一键更新。  ",
        f"> **手动安装方式**：点击下方画廊中任意皮肤卡片或下载按钮获取 `.zip`，直接拖入管理器窗口任意位置即可导入。  ",
        f"> **交互式检索**：也可以访问 **[网页版皮肤图鉴]({PAGES_URL})** 按关键词搜索、按标签筛选、点击查看大图或一键复制加速下载链接。  ",
        f"> **备用网盘下载**：若通过 GitHub 下载缓慢，可使用备用夸克网盘链接：<{BACKUP_NETDISK_URL}> ｜ 提取码：**`{BACKUP_NETDISK_CODE}`**",
        "",
        f"当前目录版本：**`{release_tag}`** · 共收录 **{total_count}** 套皮肤（**{costume_count}** 套动态时装 + **{e2_count}** 套精二动态，其中 **{pvp_count}** 套含 PvP 开战演出）· 更新日期：`{updated_date}`",
        "",
        "---",
        "",
    ]

    if new_packs:
        sections.extend(
            [
                '<a id="new-arrivals"></a>',
                f"## 🆕 本期上新（`{release_tag}` · {len(new_packs)} 套）",
                "",
                _render_grid(new_packs, is_new=True, cols=cols, downloads_by_asset=downloads_by_asset),
                "",
                "---",
                "",
            ]
        )

    if archive_packs:
        sections.extend(
            [
                '<a id="archive-packs"></a>',
                f"## 📚 往期收录（{len(archive_packs)} 套）",
                "",
                _render_grid(archive_packs, is_new=False, cols=cols, downloads_by_asset=downloads_by_asset),
                "",
                "---",
                "",
            ]
        )
    elif not new_packs:
        sections.extend(
            [
                '<a id="all-packs"></a>',
                f"## 🖼️ 全部收录皮肤（{total_count} 套）",
                "",
                _render_grid(packs, is_new=False, cols=cols, downloads_by_asset=downloads_by_asset),
                "",
                "---",
                "",
            ]
        )

    sections.extend(
        [
            '<a id="feedback"></a>',
            "## 💬 问题反馈、交流群与皮肤许愿",
            "",
            "<table>",
            "  <tr>",
            '    <td align="center" width="210">',
            f'      <img src="assets/qq-group-qr.png" width="180" alt="大巴扎 Mod 皮肤管理器 QQ 交流群二维码（{QQ_GROUP_NUMBER}）" />',
            "    </td>",
            "    <td>",
            f"      <b>📌 软件官方 QQ 交流群：<code>{QQ_GROUP_NUMBER}</code></b><br /><br />",
            "      <ul>",
            "        <li>🛠️ <b>使用答疑与问题解决</b>：皮肤安装、锚点偏移、语音或游戏更新问题实时咨询</li>",
            "        <li>🎨 <b>皮肤许愿与上新动态</b>：欢迎进群许愿想看的干员时装并第一时间获取上新通知</li>",
            f'        <li>🐛 <b>GitHub Issues 入口</b>：本仓库仅托管在线目录与 Release 资源，如需提交截图或「导出诊断」压缩包，请前往 <a href="https://github.com/{MANAGER_REPO}/issues">主仓库 Issues</a></li>',
            "      </ul>",
            f"      <sub>使用手机 QQ 扫描左侧二维码，或直接搜索群号 <b>{QQ_GROUP_NUMBER}</b> 即可加入</sub>",
            "    </td>",
            "  </tr>",
            "</table>",
            "",
            "---",
            "",
            '<a id="disclaimer"></a>',
            "## 📜 免责与版权声明",
            "",
            "- 本仓库收录的所有皮肤包均为**完全免费、非商业性质**的社区爱好者自制 Mod，仅供个人学习与娱乐交流使用，严禁用于任何商业用途或倒卖。",
            "- 角色立绘、Spine 骨骼动画及日配语音等原始美术与音频资源版权均归属原权利方所有；游戏本体及相关素材版权归属《The Bazaar》官方所有。",
            f"- 如有版权异议或侵权通知，请通过 **[主仓库 Issues](https://github.com/{MANAGER_REPO}/issues)** 联系处理，我们将在核实后第一时间下架相关资源。",
            "",
        ]
    )

    return "\n".join(sections)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate README.md from catalog.json")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Path to bazaar-skin-packs repository root",
    )
    parser.add_argument("--cols", type=int, default=4, help="Gallery columns per row (default: 4)")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with non-zero status if README.md is out of date without writing",
    )
    parser.add_argument(
        "--no-downloads",
        action="store_true",
        help="Skip fetching per-skin download counts from GitHub Releases API",
    )
    args = parser.parse_args()

    rendered = generate_readme(
        args.repo_root,
        cols=max(1, args.cols),
        fetch_downloads=not args.no_downloads,
    )
    readme_path = args.repo_root / "README.md"

    if args.check:
        current = readme_path.read_text(encoding="utf-8") if readme_path.exists() else ""
        if current != rendered:
            print("README.md is out of date. Run scripts/generate_readme.py to update.", file=sys.stderr)
            return 1
        print("README.md is up to date.")
        return 0

    readme_path.write_text(rendered, encoding="utf-8", newline="\n")
    print(f"Generated {readme_path} ({len(rendered)} chars)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
