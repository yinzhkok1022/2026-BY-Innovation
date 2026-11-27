"""管理后台接口:模板下载、导入校验、导入合并。"""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app import llm, runtime_config
from app.auth import require_admin
from app.data_store import load_library, save_library
from app.importer import (
    check_commit_row,
    clean_commit_data,
    commit_rows,
    generate_template,
    parse_workbook,
    validate_rows,
)
from app.metrics import reset_search, search_count
from app.ppt_importer import parse_ppt_with_meta

logger = logging.getLogger("app.admin")

# 全部管理接口默认要求登录;登录/登出/me 在 auth.router,不挂此依赖
router = APIRouter(dependencies=[Depends(require_admin)])

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# 上传守卫:xlsx/pptx 本质是 zip 包,先验扩展名与 PK 魔数再限量读入,
# 避免 zip bomb / 改名伪装 / 超大文件全量进内存
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_ZIP_MAGIC = b"PK\x03\x04"


async def _read_upload(file: UploadFile, ext: str) -> bytes:
    filename = (file.filename or "").lower()
    if not filename.endswith(ext):
        raise HTTPException(status_code=415, detail=f"仅支持上传 {ext} 文件")
    # 多读 1 字节用于判断超限,不会把超大文件整体读进内存
    content = await file.read(_MAX_UPLOAD_BYTES + 1)
    if len(content) > _MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件超过 10MB 上限,请拆分后上传")
    if not content.startswith(_ZIP_MAGIC):
        raise HTTPException(status_code=415, detail="文件已损坏或不是有效的 Office 文件")
    return content


class CommitRow(BaseModel):
    row_id: int
    sheet: Literal["tech"]
    status: str
    errors: list[str] = Field(default_factory=list)
    data: dict


class CommitRequest(BaseModel):
    rows: list[CommitRow] = Field(max_length=500)


class LlmConfigPayload(BaseModel):
    # None = 本次未提供:只更新给出的字段,不再把生效配置静默覆盖回默认
    mock_ai: bool | None = None
    llm_base_url: str | None = None
    llm_api_key: str | None = None  # 空串表示保留已配置值
    llm_model: str | None = None
    llm_verify_ssl: bool | None = None
    llm_proxy_mode: Literal["auto", "direct", "system"] | None = None
    clear_api_key: bool = False  # 显式吊销已配置密钥(误配/泄露时使用)
    # PPT 视觉模型(可选):base_url/api_key 留空时默认复用上方主模型配置
    vision_base_url: str | None = None
    vision_api_key: str | None = None
    vision_model: str | None = None
    clear_vision_api_key: bool = False


class LlmTestPayload(BaseModel):
    target: Literal["llm", "vision"] = "llm"
    llm_base_url: str | None = None
    llm_api_key: str | None = None  # 留空时自动沿用当前已保存密钥
    llm_model: str | None = None
    llm_verify_ssl: bool | None = None
    llm_proxy_mode: Literal["auto", "direct", "system"] | None = None
    vision_base_url: str | None = None
    vision_api_key: str | None = None
    vision_model: str | None = None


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


@router.post("/api/admin/library/clear")
def clear_library():
    """清空技术成果、展台、专家与部门字典(原子写回空数组并重置搜索计数)。"""
    save_library({"techs": [], "booths": [], "experts": [], "departments": []})
    reset_search()
    logger.info("管理后台已清空全部成果库数据")
    return {
        "tech_count": 0,
        "booth_count": 0,
        "expert_count": 0,
        "department_count": 0,
        "search_count": 0,
    }


@router.get("/api/admin/template")
def download_template():
    # filename 为 ASCII 兜底,filename* 按 RFC 5987 发中文名,与前端 link.download 保持一致
    return Response(
        content=generate_template(),
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": (
                "attachment; filename=innovation-template.xlsx; "
                "filename*=UTF-8''%E6%8A%80%E6%9C%AF%E6%88%90%E6%9E%9C%E5%AF%BC%E5%85%A5%E6%A8%A1%E6%9D%BF.xlsx"
            ),
        },
    )


@router.post("/api/admin/import/validate")
async def import_validate(file: UploadFile = File(...)):
    content = await _read_upload(file, ".xlsx")
    try:
        parsed = parse_workbook(content)
    except Exception as exc:  # noqa: BLE001 — 任何解析失败都按"文件不符合模板"返回
        logger.warning("Excel 解析失败", exc_info=True)
        raise HTTPException(status_code=400, detail="文件解析失败,请使用下载的标准模板上传") from exc
    if not any(parsed.values()):
        raise HTTPException(status_code=400, detail="未识别到标准模板的表头,请下载模板并按标准表头填写后再上传")
    return validate_rows(load_library(), parsed)


