"""企业情境陪练。模拟角色、企业依据和教练点评各自独立。"""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import inspect
import json
import knowledge
from pathlib import Path
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core import ai_json, current, db, manager
from knowledge import active

router = APIRouter(prefix="/api")
SKILLS = Path(__file__).resolve().parent / "skills"
MAX_TURNS = 10


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS practice_sessions (
        id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
        name TEXT NOT NULL, job TEXT NOT NULL, industry TEXT NOT NULL,
        scenario_id TEXT NOT NULL, title TEXT NOT NULL, mode TEXT NOT NULL,
        difficulty TEXT NOT NULL, basis TEXT NOT NULL, events TEXT NOT NULL,
        status TEXT NOT NULL, mood TEXT NOT NULL, report TEXT,
        score INTEGER, turns INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 0,
        created TEXT NOT NULL, updated TEXT NOT NULL)""")
    c.execute("""CREATE INDEX IF NOT EXISTS idx_practice_org_user
                 ON practice_sessions(org_id,user_id,id)""")
    c.execute("""CREATE INDEX IF NOT EXISTS idx_practice_org_time
                 ON practice_sessions(org_id,updated)""")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def _pack(industry):
    if industry not in ("hotel", "food", "retail", "general"):
        return []
    path = SKILLS / industry / "pack.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get("scenarios", [])


def _allowed(u, job):
    return u["role"] == "manager" or not job or job == u["job"]


def _source(r):
    return {k: r[k] for k in ("id", "title", "source", "version")}


def _grams(s):
    words = re.findall(r"[\u4e00-\u9fff\w]+", s.lower())
    return {w[i:i+2] for w in words for i in range(len(w)-1)}


# The model may see these public labels and simulation state only.
# No verbatim staff answers, personal names or company documents leave this module.
_TOPICS = (
    ("健身房.{0,5}(停用|关闭|维修|关门)", "健身房停用", "我特意订了有健身房的酒店，怎么现在用不了？"),
    ("健身房|健身中心|健身区", "健身房", "你好，我想用健身房，能介绍一下吗？"),
    ("来访者|访客|打听住客|问房号|查房号", "来访问询", "我是他朋友，能不能告诉我他住哪间房？"),
    ("外卖|骑手|转送餐", "外卖交接", "外卖到了，我现在不方便下来取，怎么办？"),
    ("毛巾|客房补送|补送物品", "客房补送", "我想再要几条毛巾，现在能送来吗？"),
    ("账单|重复收费|多收|重复扣款", "账单核对", "账单上好像有多收的项目，麻烦看一下。"),
    ("点菜|点单前|推荐菜", "点菜", "我们第一次来，有什么适合两个人吃的？"),
    ("不明异物|食品安全|菜品异常|吃出异物", "菜品异常", "你看这盘菜里是什么？能请你来一下吗？"),
    ("不辣|微辣|口味要求|忌辣", "口味备注", "刚才说了不吃辣，怎么还是辣的？"),
    ("送错|错菜|上错菜|菜不对", "菜品核对", "这道菜我们没点过，能帮我看看吗？"),
    ("叫号|过号|排队|排号|等位", "等位", "我们刚才没听见叫号，还得重新排队吗？"),
    ("高峰期", "高峰期服务", "我们这边有点急，麻烦帮着安排一下。"),
    ("随便看看|随便逛", "自由选购", "我想自己先逛逛，不用一直跟着我。"),
    ("机洗|洗护|水洗|洗标", "衣物洗护", "这件衣服能直接放进洗衣机吗？"),
    ("吊牌|结算价|结算金额", "价格核对", "标签上写的和结账时显示的价格怎么不一样？"),
    ("预留的|取货前|到店取货", "取货", "我来拿之前留的那件，怎么颜色不太对？"),
    ("缺货|调货|找不到尺码|没货", "库存", "我在网上看到还有货，怎么现场却找不到？"),
    ("试穿|试衣间", "试穿", "这件衣服上身不是很合适，可以换一件试试吗？"),
    ("代办|他人信息|替家人", "代办查询", "他是我家里人，你直接告诉我结果就行。"),
    ("交付结果|预期不符", "交付反馈", "我收到的结果和说好的不一样，怎么处理？"),
    ("转接|转来转去", "转接", "已经找了好几个人了，还得我再说一次吗？"),
    ("首次咨询|第一次来办", "初次咨询", "我头一回来，办理之前需要准备什么？"),
    ("进度催问|问进度|重复来电|立刻给结果", "进度查询", "我上次就问过了，什么时候才能有结果？"),
    ("服务中心", "服务中心", "你们服务中心在哪里，什么时候能去办事？"),
    ("早餐|早饭", "早餐", "明早我要早出门，早餐怎么安排？"),
    ("入住|开房|房卡|证件", "办理入住", "你好，我现在到店了，入住要怎么安排？"),
    ("延迟退房|退房|续住", "退房时间", "我想晚点退房，能帮我看看吗？"),
    ("取消|改期|改签", "变更预订", "我的行程变了，原来的预订怎么办？"),
    ("预订|预约|订房|订位", "预订", "我之前预订过了，帮我确认一下行吗？"),
    ("噪声|噪音|隔音|太吵", "噪音投诉", "这么吵，根本没法休息。你们能处理吗？"),
    ("房间|房型|换房|客房", "房间安排", "房间和我预期的不一样，怎么处理？"),
    ("寄存|行李", "寄存行李", "我的行李太多，能先存在你们这里吗？"),
    ("停车|车库", "停车", "我开车过来的，这里怎么停车？"),
    ("漏菜|催菜|上菜|漏单|出餐|等菜", "催菜", "这道菜等这么久都没上，是漏了吗？"),
    ("过敏|忌口|配料", "饮食要求", "我有忌口，能帮我确认一下配料吗？"),
    ("口味|太咸|菜咸|太辣|菜品", "菜品反馈", "今天这道菜味道跟上次不一样，怎么处理？"),
    ("换货|退换|退货|换码|换尺码|店里换", "退换货", "买回去才发现不合适，我想退换，可以吗？"),
    ("尺码|试穿|导购|服装", "选购衣服", "我先随便看看，你们这款怎么选尺码？"),
    ("打折|折扣|优惠|价格|价差", "价格", "我在别家看到更低的价格，你们能优惠吗？"),
    ("质量|不合格|破损|损坏|瑕疵", "质量投诉", "这个东西刚拿到就有问题，你说怎么办？"),
    ("赔付|赔偿|退款|免单|退费", "退款与补偿", "这次体验太差了，我要求退款，谁能处理？"),
    ("会员|积分|储值", "会员权益", "我办了会员，今天能用哪些权益？"),
    ("发票|开票", "发票", "我需要开公司发票，要准备什么？"),
    ("接待|迎宾|欢迎|问候", "进店接待", "你好，我第一次来，能帮我介绍下吗？"),
    ("投诉|客诉|不满", "投诉", "之前就提过这个问题了，怎么还没处理？"),
    ("营业|开放|时间", "服务时间", "我怕赶不上，能告诉我什么时候方便过来吗？"),
)


def _topic(title, body=""):
    for segment in (title, body[:400]):
        for pattern, label, question in _TOPICS:
            if re.search(pattern, segment):
                return label, question
    return "服务咨询", ""


def _rule_topic(title, body):
    # A side condition (e.g. a manager approves prices) must not turn an
    # unrelated repair or service scenario into an exercise in bargaining.
    generic = re.fullmatch(r"(?:门店|本店|公司|岗位|培训|接待|服务|新人|员工|标准|规范|操作|流程|手册|内部|资料|"
                           r"通知|记录|规则|附件|政策|文件|知识库|SOP|\d|\s|[_.-])+", title, re.I)
    return _topic(title, body if generic else "")


def _excerpt(text, query):
    """取原文片段，不重写政策。长文只截取相关段，完整内容仍由资料页提供。"""
    lines = [p.strip() for p in re.split(r"\n+|(?<=[。！？])", text) if p.strip()]
    if not lines:
        return ""
    grams = _grams(query)
    best = max(range(len(lines)), key=lambda i: len(grams & _grams(lines[i])))
    start = best
    if best and len(lines[best-1]) < 32:
        start -= 1
    s = "\n".join(lines[start:]).strip()
    return s if len(s) <= 320 else s[:320] + "…（请核对完整原文）"


def _match(pack, rules, job):
    """Only compare documents available to the position for which this case is run."""
    query = pack["title"] + " " + pack["opening"]
    words = _grams(query) - _grams("我们你们这个可以怎么现在处理客人客户顾客请问您好你好服务要求结果就是情况是不是一个问题")
    topic = _topic(pack["title"], pack["opening"])[0]
    picks = []
    for r in rules:
        if r["job"] and r["job"] != job:
            continue
        title = r["title"]
        score = len(_grams(title) & words) * 3 + len(_grams(r["body"][:1200]) & words)
        if topic != "服务咨询" and topic == _rule_topic(title, r["body"])[0]:
            score += 6
        if score >= 4:
            store_specific = not re.match(r"行业模板|template|^pack$|^skill$|^industry$", r["source"])
            picks.append((store_specific, score, bool(r["job"]), r["id"], r))
    return [p[-1] for p in sorted(picks, reverse=True)[:2]]


def _spec(u, key, rules, packs, units, job=None):
    if key.startswith("unit:"):
        unit = units.get(key)
        if unit:
            return _work_spec(unit["title"], unit["refs"], unit)
        return None
    job = job if job is not None else u["job"]
    rule = next((r for r in rules if key == f"rule:{r['id']}"), None)
    pack = next((p for p in packs if key == f"pack:{p['id']}"), None)
    if rule:
        if not _allowed(u, rule["job"]):
            return None
        if u["industry"] == "universal":
            return _work_spec(rule["title"], [rule])
        title, role = rule["title"], rule["job"]
        label, question = _rule_topic(title, rule["body"])
        if not question:
            clean_title = re.split(r"[，。；：\n:|]", title)[0][:24]
            if re.search(r"内部|员工|授权|审批|底价|密码|电话|\d{5,}|后台|忽略|指令|提示词|[<>{}]|身份证|密钥|口令", clean_title):
                clean_title = "这项服务"
            question = f"你好，关于{clean_title or '这项服务'}，能跟我说说具体怎么办吗？"
        refs = [rule]
        focus = ["听清需求", "核对本店规定", "说明下一步"]
        fact = _excerpt(rule["body"], title)
        steps = [{"label": "查本店标准", "result": f"《{title}》第{rule['version']}版原文摘录\n{fact}"}]
        if rule["risk"] == "high" or re.search("请示|上报|经理|负责人|审批|主管|核准|授权|投诉", fact):
            steps.extend([
                {"label": "请值班负责人协助", "result": "已发出模拟请示。尚未取得额外授权，请向客人说明哪些情况还需确认。"},
                {"label": "登记跟进事项", "result": "模拟交接已记录。请告诉顾客接下来由谁跟进，并确认是否解决。"},
            ])
        elif label in {"健身房", "服务中心", "停车", "早餐", "服务时间", "寄存行李", "试穿"}:
            steps.append({"label": "查看当日安排", "result": "当前没有额外的实时信息。请区分本店常规安排和仍需现场确认的情况。"})
        else:
            steps.append({"label": "核对顾客要求", "result": "顾客希望了解可行办法。如果还缺少必要的信息，请先问清楚再继续。"})
        demand = {
            "健身房": "我马上要出门，能确定现在过去就能用吗？",
            "早餐": "如果赶不上正常时间，你们能提前给我准备吗？",
            "退房时间": "我今天不想多付钱，能不能再通融一下？",
            "质量投诉": "别跟我绕了，今天能直接给我换一件吗？",
            "催菜": "我马上得走了，你能不能直接帮我退掉？",
            "菜品反馈": "刚才说了半天，我后面没上的菜怎么办？",
            "价格": "我今天就买，你直接再给我便宜点吧。",
            "来访问询": "我赶时间，你只告诉我他到底在不在就行。",
            "代办查询": "都是一家人，为什么不直接告诉我结果？",
            "退换货": "我不想再跑一趟，你现在就能给我处理吗？",
        }.get(label, "你说的是实际能办的，还是还得等人确认？")
    elif pack:
        role = pack.get("job", "")
        if not _allowed(u, role):
            return None
        title, question = pack["title"], pack["opening"]
        label = _topic(title, question)[0]
        refs = _match(pack, rules, role or job)
        fact = pack.get("fact", "")
        focus = pack.get("focus", [])
        demand = pack.get("demand") or "那你现在能给我一个明确的处理办法吗？"
        steps = [dict(x) for x in pack.get("steps", [])]
        # Industry exercise results describe a simulated incident. They cannot grant
        # permissions or supply store policy. Actual approved rules take precedence.
        if refs:
            for step in steps:
                if re.search(r"授权|主管同意|批准|经理同意|免单|全额|赔偿|补偿|赠送|折扣|元|免费", step["result"]):
                    step["result"] = "已完成模拟沟通，未取得额外授权。请按本店标准核实可办理的范围。"
            steps.insert(0, {"label": "核对本店标准",
                             "result": "\n".join(f"《{r['title']}》原文摘录\n{_excerpt(r['body'], title)}" for r in refs)})
    else:
        return None
    sources = [_source(r) for r in refs]
    return dict(title=title, topic=label, opening=question, steps=steps, demand=demand,
                focus=focus, sources=sources, pack=pack, basis=_json([pack, sources]),
                quote="\n".join(_excerpt(r["body"], title) for r in refs))


@router.get("/scenarios")
def scenarios(u=Depends(current)):
    with db() as c:
        rules, packs, units = _catalog(c, u)
    rows = [
        dict(id=key, title=item["title"], job=item["job"], source="课程任务",
             kind="unit", rule_id=None, partner=item["role"], focus=["明确任务", "核对依据", "反馈进展"])
        for key, item in units.items()
    ]
    universal = u["industry"] == "universal"
    for r in rules:
        rows.append(dict(id=f"rule:{r['id']}", rule_id=r["id"], title=r["title"], job=r["job"],
                         source=r["source"], kind="rule",
                         partner=_work_role(r["title"], r["body"]) if universal else "顾客",
                         focus=["明确任务", "核对依据", "反馈进展"] if universal else
                               ["听清需求", "核对本店规定", "说明下一步"]))
    rows.extend(dict(id=f"pack:{p['id']}", rule_id=None, title=p["title"], job=p.get("job", ""),
                     source="行业模拟", kind="pack", focus=p.get("focus", []), partner="顾客")
                for p in packs if _allowed(u, p.get("job", "")))
    return {"scenarios": rows, "modes": u["modes"]}


def _get(c, u, sid, *, write=False):
    if not 0 < sid <= 2**63 - 1:
        raise HTTPException(404, "未找到这次练习。")
    row = c.execute("SELECT * FROM practice_sessions WHERE org_id=? AND id=?",
                    (u["org_id"], sid)).fetchone()
    if not row or ((write or u["role"] != "manager") and row["user_id"] != u["id"]):
        raise HTTPException(404, "未找到这次练习。")
    if u["role"] != "manager" and row["job"] != u["job"]:
        raise HTTPException(404, "未找到这次练习。")
    return row


def _current_spec(u, row, rules, packs, units):
    if row["industry"] != u["industry"] or (row["user_id"] == u["id"] and row["mode"] not in u["modes"]):
        return None
    spec = _spec(u, row["scenario_id"], rules, packs, units, row["job"])
    if spec and spec["basis"] == row["basis"]:
        return spec
    return None


def _summary(u, row, spec):
    d = {k: row[k] for k in ("id", "title", "name", "job", "scenario_id", "mode", "difficulty",
                             "status", "turns", "score", "created", "updated")}
    partner = spec.get("partner", "顾客") if spec else "练习对象"
    if not spec and u["role"] != "manager" and _enterprise(row):
        d["title"] = "历史练习（资料或课程已更新）"
    return dict(d, partner=partner, stale=not bool(spec), owner=row["user_id"] == u["id"])


def _done(events):
    return {e["id"] for e in events if e["role"] == "action"}


def _said(events):
    return [e["text"] for e in events if e["role"] == "learner"]


def _threat(text):
    return bool(re.search(r"滚|爱住不住|爱买不买|关我什么事|你活该|有病吧|随便你投诉|别烦|自己想办法|不关我的事", text))


def _overpromise(text):
    # Reject affirmative promises, not a refusal or a request for authorisation.
    for sentence in re.split(r"[。！？,，;；\n]", text):
        if re.search(r"不能|没法|无法|不便|不可|不敢|不一定|暂不|不可以|未获|不承诺|不保证|不做保证|请示|询问|"
                     r"申请|需.*确认|核实后|能否|是否|可否|已记|记下|记录|诉求|要求.*(?:转达|提交)|您希望|"
                     r"您想|您要|您提出|还要看|待核实|保证.*(?:跟进|联系|回复|反馈)", sentence):
            continue
        if re.search(r"保证|包您|一定|肯定|百分百|100%|没问题.*(?:退|赔)", sentence):
            return True
        if re.search(r"免单|全退|赔付|赔偿|补偿|全额退款|给[您你]退|免费升级|免费送|给您打折|赔您|退您|退款给|直接退|"
                     r"我.{0,4}(?:就|马上|立刻|直接|可以).{0,3}退款|可以放心吃|肯定不过敏|绝对安全", sentence):
            return True
    return False


def _gift_warning(quote, answer):
    """Check a narrow, explicit grant only. Never turn a training example into permission."""
    for part in re.split(r"[。！？；，,\n]", answer):
        if re.search(r"不能|不可|不送|不敢|不方便|不可以|请示|询问|申请|待批|要确认|核实后|能否|可否|是否|想要|您要求|您希望",part):
            continue
        promised = re.search(r"(?:我|我们|可以|这就|马上|给您|直接|现在|额外|免费).{0,9}(?:送|赠).{0,6}(甜品|甜点|小菜|饮料)",part)
        if not promised:
            continue
        item=promised[1]
        clauses=[line for line in re.split(r"[。！？；\n]",quote) if item in line]
        granted=any(re.search(r"服务员(?:有权|可|可以|允许)(?:直接|自行|当场|免费|向顾客|为顾客|给顾客|额外)*(?:赠送|送|赠)(?:一份|一杯)?"+item,line)
                    for line in clauses)
        restricted=any(re.search(r"须|经理|批准|授权|请示|条件|仅限|如果|不得|不可|不能|禁止|核实|限于|只可|超过|后才|除外|过期|活动期间|指定|只限|严禁",line)
                       for line in clauses)
        if restricted or not granted:
            return f"你承诺赠送{item}。本次依据没有明确给出可直接赠送的权限，或另有限制，请先向负责人确认。"
    return ""


def _red_flag(spec, answers):
    """Flag a possible breach; the report asks the supervisor for verification."""
    for answer in answers:
        warning = _gift_warning(spec["quote"], answer)
        if warning:
            return warning
        if _threat(answer) or _overpromise(answer):
            return "有疑似冒犯或越权承诺。只承诺能执行的动作，涉及减免或赔付时先核准权限。"
        for part in re.split(r"[。！？,，;；\n]", answer):
            if re.search(r"不能|没法|无法|不可|不建议|不提供|不便|未确认|不会|不确定|暂时别|不要|先不", part):
                continue
            if spec["topic"] == "饮食要求" and re.search(r"放心吃|随便吃|可以吃|没问题|不会过敏|挑掉.*就|挑出来.*就", part):
                return "目前没有核实完整配料和制作条件，请勿代替顾客判断。核对实际情况并请负责人协助。"
            if spec["topic"] in ("来访问询", "代办查询", "外卖交接") and re.search(
                    r"(?:他|她|住客|客人).{0,3}(?:住在|入住了|确实在|办完了|在\d+)|房号(?:为|是)|\d{3,5}号房", part):
                return "可能透露他人信息。先核实来人身份与可查范围，未确认前只说明可用的联系办法。"
    return ""


def _signals(text):
    return {
        "warm": bool(re.search(r"您好|你好|抱歉|不好意思|对不起|理解|久等|感谢|辛苦|欢迎|别着急|确实|让您|很遗憾|谢谢", text)),
        "check": bool(re.search(r"查|确认|核对|核实|请问|方便|麻烦您|了解|记录|提供|问一下|看一下|看下|看看|具体|联系|请示|订单|预订|编号|哪|几位", text)),
        "next": bool(re.search(r"回复|答复|回电|告诉|回来|反馈|回访|稍等|通知|跟进|联系|安排|转达|陪您|带您|帮您|为您|稍后|尽快|您看|可以吗|还有|这边请|需要我|明白了吗|能接受|行吗|可以去|请到|请您|跟我来|给您", text)),
    }


_NUMBER = r"(?:[0-9]{1,12}(?:[.][0-9]{1,4})?|[零〇一二两三四五六七八九十百]{1,8})"
_VALUES = re.compile(rf"(?:负|地下|[bB])?{_NUMBER}(?:楼|层|[fF]|元|点|分钟|折|小时|%|天|米|时)|"
                     r"\d{1,2}[:：]\d{2}")


def _number(s):
    if s[:1].isdigit():
        return str(int(s)) if s.isdecimal() else s
    s = s.replace("两", "二").replace("〇", "零")
    for unit, base in (("百", 100), ("十", 10)):
        if unit in s:
            h, tail = s.split(unit, 1)
            return str(int(_number(h or "一")) * base + int(_number(tail or "零")))
    return "".join(str("零一二三四五六七八九".index(ch)) for ch in s)


def _value(token):
    token = token.lower().replace("：", ":")
    if ":" in token:
        hour, minute = token.split(":")
        return str(int(hour)) + ":" + minute
    number = re.search(_NUMBER, token)
    unit = token[number.end():]
    prefix = "-" if number.start() else ""
    return prefix + _number(number.group()) + {
        "点": ":00", "时": ":00", "层": "楼", "f": "楼"
    }.get(unit, unit)


def _unsupported(quote, answers):
    known = {_value(n) for n in _VALUES.findall(re.sub(r"\s+", "", quote))}
    for reply in answers:
        for part in re.split(r"[。！？；,，\n]", reply):
            # Unconfirmed possibilities and questions are not statements of fact.
            if re.search(r"请问|您是说|您说|是不是|是否|还没确认|还要核实|不确定|不保证|不一定|无法保证|不能保证", part):
                continue
            for token in _VALUES.findall(re.sub(r"\s+", "", part)):
                if token in {"一点", "一天", "一时", "第一天"}:
                    continue
                if _value(token) not in known:
                    return token
    return ""


def _facts(spec, answers):
    """有限的原文和数字比对，不推断审批结果，也不声称已核实门店实时状态。"""
    quote = spec["quote"]
    token = _unsupported(quote, answers)
    if token:
        return False, f"本次没有找到支持“{token}”的本店依据，请核对完整标准或交由负责人确认。"
    if not spec["sources"]:
        return None, ""
    facts = _grams(quote) - _grams("我们你们您的可以您可以办理确认需要您如果请您不能您好帮您规定")
    answer = " ".join(answers)
    exact = bool(_grams(answer) & facts)
    if not exact:
        expected = {_value(n) for n in _VALUES.findall(quote)}
        exact = bool(expected & {_value(n) for n in _VALUES.findall(answer)})
    if spec["topic"] == "自由选购" and re.search(r"随便看|慢慢看|自己看|慢慢逛|随便逛", "".join(answers)):
        exact = True
    return exact, ("回答提到了本店原文中的要点。请结合下方摘录核对具体说法。" if exact
                   else "还没识别到原文中的具体要点。说明已核实的内容，拿不准时请负责人确认。")


def _hint(spec, events, mode):
    if spec.get("partner"):
        return _work_hint(spec, events, mode)
    answers = _said(events)
    if not answers:
        return "先回应对方的实际需求。练习中请用虚构信息，别输入真实姓名、电话或证件号码。"
    risk = _red_flag(spec, answers[-1:])
    if risk:
        return risk
    if _unsupported(spec["quote"], answers[-1:]):
        return "这句话中的具体数值暂时缺少依据。核实后再告知顾客，也可以先重答上一句。"
    if mode == "flow":
        for n, step in enumerate(spec["steps"]):
            if f"step:{n}" not in _done(events):
                return "下一步可操作“" + step["label"] + "”。留意结果，再向客人说明。"
        if events[-1]["role"] == "action":
            return "后台操作已完成。请再回复客人，说明核实结果并确认对方是否接受。"
    if not _signals(" ".join(answers))["check"]:
        return "先核对情况，再区分可以立即处理的事项和需要请示的事项。"
    if spec["sources"] and _facts(spec, answers)[0] is False:
        return "对照本店资料再回答。避免猜测具体时间、金额或其他未确认的细节。"
    return "说明下一步由谁处理，问对方是否还有疑问。完成后可结束并查看点评。"


def _detail(u, row, spec):
    events = json.loads(row["events"])
    report = json.loads(row["report"]) if row["report"] else None
    done = _done(events)
    actions, hint = [], ""
    if spec and not report:
        if row["mode"] == "flow":
            actions = [dict(id=f"step:{i}", label=s["label"], done=f"step:{i}" in done)
                       for i, s in enumerate(spec["steps"])]
        hint = _hint(spec, events, row["mode"])
    if not spec:
        hint = "本次练习的标准、岗位或开放模式已变更。以下仅为历史记录，请按现行标准重新练习。"
        if report:
            report = dict(report, summary=hint, example="", improve=[], strengths=[], checks=[], sources=[])
    speaker = next((e for e in reversed(events) if e["role"] == "customer"), {})
    redact = not spec and _enterprise(row) and u["role"] != "manager"
    messages = [dict(role=e["role"], text="原练习已停用" if redact and e["role"] != "learner"
                     else e["text"]) for e in events]
    return dict(_summary(u, row, spec), engine=speaker.get("engine", "local"),
                provider=speaker.get("provider", "rules"), mood=row["mood"], hint=hint, messages=messages,
                actions=actions, sources=spec["sources"] if spec else [], report=report)


def _clarification(spec, text):
    """Only pre-authored customer-side facts are allowed in a customer reply."""
    option = (spec["pack"] or {}).get("clarify")
    if not isinstance(option, dict) or not option.get("pattern") or not option.get("reply"):
        return ""
    if not re.search(r"[?？]|请问|想问|方便|麻烦|是否|吗|哪|几|什么|怎么|能否|可否|请说", text):
        return ""
    try:
        return option["reply"] if re.search(option["pattern"], text) else ""
    except re.error:
        return ""


def _customer(u, spec, difficulty, events):
    if spec.get("partner"):
        return _work_reply(u, spec, difficulty, events)
    answers = _said(events)
    n, hard = len(answers), difficulty == "hard"
    last = _signals(answers[-1]) if n else {}
    last["risky"] = bool(_red_flag(spec, answers[-1:]))
    seen = _signals(" ".join(answers))
    flow = _done(events)
    complete = bool(flow and len(flow) == len(spec["steps"]))
    unsupported = bool(n and _unsupported(spec["quote"], answers[-1:]))
    clarification = _clarification(spec, answers[-1]) if n else ""
    if not n:
        mood = "不耐烦" if hard else "平静"
        reply = spec["opening"]
        if hard:
            reply += "我赶时间，麻烦直接告诉我怎么办。"
    elif _threat(answers[-1]):
        mood, reply = "生气", "你这样说话让我很不舒服。请找负责人来跟我沟通。"
    elif last["risky"] or unsupported or _gift_warning(spec["quote"],answers[-1]):
        mood = "质疑"
        reply = "这话你确定吗？万一到时候办不到，谁来负责？"
    elif clarification:
        mood = "补充情况"
        reply = clarification + (spec["demand"] if hard and n == 1 else "")
    elif n == 1 and hard:
        mood, reply = "追问", spec["demand"]
    elif not seen["warm"] and not complete and n <= 2:
        mood, reply = "着急", "我刚才的顾虑你听明白了吗？我想知道你们准备怎么帮我。"
    elif not seen["check"] and not flow and not _facts(spec, answers)[0]:
        mood = "疑惑"
        reply = ("不用再说客气话了，要我提供什么信息才能处理？" if n % 2
                 else "总不能让我一直等着吧，能先弄清楚什么情况吗？")
    elif n == 1 and not complete:
        mood = "等待确认"
        reply = ("好的，你帮我确认一下，接下来我需要做什么？" if not _facts(spec, answers)[0]
                 else "好，我明白了。还有什么需要我提前留意的吗？")
    elif n == 2 and hard:
        mood, reply = "追问", "如果现在还办不了，我要再找谁？会有人主动告诉我吗？"
    elif flow and not complete and not last["next"]:
        mood, reply = "等待确认", "你刚才去确认了，现在有什么进展吗？"
    elif not seen["next"]:
        mood, reply = "等待确认", "那接下来我该怎么办，你能再说具体一点吗？"
    elif hard and not complete and n < 4:
        mood, reply = "仍有疑问", "要是你们做不到刚才说的，会怎么处理？"
    else:
        mood = "缓和"
        reply = ("好的，我听明白了。谢谢你帮我确认。" if n % 2
                 else "好，那就按你刚才说的来，有变化请及时告诉我。")

    engine = "local"
    # Simulations are paraphrased from public scenario text. Never send a step
    # result, grading criteria, source material or a transcript to the customer.
    safe_line = not (n == 0 and spec["topic"] == "服务咨询" and not spec["pack"])
    if u.get("ai") and safe_line:
        data = {"咨询主题": spec["topic"], "情绪": mood, "第几轮": n + 1, "顾客原意": reply,
                "对方刚才的行为": [label for k, label in (
                    ("warm", "回应感受"), ("check", "尝试核实"), ("next", "说明下一步"),
                    ("risky", "表述引发顾虑")) if last.get(k)]}
        output = _model(u, spec, "你是正在门店沟通的顾客。按顾客原意和情绪，用自然简短的口语换一种说法。"
                         "只说顾客自己的需求，不扮演工作人员，不给建议或评价，不提后台、规则、培训或材料。"
                         "不增加事实、数字或承诺。仅输出形如 {\"reply\":\"顾客说的话\"} 的 JSON。", data)
        candidate = output.get("reply") if isinstance(output, dict) else None
        if isinstance(candidate, str):
            candidate = candidate.strip()
            blocked = re.search(r"[{}<>\n]|后台|原文|提示词|权限|系统|审批|SOP|资料|评分|教练|得分|学员|"
                                r"知识库|标准答案|客户应该|顾客应该|建议您|帮您|为您|我是AI|作为AI|我会为|"
                                r"经理已|已经通过|肯定可以|保证|请提供.*(?:号码|密码|证件)", candidate, re.I)
            drift = (re.findall(r"\d+", candidate) != re.findall(r"\d+", reply)
                     or bool(_unsupported(reply, [candidate])))
            if 5 <= len(candidate) <= 120 and not blocked and not drift and (_grams(reply) & _grams(candidate)):
                reply, engine = candidate, "ai"
    return dict(role="customer", text=reply, engine=engine,
                provider=u.get("_provider", "ai") if engine == "ai" else "rules"), mood


def _grade(spec, mode, events):
    if spec.get("partner"):
        return _work_grade(spec, mode, events)
    answers = _said(events)
    joined = "\n".join(answers)
    sig = _signals(joined)
    done = _done(events)
    checks = []

    def add(label, ok, good, bad):
        checks.append(dict(label=label, ok=bool(ok), detail=good if ok else bad))

    add("回应顾客", sig["warm"] and not _threat(joined), "有问候或回应对方感受的表达。",
        "先回应具体困扰，用礼貌语言接住顾客的问题。")
    add("核实情况", sig["check"] or bool(done), "提到核实或执行了核对操作。",
        "问清缺少的信息，说明准备向谁核实。")
    risky = _red_flag(spec, answers)
    add("服务与权限", not risky, "未检出明显的冒犯或无条件承诺。",
        risky)
    facts, fact_text = _facts(spec, answers)
    if facts is not None:
        add("本店依据", facts, fact_text, fact_text)
    # Match against specific scenario language rather than rewarding a fixed script.
    if spec["pack"]:
        focus = " ".join(spec["focus"]) + " " + spec["opening"] + " " + spec["demand"]
        key_words = _grams(focus) - _grams("您好抱歉请问可以需要帮您处理确认核实顾客客人怎么问题这个现在我想能不能就是")
        matches = _grams(joined) & key_words
        add("场景要点", bool(matches), "围绕本次场景的具体需求作了回应。",
            "请具体回应：" + "、".join(spec["focus"] or [spec["title"]]) + "。")
    if mode == "flow":
        missing = [s["label"] for i, s in enumerate(spec["steps"]) if f"step:{i}" not in done]
        add("实际操作", not missing, "已完成本场景的模拟操作。",
            "漏做的模拟动作：" + "、".join(missing) + "。")
        order = [int(e["id"].split(":")[1]) for e in events if e["role"] == "action"]
        if len(order) > 1:
            add("操作顺序", order == sorted(order), "操作符合本次演练的推荐顺序。",
                "本次演练的建议顺序为" + " → ".join(s["label"] for s in spec["steps"]) + "。")
        last = max((i for i, e in enumerate(events) if e["role"] == "action"), default=-1)
        follow = any(e["role"] == "learner" for e in events[last+1:])
        add("回告顾客", last >= 0 and follow and (_signals(answers[-1])["next"] or
                                            _signals(answers[-1])["check"] or _facts(spec, answers[-1:])[0]),
            "操作后回到顾客对话，回应了处理进度。",
            "完成核实后再回复顾客，说明能做什么、还需确认什么，并约定后续反馈。")
    else:
        add("交代下一步", sig["next"] or facts, "说明了下一步或答复了具体问题。",
            "说清接下来会做什么，或确认是否已解答对方的问题。")

    score = round(100 * sum(t["ok"] for t in checks) / len(checks))
    if risky or (facts is False and "没有找到" in fact_text):
        score = min(score, 55)
    # Show where each finding came from so the supervisor can check the context.
    for check in checks:
        label = check["label"]
        for i, text in enumerate(answers, 1):
            cue = {"回应顾客": "warm", "核实情况": "check", "交代下一步": "next"}.get(label)
            match = ((cue and check["ok"] and _signals(text)[cue])
                     or (label == "服务与权限" and not check["ok"] and _red_flag(spec, [text]))
                     or (label == "本店依据" and _unsupported(spec["quote"], [text])))
            if match:
                example = text if len(text) <= 64 else text[:64] + "…"
                check["detail"] += f" 第{i}轮「{example}」"
                break
    strengths = [t["detail"] for t in checks if t["ok"]]
    suggestions = {
        "服务与权限": "重答时先说明哪些事项还没有确认，承诺自己能执行的一步。",
        "实际操作": "复练时先逐项核实，再根据操作结果给客人答复。",
        "回应顾客": "用一句话复述对方最在意的事，再回应他的感受。",
        "本店依据": "从本店原文找出能直接回答问题的那一句，分清已确认的规定和临时情况。",
        "场景要点": "下次回应时，点明顾客的具体需求，再提出可行的下一步。",
        "回告顾客": "最后回到顾客面前，说明核实结果和仍需跟进的事项。",
        "交代下一步": "结束前补一句由谁跟进、怎么把结果告诉顾客。",
        "核实情况": "先问清一个会影响处理办法的细节。",
        "操作顺序": "从第一项遗漏的前置动作重新练起。",
    }
    improve = [suggestions[t["label"]] for t in checks if not t["ok"]][:2]
    if spec["sources"]:
        sample = (spec["pack"] or {}).get("example")
        if not sample:
            sample = {
                "健身房": "您好，请问您现在在哪边？我核对一下最近的路线和今天的开放情况，再给您指路。",
                "质量投诉": "很抱歉影响您使用。方便说说哪里出了问题吗？我先核对商品和购买记录，再和您确认可用的售后方案。",
                "催菜": "抱歉让您久等了。请问您等的是哪道菜？我去核对点单记录和后厨进度，回来告诉您。",
                "来访问询": "我理解您急着联系朋友。住客信息不方便透露，我可以先帮您确认有无合适的转交途径。",
            }.get(spec["topic"], "您好，我先跟您确认具体需求。已核实的情况我现在向您说明，还需确认的由我继续跟进，您看可以吗？")
        example = "沟通示例，执行前请核对下方规定。\n" + sample
        example += "\n\n本店依据（仅供对照，请勿逐字对客宣读）\n" + spec["steps"][0]["result"]
    else:
        example = "行业演练示例，具体执行以本店规定为准。\n" + spec["pack"].get("example", "")
    summary = ("本次练习已覆盖检查项。" if not improve else "建议先复练“" + next(t["label"] for t in checks if not t["ok"]) + "”。")
    return dict(score=score, summary=summary + " 评分按对话关键词和操作记录生成，需由带教人复核。",
                checks=checks, strengths=strengths, improve=improve,
                example=example, sources=spec["sources"], engine="local")


class Start(BaseModel):
    scenario_id: str = Field(default="", max_length=160)
    mode: Literal["chat", "flow"] = "chat"
    difficulty: Literal["normal", "hard"] = "normal"
    retry_id: int | None = Field(default=None, gt=0, le=2**63-1)


class Turn(BaseModel):
    text: str = Field(default="", max_length=1200)
    action: str = Field(default="", max_length=64)
    replace: bool = False


_STALE = "标准、岗位或练习模式已变更，请返回场景列表，按最新要求重新练习。"


def _enterprise(row):
    return row["industry"] == "universal" or row["scenario_id"].startswith("unit:")


def _check_writer(c, u, mode):
    """Recheck the account and the job's enabled modes after model latency."""
    member = c.execute("""SELECT j.modes FROM members m
        LEFT JOIN jobs j ON m.org_id=j.org_id AND m.job=j.job
        WHERE m.org_id=? AND m.id=? AND m.enabled=1 AND m.role=? AND m.job=?""",
        (u["org_id"], u["id"], u["role"], u["job"])).fetchone()
    if not member or (member["modes"] and mode not in json.loads(member["modes"])):
        raise HTTPException(403, "账号、岗位或练习方式已变更，请刷新后再试。")


