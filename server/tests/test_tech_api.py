async def test_tech_detail_returns_booth_experts_and_questions(client):
    r = await client.get("/api/techs/T001")
    assert r.status_code == 200
    body = r.json()
    assert body["tech"]["id"] == "T001"
    assert body["booth"]["id"] == "A12"
    assert body["booth"]["location"]
    assert len(body["experts"]) > 0
    assert all("name" in e and "title" in e for e in body["experts"])
    assert len(body["suggested_questions"]) == 3

async def test_tech_detail_404_for_unknown_id(client):
    r = await client.get("/api/techs/T999")
    assert r.status_code == 404


def test_suggested_questions_for_excel_imported_tech():
    """无 scenarios 的 Excel 导入技术应生成基于新字段的 3 条可读建议问题。"""
    from app.routers.tech import suggested_questions

    questions = suggested_questions({
        "scenarios": "",
        "problems": "跨厂区数据孤岛导致排障慢。",
        "promotion": "已在华东两厂复制推广",
        "cooperation_mode": "联合试点与工具复用",
    })
    assert len(questions) == 3
    assert all(not q.startswith("场景下") for q in questions)
    assert "复制与推广" in questions[1]
    assert "合作方式" in questions[2]

