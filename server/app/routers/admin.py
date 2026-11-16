"""管理后台接口:模板下载、导入校验、导入合并。"""

from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import runtime_config
from app.auth import require_admin
from app.data_store import load_library
from app.importer import (
    check_commit_row,
    clean_commit_data,
    commit_rows,
    generate_template,
    parse_workbook,
    validate_rows,
)
from app.metrics import search_count
from app.ppt_importer import parse_ppt

# 全部管理接口默认要求登录;登录/登出/me 在 auth.router,不挂此依赖
router = APIRouter(dependencies=[Depends(require_admin)])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class CommitRow(BaseModel):
    row_id: int
    sheet: Literal["tech", "booth", "expert"]
    status: str
    errors: list[str] = Field(default_factory=list)
    data: dict


class CommitRequest(BaseModel):
    rows: list[CommitRow] = Field(max_length=500)


class LlmConfigPayload(BaseModel):
    mock_ai: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""  # 空串表示保留已配置值
    llm_model: str = ""


class PptCardPayload(BaseModel):
    fields: dict


@router.get("/api/admin/stats")
def admin_stats():
    lib = load_library()
    return {
        "tech_count": len(lib["techs"]),
        "booth_count": len(lib["booths"]),
        "expert_count": len(lib["experts"]),
        "department_count": len(lib["departments"]),
        "search_count": search_count(),
    }


@router.get("/api/admin/template")
def download_template():
    return Response(
        content=generate_template(),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": "attachment; filename=innovation-template.xlsx"},
    )


@router.post("/api/admin/import/validate")
async def import_validate(file: UploadFile = File(...)):
    content = await file.read()
    try:
        parsed = parse_workbook(content)
    except Exception as exc:  # noqa: BLE001 — 任何解析失败都按"文件不符合模板"返回
        raise HTTPException(status_code=400, detail="文件解析失败,请使用下载的标准模板上传") from exc
    if not any(parsed.values()):
        raise HTTPException(status_code=400, detail="未识别到标准模板的表头,请下载模板并按原表名填写后再上传")
    return validate_rows(load_library(), parsed)


@router.post("/api/admin/import/ppt/validate")
async def import_ppt_validate(file: UploadFile = File(...)):
    """PPT(每文件一项技术)→ 抽取字段 → 复用合并库校验,供管理员人工修正。"""
    content = await file.read()
    try:
        fields = await parse_ppt(content)
    except Exception as exc:  # noqa: BLE001 — 任何解析失败都按"文件不符合"返回
        raise HTTPException(status_code=400, detail="PPT 解析失败,请上传 .pptx 文件") from exc
    row = validate_rows(load_library(), {"tech": [fields]})["rows"][0]
    return {"fields": fields, "row": row}


@router.post("/api/admin/import/ppt/revalidate")
def import_ppt_revalidate(body: PptCardPayload):
    """管理员编辑后的卡片提交前重新校验,防止失效展台引用等错误行入库。"""
    row = validate_rows(load_library(), {"tech": [body.fields]})["rows"][0]
    return {"row": row}


@router.post("/api/admin/import/commit")
def import_commit(body: CommitRequest):
    """客户端回传的 rows 一律不可信:提交前重跑必填/引用/长度复核并做字段白名单。

    复核失败整批拒绝(400),不落库;重复 ID 不算错误,仍由 commit_rows skip。
    """
    lib = load_library()
    batch_booth_ids = {
        row.data["id"] for row in body.rows
        if row.sheet == "booth" and isinstance(row.data.get("id"), str) and row.data.get("id")
    }
    rejected: list[str] = []
    cleaned_rows = []
    for row in body.rows:
        data = clean_commit_data(row.sheet, row.data)
        errors = check_commit_row(lib, row.sheet, data, batch_booth_ids)
        if errors:
            rejected.append(f"行{row.row_id}({';'.join(errors)})")
        else:
            payload = row.model_dump()
            payload["data"] = data
            cleaned_rows.append(payload)
    if rejected:
        raise HTTPException(
            status_code=400,
            detail="以下行未通过服务端复核,已拒绝导入:" + ";".join(rejected[:5]),
        )
    return commit_rows(lib, cleaned_rows)


def _llm_config_response() -> dict:
    eff = runtime_config.effective_settings()
    return {
        "mock_ai": eff["mock_ai"],
        "llm_base_url": eff["llm_base_url"],
        "llm_api_key": runtime_config.masked_key(eff["llm_api_key"]),
        "llm_api_key_set": bool(eff["llm_api_key"]),
        "llm_model": eff["llm_model"],
    }


@router.get("/api/admin/llm-config")
def get_llm_config():
    return _llm_config_response()


@router.post("/api/admin/llm-config")
def save_llm_config(body: LlmConfigPayload):
    try:
        runtime_config.save_runtime(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _llm_config_response()