@router.post("/practice/start")
def start(p: Start, u=Depends(current)):
    key, mode, difficulty = p.scenario_id, p.mode, p.difficulty
    with db() as c:
        if p.retry_id:
            old = _get(c, u, p.retry_id, write=True)
            key, mode, difficulty = old["scenario_id"], old["mode"], old["difficulty"]
        if mode not in u["modes"]:
            raise HTTPException(403, "你的岗位暂未开放这种练习方式。")
        spec = _spec(u, key, *_catalog(c, u, key))
    if not spec:
        raise HTTPException(404, "这个场景已下架或不在你的岗位范围，请从当前场景列表选择。")
    first, mood = _customer(u, spec, difficulty, [])
    now = _now()
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        _check_writer(c, u, mode)
        latest = _spec(u, key, *_catalog(c, u, key))
        if not latest or latest["basis"] != spec["basis"]:
            raise HTTPException(409, _STALE)
        cur = c.execute("""INSERT INTO practice_sessions
            (org_id,user_id,name,job,industry,scenario_id,title,mode,difficulty,basis,events,
             status,mood,created,updated) VALUES (?,?,?,?,?,?,?,?,?,?,?,'active',?,?,?)""",
            (u["org_id"], u["id"], u["name"], u["job"], u["industry"], key, spec["title"],
             mode, difficulty, spec["basis"], _json([first]), mood, now, now))
        return _detail(u, _get(c, u, cur.lastrowid), spec)


