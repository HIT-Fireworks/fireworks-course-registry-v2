# HIT 课程注册表

课程代码、教学计划记录和资料仓库路由的权威数据。资料直接归仓，不维护仓内资源组或持久文件清单。

资料使用预设中文分类：教材、笔记、课件、试卷、作业、实验、软件、教程、模板、项目、其他。维护者不得自行新增根级分类；软件和多文件文档保留必要内部结构。

维护教务增量、分类规则或课程归属前，先读[课程分类维护规范](docs/COURSE_CLASSIFICATION_AGENT_SPEC.md)。使用 `python3 -B scripts/validate-registry.py --root . --require-classification` 校验分片、课程绑定、计划索引、仓库级路由和分类契约。分类结果和同批 `classification-drift-report.json` 必须一起审阅。

资料目录由各资料仓固定提交的 Git Tree 快照提供；Registry 只保存课程、专题与仓库的稳定路由，不保存文件归属。

来源附件仓只保留冻结迁移证据；当前文件列表与下载路径以资料仓 Git Tree 为准。
