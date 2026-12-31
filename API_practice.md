# 陪练接口

企业通用版先读[培训、授权与问答](API_training.md)。下文还保留了单条资料与可选模板的兼容调用示例。

请求和响应为 JSON，登录后调用。时间 created、updated 为 UTC ISO 字符串。错误用 FastAPI detail。

- GET /api/scenarios → `{scenarios:[{id:"pack:late",title:"催菜",job:"服务员",kind:"pack",focus:["核单"],source:"行业模拟",rule_id:null}],modes:["chat","flow"]}`。企业知识自动提供 kind="rule"、id="rule:12"、rule_id=12，先列企业后列行业。支持行业默认岗位和全员，管理员能看全部。
- POST /api/practice/start 参数 `{scenario_id:"pack:late",mode:"flow",difficulty:"hard"}`，模式 chat / flow，难度 normal / hard。也能传 `{retry_id:123}` 重新开一局，保留旧记录，采用当前有效标准。开始、后续操作和获取详情均直接返回下文详情。
- GET /api/practice/{id} 查看本人，负责人可查看本企业成员。POST /api/practice/{id}/turn 参数 `{text:"我先帮您核实。"}` 或 `{action:"step:0"}` 二选一。动作按钮只用于 flow，按 actions 渲染，done 时禁用。发给顾客的文字记为一轮，最多 10 轮，达到上限自动点评。练完可自行点结束，至少回复一次。POST /api/practice/{id}/finish 参数 `{}`。提示直接读 hint，UI 可折叠；复练见 start。若 stale=true，禁用操作并提示重开当前场景。
- GET /api/practice → `{items:[{id:1,title:"催菜",name:"小林",job:"服务员",scenario_id:"pack:late",mode:"flow",difficulty:"normal",status:"active",turns:1,score:null,created:"...",updated:"...",stale:false,owner:true}]}`，本人最近 100 局。
- GET /api/progress 经理限定 → `{total:12,finished:8,avg:79,weak:[{label:"核实情况",count:4}],members:[{id:1,name:"小林",job:"服务员",total:4,finished:2,avg:80,weak:[{label:"核实情况",count:1}]}],items:[同上，本企业最近 100 局]}`。只统计至少开局一次的人，没完成时 avg=null。

## 详情示意

```json
{
 "id":1, "title":"催菜", "name":"小林", "job":"服务员", "scenario_id":"pack:late",
 "mode":"flow", "difficulty":"hard", "status":"active", "turns":1, "score":null,
 "created":"...", "updated":"...", "stale":false,"owner":true,
 "engine":"local", "mood":"着急", "hint":"先听清对方诉求",
 "messages":[{"role":"customer","text":"等多久了？"},{"role":"learner","text":"我先查一下"},{"role":"action","text":"查单 · 已经漏单"}],
 "actions":[{"id":"step:0","label":"查单","done":true}],
 "sources":[{"id":12,"title":"催菜","source":"公司手册","version":1}],
 "report":null
}
```

engine 为 local / ai，messages 只有 customer / learner / action。status 为 active / done。完成后 score 为 0–100 整数，report 为如下对象。过期后隐藏旧示例、不再提供学习建议，仍可查看当次对话和分数。

```json
{"score":75,"summary":"已处理主要问题","checks":[{"label":"核实情况","ok":true,"detail":"核对了订单"}],"strengths":["..."],"improve":["..."],"example":"示范回复","sources":[{"id":12,"title":"催菜","source":"公司手册","version":1}],"engine":"local"}
```

- 重答上一句用 `POST /api/practice/{id}/turn` 传 `{"text":"新的回复","replace":true}`，限本人的进行中练习且至少回答过一次。会回到上一句回答之前，该句之后的模拟操作需重做。
- POST /finish 与 /turn 返回格式相同。engine 反映最近的顾客说话方式，report.engine 为 local，表示由本地可解释检查项评分。文档知识的事实检测只核对部分关键词和数字，点评供带教复核。报告中的原文摘录按纯文本和换行显示。
- 已关闭的岗位模式会使旧记录变为 stale；已撤下的规则不能按旧 ID 重开，请从列表选择当前版本。报告、分数和成员弱项统计包含历史场次。

## 内容与核查边界

- 只有生效且与岗位相符的资料进入情境。负责人可以体验各岗位。自定义标题与行业常见问题匹配时，从对应主题生成顾客提问；新主题以标题发问。店内依据始终来自生效版本，模拟结果不执行真实业务。
- 行业包可选 `clarify: {pattern,reply}`。员工提出对应问题时，顾客才补充这条自己知道的信息。模拟顾客不会得到员工原话、内部资料正文、后台操作结果或评分提示。模型仅根据顾客要表达的意思、情绪、轮次、主题与回应类型生成台词。输出不合适时使用脚本。
- 教练用词语、部分数值匹配和操作记录给出下次复练建议，可能误判同义表达和复杂条件。分数只供练习参考。资料更新后旧练习保留对话与当时得分，不能继续提交。
- 本地检查用 `.venv/bin/python -m pytest -q tests/test_practice.py`。测试通过临时数据库和模拟返回值执行，不连接真实模型。