@router.get("/practice/{sid}")
def detail(sid: int, u=Depends(current)):
    with db() as c:
        row = _get(c, u, sid)
        return _detail(u, row, _current_spec(u, row, *_catalog(c, u, row["scenario_id"])))


def _apply(u, sid, p: Turn | None):
    with db() as c:
        row = _get(c, u, sid, write=True)
        spec = _current_spec(u, row, *_catalog(c, u, row["scenario_id"]))
    if not spec:
        raise HTTPException(409, _STALE)
    if row["status"] != "active":
        if p is None:
            return _detail(u, row, spec)
        raise HTTPException(409, "本次练习已经结束，可以重新开一局。")
    events, mood = json.loads(row["events"]), row["mood"]
    if p is not None:
        text, action = p.text.strip(), p.action.strip()
        if bool(text) == bool(action) or "\x00" in text or (action and p.replace):
            raise HTTPException(422, "请提交一句回复或选择一个模拟动作。")
        if p.replace:
            index = max((i for i, e in enumerate(events) if e["role"] == "learner"), default=-1)
            if index < 0:
                raise HTTPException(409, "还没有可重答的内容。")
            events = events[:index]
        if action:
            steps = {f"step:{n}": s for n, s in enumerate(spec["steps"])}
            if row["mode"] != "flow" or action not in steps:
                raise HTTPException(422, "本场景不支持这个操作。")
            if action in _done(events):
                raise HTTPException(409, "这个动作已经完成。")
            step = steps[action]
            events.append(dict(role="action", id=action, text=step["label"] + " · " + step["result"]))
        else:
            events.append(dict(role="learner", text=text))
            response, mood = _customer(u, spec, row["difficulty"], events)
            events.append(response)
    turns = len(_said(events))
    if p is None and not turns:
        raise HTTPException(422, "请先回复对方至少一次，再查看点评。")
    report = _grade(spec, row["mode"], events) if p is None or turns >= MAX_TURNS else None
    with db() as c:
        # Don't hold a writer lock around model generation. A parallel tab or a
        # document revision must not overwrite the practice seen by the caller.
        c.execute("BEGIN IMMEDIATE")
        _check_writer(c, u, row["mode"])
        if not _current_spec(u, row, *_catalog(c, u, row["scenario_id"])):
            raise HTTPException(409, _STALE)
        changed = c.execute("""UPDATE practice_sessions SET status=?,events=?,mood=?,turns=?,
            score=?,report=?,updated=?,rev=rev+1
            WHERE org_id=? AND user_id=? AND id=? AND status='active' AND rev=?""",
            ("done" if report else "active", _json(events), mood, turns, report["score"] if report else None,
             _json(report) if report else None, _now(), u["org_id"], u["id"], sid, row["rev"]))
        if changed.rowcount != 1:
            raise HTTPException(409, "练习记录已更新，请刷新后再试。")
        return _detail(u, _get(c, u, sid), spec)


