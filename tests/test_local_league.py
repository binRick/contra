import runpy
from pathlib import Path
M=runpy.run_path(str(Path(__file__).resolve().parent.parent/'scripts/local-league.py'))


def test_fresh_trial_root_creates_state_directory(tmp_path,monkeypatch):
    prepare=M['prepare_states']
    seed=tmp_path/'seed.state';seed.write_bytes(b'initial state')
    monkeypatch.setitem(prepare.__globals__,'SCENARIOS',('jungle',))
    monkeypatch.setitem(prepare.__globals__,'start_state_path',lambda cfg:seed)
    class Emulator:
        def load_state(self,data):self.data=data
        def save_state(self):return self.data
    root=tmp_path/'fresh-trial'
    prepare(root,None,Emulator())
    assert (root/'states'/'jungle.state').read_bytes()==b'initial state'


def test_pairings_cover_every_role_and_keep_vision_separate():
    models={key:{'status':'ready','vision':vision} for key,tag,vision in M['registry'].ROSTER}
    jobs=M['schedule'](models)
    assert len(jobs)==234 and len({j['id'] for j in jobs})==234
    assert sum(j['mode']=='facts' for j in jobs)==216
    assert sum(j['mode']=='vision' for j in jobs)==18
    for j in jobs:
        assert any(k['mode']==j['mode'] and k['scenario']==j['scenario'] and k['p1']==j['p2'] and k['p2']==j['p1'] for k in jobs)
        if j['mode']=='vision':assert models[j['p1']]['vision'] and models[j['p2']]['vision']


def test_unavailable_models_are_never_scheduled():
    models={'a':{'status':'ready','vision':False},'b':{'status':'ready','vision':False},'c':{'status':'unavailable','vision':True}}
    assert len(M['schedule'](models))==6
    assert all('c' not in (j['p1'],j['p2']) for j in M['schedule'](models))


def test_public_host_names_are_withheld_without_blocking_model_names():
    h=runpy.run_path(str(Path(__file__).resolve().parent.parent/'scripts/league-highlights.py'))
    assert h['public_text_ok']('Qwen3 4B and Granite on the waterfall camera.')
    assert not h['public_text_ok']('on a Mac')
    assert not h['public_text_ok']('mini hardware')
    assert not h['public_text_ok']('macOS')
