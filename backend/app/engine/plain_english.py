"""Korean plain-language explanations next to the professional terms."""
from typing import Dict


def _money(v: float) -> str:
    return f"${abs(v):,.2f}"


def greeks_explained(g: Dict[str, float]) -> Dict[str, str]:
    """g holds position-level Greeks in dollars (already multiplied by 100 x contracts)."""
    out = {}
    d = g.get("delta", 0.0)
    out["delta"] = (f"Delta {d:+.2f} → 주가가 $1 오르면 포지션 가치가 약 {_money(d)} "
                    f"{'늘어납니다' if d >= 0 else '줄어듭니다'} (주식 약 {abs(d):.0f}주를 "
                    f"{'산' if d >= 0 else '공매도한'} 것과 비슷한 노출)")
    gm = g.get("gamma", 0.0)
    out["gamma"] = (f"Gamma {gm:+.3f} → 주가가 $1 움직일 때마다 Delta가 {gm:+.3f}씩 변합니다"
                    + (" (가격이 크게 움직일수록 유리)" if gm > 0 else " (가격이 크게 움직일수록 불리)"))
    t = g.get("theta", 0.0)
    out["theta"] = (f"Theta {t:+.2f} → 주가가 가만히 있어도 하루가 지날 때마다 옵션 가치가 약 {_money(t)}씩 "
                    f"{'늘어납니다 (시간이 내 편)' if t >= 0 else '줄어듭니다 (시간이 내 적)'}")
    v = g.get("vega", 0.0)
    out["vega"] = (f"Vega {v:+.2f} → 내재변동성(IV)이 1%p 오르면 포지션 가치가 약 {_money(v)} "
                   f"{'늘어납니다' if v >= 0 else '줄어듭니다'}"
                   + (" (실적 발표 후 IV 급락 시 손실 위험)" if v > 0 else " (IV가 떨어지면 이익)"))
    return out


def contract_greeks_explained(c: dict) -> Dict[str, str]:
    """Per-contract (100 shares) explanations for a single chain row."""
    return greeks_explained({k: c[k] * 100 for k in ("delta", "gamma", "theta", "vega")})


def iv_explained(iv: float, iv_rank, regime: str) -> str:
    level = {"high": "높은 편 → 옵션이 비쌉니다. 매도(크레딧) 전략이 유리한 환경",
             "low": "낮은 편 → 옵션이 싼 편입니다. 매수(데빗) 전략이 유리한 환경",
             "normal": "보통 수준"}[regime]
    rank = f"IV Rank {iv_rank:.0f}" if iv_rank is not None else "IV Rank 추정 불가"
    return f"IV {iv * 100:.1f}% ({rank}): 과거 1년 대비 {level}"


def expected_move_explained(em: dict, expiration: str) -> str:
    return (f"{expiration} 만기까지 시장이 예상하는 변동폭 ±${em['dollars']:.2f} (±{em['percent']:.1f}%) → "
            f"약 68% 확률로 ${em['lower']:.2f} ~ ${em['upper']:.2f} 사이에서 마감할 것으로 가격에 반영")