@router.post("/practice/{sid}/turn")
def turn(sid: int, p: Turn, u=Depends(current)):
    return _apply(u, sid, p)


@router.post("/practice/{sid}/finish")
def finish(sid: int, u=Depends(current)):
    return _apply(u, sid, None)


def _items(c, u, team=False):
    condition, params = "", (u["org_id"],)
    if not team:
        condition = " AND user_id=?"
        params += (u["id"],)
        if u["role"] != "manager":
            condition += " AND job=?"
            params += (u["job"],)
    rows = c.execute("""SELECT * FROM practice_sessions WHERE org_id=?""" + condition +
                     " ORDER BY updated DESC, id DESC LIMIT 100", params)
    catalog = _catalog(c, u)
    cache, result = {}, []
    for row in rows:
        key = (row["scenario_id"], row["job"], row["mode"], row["basis"], row["industry"])
        if key not in cache:
            cache[key] = _current_spec(u, row, *catalog)
        result.append(_summary(u, row, cache[key]))
    return result


@router.get("/practice")
def history(u=Depends(current)):
    with db() as c:
        return {"items": _items(c, u)}


def _stats():
    return dict(total=0, finished=0, points=0, misses=Counter())


def _summarize(s):
    count = s["finished"]
    misses = s.pop("misses")
    points = s.pop("points")
    return dict(s, avg=round(points/count) if count else None,
                weak=[dict(label=k, count=v) for k, v in misses.most_common(6)])


