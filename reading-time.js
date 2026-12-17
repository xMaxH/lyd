'use strict'

// Retain speech timings independently of the PDF pages mounted in the viewer.
// No audio, page images or DOM elements are kept here.
class ReadingTime {
  constructor(doc){
    this.sample=!doc.key
    this.sections=doc.sections.map(([,text])=>({
      words:doc.kind==='pdf' && !text.trim() ? null : (text.match(/\S{1,350}/gu)?.length || 0),
      scanned:false,voices:new Map()
    }))
  }

  select(index,wordCount,scanned=false){
    this.index=index
    const section=this.sections[index]
    if(section.words!==wordCount || section.scanned!==scanned) section.voices.clear()
    section.words=wordCount
    section.scanned=scanned
    this.summary=null
  }

  record(voice,row,{duration,marks}){
    const {voices}=this.sections[this.index]
    if(!voices.has(voice)) voices.set(voice,{seconds:0,words:0,passages:new Map()})
    const stats=voices.get(voice)
    const old=stats.passages.get(row.start)
    stats.seconds+=duration-(old?.duration || 0)
    stats.words+=row.words.length-(old?.count || 0)
    stats.passages.set(row.start,{duration,marks,count:row.words.length})
    this.summary=null
  }

  // Recalculate only when the selected section, voice or measured audio changes.
  summarize(voice){
    let words=0,seconds=0,measured=0,unread=0,scanned=0,scanWords=0
    let later=0,laterSeconds=0,laterMeasured=0,laterUnread=0
    for(const [i,section] of this.sections.entries()){
      if(this.sample && i!==this.index) continue
      const stats=section.voices.get(voice)
      if(section.words===null){
        unread++
        if(i>this.index) laterUnread++
        continue
      }
      if(section.scanned && section.words){
        scanned++
        scanWords+=section.words
      }
      words+=section.words
      seconds+=stats?.seconds || 0
      measured+=stats?.words || 0
      if(i>this.index){
        later+=section.words
        laterSeconds+=stats?.seconds || 0
        laterMeasured+=stats?.words || 0
      }
    }
    // Estimate image-only pages without running OCR on the entire book up front.
    const average=scanned ? scanWords/scanned : words/Math.max(1,this.sections.length-unread)
    const unknown=words+unread*average-measured
    const laterUnknown=later+laterUnread*average-laterMeasured
    // A short heading is a poor sample of a voice's usual speed.
    const prior=Math.max(0,30-measured)
    const pace=(seconds+prior*60/165)/(measured+prior)
    return {voice,pace,total:seconds+unknown*pace,approx:unknown>0 || unread>0,
      later:laterSeconds+laterUnknown*pace,laterApprox:laterUnknown>0 || laterUnread>0}
  }

  estimate(voice,start,word,position,speed){
    if(this.summary?.voice!==voice) this.summary=this.summarize(voice)
    const s=this.summary
    const section=this.sections[this.index]
    const timings=section.voices.get(voice)?.passages
    let left=s.later,unknown=section.words-start
    if(timings){
      for(const [offset,timing] of timings){
        if(offset<start) continue
        const elapsed=offset===start ? (position ?? timing.marks[word] ?? 0) : 0
        left+=Math.max(0,timing.duration-elapsed)
        unknown-=timing.count
      }
    }
    if(!timings?.has(start)) unknown-=word
    left+=unknown*s.pace
    return {total:s.total/speed,left:left/speed,totalApprox:s.approx,leftApprox:s.laterApprox || unknown>0}
  }

  static format(seconds,approx){
    const n=Math.ceil(Math.max(0,seconds))
    const pad=value=>String(value).padStart(2,'0')
    const minutes=Math.floor(n/60)
    const time=minutes>=60 ? Math.floor(minutes/60)+':'+pad(minutes%60) : String(minutes)
    return (approx?'≈ ':'')+time+':'+pad(n%60)
  }
}

if(typeof module!=='undefined') module.exports=ReadingTime
