#!/usr/bin/env python3
"""Generate README.md gallery for Kienan-Mengxi/bazaar-skin-packs from catalog.json."""

from __future__ import annotations

import argparse
import html
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

MANAGER_REPO = "Kienan-Mengxi/bazaar-skin-manager-lite"
PAGES_URL = "https://kienan-mengxi.github.io/bazaar-skin-packs/"


def _format_mb(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):.1f} MB"


def _badge_url(label: str, color: str, style: str = "flat-square") -> str:
    # shields.io single-segment badge: '-' -> '--', '_' -> '__', ' ' -> '_'
    escaped = label.replace("-", "--").replace("_", "__").replace(" ", "_")
    encoded = urllib.parse.quote(escaped, safe="")
    return f"https://img.shields.io/badge/{encoded}-{color}?style={style}"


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


def _render_card(pack: dict[str, Any], *, is_new: bool, col_width: int) -> str:
    operator = html.escape(str(pack.get("operator") or pack.get("name") or ""))
    subtitle = html.escape(str(pack.get("skin_subtitle") or ""))
    alt_text = html.escape(str(pack.get("name") or operator))
    thumb_rel = html.escape(str(pack.get("thumb_rel") or ""))
    download_url = html.escape(str(pack.get("download_url") or ""), quote=True)
    size_text = _format_mb(int(pack.get("size") or 0))
    dl_badge = _badge_url(f"⬇ {size_text}", "2ea44f")

    title_prefix = "🆕 " if is_new else ""
    subtitle_line = f"      <sub>{subtitle}</sub><br />\n" if subtitle else ""

    return (
        f'    <td align="center" width="{col_width}%">\n'
        f'      <a href="{download_url}">\n'
        f'        <img src="{thumb_rel}" width="160" alt="{alt_text}" />\n'
        f"      </a><br />\n"
        f"      <b>{title_prefix}{operator}</b><br />\n"
        f"{subtitle_line}"
        f'      <a href="{download_url}">\n'
        f'        <img src="{dl_badge}" alt="下载 {alt_text}" />\n'
        f"      </a>\n"
        f"    </td>"
    )


def _render_grid(packs: list[dict[str, Any]], *, is_new: bool, cols: int) -> str:
    if not packs:
        return ""
    col_width = 100 // cols
    rows: list[str] = ["<table>"]
    for i in range(0, len(packs), cols):
        chunk = packs[i : i + cols]
        rows.append("  <tr>")
        for pack in chunk:
            rows.append(_render_card(pack, is_new=is_new, col_width=col_width))
        for _ in range(cols - len(chunk)):
            rows.append(f'    <td width="{col_width}%"></td>')
        rows.append("  </tr>")
    rows.append("</table>")
    return "\n".join(rows)


def generate_readme(repo_root: Path, *, cols: int = 4) -> str:
    catalog_path = repo_root / "catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

    repo = str(catalog.get("repo") or "Kienan-Mengxi/bazaar-skin-packs").strip()
    release_tag = str(catalog.get("release_tag") or "latest").strip()
    updated_utc = str(catalog.get("updated_at_utc") or "").strip()
    updated_date = updated_utc[:10] if len(updated_utc) >= 10 else updated_utc
    packs: list[dict[str, Any]] = list(catalog.get("packs") or [])

    total_count = len(packs)
    e2_count = sum(1 for p in packs if "精二" in str(p.get("skin_subtitle") or ""))
    costume_count = total_count - e2_count
    pvp_count = sum(1 for p in packs if p.get("has_pvp_anim"))

    new_slugs = _detect_new_slugs(repo_root, catalog)
    new_packs = [p for p in packs if str(p.get("slug") or "") in new_slugs]
    archive_packs = [p for p in packs if str(p.get("slug") or "") not in new_slugs]

    count_badge = f"https://img.shields.io/badge/{urllib.parse.quote('收录皮肤')}-{total_count}_{urllib.parse.quote('套')}-e85d9e?style=flat-square"
    spine_badge = f"https://img.shields.io/badge/Spine-4.2_{urllib.parse.quote('全动态')}-f0883e?style=flat-square"
    btn_manager = f"https://img.shields.io/badge/{urllib.parse.quote('🚀_下载皮肤管理器_(推荐一键安装)')}-2ea44f?style=for-the-badge"
    btn_pages = f"https://img.shields.io/badge/{urllib.parse.quote('🌐_网页版皮肤图鉴_(支持搜索筛选)')}-2f81f7?style=for-the-badge"
    btn_releases = f"https://img.shields.io/badge/{urllib.parse.quote('📦_查看全部_Release_资源')}-6f42c1?style=for-the-badge"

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
        f'    <img src="https://img.shields.io/github/downloads/{repo}/total?style=flat-square&color=2ea44f&label={urllib.parse.quote("累计下载")}" alt="Downloads" />',
        "  </a>",
        f'  <img src="{spine_badge}" alt="Spine 4.2 全动态" />',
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
        f"> **交互式检索**：也可以访问 **[网页版皮肤图鉴]({PAGES_URL})** 按关键词搜索、按标签筛选、点击查看大图或一键复制加速下载链接。",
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
                _render_grid(new_packs, is_new=True, cols=cols),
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
                _render_grid(archive_packs, is_new=False, cols=cols),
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
                _render_grid(packs, is_new=False, cols=cols),
                "",
                "---",
                "",
            ]
        )

    sections.extend(
        [
            '<a id="feedback"></a>',
            "## 💬 问题反馈与皮肤许愿",
            "",
            f"- 本仓库仅用于托管在线皮肤目录与 Release 资源，**反馈与许愿统一在主仓库处理**：前往 **[bazaar-skin-manager-lite Issues](https://github.com/{MANAGER_REPO}/issues)** 提交。",
            "- 若遇到某款皮肤的锚点偏移、语音缺失、PvP 动画异常，欢迎附上皮肤名称与截图（或管理器顶部「导出诊断」生成的诊断包）以便快速修复。",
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
    args = parser.parse_args()

    rendered = generate_readme(args.repo_root, cols=max(1, args.cols))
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
