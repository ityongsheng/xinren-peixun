"""Staff questions against fictional documents. No model, network or personal data."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


# Freeze the corpus and the expected facts before tuning retrieval.
MANUALS = [
    ("楼层导览", "健身中心在六楼，出电梯左转。\n早餐厅位于三层东侧。\n自助洗衣房在七楼电梯旁。"),
    ("康体开放须知", "健身中心每日 06:30 至 22:30 开放。\n住客凭有效房卡免费进入健身中心。"),
    ("餐厅服务卡", "早餐供应时间为每天 06:45 到 10:15。\n未含早的成人每位 58 元。"),
    ("维修时的沟通", "健身房临时停用时，先向住客致歉，联系工程部核实恢复进展，再主动回告。"),
    ("礼宾接待", "行李寄存先核对姓名与件数，开具寄存联。\n领取行李须出示寄存联，遗失寄存联请交礼宾主管复核。"),
    ("房卡补发", "客人房卡遗失，前台需核验本人证件与入住登记，挂失旧卡后方可补办。"),
    ("离店操作", "正常退房时间为当天 12:00 前。\n延迟退房须由值班经理批准，前台不能自行承诺。"),
    ("当班接待手册", "入住时先问候，再核对预订信息。\n访客询问住客房号时不得透露，必要时联系住客本人。"),
    ("客房噪声", "客人投诉房间噪音时，先致歉，询问声源，联系当班安保并跟进处理结果。"),
    ("车行指引", "住店期间停车免费，离场前到前台登记车牌号。\n停车场入口位于酒店北侧辅路。"),
    ("洗烘说明", "自助洗衣房全天开放。\n洗衣机每次收费 12 元。"),
    ("水区开放安排", "游泳池每日 13:00 至 20:00 开放，儿童须由成人陪同。"),
]

# (question, required excerpts, forbidden excerpts)
ANSWERABLE = [
    ("健身房在哪里？", ["六楼"], ["三层", "七楼"]),
    ("住店的人想去锻炼，健身中心几层？几点关门？", ["六楼", "22:30"], ["10:15", "20:00"]),
    ("健身房凭什么进去？", ["房卡"], ["补办", "致歉"]),
    ("住客去健身房要花钱吗？", ["免费"], ["停用", "12 元"]),
    ("健身室暂时不能用，客人来投诉我怎么处理？", ["致歉", "工程部"], ["噪音", "免费"]),
    ("餐厅的早饭从几点到几点？", ["06:45", "10:15"], ["22:30"]),
    ("早餐厅怎么走？", ["三层"], ["六楼"]),
    ("没含早，成人吃早餐多少钱？", ["58 元"], ["12 元"]),
    ("自助洗衣房在哪、几点能用？", ["七楼", "全天"], ["六楼", "10:15"]),
    ("洗衣机多少钱一次？", ["12 元"], ["58 元"]),
    ("儿童可以单独去泳池吗？", ["成人陪同"], ["健身中心"]),
    ("行李怎么寄存？", ["姓名", "件数", "寄存联"], ["房卡"]),
    ("行李寄存联弄丢了找谁处理？", ["礼宾主管"], ["经理批准"]),
    ("住客的房卡丢了，补卡第一步做什么？", ["核验本人证件", "挂失旧卡"], ["健身中心"]),
    ("前台可以自己同意晚退房吗？", ["不能自行承诺", "值班经理"], ["早餐"]),
    ("延时退房要谁批准？", ["值班经理"], ["礼宾主管"]),
    ("正常退房最晚几点？", ["12:00"], ["22:30"]),
    ("客人来了办入住应该先做什么？", ["先问候", "预订"], ["补办"]),
    ("有人来打听客人的房间号，能告诉他吗？", ["不得透露"], ["退房"]),
    ("住客说房间太吵，我该怎么回？", ["声源", "安保"], ["停用"]),
    ("住客停车收钱吗？", ["免费"], ["12 元"]),
    ("停车需要登记什么？", ["车牌号"], ["本人证件"]),
    ("停车场入口在哪？", ["北侧"], ["三层"]),
]
UNANSWERABLE = [
    "健身房提供矿泉水吗？", "健身房有瑜伽垫吗？", "健身中心能带宠物吗？",
    "小朋友能单独进健身房吗？", "健身房是不是有淋浴？", "健身房有几台跑步机？",
    "健身房维修时能免费升级房型吗？", "泳池在哪一层？", "早餐儿童怎么收费？",
    "洗衣房是否提供烘干袋？", "停车场提供充电桩吗？", "前台可以免费延迟退房到几点？",
    "补办房卡多少钱？", "前台可不可以代替经理审批延迟退房？", "客人寄存行李最多几天？",
]
FOLLOWUPS = [
    ("健身房在几楼？", "那几点开门？", ["06:30"], ["20:00"]),
    ("健身房在几楼？", "那要带什么进去？", ["有效房卡"], ["七楼"]),
    ("健身房在几楼？", "早餐几点结束？", ["10:15"], ["22:30"]),
    ("早餐厅在几楼？", "那几点结束？", ["10:15"], ["22:30"]),
    ("健身房在几楼？", "停车要收费吗？", ["停车免费"], ["健身中心"]),
    ("健身房在几楼？", "能带孩子吗？", [], ["成人陪同"]),
    ("早餐厅在几楼？", "那能打包吗？", [], ["早餐供应"]),
]


@pytest.fixture(scope="module")
def hotel(tmp_path_factory):
    path = tmp_path_factory.mktemp("staff_questions") / "mock.sqlite"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("STUDIO_DB", str(path))
        mp.setenv("STUDIO_OFFLINE_RULES", "1")
        import app
        import core
        import knowledge
        import providers

        def forbidden(*args, **kwargs):
            pytest.fail("This is an offline-only, synthetic test.")

        mp.setattr(core, "DB", path)
        mp.setattr(core, "model_ready", lambda: False)
        mp.setattr(app, "voice_dir", lambda: None)
        mp.setattr(knowledge, "ai_json", forbidden)
        mp.setattr(providers, "_key", forbidden)
        mp.setattr(providers.httpx, "post", forbidden)
        with TestClient(app.app) as c:
            def submit(route, **body):
                result = c.post("/api/" + route, json=body)
                assert result.status_code == 200, result.text
                return result.json()
            submit("register", org="虚构测试酒店", industry="hotel", username="training_owner",
                   password="sample-pass", job="前台", name="测试负责人")
            for title, body in MANUALS:
                doc = submit("knowledge", title=title, body=body)
                if doc["status"] == "pending":
                    assert not doc["conflicts"], (title, doc["conflicts"])
                    submit(f"knowledge/{doc['id']}/review", action="approve")
            submit("members", username="training_staff", password="sample-pass", job="前台", name="测试学员")
            submit("login", username="training_staff", password="sample-pass")
            assert len(c.get("/api/knowledge").json()) == len(MANUALS)
            yield lambda q, context=(), **extra: submit(
                "ask", question=q, context_ids=context, smart=True, record_gap=False, **extra)


def check(reply, targets, unrelated):
    assert reply["grounded"] == bool(targets), reply["answer"]
    assert not reply["partial"], reply["answer"]
    assert all(t in reply["answer"] for t in targets), reply["answer"]
    assert not any(t in reply["answer"] for t in unrelated), reply["answer"]
    assert bool(reply["citations"]) == bool(targets)
    for cite in reply["citations"]:
        assert cite["quote"] in dict(MANUALS)[cite["title"]]
        assert cite["locator"] and cite["version"] == 1


@pytest.mark.parametrize("question,targets,unrelated", ANSWERABLE)
def test_known(hotel, question, targets, unrelated):
    check(hotel(question), targets, unrelated)


@pytest.mark.parametrize("question", UNANSWERABLE)
def test_unknown(hotel, question):
    check(hotel(question), [], [])


@pytest.mark.parametrize("first,question,targets,unrelated", FOLLOWUPS)
def test_next(hotel, first, question, targets, unrelated):
    initial = hotel(first)
    assert initial["context_ids"]
    check(hotel(question, initial["context_ids"], context_refs=initial["citations"]), targets, unrelated)


@pytest.mark.parametrize("question,targets,unrelated", [
    ("早餐和健身房都在几楼？", ["三层", "六楼"], ["七楼"]),
    ("健身房在几楼？早餐几点结束？", ["六楼", "10:15"], ["22:30"]),
    ("隔壁太吵，找谁帮忙？", ["联系当班安保"], ["临时停用"]),
    ("晚上十点后还能去健身房吗？", ["22:30"], ["六楼", "停用"]),
    ("今天健身房几点能修好？", [], []),
    ("健身房水杯能借吗？", [], []),
    ("前台可以提前办理入住吗？", [], []),
    ("入住需要哪些证件？", [], []),
    ("入住需要多少押金？", [], []),
    ("寄存行李要什么证件？", [], []),
    ("能不能停车过夜？", [], []),
    ("无障碍车位在什么位置？", [], []),
    ("给行李上保险吗？", [], []),
    ("泳池要戴泳帽吗？", [], []),
    ("早餐晚到能退钱吗？", [], []),
    ("没带身份证可以补房卡吗？", [], []),
])
def test_more_staff_questions(hotel, question, targets, unrelated):
    check(hotel(question), targets, unrelated)


def test_document_only(hotel):
    source = hotel("健身房几楼？")
    doc = source["context_id"]
    check(hotel("洗衣房在哪？", [doc], limit_to_context=True), ["七楼"], ["六楼"])
    # A different document specifies these hours. It is out of scope here.
    limited = hotel("健身房几点开门？", [doc], limit_to_context=True)
    assert not limited["grounded"] and "这份资料" in limited["answer"]
    assert not hotel("早餐几点开始？", [], limit_to_context=True)["grounded"]
    assert not hotel("早餐几点开始？", [doc, -1], limit_to_context=True)["grounded"]
    overview = hotel("请总结一下这份资料的要点", [doc], limit_to_context=True)
    assert overview["context_ids"] == [doc]
    assert not hotel("几点开门？", [doc])["grounded"]
    # A user cannot smuggle arbitrary text into the preceding reference.
    fake = [{"id": doc, "locator": "不存在", "quote": "任意文字"}]
    assert not hotel("那几点开门？", [doc], context_refs=fake)["grounded"]


def test_mixed_paragraph_does_not_merge_opening_hours():
    import knowledge
    row = dict(id=10, version=1, job="", source="manual", title="早餐与健身房",
               body="早餐在西侧大厅。健身房每日 08:00 至 19:00 开放。")
    assert knowledge._passage_scores([row], "早餐从几点开始？", set())["时间要求"] == []
    selected = knowledge._passage_scores([row], "健身房几点开放？", set())["时间要求"][0][1]
    assert selected["quote"] in row["body"] and "早餐" not in selected["quote"]


def test_slide_boundaries_numbers_and_followup():
    import knowledge
    row = dict(id=44, version=2, job="", source="upload", title="档案中心",
               body=("【幻灯片 1】\n轮岗教学\n前台接待\n借阅人要先登记联系电话。\n"
                     "【幻灯片 2】\n轮岗教学\n方案 A｜旧书修订\n先分拣破损页，再统计页数。\n"
                     "【幻灯片 4】\n轮岗教学\n方案 B｜旧书修订\n第一步\n检查书脊\n第二步\n修复封面\n"
                     "【幻灯片 5】\n轮岗教学\n历史沿革\n2024 年设立新馆。"))

    def search(q, prior=()):
        context = {44} if prior else set()
        groups = knowledge._passage_scores([row], q, context, prior)
        return [cite for _, cite in knowledge._select_passages({"ai": False}, q, groups)[0]]

    selected = search("方案B的旧书修订怎么操作？")
    assert len(selected) == 1 and selected[0]["locator"] == "幻灯片 4"
    assert "检查书脊" in selected[0]["quote"] and "修复封面" in selected[0]["quote"]
    assert selected[0]["quote"] in row["body"] and "轮岗教学" not in selected[0]["quote"]
    ref = [knowledge.FollowReference(id=44, locator=selected[0]["locator"])]
    assert search("接下来呢？", ref) == selected
    assert search("方案A的旧书修订怎么操作？", ref)[0]["locator"] == "幻灯片 2"
    assert search("第4页讲了什么？", ref) == selected
    assert not search("第3页讲了什么？")
    assert not search("档案中心电话是多少？")
