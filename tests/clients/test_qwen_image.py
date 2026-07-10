from showrunner import config
from showrunner.budget import BudgetLedger
from showrunner.clients.qwen_image import QwenImageClient


def test_generate_reference_mock(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", True)
    c = QwenImageClient(BudgetLedger(), out_dir=str(tmp_path))
    p = c.generate_reference("Kael", "a detective")
    assert p.endswith(".png")


def test_edit_keyframe_real_calls_helper(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MOCK", False)
    seen = {}

    def fake_gen(prompt, *, out_path, model, input_image=None):
        open(out_path, "wb").write(b"x")
        seen.update(model=model, input_image=input_image)

        class M:
            def verify(self):
                return True

        return M()

    monkeypatch.setattr("showrunner.clients.qwen_image._genblaze.generate_image", fake_gen)
    c = QwenImageClient(BudgetLedger(), out_dir=str(tmp_path))
    ref = tmp_path / "ref.png"
    ref.write_bytes(b"r")
    p = c.edit_keyframe(str(ref), "Kael, close-up", shot_index=3, size=config.FINAL_SIZE)
    assert p.endswith("shot_03.png")
    assert seen["input_image"] == str(ref)
    assert seen["model"] == config.IMAGE_EDIT_MODEL
