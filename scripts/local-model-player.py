#!/usr/bin/env python3
"""Facts-only Ollama player. Every button and word is model output; no policy fallback."""
import json
import base64
import sys
import urllib.request
from pathlib import Path

SYSTEM = '''Play NES Contra cooperatively. You control only the side in the observation. P1=p1 and P2=p2.
Your goal is team progress and survival. Both players share a camera. Right moves forward in Stage 1.
Controls: up/down/left/right/jump/fire. A jump begins on a press, so release before another jump.
Fire repeatedly; if out, jump can steal a partner spare life. Communicate useful plans to your teammate.
You receive facts and partner messages, not vision. Do not claim you can see enemies or terrain.
Choose named buttons and durations, not numeric button codes. For example a segment with buttons ["right","fire"]
and duration 12 holds exactly those buttons for all 12 frames. A segment with no buttons releases them.
Return exactly one compact JSON object: decision (current integer), segments (exactly one button set with duration 12, held for the entire block),
why (one short sentence ending in a period, <=120 characters), to_partner (optional message <=200 characters).
No prose outside JSON. You choose every button on every frame. /no_think'''
BUTTONS = ['up', 'down', 'left', 'right', 'jump', 'fire']

def schema(decision):
    return {'type': 'object', 'properties': {
        'decision': {'type': 'integer', 'enum': [decision]},
        'segments': {'type': 'array', 'minItems': 1, 'maxItems': 1,
                     'items': {'type': 'object', 'properties': {
                         'buttons': {'type': 'array', 'minItems': 0, 'maxItems': 3,
                                     'items': {'type': 'string', 'enum': BUTTONS}},
                         'duration': {'type': 'integer', 'enum': [12]}},
                         'required': ['buttons', 'duration'], 'additionalProperties': False}},
        'why': {'type': 'string', 'maxLength': 120, 'pattern': r'^[^.!?\n]{1,119}\.$'},
        'to_partner': {'type': 'string', 'maxLength': 200}},
        'required': ['decision', 'segments', 'why'], 'additionalProperties': False}


def wire_answer(raw):
    try:
        answer = json.loads(raw)
        segments = answer.get('segments')
        if (isinstance(segments, list) and all(isinstance(s, dict) and type(s.get('duration')) is int
                and 1 <= s['duration'] <= 12 and isinstance(s.get('buttons'), list)
                and all(b in BUTTONS for b in s['buttons']) for s in segments)
                and sum(s['duration'] for s in segments) == 12):
            answer['frames'] = [list(s['buttons']) for s in segments for _ in range(s['duration'])]
            del answer['segments']  # exact run-length decoding only; no padding, policy or corrections
        return json.dumps(answer)
    except (ValueError, AttributeError):
        return raw


def main():
    settings = json.loads(Path(sys.argv[1]).read_text())
    history = []
    prompt = settings.get('prompt', SYSTEM)
    for line in sys.stdin:
        message = json.loads(line)
        if message['type'] == 'bye':
            break
        if message['type'] != 'decide':
            continue
        # Fixed field selection and a fixed history window; no interpretation of game state.
        observation = {k: message[k] for k in ('decision', 'side', 'facts', 'partner_said')}
        user = {'role': 'user', 'content': json.dumps(observation)}
        if settings.get('vision'):
            user['images'] = [base64.b64encode(Path(message['screenshot']).read_bytes()).decode()]
        payload = {'model': settings['model'], 'stream': False,
                   'messages': [{'role': 'system', 'content': prompt}, *history[-4:],
                                user],
                   'format': schema(message['decision']),
                   'options': {'num_ctx': settings.get('context', 4096), 'num_predict': 256, 'temperature': 0.2, 'seed': 17}}
        if settings['model'].startswith('qwen3'):
            payload['think'] = False
        try:
            req = urllib.request.Request(settings['endpoint'] + '/api/chat', data=json.dumps(payload).encode(),
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=settings.get('timeout_s', 18)) as response:
                result = json.load(response)
            print('[provider] '+json.dumps({k: result.get(k) for k in ('model','done_reason','prompt_eval_count','eval_count','eval_duration')}), file=sys.stderr, flush=True)
            raw = result['message']['content']
            print('[model] '+json.dumps(raw), file=sys.stderr, flush=True)
            wire = wire_answer(raw)
            print(wire, flush=True)  # never repair, pad or replace the model's answer
            history.extend([{'role': 'user', 'content': json.dumps(observation)}, {'role': 'assistant', 'content': raw}])
        except Exception as error:
            print(json.dumps({'decision': message['decision'], 'error': 'unavailable'}), flush=True)
            print(str(error), file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
