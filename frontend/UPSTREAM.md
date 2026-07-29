# 上游代码与设计来源

Xirang Phase 2 前端是仓库内独立实现，未复制或嵌入 OpenHands Agent Canvas、Devin、Claude Code、Codex 等产品的源代码、组件树或固定布局。

## 实现边界

- UI 只消费 Xirang 已有 REST/SSE 契约和本仓库领域对象。
- `src/mock/` 仅提供开发态标杆状态包，使用真实协议形状并经过生产 reducer，不进入生产路由。
- 未启用 planning、steering、Ask persona、通用 HITL、交互式 shell、Browser/Desktop 接管或后端未实现的任务状态机。
- 竞品调研只用于提炼任务导向、渐进披露、证据可达等体验原则，不构成代码或布局来源。

## 第三方依赖

直接依赖及其许可信息见 `THIRD_PARTY_NOTICES.md`；完整解析版本由 `pnpm-lock.yaml` 锁定。
