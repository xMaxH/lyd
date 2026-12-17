'use strict'
const $ = s => document.querySelector(s)
const text = $('#text'), voice = $('#voice'), main = $('main'), seek = $('#seek')
const sections = $('#sections'), editor = $('#editor'), file = $('#file')
const sessionKey=location.hash.slice(1) || sessionStorage.getItem('lyd-session')
if(location.hash){
  sessionStorage.setItem('lyd-session',sessionKey)
  history.replaceState(null,'','/')
}
const settings = localStorage
const devices=$('#devices'), device=$('#device')
device.value=settings.device || 'auto'
if(!device.value) device.value='auto'
function reportDevice(info,actual){
  const tag=info.active.toUpperCase()
  $('#deviceTag').textContent=tag
  const detail=(actual?'Using ':'Selected ')+info.label+(info.reason?' · '+info.reason:'')
  $('#processor').title='Speech settings · '+detail
  $('#deviceStatus').textContent=detail
}
let deviceRequest=0
async function refreshDevice(){
  const id=++deviceRequest
  const data=await api('device',JSON.stringify({voice:voice.value,device:device.value})).catch(()=>null)
  if(data && id===deviceRequest) reportDevice(data,false)
}
$('#processor').onclick=()=>devices.showModal()
$('#done').onclick=()=>devices.close()
device.onchange=()=>{
  settings.device=device.value
  cache.clear()
  refreshDevice()
  if(lines.length && !finished) jump(line,word,playing)
}

const sample = [
  ['English', 'Welcome to Lyd. Press play to listen, and follow the highlighted passage as you read.\n\nOpen a PDF, EPUB or TXT file, or drop it anywhere in this window. You can also paste a passage from your clipboard.\n\nClick a word to start there. Use the up and down arrows to adjust the speed, and the left and right arrows to skip between sentences. Press the space bar to pause.'],
  ['Norsk', 'Velkommen til Lyd. Trykk på avspillingsknappen og følg den markerte teksten mens du leser.\n\nÅpne en bok eller et dokument, eller lim inn en tekst fra utklippstavlen.\n\nKlikk på et ord for å starte der. Bruk piltastene opp og ned for å endre hastigheten. Trykk på mellomromstasten for å ta en pause.']
]
for(const [i,code] of 'KNN KSV MMN KON MNN MSV MON MNV KMN KNV'.split(' ').entries())
  $('optgroup:last-child').append(new Option('Norsk · '+code,'nvcc:'+i))

async function api(route,body='',signal) {
  const r=await fetch('/'+route,{method:'POST',headers:{'X-Lyd':sessionKey},body,signal})
  if(r.ok && route==='pdf-image') return r.blob()
  const result=await r.json()
  if(!r.ok) throw Error(result)
  return result
}
let timer
function notice(message='',sticky=false){
  clearTimeout(timer)
  $('#status').hidden=!message
  $('#status').textContent=message
  if(!sticky && message) timer=setTimeout(()=>notice(),4200)
}
window.addEventListener('pagehide',()=>fetch('/close',{method:'POST',keepalive:true,headers:{'X-Lyd':sessionKey}}))
setInterval(()=>api('ping').catch(()=>notice('Lyd stopped. Reopen the app to continue.',true)),15000)

let finished=false, doc, readingTime, page=0, lines=[], line=0, word=0, playing=false, audio=null, epoch=0, request=0
let size=Number(settings.size)||25, speed=Number(settings.speed)||1.2
const cache=new Map()
const clamp=(n,lo,hi)=>Math.min(hi,Math.max(lo,n))
function speedTo(n){
  speed=clamp(Math.round(n*10)/10,.5,4)
  settings.speed=speed
  $('#rate').textContent=speed.toFixed(1)+'×'
  if(audio) audio.playbackRate=speed
  if(readingTime) updateRemaining()
}
function font(n){
  size=clamp(n,16,44)
  settings.size=size
  text.style.setProperty('--size',size+'px')
}
const readingWidth=$('#readingWidth')
function setReadingWidth(value){
  const width=clamp(Number(value)||760,360,1800)
  readingWidth.value=width
  settings.readingWidth=width
  $('#widthValue').textContent=width+' px'
  document.documentElement.style.setProperty('--reading-width',width+'px')
}
readingWidth.oninput=()=>setReadingWidth(readingWidth.value)
setReadingWidth(settings.readingWidth)
font(size)
speedTo(speed)
document.documentElement.classList.toggle('light',settings.light==='true')
$('#theme').onclick=()=>settings.light=document.documentElement.classList.toggle('light')
$('#minus').onclick=()=>font(size-2)
$('#plus').onclick=()=>font(size+2)
$('#faster').onclick=()=>speedTo(speed+.1)
$('#slower').onclick=()=>speedTo(speed-.1)
$('#rate').onclick=()=>speedTo(1)

