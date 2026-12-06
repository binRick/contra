#!/usr/bin/env python3
"""Facts-only Ollama player. Every button and word is model output; no policy fallback."""
import json
import sys
import urllib.request
from pathlib import Path

SYSTEM = '''Play NES Contra cooperatively. You control only the side in the observation. P1=p1 and P2=p2.
Your goal is team progress and survival. Both players share a camera. Right moves forward in Stage 1.
Controls: up/down/left/right/jump/fire. A jump begins on a press, so release before another jump.
Fire repeatedly; if out, jump can steal a partner spare life. Communicate useful plans to your teammate.
You receive facts and partner messages, not vision. Do not claim you can see enemies or terrain.
For concise output, encode each frame as an integer mask: up=1, down=2, left=4, right=8, jump=16, fire=32.
Add values for held buttons: right+fire=40, right+jump+fire=56, fire alone=32, no buttons=0.
Return exactly one compact JSON object: decision (current integer), masks (exactly 12 integers, one per frame),
why (one short sentence ending in a period, <=120 characters), to_partner (optional message <=200 characters).
No prose outside JSON. You choose every button on every frame. /no_think'''
BUTTONS = ['up', 'down', 'left', 'right', 'jump', 'fire']

def schema(decision):
    return {'type': 'object', 'properties': {
        'decision': {'type': 'integer', 'enum': [decision]},
        'masks': {'type': 'array', 'minItems': 12, 'maxItems': 12,
                  'items': {'type': 'integer', 'minimum': 0, 'maximum': 63}},
        'why': {'type': 'string', 'maxLength': 120},
        'to_partner': {'type': 'string', 'maxLength': 200}},
        'required': ['decision', 'masks', 'why'], 'additionalProperties': False}


def wire_answer(raw):
    try:
        answer = json.loads(raw)
        masks = answer.get('masks')
        if isinstance(masks, list) and len(masks) == 12 and all(type(m) is int and 0 <= m <= 63 for m in masks):
            answer['frames'] = [[b for i, b in enumerate(BUTTONS) if mask & (1 << i)] for mask in masks]
            del answer['masks']  # exact bit-set decoding only; no padding, policy or button correction
        return json.dumps(answer)
    except (ValueError, AttributeError):
        return raw


def main():
    settings = json.loads(Path(sys.argv[1]).read_text())
    history = []
    for line in sys.stdin:
        message = json.loads(line)
        if message['type'] == 'bye':
            break
        if message['type'] != 'decide':
            continue
        # Fixed field selection and a fixed history window; no interpretation of game state.
        observation = {k: message[k] for k in ('decision', 'side', 'facts', 'partner_said')}
        payload = {'model': settings['model'], 'stream': False,
                   'messages': [{'role': 'system', 'content': SYSTEM}, *history[-4:],
                                {'role': 'user', 'content': json.dumps(observation)}],
                   'format': schema(message['decision']),
                   'options': {'num_ctx': 4096, 'num_predict': 256, 'temperature': 0.2, 'seed': 17}}
        if settings['model'].startswith('qwen3'):
            payload['think'] = False
        try:
            req = urllib.request.Request(settings['endpoint'] + '/api/chat', data=json.dumps(payload).encode(),
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=18) as response:
                result = json.load(response)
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