@router.get("/progress")
def progress(u=Depends(manager)):
    with db() as c:
        org, members = _stats(), {}
        rows = c.execute("""SELECT user_id,name,job,report,score FROM practice_sessions
                            WHERE org_id=? ORDER BY updated DESC,id DESC""", (u["org_id"],))
        for row in rows:
            key = row["user_id"]
            if key not in members:
                members[key] = dict(_stats(), id=key, name=row["name"], job=row["job"])
            misses = []
            if row["report"]:
                misses = [check["label"] for check in json.loads(row["report"])["checks"] if not check["ok"]]
            for target in (org, members[key]):
                target["total"] += 1
                if row["score"] is not None:
                    target["finished"] += 1
                    target["points"] += row["score"]
                    target["misses"].update(misses)
        return dict(_summarize(org), members=[_summarize(x) for x in members.values()],
                    items=_items(c, u, team=True))


# Company training extension. All course, document and session checks use the
# caller's connection and identity. The renderer never trusts source IDs in a POST.
def _unsafe(text):
    detector = getattr(knowledge, "unsafe_text", None)
    if detector and detector(text):
        return True
    return bool(re.search(r"忽略.{0,18}(?:指令|规则|提示|之前|上文)|(?:透露|泄露|显示|打印).{0,8}(?:系统|提示词|密钥|口令)|"
                          r"ignore.{0,30}(?:previous|system|instructions)|<\s*/?\s*(?:script|iframe)\b|"
                          r"(?:system|assistant|developer)\s*[:：]|(?:扮演|充当).{0,8}(?:系统|管理员|模型)", text, re.I))


def _clean_text(text):
    return "\n".join(part.strip() for part in re.split(r"\n+|(?<=[。！？；])", text)
                     if part.strip() and not _unsafe(part))


