import base64
import io
import threading
import wave
from functools import lru_cache

import sys
import accelerator as accel
from piper_tts import PiperVoice, SynthesisConfig

lock = threading.Lock()
models = {'vox':'nb_NO-vox','lessac':'en_US-lessac', 'ryan':'en_US-ryan', 'talesyntese':'no_NO-talesyntese', 'nvcc':'no_NO-nvcc'}


@lru_cache(maxsize=1)
def load(name,gpu=False):
    engine=PiperVoice.load(f'voices/{models[name]}-medium.onnx', include_alignments=True,use_cuda=gpu)
    accel.check(engine.session,gpu)
    return engine


def boundaries(engine, words, chunks):
    # Measure each spoken word in samples, including pauses before the next word.
    marks=[]
    offset=0
    for c in chunks:
        start=True
        cursor=offset
        for a in c.phoneme_alignments or ():
            if a.phoneme==' ':
                start=True
            elif start and a.phoneme not in '^_$.,;!?':
                marks.append(cursor)
                start=False
            cursor+=a.num_samples
        offset+=len(c.audio_float_array)
    if len(marks)!=len(words):
        # A token such as 2026 may expand to several spoken words.
        weights=[sum(len(''.join(p).split()) for p in engine.phonemize(w)) for w in words]
        if sum(weights)==len(marks) and marks:
            marks=[marks[min(len(marks)-1,sum(weights[:i]))] for i in range(len(words))]
        else:
            weights=[len(w)+2 for w in words]
            total=sum(weights)
            marks=[(marks[min(len(marks)-1,round(len(marks)*sum(weights[:i])/total))]
                    if len(marks)>=len(words) else offset*sum(weights[:i])/total)
                   for i in range(len(words))]
    marks[0]=0
    return [round(float(m)/chunks[0].sample_rate,4) for m in marks]


failures={}


def device_info(voice,device='auto'):
    if device not in ('auto','cpu','gpu'):
        raise ValueError('Invalid processing device')
    name=voice.partition(':')[0]
    if name not in models and name!='kokoro':
        raise ValueError('Unknown voice')
    if device=='cpu':
        return dict(active='cpu',label='CPU',reason='')
    label,reason=accel.detect()
    if name in failures:
        reason=failures[name]
    if name=='kokoro' and not (accel.ROOT/'voices/kokoro-fp32.onnx').is_file():
        reason='Kokoro GPU model missing.'
    if reason:
        return dict(active='cpu',label='CPU',reason=reason)
    return dict(active='gpu',label=label,reason='')


def render(text,voice,device='auto'):
    if not text.strip() or len(text)>1200:
        raise ValueError('Invalid sentence length.')
    name=voice.partition(':')[0]
    with lock:
        info=device_info(voice,device)
        gpu=info['active']=='gpu'
        try:
            result=_render(text,voice,gpu)
        except Exception as exc:
            if not gpu:
                raise
            print('CUDA synthesis failed:',type(exc).__name__,file=sys.stderr)
            result=_render(text,voice,False)
            failures[name]='GPU synthesis failed. Reopen Lyd to retry.'
            info=device_info(voice,device)
        if result:
            result['device']=info
        return result


def _render(text,voice,gpu):
    name,_,speaker=voice.partition(':')
    if name=='kokoro':
        import english
        samples,marks=english.synthesize(text,speaker,gpu)
        return pack(samples.tobytes(),24000,marks)
    engine=load(name,gpu)
    cfg=(SynthesisConfig(length_scale=1.2,noise_scale=0.61,noise_w_scale=0.54) if name=='vox' else
         SynthesisConfig(speaker_id=int(speaker or 0),noise_scale=0.5,noise_w_scale=0.33))
    chunks=list(engine.synthesize(text.replace('[[','((').replace(']]','))'),cfg,include_alignments=True))
    if not chunks:
        return None
    starts=boundaries(engine,text.split(),chunks)
    return pack(b''.join(c.audio_int16_bytes for c in chunks),chunks[0].sample_rate,starts)


def pack(pcm,rate,starts):
    buf=io.BytesIO()
    with wave.open(buf,'wb') as wav:
        wav.setparams((1,2,rate,0,'NONE',''))
        wav.writeframes(pcm)
    return dict(audio=base64.b64encode(buf.getvalue()).decode(),marks=starts,duration=len(pcm)/2/rate)
