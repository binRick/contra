#!/usr/bin/env python3
"""Download a broad local roster into the dedicated league service; checkpoint each verified tag."""
import argparse,json,plistlib,subprocess,time,urllib.request
from pathlib import Path
UUID='C655A2F6-DC3D-41CE-B259-CD107B54BCA2'
ROSTER=[('qwen4','qwen3:4b',False),('llama3','llama3.2:3b',False),('gemma4','gemma3:4b',True),
        ('granite2','granite3.3:2b',False),('smol2','smollm2:1.7b',False),('mistral7','mistral:7b',False),
        ('qwen8','qwen3:8b',False),('qwenvl4','qwen3-vl:4b',True),('llava7','llava:7b',True)]

def mounted():
    d=plistlib.loads(subprocess.check_output(['diskutil','info','-plist','/Volumes/SharedSSD']))
    if d.get('VolumeUUID')!=UUID or d.get('MountPoint')!='/Volumes/SharedSSD':raise RuntimeError('expected SSD is not mounted')

def api(endpoint,path,data=None,timeout=7200):
    req=urllib.request.Request(endpoint+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'})
    return urllib.request.urlopen(req,timeout=timeout)

def save(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');tmp.replace(path)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);ap.add_argument('--endpoint',default='http://127.0.0.1:11446');a=ap.parse_args()
    mounted();a.root.resolve().relative_to(Path('/Volumes/SharedSSD'))
    if (a.root/'status.json').exists() and json.loads((a.root/'status.json').read_text()).get('state')=='running':
        raise SystemExit('league is running; refuse roster changes')
    (a.root/'roster-ready.json').unlink(missing_ok=True)
    path=a.root/'roster.json';data=json.loads(path.read_text()) if path.exists() else {}
    for key,tag,vision in ROSTER:
        mounted();print('PULL',tag,flush=True)
        try:
            with api(a.endpoint,'/api/pull',{'model':tag,'stream':True}) as r:
                previous='';last=0
                for line in r:
                    obj=json.loads(line)
                    if 'error' in obj:raise RuntimeError(obj['error'])
                    status=obj.get('status','')
                    if status!=previous or time.monotonic()-last>30:
                        print(tag,status,obj.get('completed',''),obj.get('total',''),flush=True);previous=status;last=time.monotonic()
            with api(a.endpoint,'/api/show',{'model':tag}) as r:show=json.load(r)
            with api(a.endpoint,'/api/tags') as r:tags=json.load(r)['models']
            model=next(m for m in tags if m['name']==tag)
            data[key]={'key':key,'tag':tag,'status':'ready','digest':model['digest'],'details':model.get('details'),
                       'vision':vision and 'vision' in show.get('capabilities',[]),'capabilities':show.get('capabilities',[])}
        except Exception as e:
            data[key]={'key':key,'tag':tag,'status':'unavailable','error':str(e),'vision':False}
            print('UNAVAILABLE',tag,str(e),flush=True)
        save(path,data)
    save(a.root/'roster-ready.json',{'ready':sum(m['status']=='ready' for m in data.values()),'updated':time.time()})
    print('ROSTER COMPLETE',sum(m['status']=='ready' for m in data.values()),flush=True)