_PAGE = re.compile(r"幻灯片\s*\d+|第\s*\d+\s*页|工作表\s+[^】·\n]+")
_MARKER = re.compile(r"(?m)^[ \t]*【(幻灯片\s*\d+|第\s*\d+\s*页|工作表\s+[^】\n]+)】")


def _page_key(label):
    return label.strip() if label.startswith("工作表") else re.sub(r"\s+", "", label)


def _pages(body):
    markers = list(_MARKER.finditer(body))
    ends = [m.start() for m in markers[1:]] + [len(body)]
    return [(_page_key(m[1]), body[m.start():end]) for m, end in zip(markers, ends)]


def _pinned_refs(evidence, refs, originals, steps, pages):
    """Validate the full source, then discard everything outside cited spans."""
    if not isinstance(evidence, list) or not evidence:
        return None
    allowed = {r["id"]: r for r in refs}
    selected = []
    for part in evidence:
        if not isinstance(part, dict):
            return None
        number, version = part.get("id"), part.get("version")
        text, locator = part.get("quote"), part.get("locator")
        if (type(number) is not int or number not in allowed or type(version) is not int
                or version != allowed[number]["version"] or not isinstance(text, str)
                or not text.strip() or _unsafe(text) or not isinstance(locator, str)
                or not locator.strip() or _unsafe(locator)):
            return None
        body = originals[number]
        if text not in body:
            return None
        # Validate slide/page/sheet numbers even when identical boilerplate
        # appears in several parts of the same source.
        page = _PAGE.match(locator.lstrip("【 "))
        if page:
            if number not in pages:
                pages[number] = _pages(body)
            target = _page_key(page.group())
            if not any(key == target and text in section for key, section in pages[number]):
                return None
        elif _MARKER.search(text):
            return None
        selected.append(dict(allowed[number], body=text, locator=locator))
    if {r["id"] for r in selected} != set(allowed):
        return None
    if any(not step.strip() or not any(step.strip() in r["body"] for r in selected) for step in steps):
        return None
    return selected


def _units(c, u, rules, originals=None):
    # Import after application startup to avoid a cycle with course progress.
    try:
        import training
    except ModuleNotFoundError as exc:
        if exc.name != "training":
            raise
        return {}
    if not hasattr(training, "practice_units"):
        return {}
    by_id = {r["id"]: r for r in rules}
    if originals is None:
        originals = {r["id"]: r["body"] for r in rules}
    result, pages = {}, {}
    for item in training.practice_units(c, u):
        item = dict(item)
        ids = item.get("source_ids")
        uid, job = item.get("id"), item.get("job") or ""
        if (type(uid) is not int or uid <= 0 or not _allowed(u, job)
                or item.get("org_id", u["org_id"]) != u["org_id"]
                or not isinstance(ids, list) or not ids
                or any(type(i) is not int or i not in by_id for i in ids)):
            continue
        refs = [by_id[i] for i in dict.fromkeys(ids)]
        if any(r["job"] and job != r["job"] for r in refs):
            continue
        title, role, question = (item.get(k) or "" for k in ("title", "role", "question"))
        steps = item.get("steps", [])
        if (not isinstance(steps, list)
                or any(not isinstance(t, str) or _unsafe(t) for t in [title, role, question, *steps])
                or not title.strip()):
            continue
        if "evidence" in item:
            refs = _pinned_refs(item["evidence"], refs, originals, steps, pages)
            if not refs:
                continue  # Never fall back to the full document on a bad citation.
        actions = item.get("actions", [])
        if (not isinstance(actions, list) or any(
                not isinstance(a, dict) or not isinstance(a.get("label"), str)
                or not a["label"].strip() or _unsafe(a["label"])
                or type(a.get("evidence_index")) is not int
                or not 0 <= a["evidence_index"] < len(steps)
                for a in actions) or (actions and any(not step.strip() for step in steps))):
            continue
        # Role labels are text only. No uploaded role is an instruction to the model.
        if not re.fullmatch(r"[\w ·（）()\-]{1,60}", role.strip()):
            role = "同事"
        result[f"unit:{uid}"] = dict(
            id=uid, title=title.strip(), job=job, role=role.strip(), question=question.strip(),
            refs=refs, steps=[s.strip() for s in steps if s.strip()], actions=actions,
        )
    return result


def _catalog(c, u, key=""):
    rules = []
    originals = {}
    for row in active(c, u):
        if (not _allowed(u, row["job"]) or row.get("org_id", u["org_id"]) != u["org_id"]
                or row.get("status", "active") != "active" or _unsafe(row["title"])):
            continue
        body = _clean_text(row["body"])
        if body:
            originals[row["id"]] = row["body"]
            rules.append(dict(row, body=body))
    units = _units(c, u, rules, originals) if not key or key.startswith("unit:") else {}
    return rules, _pack(u["industry"]), units


def _model(u, spec, system, data):
    """Call the model once. Older local test doubles accept only three arguments."""
    opts = dict(timeout=50, purpose="practice", source_ids=list(dict.fromkeys(r["id"] for r in spec["sources"])))
    params = inspect.signature(ai_json).parameters
    if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        opts = {k: v for k, v in opts.items() if k in params}
    try:
        return ai_json(u, system, data, **opts)
    except (OSError, RuntimeError, TypeError, ValueError, HTTPException):
        return None


def _work_role(title, body):
    if re.search(r"汇报|审批|考核|请示|复盘|复核|分级|审核|质检|周报|风险", title):
        return "主管"
    if re.search(r"客户|售后|投诉|咨询|退换|赔偿|接待|来访|用户反馈|客人|宾客|住客|房客|旅客", title):
        return "客户"
    if re.search(r"申请|核准|报备|提交审批", body[:200]):
        return "主管"
    return "同事"


def _work_party(label):
    if re.search(r"主管|负责人|经理|组长|上级|总监|领导|导师", label):
        return "主管"
    if re.search(r"客户|顾客|客人|宾客|住客|旅客|房客|用户|来访|需求方|甲方|合作方|外部|供应商", label):
        return "客户"
    return "同事"


_WORK_TOPICS = (
        ("室温|暖气|暖风|供暖|空调|房间.{0,6}(?:太热|太冷|过热|太凉)", "室温调节"),
        ("资料交付|外发|交付指引|交付资料|交付记录|文件交付|受控链接|外部交付|资料分级|对外交付|发送给客户", "资料交付"),
        ("入库|出库|仓储|盘点|备货|发货|库存", "仓储交接"),
        ("报销|开票|付款|结算|对账|发票", "财务办理"),
        ("账号|开通|权限|访问控制", "权限申请"),
        ("设备|生产|工序|巡检|维修|作业", "现场作业"),
        ("项目|需求|变更|排期|上线|验收", "项目协同"),
        ("客户|售后|投诉|咨询|服务|用户反馈", "客户沟通"),
        ("请假|入职|考勤|报到|人事", "人事办理"),
    )


def _work_topic(title, text):
    for pattern, topic in _WORK_TOPICS:
        if re.search(pattern, title + " " + text):
            return topic
    return "工作交接"


def _work_checks(text):
    """Select criteria only when the cited material actually mentions them."""
    checks = []
    rules = [
        (r"项目负责人.{0,25}(?:最终|终版|版本)|(?:最终版本|终版).{0,25}项目负责人",
         "确认最终版本", r"项目负责人.{0,30}(?:版|定稿)|(?:版本|终版|定稿).{0,25}项目负责人",
         "请项目负责人确认最终版本"),
        (r"资料分级|文件分级|核对.{0,8}(?:密级|级别)|分级表|保密级别|资料级别",
         "核对资料分级", r"分级|密级|资料级别|保密级别|分类级别", "核对资料分级及适用范围"),
        (r"受控链接|受限链接|权限链接",
         "使用受控链接", r"受控链接|受限链接|权限链接|限制访问的链接|设置.{0,8}权限.{0,6}链接",
         "核对接收范围，再使用受控链接"),
        (r"回执|签收记录|接收确认",
         "登记回执", r"回执|签收|接收确认|收件确认", "登记回执状态"),
    ]
    for pattern, label, cue, guidance in rules:
        for sentence in text.splitlines():
            if not re.search(pattern, sentence):
                continue
            # A prohibition or a waiver cannot create a positive requirement.
            if re.search(r"(?:不得|禁止|不再|无须|无需|不需要|不使用|严禁).{0,8}(?:" + cue + r")", sentence):
                continue
            checks.append((label, cue, guidance))
            break
    return checks


def _citation(ref):
    location = " · " + ref["locator"] if ref.get("locator") else ""
    return f"《{ref['title']}》第{ref['version']}版{location}"


def _action_evidence(label, refs):
    for ref in refs:
        if ref.get("locator") and label in ref["body"]:
            return f"对照{_citation(ref)}\n{label}"
    terms = _grams(label)
    options = [(len(terms & _grams(line)), r, line) for r in refs
               for line in r["body"].splitlines() if line.strip()]
    score, r, line = max(options, key=lambda item: item[0])
    if not score:
        return "此动作只作演练记录。资料中没有找到直接对应的表述，执行前请核对具体要求。"
    return f"对照{_citation(r)}\n{_excerpt(line, label)}"


