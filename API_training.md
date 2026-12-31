# 企业培训 3.1 接口

本机同源请求使用登录会话。新企业调用 `POST /api/register` 提交 org、name、username、password，无需行业或岗位字段。首次登录后取 `GET /api/me`。网页发送 X-Studio-Account、X-Studio-Cloud-Scope、X-Studio-Policy，依次来自 id、cloud_scope、policy_version。账号切换会触发 401，授权变化的旧页面提交返回 412。应刷新并核对范围，勿自动重放。API 前缀为 `/api`。

## 企业资料和模型设置

- `POST /knowledge/parse` 单文件 multipart，字段 file。成功后核对 title、body、filename 和 warnings。不要提交未经核对的敏感资料。
- `POST /intake` 提交 entries 数组，每项含 title、body、filename、job、partial。有提取警告时带上 partial=true。空岗位表示全员。返回 items 按提交顺序列出 active、pending 或 duplicate，遇到冲突通过[资料审核](API_knowledge.md)处理。
- `GET /ai` 查询本企业授权范围、可用资料编号、用量和服务端限制。负责人调用 `POST /ai` 保存 scope、allowed、quota、consent。scope 可选 local、course、all。外发时须显式同意并传当前有效的版本编号集合。变更后重新读取 me。密钥全程由服务端持有。
- `POST /ask` 提交 question、smart=true、context_ids、record_gap。context_ids 是上一轮引用或当前任务的来源编号，最多 12 个。响应包含 answer、grounded、citations、provider、partial、missing 和 gap_id。缺少依据的部分需要人工核实。负责人查 `GET /gaps`，核对后调用 `POST /gaps/{id}/resolve`。

## 原件与单份资料阅读

- 仅在负责人主动勾选分享原件时，逐份调用 `POST /originals`，multipart 字段 file、title、body、job、partial。正文与服务端重新解析结果不符时拒绝。返回已保存的知识条目及 original 元数据。纯文字走原有 intake。
- `GET /knowledge` 为有原件的条目返回 original，含 filename、mime、size、sha256。下载用 `GET /originals/{id}?download=1`，预览用 `GET /originals/{id}/preview?page=1`。预览返回 PNG 及 X-Pages。id 是知识版本编号。学员只能访问所属企业及岗位的生效版本。
- `POST /ask` 可传 context_refs 数组，每项为 id 和 locator。单文件问答传 limit_to_context=true 且 context_ids 只能指定一份可访问资料。回答按原文附出处。
- 审核遇到冲突时，resolve_ids 表示被替代的版本，keep_ids 表示已确认互补、需并列保留的版本。后者要求不同标题，并填写 note。

## 从草稿到学习记录

1. `POST /course/generate` 提交可选 title、job、focus。空对象按全部生效资料编课。返回草稿、rev、来源、编课方式和提示。发生并发变更时先刷新。
2. `POST /course/{id}/edit` 提交 rev、title 和按目标顺序排列的 units。每项传 id，可改 title、goal、method、role、question。可选 steps 是从 all_steps 或原始 steps 勾选的非重复原文要点，保留一至八项。演练可传 actions，每项含 label 和从零起算的 evidence_index，对应所选 steps 中的一项。空数组恢复原文操作。遗漏的单元会退出草稿。保留响应中的新 rev。四种 method 依次为 read、talk、practice、lookup。
3. `POST /course/{id}/publish` 提交 rev。按单个岗位发布时保留其他岗位及全员有效任务。发布后重新取 `GET /course` 的 live。负责人还可见 draft。学员只看到全员任务和本人岗位的有效任务。未变更的单元可能复用历史 id。
4. `POST /units/{id}/explain` 的 style 取 plain 或 example。讲解和虚构情境仅用于辅助学习。复述和阅读通过 `POST /units/{id}/learn` 提交，复述传 text，阅读与查阅传空对象。
5. 演练通过 `POST /practice/start` 传 scenario_id 为 `unit:单元编号`，mode 为 chat 或 flow，difficulty 为 normal 或 hard。按[陪练接口](API_practice.md)完成练习后，向该单元的 learn 提交 session_id。服务端核对账号、单元、资料版本及练习结果。
6. 负责人查看 `GET /course/team`。进度只计入当前可用且适合该岗位的任务，练习记录和课程进度分别保留。
