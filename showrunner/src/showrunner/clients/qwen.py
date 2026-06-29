"""Qwen text + vision-language client (OpenAI-compatible).

In MOCK mode every call returns a deterministic stub so the full graph runs with
zero spend / no network. The budget ledger is still charged with estimated
token counts so cost tests are meaningful.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from .. import config
from ..budget import BudgetLedger


def _estimate_tokens(text: str) -> int:
    # Rough 4-chars-per-token heuristic; only used for the budget ledger.
    return max(1, len(text) // 4)


class QwenClient:
    def __init__(self, ledger: Optional[BudgetLedger] = None):
        self.ledger = ledger
        self._client = None
        if not config.MOCK:
            from openai import OpenAI

            self._client = OpenAI(
                api_key=config.DASHSCOPE_API_KEY, base_url=config.DASHSCOPE_BASE_URL
            )

    # --- text chat ---------------------------------------------------------
    def chat(
        self,
        prompt: str,
        *,
        model: str,
        system: str = "",
        json_mode: bool = False,
    ) -> str:
        if config.MOCK:
            out = self._mock_chat(prompt, json_mode=json_mode)
        else:
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            kwargs: dict[str, Any] = {"model": model, "messages": messages}
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            resp = self._client.chat.completions.create(**kwargs)
            out = resp.choices[0].message.content or ""

        if self.ledger:
            self.ledger.charge_text(
                model, _estimate_tokens(system + prompt), _estimate_tokens(out)
            )
        return out

    def chat_json(self, prompt: str, *, model: str, system: str = "") -> Any:
        raw = self.chat(prompt, model=model, system=system, json_mode=True)
        return json.loads(raw)

    # --- vision-language QA (identity / shot match) ------------------------
    def vl_check(self, image_path: str, question: str, *, model: str = config.VL_MODEL) -> dict:
        """Returns {'match': bool, 'score': float, 'notes': str}."""
        if config.MOCK:
            if self.ledger:
                self.ledger.charge_text(model, 200, 50)
            return {"match": True, "score": 9.0, "notes": f"mock VL ok: {image_path}"}

        content = [
            {"type": "text", "text": question + " Reply as JSON {match, score, notes}."},
            {"type": "image_url", "image_url": {"url": image_path}},
        ]
        resp = self._client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
            response_format={"type": "json_object"},
        )
        if self.ledger:
            self.ledger.charge_text(model, 300, 80)
        return json.loads(resp.choices[0].message.content or "{}")

    # --- deterministic mocks ----------------------------------------------
    @staticmethod
    def _mock_chat(prompt: str, *, json_mode: bool) -> str:
        if not json_mode:
            return f"[mock-qwen] {prompt[:120]}"

        # Return schema-correct stubs matched by keyword to avoid infinite loops.
        p = prompt.lower()
        if "narration_lines" in p or "episode beats" in p or "character_name" in p:
            return json.dumps({
                "genre": "revenge drama",
                "logline": "A woman returns to reclaim what was stolen from her.",
                "character_name": "Lin Wan",
                "character_description": "sharp-eyed young woman in a crimson qipao, jade earrings",
                "character_voice_style": "calm and determined",
                "episode_beats": ["arrival", "recognition", "confrontation", "reveal", "cliffhanger"],
                "narration_lines": [
                    "So you thought I was gone for good.",
                    "Three years. I remember every name.",
                    "You took everything from me.",
                    "But I learned from the best.",
                    "Now it's your turn to lose everything.",
                    "The game is over.",
                    "I came back to finish this.",
                    "And I never lose twice.",
                ],
            })
        if "shot_list" in p or "shot type" in p or "camera" in p:
            return json.dumps({"shots": [
                {"index": i, "shot_type": t, "camera": "slow push-in",
                 "action": f"Lin Wan {a}", "narration": n}
                for i, (t, a, n) in enumerate([
                    ("wide", "enters the hall", "So you thought I was gone for good."),
                    ("medium", "scans the room", "Three years. I remember every name."),
                    ("close-up", "locks eyes with betrayer", "You took everything from me."),
                    ("medium", "walks forward", "But I learned from the best."),
                    ("close-up", "reaches for the folder", "Now it's your turn to lose everything."),
                    ("medium", "places folder on table", "The game is over."),
                    ("wide", "stands triumphant", "I came back to finish this."),
                    ("close-up", "turns and walks away", "And I never lose twice."),
                ])
            ]})
        if "narrative_score" in p or "consistency_score" in p:
            return json.dumps({
                "narrative_score": 9.0,
                "consistency_score": 9.0,
                "passed": True,
                "notes": "",
            })
        return json.dumps({"ok": True, "echo": prompt[:80]})
