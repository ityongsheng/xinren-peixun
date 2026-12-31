# 企业资料与带教访谈

企业通用版先读[培训、授权与问答](API_training.md)。下文还保留了单条资料与可选模板的兼容调用示例。

前端传 JSON，错误展示响应的 `detail`。除查询生效资料和问答外均须负责人登录。岗位 `job` 传空字符串表示全员。

## 资料

- `GET /api/knowledge` 直接返回资料数组。负责人看本企业全部版本，员工仅看全员及自己岗位的生效版本。
- `POST /api/knowledge` 传 `{title,body,job:"",source:"manual",filename:""}`。来源可用 `manual`、`upload`、`interview`。行业模板由服务端调用 `add_rule`。返回新资料。
- `POST /api/knowledge/parse` 用 multipart，文件字段名 `file`。返回 `{title,body,filename,source:"upload"}`，仅提取文本供修改，确认后再提交。支持 UTF-8 或 GB18030 文本、MD、CSV、PDF、DOCX、PPTX、XLSX，单文件上限 10 MiB，正文上限 60000 字符。扫描件需要先做文字识别。
- `POST /api/knowledge/{id}/edit` 传 `{title,body,job}`，省略岗位时沿用原岗位。仅编辑当前生效或待审版本，每次返回新资料，原生效版保留至新版通过。已拒绝或下架的内容可另存为新资料。
- `POST /api/knowledge/{id}/review` 传 `{action:"approve",note:"",resolve_ids:[]}`。待审可 `approve` 通过或 `reject` 驳回，生效可 `archive` 下架。编辑同条新版本通过后旧版自动失效。与其他生效资料有疑似冲突时，请展示每条冲突并确认是否整条替换，需整条替换的编号放入 `resolve_ids`。若用途不同且标题不相同，核对后可将需并存的编号放入 `keep_ids` 并填写 `note`。两组不重叠且需覆盖全部冲突编号。资料有变化时可能返回 409，重新加载后再处理。返回处理后的资料。

资料结构为 `{id,title,body,job,source,filename,version,status,risk,reason,conflicts:[{id,title,version,job}],note,created_at,updated_at}`。来源可含后端自定义值。状态 `active` 生效、`pending` 待审、`rejected` 驳回、`archived` 下架、`superseded` 已替换。风险 `high` 表示命中敏感信息或冲突，`low` 表示一般。审核队列依据状态筛选。仅待审资料提供冲突列表。

## 新人问答

`POST /api/ask` 传 `{question:"健身房在哪一层？"}`。返回 `{answer,grounded:true,citations:[{id,title,version,job,source,quote}],mode:"local"}`。模式为 `local` 或 `ai`。依据不足时 `grounded:false`，引用为空。回答和引用均作纯文本展示。

## 负责人访谈

`POST /api/interview` 传 `{job:"前台",topic:"处理客诉",turns:[{question,answer}]}`。topic 可省略。第一次传空数组，随后将每次问答追加到 turns 一并提交。返回 `{question,title,body,ready,mode}`。展示下一问及可编辑的 SOP 草稿。当 `ready` 为真，建议审阅保存。若 `question` 为空则结束访谈，最多 8 轮。访谈结束不自动保存。负责人检查后通过上述新建接口提交 `source:"interview"`。模式为 `local` 或 `ai`。

## 审核和解析边界

智能模式下，普通手写或上传内容可直接生效。涉及价格、授权、赔付、安全等敏感事项，或适用岗位发生变化时，先交负责人审核。访谈、行业模板及其修改版始终进审核队列。全审模式下所有新资料进入审核队列。

同一岗位与全员资料都会参与冲突检查。系统按同名标题、常见业务主题及其楼层、时间、费用、审批措辞差异提示负责人，无法替代人工逐条比对。待审口述不会改写旧规定。旧规定已失效时，请负责人明确下架。下架后，新问答和练习不再调用旧版本。

问答通过关键词和常见同义词检索在用资料。启用本地模型后，模型从候选段落中选择证据或拒答。服务端返回原文和版本，回答前再次检查生效状态。访谈按口述内容追问，原话分步骤保留，负责人可改写后提交。

PDF 提取文字层，最多 150 页。Word 提取正文和表格。演示文稿提取幻灯片文本和表格。Excel 读取可见工作表的单元格缓存值，公式无缓存时不显示。Office 文件解压后上限 48 MiB。保存前请对照原件检查图片、合并单元格和分页处的信息。

问答也接受可选的整数参数 `context_id`。用户选中「接着问」时，传入上一条答复的资料编号，只在仍对本人有效的对应版本内检索。过期和越权版本都不能继续引用。