function language(body){
  const words=body.toLowerCase().match(/[a-zæøå]+/g)||[]
  let score=0
  for(const w of words){
    if(/^(og|ikke|er|av|det|på|en|til|som|med|å|forfatter|den|et|har|jeg|de|fra|du|kan|norsk|vi|eller)$|[æøå]/.test(w)) score++
    if(/^(the|this|and|is|are|you|it|of|to|with|that|from|not|was|as|they|for|or|your|an|in)$/.test(w)) score--
  }
  return score>0?'no':'en'
}
function choose(lang){
  voice.value=settings['preferred-'+lang] || (lang==='no'?'vox':'kokoro:af_heart')
}
function selectedLanguage(){
  return voice.value.startsWith('kokoro:') || ['lessac','ryan'].includes(voice.value)?'en':'no'
}
function state(){
  return JSON.parse(settings.getItem('doc:'+doc.key)||'{}')
}
function save(){
  if(doc?.key && lines.length)
    settings.setItem('doc:'+doc.key,JSON.stringify({page,line,word,updated:true,voice:voice.value}))
}
function progress(){
  if(!lines.length || finished) return
  const total=+seek.max+1, index=lines[line].start+word
  seek.value=index
  $('#percent').textContent=Math.floor(100*index/total)+'%'
  updateRemaining()
}
function updateRemaining(){
  if(!readingTime || readingTime.index!==page) return
  const time=readingTime.estimate(voice.value,lines[line]?.start || 0,lines.length?word:0,audio?.currentTime,speed)
  const remaining=$('#remaining'),duration=$('#duration')
  if(time.totalApprox && time.total===0){
    remaining.textContent='Estimating…'
    duration.textContent=''
    return
  }
  const left=finished?'Finished':ReadingTime.format(time.left,time.leftApprox)+' left'
  const total=ReadingTime.format(time.total,time.totalApprox)+' total'
  if(remaining.textContent!==left) remaining.textContent=left
  if(duration.textContent!==total) duration.textContent=total
}
const viewer=new PdfViewer()
function mark(follow=true){
  const row=lines[line]
  if(!row) return
  progress()
  save()
  if(doc.kind==='pdf') return viewer.mark(row,word,follow)
  text.querySelector('.active')?.classList.remove('active')
  text.querySelector('.current')?.classList.remove('current')
  row.el.classList.add('active')
  const el=row.el.children[word]
  el.classList.add('current')
  if(!follow) return
  const y=el.getBoundingClientRect().top-main.getBoundingClientRect().top
  if(y<12 || y>main.clientHeight*.63)
    main.scrollBy({top:y-main.clientHeight*.32,behavior:'smooth'})
}
function playIcon(){
  $('#glyph').setAttribute('d',playing?'M5 5h4v14H5ZM15 5h4v14h-4Z':'M6 4v16l14-8Z')
  $('#play').setAttribute('aria-label',playing?'Pause':'Play')
}
function stop(){
  finished=false
  ++epoch
  playing=false
  playIcon()
  if(audio){
    audio.pause()
    URL.revokeObjectURL(audio.src)
    audio=null
  }
  notice()
}
// Both text and PDF playback must use the exact tokens indexed by the audio marks.
function* passages(tokens){
  const parts=new Intl.Segmenter(selectedLanguage()==='no'?'nb':'en',{granularity:'sentence'})
  let start=0,offset=0
  for(const {index,segment} of parts.segment(tokens.join(' '))){
    const end=index+segment.length
    while(offset<end && start<tokens.length){
      let i=start
      const begin=offset
      while(offset<end && offset-begin<240 && i-start<45 && i<tokens.length){
        const w=tokens[i++]
        offset+=w.length+1
        if(offset-begin>135 && /[,;:]$/.test(w)) break
      }
      const words=tokens.slice(start,i)
      if(/[\p{N}\p{L}]/u.test(words.join(''))) yield {words,start}
      start=i
    }
  }
}
function split(body){
  const result=[]
  let count=0
  for(const paragraph of body.split(/\n+/)){
    const p=document.createElement('p')
    for(const {words} of passages(paragraph.match(/\S{1,350}/gu)||[])){
      const el=document.createElement('span'),i=result.length
      words.forEach((w,j)=>{
        const b=document.createElement('b')
        b.textContent=w
        b.onclick=()=>jump(i,j,true)
        if(j) el.append(' ')
        el.append(b)
      })
      result.push({words,el,start:count})
      count+=words.length
      p.append(el,' ')
    }
    text.append(p)
  }
  return result
}
function paginate(d){
  // Limit DOM size for whole novels supplied as plain text or a single chapter.
  if(d.kind==='pdf') return
  d.sections=d.sections.flatMap(([name,s])=>{
    if(s.length<22000) return [[name,s]]
    const out=[]
    while(s.length){
      let end=s.length
      if(end>18000){
        end=s.lastIndexOf('\n',18000)
        if(end<9000) end=s.lastIndexOf(' ',18000)
        if(end<9000) end=18000
      }
      out.push([name+' · '+(out.length+1),s.slice(0,end)])
      s=s.slice(end).trimStart()
    }
    return out
  })
}
async function show(i,resume=false,pos={}){
  stop()
  const id=epoch
  page=i
  sections.value=i
  lines=[]
  text.replaceChildren()
  seek.value=0
  $('#percent').textContent='0%'
  $('#count').textContent=''
  const section=doc.sections[i]
  if(doc.kind==='pdf'){
    playing=resume
    playIcon()
    try{
      const rows=await viewer.select(i,pos)
      if(id!==epoch) return
      lines=rows
      resume=playing
    }catch(e){
      if(id===epoch){ stop(); notice(e.message) }
      return
    }
  }else{
    main.scrollTo(0,0)
    if(!doc.key) choose(i?'no':'en')
    const heading=document.createElement('h1')
    heading.textContent=doc.key?section[0]:(i?'Les og lytt':'Read along')
    if(!doc.key || doc.kind!=='epub') text.append(heading)
    lines=split(section[1])
  }
  refreshDevice()
  const count=lines.reduce((n,row)=>n+row.words.length,0)
  readingTime.select(i,count,doc.kind==='pdf' && viewer.active.scanned)
  seek.max=Math.max(0,count-1)
  $('#count').textContent=(doc.kind==='pdf'?'of '+doc.sections.length+' · ':'')+count.toLocaleString()+' words'
  if(!lines.length){
    updateRemaining()
    if(i+1<doc.sections.length && resume) return setTimeout(()=>{if(epoch===id) show(i+1,resume)},50)
    playing=false
    playIcon()
    notice('No readable text on this page.')
    return
  }
  line=clamp(pos.line||0,0,lines.length-1)
  word=clamp(pos.word||0,0,lines[line].words.length-1)
  mark(!pos.keepView)
  if(resume) play()
  else if(doc.key){
    // Prepare the first passage while the reader reviews the page.
    setTimeout(()=>{
      if(id===epoch && !playing && lines[line]) synth(line).catch(()=>{})
    },650)
  }
}
function install(d,name){
  stop()
  cache.clear()
  doc=d
  paginate(d)
  readingTime=new ReadingTime(d)
  $('#remaining').textContent=''
  $('#duration').textContent=''
  const scope=d.key && d.sections.length>1 ? (d.kind==='pdf'?'page':'section') : ''
  $('#percent').dataset.scope=scope?' of '+scope:''
  seek.title=scope?'Reading position in this '+scope:'Reading position'
  seek.setAttribute('aria-label',seek.title)
  viewer.mount(d)
  const pos=state()
  $('#title').textContent=name||d.name||'Reading room'
  sections.replaceChildren(...doc.sections.map(([label],i)=>new Option(label,i)))
  choose(language(d.sections.slice(0,12).map(s=>s[1].slice(0,2000)).join(' ')))
  if(pos.voice && pos.updated && [...voice.options].some(o=>o.value===pos.voice)) voice.value=pos.voice
  show(clamp(pos.page||0,0,doc.sections.length-1),false,pos)
}
async function openDoc(data,name,kind){
  const id=++request
  stop()
  notice('Opening document…',true)
  try{
    const d=await api(kind,data)
    if(id===request) install(d||{sections:sample},name)
  }catch(e){if(id===request) notice(e.message)}
}
function synth(i){
  const passage=lines[i], voiceId=voice.value
  const body=JSON.stringify({text:passage.words.join(' '),voice:voiceId,device:device.value})
  if(!cache.has(body)){
    if(cache.size>5) cache.delete(cache.keys().next().value)
    const task=api('speech',body)
    cache.set(body,task)
    task.catch(()=>cache.delete(body))
  }
  return cache.get(body).then(data=>{
    if(data?.duration>0 && lines[i]===passage){
      readingTime.record(voiceId,passage,data)
      updateRemaining()
    }
    return data
  })
}
async function play(){
  if(!lines.length) return
  playing=true
  playIcon()
  const id=++epoch
  try{
    if(!audio){
      const pending=setTimeout(()=>{if(id===epoch) notice('Preparing voice…',true)},350)
      const data=await synth(line).finally(()=>clearTimeout(pending))
      if(id!==epoch) return
      notice()
      if(!data) return move(1,true)
      if(data.device){ ++deviceRequest; reportDevice(data.device,true) }
      const bytes=Uint8Array.from(atob(data.audio),c=>c.charCodeAt(0))
      audio=new Audio(URL.createObjectURL(new Blob([bytes],{type:'audio/wav'})))
      audio.marks=data.marks
      audio.currentTime=data.marks[word]
    }
    const a=audio
    a.playbackRate=speed
    a.preservesPitch=true
    a.onended=()=>{if(id===epoch) move(1,true)}
    const sync=()=>{
      if(id!==epoch || !playing) return
      const w=a.marks.findLastIndex(m=>m<=a.currentTime)
      if(w>=0 && word!==w){ word=w; mark() }
    }
    a.ontimeupdate=()=>{sync();updateRemaining()}
    await a.play()
    if(id!==epoch) return
    if(lines[line+1]) synth(line+1).catch(()=>{})
    function tick(){
      if(id!==epoch || !playing) return
      sync()
      requestAnimationFrame(tick)
    }
    tick()
  }catch(e){
    if(id===epoch){stop();notice(e.message)}
  }
}
function toggle(){
  if(finished) return show(doc.key?0:page,true)
  if(doc.kind==='pdf' && viewer.loading){
    playing=!playing
    return playIcon()
  }
  if(!playing && doc.kind==='pdf' && !lines.length && viewer.empty && doc.sections[page+1])
    return show(page+1,true)
  if(!playing) return play()
  if(!audio) return stop()
  playing=false
  epoch++
  audio.pause()
  playIcon()
}
function jump(i,j=0,resume=false){
  stop()
  line=i
  word=j
  mark()
  if(resume) play()
}
function move(dir,auto=false){
  if(!lines.length){ if(doc?.sections[page+dir]) show(page+dir); return }
  if(lines[line+dir]) return jump(line+dir,0,playing)
  if(doc.key && doc.sections[page+dir])
    return show(page+dir,playing,dir<0?{line:Number.MAX_SAFE_INTEGER}:{auto})
  if(dir<0) return jump(0,0,playing)
  if(auto){
    stop()
    seek.value=seek.max
    $('#percent').textContent='100%'
    if(doc.key) settings.removeItem('doc:'+doc.key)
    finished=true
    updateRemaining()
  }
}
$('#scan').onclick=()=>show(page,playing,{scan:true,keepView:true})
$('#play').onclick=toggle
$('#next').onclick=()=>move(1)
$('#prev').onclick=()=>move(-1)
seek.oninput=()=>{
  const i=lines.findLastIndex(row=>row.start<=+seek.value)
  if(i>=0) jump(i,seek.value-lines[i].start,playing)
}
sections.onchange=()=>{show(+sections.value,playing);sections.blur()}
voice.onchange=()=>{
  const lang=selectedLanguage()
  settings['preferred-'+lang]=voice.value
  voice.blur()
  refreshDevice()
  if(!doc.key && page!==Number(lang==='no')) show(1-page,playing)
  else if(lines.length) jump(line,word,playing)
}
function readFile(f){
  if(!f) return
  const type=f.name.split('.').pop().toLowerCase()
  if(!['pdf','txt','epub'].includes(type)) return notice('Choose a PDF, EPUB or TXT file.')
  if(f.size>160*1024*1024) return notice('Choose a file under 160 MB.')
  openDoc(f,f.name,type)
}
$('#open').onclick=()=>file.click()
file.onchange=()=>{readFile(file.files[0]);file.value=''}
window.ondragover=e=>e.preventDefault()
window.ondrop=e=>{e.preventDefault();readFile(e.dataTransfer.files[0])}
$('#paste').onclick=()=>{if(playing)toggle(); editor.showModal(); $('textarea').focus()}
$('#cancel').onclick=()=>editor.close()
$('#load').onclick=()=>{
  const s=$('textarea').value.trim()
  if(!s) return
  editor.close()
  openDoc(s,'Pasted text','txt')
  $('textarea').value=''
}
window.onpaste=e=>{
  if(e.target.id==='pdfZoomInput') return
  if(!devices.open && !previews.open && !editor.open && e.clipboardData.getData('text/plain')){
    e.preventDefault()
    openDoc(e.clipboardData.getData('text/plain'),'Pasted text','txt')
  }
}
window.onkeydown=e=>{
  if(devices.open || previews.open || editor.open || ['SELECT','INPUT'].includes(e.target.tagName) || e.altKey) return
  if(e.ctrlKey || e.metaKey){
    if(e.key==='o'){e.preventDefault();file.click()}
    return
  }
  const actions={' ':()=>$('#play').click(),ArrowUp:()=>speedTo(speed+.1),
    ArrowDown:()=>speedTo(speed-.1),ArrowLeft:()=>move(-1),ArrowRight:()=>move(1)}
  if(Object.hasOwn(actions,e.key)){e.preventDefault();actions[e.key]()}
}
playIcon()
api('ping').then(()=>openDoc('','','initial'))

const previews=$('#previews')
let clip
function silence(){
  if(clip){
    clip.pause()
    clip.currentTime=0
    clip=null
  }
}
$('#compare').onclick=()=>{
  if(playing) toggle()
  previews.showModal()
}
$('#dismiss').onclick=()=>previews.close()
previews.onclose=silence
for(const [title,ids] of [['Norsk',['vox','talesyntese']],
   ['English',['af_heart','am_michael','bf_emma','bm_george','af_bella','am_fenrir']]]){
  const heading=document.createElement('h3')
  heading.textContent=title
  $('#clips').append(heading)
  for(const id of ids){
    const val=id.includes('_')?'kokoro:'+id:id
    const option=[...voice.options].find(o=>o.value===val)
    const player=new Audio('/samples/'+id+'.wav')
    player.controls=true
    player.preload='none'
    player.onplay=()=>{if(clip!==player) silence();clip=player}
    const use=document.createElement('button')
    use.textContent=option.text
    use.title='Use this voice'
    use.onclick=()=>{
      silence()
      previews.close()
      voice.value=val
      voice.onchange()
    }
    $('#clips').append(player,use)
  }
}
