# Resume Description

## 多源技术知识库 RAG Agent 后端系统 | 个人项目

独立开发面向研发文档与故障案例的可追溯 RAG Agent，支持多格式文档摄取、
混合检索、引用问答、版本过滤、技术排障和 Eval/Replay。

- 基于 FastAPI、PostgreSQL 与 Qdrant 实现 Markdown/PDF/HTML/JSON/TXT 解析、
  标题感知切分、增量索引、版本化 Metadata Filter 及召回前文档级 ACL。
- 设计 Dense + Sparse + RRF 检索链路，在 132 条人工复核用例上取得
  Recall@5 1.0000、MRR@10 0.9958、nDCG@10 0.9896；通过消融实验确认当前
  Cross-Encoder 使 MRR@10 降至 0.8611，因而将 Rerank 保留为可替换阶段。
- 封装 DeepSeek/OpenAI 兼容模型接口，实现 SSE、会话摘要、上下文预算、失败重试、
  无依据拒答、引用校验，以及 Token 用量和首 Token 延迟观测。
- 实现 4 工具、最多 5 次调用的技术排障 Agent，并以 Request Trace 持久化 Query、
  Filter、各阶段排序分数、Prompt、工具轨迹和 Replay 结果。
- 使用 Docker Compose 交付 React 调试台、API、PostgreSQL 与 Qdrant；建立 36 个
  后端单元测试及桌面/移动端 Playwright 验收。
