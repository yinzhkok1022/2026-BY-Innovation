"""库查询接口:全量技术、热门标签、快捷提问词、展台(附技术与专家)及持久化图片。"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.data_store import experts_by_booth, hot_tags, load_library, quick_prompts
from app.media_store import resolve_tech_media
from app.zones import normalize_booth_zone

router = APIRouter()


@router.get("/api/techs")
def list_techs():
    return load_library()["techs"]


@router.get("/api/hot-tags")
def get_hot_tags():
    return hot_tags(load_library())


@router.get("/api/quick-prompts")
def get_quick_prompts(limit: int = Query(default=4, ge=1, le=8)):
    return quick_prompts(load_library(), limit=limit)


@router.get("/api/booths")
def list_booths():
    lib = load_library()
    result = []
    for booth in lib["booths"]:
        booth_techs = [
            tech for tech in lib["techs"] if tech["booth_id"] == booth["id"]
        ]
        zone, sub_zone = normalize_booth_zone(booth, booth_techs)
        item = dict(booth)
        item["zone"] = zone
        item["sub_zone"] = sub_zone
        item["techs"] = [
            {"id": tech["id"], "name": tech["name"]}
            for tech in booth_techs
        ]
        item["experts"] = [
            {"id": expert["id"], "name": expert["name"], "title": expert["title"]}
            for expert in experts_by_booth(lib, booth["id"])
        ]
        result.append(item)
    return result


@router.get("/api/media/{folder}/{filename}")
def get_tech_media(folder: str, filename: str):
    path = resolve_tech_media(folder, filename)
    if path is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    return FileResponse(
        path,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )
