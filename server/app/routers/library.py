"""库查询接口:全量技术、热门标签、快捷提问词、展台(附技术与专家)。"""

from fastapi import APIRouter, Query

from app.data_store import experts_by_booth, hot_tags, load_library, quick_prompts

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
        item = dict(booth)
        item["techs"] = [
            {"id": tech["id"], "name": tech["name"]}
            for tech in lib["techs"] if tech["booth_id"] == booth["id"]
        ]
        item["experts"] = [
            {"id": expert["id"], "name": expert["name"], "title": expert["title"]}
            for expert in experts_by_booth(lib, booth["id"])
        ]
        result.append(item)
    return result
