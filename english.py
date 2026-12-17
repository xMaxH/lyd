"""Local Kokoro speech with token timing and the bundled eSpeak frontend."""
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np
import accelerator as accel
from accelerator import ort
from piper_tts.phonemize_espeak import EspeakPhonemizer

STYLES = ('af_heart','am_michael','bf_emma','bm_george','af_bella','am_fenrir')
VOCAB = json.loads(Path('voices/kokoro.json').read_text())['model']['vocab']


@lru_cache(maxsize=1)
def model(gpu=False):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.add_session_config_entry('session.intra_op.allow_spinning', '0')
    path='voices/kokoro-fp32.onnx' if gpu else 'voices/kokoro.onnx'
    providers=[accel.CPU]
    if gpu:
        providers.insert(0,(accel.CUDA,{'cudnn_conv_algo_search':'HEURISTIC',
                                          'arena_extend_strategy':'kSameAsRequested'}))
    return accel.check(ort.InferenceSession(path,opts,providers=providers),gpu)


@lru_cache(maxsize=6)
def style(name):
    if name not in STYLES:
        raise ValueError('Unknown voice')
    return np.fromfile(f'voices/{name}.bin',np.float32).reshape(-1,1,256)


@lru_cache(maxsize=1)
def frontend():
    return EspeakPhonemizer()


def phonemes(text, british):
    parts=frontend().phonemize('en' if british else 'en-us',text)
    s=' '.join(''.join(p).strip() for p in parts)
    # Map eSpeak diphthongs and affricates to the symbols in Kokoro's vocabulary.
    for src,dst in [('dʒ','ʤ'),('tʃ','ʧ'),('eɪ','A'),('aɪ','I'),('ɔɪ','Y'),
                    ('aʊ','W'),('oʊ','O'),('əʊ','Q'),('ɜː','ɜː' if british else 'ɜɹ'),
                    ('ɐ','ə'),('ʲ',''),('x','k')]:
        s=s.replace(src,dst)
    if not british:
        s=s.replace('ː','')
    return ' '.join(''.join(c for c in s if c in VOCAB and c!='$').split())


def synthesize(text,name,gpu=False):
    words=text.split()
    british=name.startswith('b')
    phones=phonemes(text,british)
    if not phones:
        return np.zeros(2400,np.int16),[0.]*len(words)
    if len(phones)>509:
        if len(words)==1:
            raise ValueError('Word too long to read. Skip the word to continue.')
        mid=len(words)//2
        a,ma=synthesize(' '.join(words[:mid]),name,gpu)
        b,mb=synthesize(' '.join(words[mid:]),name,gpu)
        return np.concatenate([a,b]),ma+[len(a)/24000+m for m in mb]
    ids=np.array([[0,*[VOCAB[p] for p in phones],0]],np.int64)
    samples,durations=model(gpu).run(None,{'input_ids':ids,'style':style(name)[len(phones)],
                                         'speed':np.array([1.],np.float32)})
    samples=samples.ravel()
    elapsed=np.cumsum(durations.ravel(),dtype=float)
    elapsed*=len(samples)/24000/elapsed[-1]
    indices=[m.start() for m in re.finditer(r'\S+',phones)]
    if len(indices)!=len(words):
        weights=[max(1,len(phonemes(w,british).split())) for w in words]
        if sum(weights)==len(indices):
            indices=[indices[sum(weights[:i])] for i in range(len(words))]
        else:
            # Contractions, punctuation and numbers can alter the word count.
            weights=[max(1,len(phonemes(w,british))) for w in words]
            indices=[int(len(phones)*sum(weights[:i])/sum(weights)) for i in range(len(words))]
    marks=[float(elapsed[i]) for i in indices]
    marks[0]=0.
    return (np.clip(samples,-1,1)*32767).astype('<i2'),marks
