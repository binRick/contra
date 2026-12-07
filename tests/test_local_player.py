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


def test_vision_payload_is_explicit_and_history_remains_text_only(tmp_path,monkeypatch,capsys):
    import io,sys
    g=PLAYER['main'].__globals__
    image=tmp_path/'frame.png';image.write_bytes(b'png-test')
    settings=tmp_path/'settings.json';settings.write_text(json.dumps({'model':'test-model','endpoint':'http://localhost','vision':True}))
    monkeypatch.setattr(sys,'argv',['player',str(settings)])
    message={'type':'decide','decision':1,'side':'P1','facts':{},'partner_said':[],'screenshot':str(image)}
    monkeypatch.setattr(sys,'stdin',io.StringIO(json.dumps(message)+'\n'+json.dumps({**message,'decision':2})+'\n'))
    requests=[]
    def response(req,timeout):
        body=json.loads(req.data);requests.append(body)
        answer={'decision':body['format']['properties']['decision']['enum'][0],'segments':[{'buttons':['jump'],'duration':12}],'why':'Jump to rejoin.'}
        return io.StringIO(json.dumps({'message':{'content':json.dumps(answer)}}))
    monkeypatch.setattr(g['urllib'].request,'urlopen',response)
    PLAYER['main']()
    assert all(r['messages'][-1]['images']==['cG5nLXRlc3Q='] for r in requests)
    assert all('images' not in m for m in requests[1]['messages'][:-1])
    assert str(image) not in json.dumps(requests)
    assert len(capsys.readouterr().out.splitlines())==2
