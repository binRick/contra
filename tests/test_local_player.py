"""The local pilot adapter expands model-selected durations without changing the action plan."""
import json
import runpy
from pathlib import Path
PLAYER = runpy.run_path(str(Path(__file__).resolve().parent.parent/'scripts/local-model-player.py'))


def test_explicit_durations_preserve_every_button_and_word():
    raw = {'decision': 7, 'segments': [{'buttons': ['right','jump','fire'], 'duration': 4},
            {'buttons': ['right','fire'], 'duration': 8}], 'why': 'I chose this.', 'to_partner': 'Wait here.'}
    result = json.loads(PLAYER['wire_answer'](json.dumps(raw)))
    assert result == {'decision': 7, 'frames': [['right','jump','fire']]*4 + [['right','fire']]*8,
                      'why': raw['why'], 'to_partner': raw['to_partner']}


def test_invalid_plan_is_not_padded_or_repaired():
    for segments in ([{'buttons':['right'],'duration':11}], [{'buttons':['fly'],'duration':12}],
                     [{'buttons':[],'duration':True}], []):
        original = {'decision': 1, 'segments': segments, 'why': 'Try this.'}
        assert json.loads(PLAYER['wire_answer'](json.dumps(original))) == original
    assert PLAYER['wire_answer']('{bad') == '{bad'