@router.post("/api/admin/import/ppt/validate")
async def import_ppt_validate(file: UploadFile = File(...)):
    """PPT(每文件一项技术)→ 抽取字段(含视觉识图)→ 复用合并库校验,供管理员人工修正。"""
    content = await _read_upload(file, ".pptx")
    try:
        fields, meta = await parse_ppt_with_meta(content)
    except Exception as exc:  # noqa: BLE001 — 任何解析失败都按"文件不符合"返回
        logger.warning("PPT 解析失败", exc_info=True)
        raise HTTPException(status_code=400, detail="PPT 解析失败,请上传 .pptx 文件") from exc
    row = _first_row(validate_rows(load_library(), {"tech": [fields]}))
    return {"fields": fields, "row": row, "meta": meta}


@router.post("/api/admin/import/ppt/revalidate")
def import_ppt_revalidate(body: PptCardPayload):
    """管理员编辑后的卡片提交前重新校验,防止失效展台引用等错误行入库。"""
    row = _first_row(validate_rows(load_library(), {"tech": [body.fields]}))
    return {"row": row}


def _first_row(report: dict) -> dict | None:
    rows = report.get("rows") or []
    return rows[0] if rows else None


@router.post("/api/admin/import/commit")
def import_commit(body: CommitRequest):
    """客户端回传的 rows 一律不可信:提交前重跑必填/引用/长度复核并做字段白名单。

    复核失败整批拒绝(400),不落库;重复 ID 不算错误,仍由 commit_rows skip。
    """
    lib = load_library()
    rejected: list[str] = []
    cleaned_rows = []
    for row in body.rows:
        data = clean_commit_data(row.sheet, row.data)
        errors = check_commit_row(lib, row.sheet, data)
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
        "llm_verify_ssl": bool(eff["llm_verify_ssl"]),
        "llm_proxy_mode": eff["llm_proxy_mode"] or "auto",
        "vision_base_url": eff["vision_base_url"],
        "vision_api_key": runtime_config.masked_key(eff["vision_api_key"]),
        "vision_api_key_set": bool(eff["vision_api_key"]),
        "vision_model": eff["vision_model"],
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


@router.post("/api/admin/llm-config/test")
async def test_llm_config(body: LlmTestPayload):
    """用表单参数(空字段回落已保存配置)发探测请求,不改写当前生效配置。"""
    eff = runtime_config.effective_settings()
    probe_kwargs: dict = {}
    if body.llm_verify_ssl is not None and bool(body.llm_verify_ssl) != bool(eff["llm_verify_ssl"]):
        probe_kwargs["verify_ssl"] = bool(body.llm_verify_ssl)
    if body.llm_proxy_mode is not None and body.llm_proxy_mode != (eff["llm_proxy_mode"] or "auto"):
        probe_kwargs["proxy_mode"] = body.llm_proxy_mode
    if body.target == "vision":
        base_url = (
            (body.vision_base_url or "").strip()
            or eff["vision_base_url"]
            or (body.llm_base_url or "").strip()
            or eff["llm_base_url"]
        )
        api_key = (
            (body.vision_api_key or "").strip()
            or eff["vision_api_key"]
            or (body.llm_api_key or "").strip()
            or eff["llm_api_key"]
        )
        model = (body.vision_model or "").strip() or eff["vision_model"]
        if not (base_url and api_key and model):
            raise HTTPException(
                status_code=400,
                detail="测试视觉模型需要填写视觉模型名称,并提供可用的接口地址与 API Key(可复用主模型配置)",
            )
        try:
            runtime_config.validate_base_url(base_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return await llm.probe_connection(base_url, api_key, model, with_image=True, **probe_kwargs)

    base_url = (body.llm_base_url or "").strip() or eff["llm_base_url"]
    api_key = (body.llm_api_key or "").strip() or eff["llm_api_key"]
    model = (body.llm_model or "").strip() or eff["llm_model"]
    if not (base_url and api_key and model):
        raise HTTPException(status_code=400, detail="测试连接需要填写接口地址、API Key 与模型名称")
    try:
        runtime_config.validate_base_url(base_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await llm.probe_connection(base_url, api_key, model, **probe_kwargs)
