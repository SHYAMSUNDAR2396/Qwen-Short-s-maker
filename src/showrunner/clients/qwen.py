"""Qwen text + vision-language client (OpenAI-compatible).

In MOCK mode every call returns a deterministic stub so the full graph runs with
zero spend / no network. The budget ledger is still charged with estimated
token counts so cost tests are meaningful.
"""
from __future__ import annotations

import json
from pathlib import Path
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

    # --- vision-language QA (single image) --------------------------------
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

    # --- vision-language QA (multiple images — video frame sequence) ------
    def vl_multi(
        self,
        image_paths: list[str],
        prompt: str,
        *,
        model: str = config.VL_MODEL,
    ) -> str:
        """Pass multiple images as a sequence to the VL model.

        Used for video frame analysis: pass 6 extracted frames and ask the model
        to describe the narrative arc across them.
        Returns a plain-text description string.
        """
        if config.MOCK:
            if self.ledger:
                self.ledger.charge_text(model, 300 * len(image_paths), 120)
            return (
                "A sharp-eyed woman in a crimson qipao stands at the entrance of "
                "a luxury boardroom. Her expression shifts from calm to cold fury "
                "as a man in a suit slides documents across the table. In the final "
                "frame she turns away — clutching a red envelope — leaving the outcome "
                "unresolved."
            )

        content: list[dict] = []
        for p in image_paths:
            # Convert local path to file URI; real URLs passed as-is
            url = p if p.startswith("http") else Path(p).resolve().as_uri()
            content.append({"type": "image_url", "image_url": {"url": url}})
        content.append({"type": "text", "text": prompt})

        resp = self._client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
        )
        if self.ledger:
            self.ledger.charge_text(model, 300 * len(image_paths), 150)
        return resp.choices[0].message.content or ""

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
                "central_conflict": "Can Lin Wan expose the man who destroyed her family before he destroys her again?",
                "stakes": "Her father's name, her freedom, and the last evidence of the truth",
                "hook": "Her hands don't shake. They never do.",
                "visual_motif": "a red envelope passed between hands",
                "act_structure": {"setup": [0, 1], "confrontation": [2, 3, 4, 5], "resolution": [6, 7]},
                "character_name": "Lin Wan",
                "character_description": "sharp-eyed young woman in a crimson qipao, jade earrings",
                "character_motivation": "to clear her father's name and reclaim her stolen life",
                "character_goal": "expose the CEO who framed her father before the board vote",
                "character_flaw": "she trusts no one, which means she fights alone",
                "character_arc": "isolated avenger → someone who accepts an unexpected ally",
                "character_voice_style": "calm and determined",
                "episode_beats": ["arrival", "recognition", "confrontation", "reveal", "cliffhanger"],
                "narration_lines": [
                    "Her hands don't shake. They never do.",
                    "Three years waiting for this moment.",
                    "You took everything from me that night.",
                    "But you forgot one thing.",
                    "The envelope you burned — I kept a copy.",
                    "His face finally breaks.",
                    "She slides the door open.",
                    "And then the light goes out.",
                ],
            })
        if "shot_list" in p or "shot type" in p or "camera" in p:
            return json.dumps({"shots": [
                {"index": i, "shot_type": t, "camera": cam,
                 "action": f"Lin Wan {a}", "narration": n}
                for i, (t, cam, a, n) in enumerate([
                    ("wide", "static", "enters the hall — red envelope in hand", "Her hands don't shake. They never do."),
                    ("medium", "slow push-in", "scans the room without blinking", "Three years waiting for this moment."),
                    ("close-up", "static", "locks eyes with the CEO", "You took everything from me that night."),
                    ("medium", "handheld", "walks forward through the crowd", "But you forgot one thing."),
                    ("close-up", "slow push-in", "slides the envelope across the table", "The envelope you burned — I kept a copy."),
                    ("close-up", "static", "watches his face fall apart", "His face finally breaks."),
                    ("medium", "pull-back", "turns toward the door", "She slides the door open."),
                    ("wide", "static hold", "steps into darkness — outcome unknown", "And then the light goes out."),
                ])
            ]})
        if "narrative_score" in p or "consistency_score" in p or "hook_score" in p:
            return json.dumps({
                "narrative_score": 9.0,
                "consistency_score": 9.0,
                "hook_score": 9.0,
                "escalation_score": 9.0,
                "cliffhanger_score": 9.0,
                "subtext_score": 9.0,
                "passed": True,
                "notes": "",
            })
        return json.dumps({"ok": True, "echo": prompt[:80]})
