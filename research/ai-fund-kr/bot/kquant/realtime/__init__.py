"""장중(분봉) 계층: 실시간 시세 → 분봉 → 상태 스냅샷 → 결정 스키마 → 하드 리스크 → 주문.

흐름 (모두 결정론적 코드, LLM은 선택 사항이며 위험을 늘릴 수 없다)
  kis_ws(체결·호가) → events → state_engine(분봉·스냅샷) → scorer(+calibrator, +llm_judge)
  → schema(진입 게이트·사이징) → risk.pre_order_check → broker → brier(장후 복기)
"""
