"""Cost ledger + hard per-episode budget cap.

Video is ~90% of marginal cost, so this is the core spend-control mechanism:
every paid call is metered, and exceeding the cap halts the run BEFORE the next
expensive (video) stage rather than after.
"""
from __future__ import annotations

from . import config
from .state import ShowState


class BudgetExceeded(Exception):
    pass


class BudgetLedger:
    def __init__(self, cap_usd: float | None = None):
        self.cap_usd = cap_usd if cap_usd is not None else config.EPISODE_BUDGET_USD
        self.entries: list[tuple[str, float]] = []

    @property
    def spent(self) -> float:
        return round(sum(amt for _, amt in self.entries), 4)

    @property
    def remaining(self) -> float:
        return round(self.cap_usd - self.spent, 4)

    def charge(self, label: str, amount_usd: float) -> None:
        self.entries.append((label, round(amount_usd, 4)))

    # --- pricing helpers ---------------------------------------------------
    def charge_video(self, model: str, res: str, seconds: float) -> float:
        rate = config.PRICES.get(model, {}).get(res, 0.0)
        cost = rate * seconds
        self.charge(f"video:{model}@{res}:{seconds}s", cost)
        return cost

    def charge_image(self, model: str, n: int = 1) -> float:
        rate = config.PRICES.get(model, {}).get("image", 0.0)
        cost = rate * n
        self.charge(f"image:{model}x{n}", cost)
        return cost

    def charge_text(self, model: str, in_tokens: int, out_tokens: int) -> float:
        p = config.PRICES.get(model, {})
        cost = (in_tokens / 1_000_000) * p.get("in", 0.0) + (
            out_tokens / 1_000_000
        ) * p.get("out", 0.0)
        self.charge(f"text:{model}", cost)
        return cost

    def charge_tts(self, model: str, chars: int) -> float:
        rate = config.PRICES.get(model, {}).get("per_10k_chars", 0.0)
        cost = (chars / 10_000) * rate
        self.charge(f"tts:{model}:{chars}c", cost)
        return cost

    # --- guardrail ---------------------------------------------------------
    def guard(self, about_to_spend: float = 0.0) -> None:
        """Raise BEFORE an expensive call if it would breach the cap."""
        if self.spent + about_to_spend > self.cap_usd:
            raise BudgetExceeded(
                f"episode cap ${self.cap_usd:.2f} would be exceeded "
                f"(spent ${self.spent:.2f}, next ${about_to_spend:.2f})"
            )

    def summary(self) -> str:
        lines = [f"  {label:<40} ${amt:.4f}" for label, amt in self.entries]
        lines.append(f"  {'TOTAL':<40} ${self.spent:.4f} / cap ${self.cap_usd:.2f}")
        return "\n".join(lines)


def sync_to_state(state: ShowState, ledger: BudgetLedger) -> ShowState:
    state.spent_usd = ledger.spent
    return state
