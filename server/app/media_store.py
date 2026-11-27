"""PPT 媒体图片暂存、落盘与路径安全校验模块。

所有路径均基于 data_store._data_dir() / "media"，自动跟随 INNOVATION_DATA_DIR 隔离。
"""

import hashlib
import re
import shutil
import time
import uuid
from pathlib import Path

from app import data_store

_SAFE_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SAFE_IMAGE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}\.jpg$")
_STAGING_TTL_SECONDS = 24 * 60 * 60


def media_root() -> Path:
    return data_store._data_dir() / "media"


def staging_root() -> Path:
    return media_root() / "_staging"


def safe_tech_dir_name(tech_id: str) -> str:
    raw = (tech_id or "").strip()
    if _SAFE_SEGMENT_RE.fullmatch(raw) and raw != "_staging":
        return raw
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"tech_{digest}"


def _cleanup_expired_staging(max_age_seconds: int = _STAGING_TTL_SECONDS) -> None:
    root = staging_root()
    if not root.is_dir():
        return
    now = time.time()
    for entry in list(root.iterdir()):
        if not entry.is_dir():
            continue
        try:
            if now - entry.stat().st_mtime > max_age_seconds:
                shutil.rmtree(entry, ignore_errors=True)
        except OSError:
            continue


def stage_ppt_images(images: list[dict]) -> list[dict]:
    """将提取出的有效图片暂存到 media/_staging/<sid>/，返回管理端预览元数据。"""
    if not images:
        return []
    _cleanup_expired_staging()
    sid = uuid.uuid4().hex[:16]
    sdir = staging_root() / sid
    sdir.mkdir(parents=True, exist_ok=True)

    staged: list[dict] = []
    for idx, img in enumerate(images, start=1):
        raw_digest = re.sub(r"[^A-Za-z0-9_-]", "", str(img.get("digest") or ""))[:16]
        digest = raw_digest or uuid.uuid4().hex[:8]
        fname = f"{idx}_{digest}.jpg"
        (sdir / fname).write_bytes(img["jpeg_bytes"])

        slide_no = int(img.get("slide_no") or 0)
        slide_title = str(img.get("slide_title") or "").strip()
        caption = (
            str(img.get("caption") or "").strip()
            or slide_title
            or (f"第{slide_no}页图示" if slide_no else f"图示 {idx}")
        )
        staged.append({
            "id": f"img-{idx}",
            "staging_id": sid,
            "filename": fname,
            "preview_url": f"/api/admin/media/staging/{sid}/{fname}",
            "slide_no": slide_no,
            "slide_title": slide_title,
            "caption": caption,
            "width": int(img.get("width") or 0),
            "height": int(img.get("height") or 0),
        })
    return staged


def resolve_staging_image(staging_id: str, filename: str) -> Path | None:
    if not _SAFE_SEGMENT_RE.fullmatch(staging_id or ""):
        return None
    if not _SAFE_IMAGE_NAME_RE.fullmatch(filename or "") or filename.startswith(".") or ".." in filename:
        return None
    base = staging_root().resolve()
    target = (base / staging_id / filename).resolve()
    if target.parent.parent != base or not target.is_file():
        return None
    return target


def resolve_tech_media(folder: str, filename: str) -> Path | None:
    if not _SAFE_SEGMENT_RE.fullmatch(folder or "") or folder == "_staging":
        return None
    if not _SAFE_IMAGE_NAME_RE.fullmatch(filename or "") or filename.startswith(".") or ".." in filename:
        return None
    base = media_root().resolve()
    target = (base / folder / filename).resolve()
    if target.parent.parent != base or not target.is_file():
        return None
    return target


def validate_staged_media_items(
    items: list[dict],
    tech_id: str,
    existing_media: list[dict],
) -> list[str]:
    """在 commit 写盘前预检所有媒体引用，防止半途出错写穿。"""
    existing_files = {
        m.get("file")
        for m in (existing_media or [])
        if isinstance(m, dict) and m.get("file")
    }
    folder = safe_tech_dir_name(tech_id)
    errors: list[str] = []
    for idx, item in enumerate(items, start=1):
        sid = item.get("staging_id")
        fname = item.get("filename")
        file_rel = item.get("file")
        if sid and fname:
            if resolve_staging_image(str(sid), str(fname)) is None:
                errors.append(f"第 {idx} 张待提交图片已失效或不存在,请重新上传 PPT")
        elif file_rel:
            file_str = str(file_rel)
            if file_str not in existing_files or not file_str.startswith(f"{folder}/"):
                errors.append(f"第 {idx} 张图片引用无效")
            else:
                parts = file_str.split("/", 1)
                if len(parts) != 2 or resolve_tech_media(parts[0], parts[1]) is None:
                    errors.append(f"第 {idx} 张已有图片文件缺失")
        else:
            errors.append(f"第 {idx} 张图片缺少文件标识")
    return errors


def commit_tech_media(
    tech_id: str,
    items: list[dict],
    existing_media: list[dict],
) -> tuple[list[dict], set[str]]:
    """将确认保留的图片落盘到 media/<folder>/，并清理不再被引用的旧图。"""
    folder = safe_tech_dir_name(tech_id)
    dest_dir = media_root() / folder
    persisted: list[dict] = []
    used_staging_ids: set[str] = set()
    kept_names: set[str] = set()

    if items:
        dest_dir.mkdir(parents=True, exist_ok=True)

    for idx, item in enumerate(items, start=1):
        sid = item.get("staging_id")
        fname = item.get("filename")
        file_rel = item.get("file")
        out_name = ""

        if sid and fname:
            src = resolve_staging_image(str(sid), str(fname))
            if src is None:
                continue
            stem_parts = Path(str(fname)).stem.split("_", 1)
            suffix_digest = re.sub(r"[^A-Za-z0-9_-]", "", stem_parts[-1]) or "img"
            out_name = f"{idx}_{suffix_digest}.jpg"
            while out_name in kept_names:
                out_name = f"{idx}_{uuid.uuid4().hex[:6]}.jpg"
            shutil.copy2(src, dest_dir / out_name)
            used_staging_ids.add(str(sid))
        elif file_rel:
            src_name = Path(str(file_rel)).name
            src = resolve_tech_media(folder, src_name)
            if src is None:
                continue
            out_name = src_name
            if out_name in kept_names:
                out_name = f"{idx}_{src_name}"
                shutil.copy2(src, dest_dir / out_name)
        else:
            continue

        slide_no = int(item.get("slide_no") or 0)
        slide_title = str(item.get("slide_title") or "").strip()
        caption = (
            str(item.get("caption") or "").strip()
            or slide_title
            or (f"第{slide_no}页图示" if slide_no else f"图示 {idx}")
        )
        persisted.append({
            "id": f"img-{idx}",
            "file": f"{folder}/{out_name}",
            "url": f"/api/media/{folder}/{out_name}",
            "slide_no": slide_no,
            "slide_title": slide_title,
            "caption": caption,
        })
        kept_names.add(out_name)

    if dest_dir.is_dir():
        for entry in list(dest_dir.iterdir()):
            if entry.is_file() and entry.name not in kept_names:
                entry.unlink(missing_ok=True)
        if not any(dest_dir.iterdir()):
            dest_dir.rmdir()

    return persisted, used_staging_ids


def cleanup_staging_ids(staging_ids: set[str]) -> None:
    root = staging_root()
    for sid in staging_ids:
        if _SAFE_SEGMENT_RE.fullmatch(sid or ""):
            shutil.rmtree(root / sid, ignore_errors=True)


def clear_all_media() -> None:
    shutil.rmtree(media_root(), ignore_errors=True)