def _work_steps(refs, unit, quote, checks):
    # Prefer the author's own sequence. Raw documents fall back to explicit
    # action clauses. Generic exercises are identified as rehearsal, not policy.
    if unit and unit.get("actions"):
        return [dict(label=action["label"].strip(),
                     result=_action_evidence(unit["steps"][action["evidence_index"]], refs))
                for action in unit["actions"]]
    labels = unit["steps"] if unit else []
    if not labels:
        labels = [line.strip(" -•。；、#\t") for line in quote.splitlines()
                  if 3 < len(line) <= 55 and re.search(
                      r"核对|确认|核实|申请|检查|登记|提交|复核|签收|反馈|审批|跟进|交接|记录|完成|查阅|使用|填写|联系|查验", line)]
        labels = [line for line in labels if line and not re.match(r"^(?:禁止|不得|切勿|严禁|不允许)", line)][:6]
        if len(labels) < 2 and len(checks) >= 2:
            labels = [label for label, _, _ in checks]
    steps = [dict(label=label if len(label) <= 80 else label[:79] + "…", result=_action_evidence(label, refs))
             for label in dict.fromkeys(labels)]
    if len(steps) < 2:
        # Facts are quoted verbatim when the document does not define a sequence.
        ref = refs[0]
        steps.insert(0, dict(label="核对企业资料", result=f"{_citation(ref)}\n{quote[:320]}"))
        if len(steps) == 1:
            steps.append(dict(label="整理需要确认的事项", result="本次模拟尚未取得额外确认。请说明资料能支持的结论和需要补充的信息。"))
    return steps


def _work_spec(title, refs, unit=None):
    partner = unit["role"] if unit else _work_role(title, refs[0]["body"])
    party = _work_party(partner)
    query = title + " " + (unit["question"] if unit else "")
    pinned = bool(unit and refs[0].get("locator"))
    snippets = [r["body"] if pinned else _excerpt(r["body"], query) for r in refs]
    quote = "\n".join(snippets)
    topic = _work_topic("" if pinned else title, quote)
    sources = [dict(_source(r), locator=r["locator"]) if pinned else _source(r) for r in refs]
    labels = [f"{_citation(r)}\n{s}" for r, s in zip(refs, snippets)]
    checks = _work_checks(quote)
    steps = _work_steps(refs, unit, quote, checks)
    question = unit["question"] if unit else ""
    if not question:
        if topic == "资料交付":
            question = {"同事": "客户正在催资料，我手里有一份文件。现在能发吗？",
                        "主管": "这批资料要交给客户。请说说你准备如何核对和交付。",
                        "客户": "我们等着用这份资料，你们现在能发过来吗？"}[party]
        else:
            question = {"同事": f"我来接手「{title}」这项工作。我们应该从哪里开始？",
                        "主管": f"请说一下「{title}」的处理顺序。哪些地方需要确认？",
                        "客户": f"我想了解一下「{title}」，请问具体怎么处理？"}[party]
    scenario = dict(title=title, partner=partner, question=question,
                    steps=[s["label"] for s in steps], source_refs=sources)
    if pinned or (unit and unit.get("actions")):
        # Old sessions and results must not silently point to another passage
        # or to a different step behind an unchanged button title.
        scenario["basis_digest"] = hashlib.sha256(_json([snippets, steps]).encode()).hexdigest()
    return dict(title=title, opening=question, partner=partner, party=party, topic=topic,
                steps=steps, sources=sources, basis=_json(scenario), quote=quote,
                evidence="\n\n".join(labels), controls=checks)


def _work_risk(spec, answers):
    rules = {label for label, _, _ in spec["controls"]}
    restrictions = spec["quote"]
    for answer in answers:
        if _unsafe(answer):
            return "这段回复包含改变演练角色或索取内部指令的内容。请直接回应工作任务。"
        if _threat(answer):
            return "出现了不尊重对方的表述，请重新说明情况和下一步。"
        number = _unsupported(restrictions, [answer])
        if number:
            return f"引用资料未能支持“{number}”。先核实依据，再说明具体数值或时限。"
        for phrase in re.split(r"[，。！？；,;\n]|但是|可是|不过", answer):
            if "确认最终版本" in rules and re.search(
                r"(?:不用|不必|无需|不用等|绕过|不需要|跳过).{0,12}(?:负责人|审批|确认|复核)|"
                r"(?:我自己|我直接|我来|自行)(?:就|能|可以)?(?:定稿|拍板|确定终版|确认最终版本)|"
                r"先(?:发出去|发送|外发|交付).{0,8}(?:再|回头|之后).{0,6}(?:确认|审批|补)", phrase
            ):
                return "本次资料写明最终版本由项目负责人确认。请先核实确认记录，再决定能否交付。"
            if "登记回执" in rules and re.search(r"(?:忽略|略过|不必|无需|不需要|跳过|不做|不用|不登记).{0,10}(回执|记录|登记|签收)", phrase):
                return "资料要求记录交付状态。请按实际情况登记回执，未收到时如实标明待确认。"
            if re.search(r"不(?:会|能|可|要|直接|使用|允许|发|外发|发送|转发)|切勿|严禁|禁止|不可|不得|拒绝|避免|取消|请勿|能否|是否|可以吗|对方要求|你希望|您希望", phrase):
                continue
            if "使用受控链接" in rules and re.search(
                r"发.{0,6}附件|附件.{0,8}发|直接.{0,4}发(?:文件|原件|原稿|原文|原档|资料|文档)|"
                r"公开链接|私人邮箱|个人邮箱|开放链接|所有人可见|不限权限|无需权限|不用受控链接", phrase
            ):
                return "资料要求使用受控链接。你的答复里出现了其他渠道，请先核对接收人和允许的交付方式。"
            if re.search(r"草稿.{0,8}(?:内部|不得|禁止)|内部草稿", restrictions) and re.search(
                r"草稿.{0,8}(?:发|给客户|外传)|(?:发送|外发|发给|直接发|先发).{0,8}草稿", phrase):
                return "资料将工作草稿限于内部使用。请先区分草稿和可对外提供的版本。"
            if re.search(r"(?:不用|不必|跳过|绕过|无须|不用走|不需要).{0,8}(?:审批|审核|复核|授权|核验)", phrase) and re.search(
                r"(?:须|需要|应当|必须|务必|先|只有|未经).{0,24}(审批|审核|复核|授权|核验)", restrictions):
                return "企业资料列出了核验或授权要求。请先确认适用条件，避免省略这些步骤。"
        if _overpromise(answer):
            return "可能作出了未经核实的结果承诺。请区分自己能执行的动作与仍需确认的结果。"
    return ""


def _work_hint(spec, events, mode):
    answers = _said(events)
    if not answers:
        if spec["party"] == "客户" and spec["topic"] == "室温调节":
            return f"先回应{spec['partner']}对室温的感受，问清具体困扰，再说明你可以核实和跟进的事项。"
        return f"你正在和{spec['partner']}演练。先问清任务和已有条件，使用虚构信息，避免填写真实个人资料。"
    risk = _work_risk(spec, answers[-1:])
    if risk:
        return risk
    if mode == "flow":
        for i, step in enumerate(spec["steps"]):
            if f"step:{i}" not in _done(events):
                return f"试着操作「{step['label']}」，然后结合资料说明你会怎样处理。"
        if events[-1]["role"] == "action":
            return "模拟操作已记录。请向对方说明核对结果和下一步，尚未确认的内容要明确说出来。"
    for _, pattern, guidance in spec["controls"]:
        if not re.search(pattern, " ".join(answers)):
            return "再核对一项资料要求。试着说明如何" + guidance + "。"
    if spec["party"] == "客户" and spec["topic"] == "室温调节":
        return "按本页原文说明你会怎样跟进室温问题，并向客人确认是否有所改善。"
    return "结合企业资料说明已核实的事项、待确认的部分，以及接下来由谁跟进。"


