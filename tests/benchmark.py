"""Run from Lyd with .runtime/bin/python -m tests.benchmark."""
import base64
import io
import statistics
import time
import wave
import speech
import english

def benchmark(mode,voice,text):
    times=[]
    for i in range(4):
        start=time.perf_counter()
        data=speech.render(text,voice,mode)
        times.append(time.perf_counter()-start)
        with wave.open(io.BytesIO(base64.b64decode(data['audio']))) as wav:
            duration=wav.getnframes()/wav.getframerate()
        marks=data['marks']
        assert len(marks)==len(text.split()) and marks[0]==0 and marks[-1]<duration
        assert all(a<=b for a,b in zip(marks,marks[1:]))
        assert data['device']['active']==mode,data['device']
    session=english.model(mode=='gpu') if voice.startswith('kokoro') else speech.load(voice,mode=='gpu').session
    print(voice,session.get_providers(),f'cold={times[0]:.3f}s warm median={statistics.median(times[1:]):.3f}s audio={duration:.2f}s',flush=True)

if __name__=='__main__':
    import sys
    print(speech.accel.detect(),flush=True)
    for mode in sys.argv[1:] or ('cpu','gpu'):
        benchmark(mode,'vox','Før byen våkner, går jeg en tur langs elva og hører på fuglene.')
        benchmark(mode,'kokoro:af_heart','Before the city wakes up, I walk along the river and listen to the birds.')
