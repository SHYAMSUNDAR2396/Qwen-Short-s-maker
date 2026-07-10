from showrunner import config


def test_model_ids_are_non_empty_strings():
    assert isinstance(config.video_model(config.Tier.FINAL), str) and config.video_model(config.Tier.FINAL)
    assert config.IMAGE_MODEL and config.IMAGE_EDIT_MODEL
    assert config.TEXT_MODELS[config.Tier.FINAL] and config.VL_MODEL


def test_pricing_has_entries_for_active_models():
    for m in (config.IMAGE_MODEL, config.IMAGE_EDIT_MODEL,
              config.VIDEO_MODELS[config.Tier.FINAL]):
        assert m in config.PRICES