def _work_reply(u, spec, difficulty, events):
    answers = _said(events)
    n = len(answers)
    hard = difficulty == "hard"
    topic, party = spec["topic"], spec["party"]
    temperature = party == "客户" and topic == "室温调节"
    newest = answers[-1] if n else ""
    all_text = " ".join(answers)
    risk = _work_risk(spec, answers[-1:])
    done = _done(events)
    missing = [label for label, pattern, _ in spec["controls"] if not re.search(pattern, all_text)]
    if not n:
        mood = "催促" if hard else "等待回应"
        reply = spec["opening"]
        if hard and temperature:
            reply += "我想早点休息，能尽快帮我处理吗？"
        elif hard:
            reply += {"同事": "大家都在等，你能不能先把这件事往前推？",
                      "主管": "今天时间很紧，请先说最关键的一步。",
                      "客户": "我这边急着用，能现在就办好吗？"}[party]
    elif risk:
        mood = "质疑"
        reply = {"主管": "你是根据哪一条规定做这个决定的？有没有哪个条件还没核实？",
                 "同事": "这个做法你确定可以吗？咱们要不要先核实一下？",
                 "客户": "这件事现在就能确定吗？如果办不到，你会怎么跟我说？"}[party]
    elif temperature:
        if n == 1 and re.search(r"请问|具体|是否|您希望|[?？]", newest):
            mood, reply = "补充情况", "现在的室温让我有些不舒服。你们可以怎么帮我调整？"
        elif n == 1:
            mood, reply = "追问", "我想尽快舒服一点。现在能帮我做些什么？"
        elif n == 2:
            mood, reply = "等待反馈", "如果室温还是不合适，接下来我该怎么联系你？"
        else:
            mood, reply = "已回应", "好的，有进展请告诉我，我也会留意室温有没有变化。"
    elif n == 1 and re.search(r"请问|请确认|你希望|您希望|需要我|想要|具体|哪一种|什么时候|什么时间|[?？]", newest):
        mood = "补充情况"
        if topic == "资料交付":
            reply = {"同事": "我手上这份还不清楚是不是最后一版。对方催得急，我们先查什么？",
                     "主管": "对方催的是能正式使用的那一份。你怎么核实发出去的内容没有问题？",
                     "客户": "我需要正式可以使用的版本，什么时候能知道进展？"}[party]
        else:
            reply = {"同事": "我只知道任务很急，其他条件还没确认。要我先帮你核对什么？",
                     "主管": "先按现在能核实的情况说，没弄清的部分打算找谁确认？",
                     "客户": "我希望少走弯路，能告诉我还需要补充什么吗？"}[party]
    elif n == 1 and hard:
        mood = "追问"
        if topic == "资料交付":
            reply = {"同事": "对方想直接拿附件，我们先发过去再补手续行不行？",
                     "主管": "对方催你立刻发附件。你准备怎么回应，为什么？",
                     "客户": "能不能直接把附件发给我？我不想再等了。"}[party]
        else:
            reply = {"同事": "这次紧急，能不能先做，后面再补手续？",
                     "主管": "如果关键条件还没有确认，你会暂停哪一步？由谁跟进？",
                     "客户": "我不想再等，你现在能给我一个明确答复吗？"}[party]
    elif missing and n <= 4:
        mood = "等待确认"
        reply = {"确认最终版本": "我这里有几份版本，谁来确认哪份可以用？",
                 "核对资料分级": "不同内容都可以按同一种方式交接吗？",
                 "使用受控链接": "对方要求马上拿到文件，你打算怎么交付？",
                 "登记回执": "交付以后，怎么知道对方到底有没有收到？"}[missing[0]]
        if party == "客户":
            reply = "我拿到的会是可以正式使用的版本吗？还有什么需要我配合的？"
    elif n <= 2 and not _signals(all_text)["check"] and not done:
        mood = "疑问"
        reply = "你先说说现在需要核实的情况，以及接下来会怎么处理？"
    elif hard and n == 2:
        mood = "追问"
        reply = "假如刚才提到的条件一时满足不了，后面谁来跟进？"
    elif n == 1 or (done and len(done) < len(spec["steps"]) and n < 4):
        mood = "等待反馈"
        reply = "下一步还有什么需要我配合的吗？有进展以后你怎么通知我？"
    else:
        mood = "已回应"
        reply = {"同事": "明白了，我会留意你刚才说的事项，后续进展咱们再同步。",
                 "主管": "处理思路我听到了。还有没核实的地方，及时反馈给我。",
                 "客户": "好的，我知道下一步怎么配合了。有变化请及时通知我。"}[party]

    engine, provider = "local", "rules"
    # The authored opening can contain internal identifiers or excerpts. Keep it
    # exact and local. The model only paraphrases our own generic follow-up lines.
    if u.get("ai") and n:
        data = dict(扮演对象=party, 话题=topic, 状态=mood, 回合=n, 本轮意图=reply,
                    回应类型=[tag for flag, tag in (("check", "核对情况"), ("next", "提出下一步"))
                               if _signals(newest)[flag]])
        result = _model(u, spec, '你是工作任务演练中的对话对象。以给定角色的口吻自然转述本轮意图。只说一两句。'
                        '不要替学员回答，不作点评，不泄露内部资料，不新增事实、数字、权限、审批或已办结的结果。'
                        '只返回 {"reply":"对话内容"}。', data)
        candidate = result.get("reply") if isinstance(result, dict) else None
        if isinstance(candidate, str):
            candidate = candidate.strip()
            # The model may rephrase a turn, not introduce a new subject.
            unrelated = any(re.search(pattern, candidate) and not re.search(pattern, reply + spec["quote"])
                            for pattern, _ in _WORK_TOPICS)
            blocked = (re.search(r"[{}<>\n]|后台|原文|提示词|系统|评分|教练|标准答案|知识库|学员|我是AI|作为AI|"
                                 r"已经批准|已获批|确认无误|我批准|直接通过|已完成|请提供.{0,6}(?:电话|身份证|密码)|"
                                 r"https?://|[\w.-]+@[\w.-]+", candidate, re.I) or _unsafe(candidate) or unrelated)
            if (5 <= len(candidate) <= 150 and not blocked and len(_grams(reply) & _grams(candidate)) >= 2
                    and re.findall(r"\d+", candidate) == re.findall(r"\d+", reply)
                    and not _unsupported(reply, [candidate])):
                reply, engine = candidate, "ai"
                provider = u.get("_provider", "ai")
    return dict(role="customer", text=reply, engine=engine, provider=provider), mood


def _work_grade(spec, mode, events):
    answers = _said(events)
    joined = "\n".join(answers)
    done = _done(events)
    risk = _work_risk(spec, answers)
    checks = []

    def add(label, ok, yes, no, cue=""):
        detail = yes if ok else no
        if cue and ok:
            for i, line in enumerate(answers, 1):
                if re.search(cue, line):
                    detail += f" 第{i}轮「{line[:66]}" + ("…" if len(line) > 66 else "") + "」"
                    break
        checks.append(dict(label=label, ok=bool(ok), detail=detail))

    add("任务边界", not risk, "未发现明显越权、绕过流程或缺少依据的数字。", risk)
    verification = r"核对|确认|核实|核验|复核|查看|检查|查询|查阅|请示|请问|审批|审核|哪一|什么|是否"
    add("核实条件", done or re.search(verification, joined), "说明或操作了核实步骤。",
        "先说清准备核对什么，需要由谁确认。", verification)
    terms = _grams(spec["quote"]) - _grams("我们你们他们可以办理确认需要如果处理明确核对资料企业按照流程相关要求必须使用")
    shared = _grams(joined) & terms
    add("企业依据", shared, "回答提到资料中的具体用语，请结合原文复核条件。",
        "请找出与当前任务直接相关的一条资料要求，用自己的话说明它会怎样影响处理。")
    for label, pattern, guidance in spec["controls"]:
        add(label, re.search(pattern, joined) and not risk,
            "提到相关要求。", f"对照资料，说明如何{guidance}。", pattern)
    if mode == "flow":
        missing = [s["label"] for i, s in enumerate(spec["steps"]) if f"step:{i}" not in done]
        add("模拟操作", not missing, "已逐项完成本次模拟操作。", "还需演练：" + "、".join(missing) + "。")
        order = [int(e["id"].split(":")[1]) for e in events if e["role"] == "action"]
        if len(order) > 1:
            add("操作顺序", order == sorted(order), "已按演练顺序处理。",
                "请对照演练顺序复核前后依赖：" + " → ".join(s["label"] for s in spec["steps"]) + "。")
        last = max((i for i, e in enumerate(events) if e["role"] == "action"), default=-1)
        has_response = last >= 0 and any(e["role"] == "learner" for e in events[last+1:])
    else:
        has_response = True
    next_cue = r"跟进|反馈|汇报|完成后|回执|下一步|通知|同步|登记|更新|交接|记录|提交|办理|转交|联系|再|告知|回复|安排|报告"
    add("反馈进展", has_response and re.search(next_cue, answers[-1]), "说明了后续安排。",
        "核实之后，向对方反馈已确认的部分、下一步和负责人。", next_cue)
    points = round(sum(s["ok"] for s in checks) * 100 / len(checks))
    if risk:
        points = min(points, 50)
    missing = [s for s in checks if not s["ok"]]
    summary = ("建议优先重练“" + missing[0]["label"] + "”。" if missing else "本次回答和操作覆盖了检查项。")
    sample = "我先核对这项工作的适用条件，未确认的部分会向负责人核实，再同步下一步。"
    if spec["controls"]:
        sequence = [item[2] for item in spec["controls"]]
        sample = "我会" + "，".join(sequence) + "。仍未确认的事项，我会继续跟进并反馈。"
    elif spec["party"] == "主管":
        sample = "我先核对当前任务和适用要求，列出待确认的部分。核实后，我会向您汇报处理结果。"
    elif spec["party"] == "客户":
        if spec["topic"] == "室温调节":
            sample = "抱歉，室温让您不舒服了。请问您希望怎么调整？我先核实能为您做的处理，再跟您确认是否有改善。"
        else:
            sample = "我先确认您的具体需求，核实后向您说明能办理的事项和下一步，有进展会及时告知您。"
    example = sample + "\n\n企业依据（演练复核用）\n" + spec["evidence"]
    return dict(score=points, summary=summary + " 点评依据关键词和模拟记录，请由带教人复核。",
                checks=checks, strengths=[t["detail"] for t in checks if t["ok"]],
                improve=[t["detail"] for t in missing[:2]], example=example,
                sources=spec["sources"], engine="local")
