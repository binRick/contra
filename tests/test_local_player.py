"""The local pilot adapter translates model-selected bits without changing the action plan."""
import json
import runpy
from pathlib import Path

PLAYER = runpy.run_path(str(Path(__file__).resolve().parent.parent/'scripts/local-model-player.py'))


def test_masks_preserve_each_button_and_private_and_partner_text():
    for mask in range(64):
        raw = {'decision': 7, 'masks': [mask]*12, 'why': 'I chose this.', 'to_partner': 'Wait here.'}
        converted = json.loads(PLAYER['wire_answer'](json.dumps(raw)))
        assert converted['decision'] == 7 and converted['why'] == raw['why'] and converted['to_partner'] == raw['to_partner']
        assert len(converted['frames']) == 12
        for frame in converted['frames']:
            assert sum(1 << PLAYER['BUTTONS'].index(button) for button in frame) == mask


def test_invalid_plan_is_not_padded_or_repaired():
    for masks in ([40], [64]*12, [True]*12):
        original = {'decision': 1, 'masks': masks, 'why': 'Try this.'}
        assert json.loads(PLAYER['wire_answer'](json.dumps(original))) == original
    assert PLAYER['wire_answer']('{bad') == '{bad'
