'use strict'

// The image and word rectangles share PDFium's page transform. Only pages
// around the viewport and the page being spoken need an image or text layer.
class PdfViewer {
  constructor(){
    this.root=$('#pdfViewer')
    this.layout=$('#pdfLayout')
    this.zoom=$('#pdfZoom')
    this.zoomInput=$('#pdfZoomInput')
    this.levels=Array.from(this.zoom.options,o=>parseFloat(o.value)).filter(Number.isFinite)
    this.follow=$('#pdfFollow')
    this.layout.value=settings.pdfLayout || 'continuous'
    this.setZoom(settings.pdfZoom || 'width')
    this.follow.checked=settings.pdfFollow!=='false'
    this.layout.onchange=()=>{
      settings.pdfLayout=this.layout.value
      this.resize()
      this.reveal(true)
      this.layout.blur()
    }
    this.zoom.onchange=()=>{
      this.setZoom(this.zoom.value)
      this.zoom.blur()
    }
    this.zoomInput.onfocus=()=>this.zoomInput.select()
    this.zoomInput.onkeydown=e=>{
      if(e.key==='Escape') this.zoomInput.value=this.zoomLabel
      if(e.key==='Enter' || e.key==='Escape'){
        e.preventDefault()
        this.zoomInput.blur()
      }
    }
    this.zoomInput.onblur=()=>{
      const value=this.zoomInput.value.trim()
      if(value && value!==this.zoomLabel) this.setZoom(value)
      this.zoomInput.value=this.zoomLabel
    }
    this.follow.onchange=()=>{
      settings.pdfFollow=this.follow.checked
      if(this.follow.checked) this.reveal(true)
      this.follow.blur()
    }
    $('#pageBack').onclick=()=>show(page-1,playing)
    $('#pageForward').onclick=()=>show(page+1,playing)
    $('#zoomOut').onclick=()=>this.step(-1)
    $('#zoomIn').onclick=()=>this.step(1)
    this.observer=new IntersectionObserver(entries=>{
      for(const {target,isIntersecting} of entries){
        if(!target.isConnected) continue
        target.near=isIntersecting
        if(isIntersecting) this.queue.add(target)
        else this.release(target)
      }
      this.loadNearby()
    },{root:main,rootMargin:'350px 0px'})
    this.queue=new Set()
    this.busy=0
    new ResizeObserver(()=>{
      if(!this.active) return
      this.resize()
      if(this.follow.checked && this.current) this.reveal(true)
    }).observe(main)
    main.addEventListener('scrollend',()=>{
      if(!this.active || playing || this.loading || !this.follow.checked || this.layout.value==='single') return
      const view=main.getBoundingClientRect(),current=this.active.getBoundingClientRect()
      if(current.bottom>view.top && current.top<view.bottom && current.right>0 && current.left<view.right) return
      // While paused, browsing to a different page also moves the Play target.
      const target=document.elementsFromPoint(view.width*.4,view.top+view.height*.35)
        .map(el=>el.closest('.pdf-sheet')).find(Boolean)
      if(target && target!==this.active) show(target.index,false,{keepView:true})
    })
  }

  mount(d){
    this.observer.disconnect()
    this.queue.clear()
    this.active=null
    this.current=null
    for(const sheet of this.root.children) this.release(sheet)
    this.root.replaceChildren()
    const pdf=d.kind==='pdf'
    document.body.classList.toggle('pdf-mode',pdf)
    for(const id of ['#pageBack','#pageForward','#pdfControls','#scan','#pdfViewer']) $(id).hidden=!pdf
    for(const id of ['#minus','#plus','#widthControl','#text']) $(id).hidden=pdf
    if(!pdf) return
    const pages=document.createDocumentFragment()
    d.sections.forEach(([label,,width,height],index)=>{
      const sheet=document.createElement('div')
      sheet.className='pdf-sheet'
      sheet.index=index
      sheet.key=d.key
      sheet.setAttribute('role','group')
      sheet.setAttribute('aria-label',label)
      sheet.style.aspectRatio=width+'/'+height
      sheet.style.setProperty('--natural',width*4/3+'px')
      sheet.ratio=width/height
      sheet.style.setProperty('--ratio',sheet.ratio)
      pages.append(sheet)
      this.observer.observe(sheet)
    })
    this.root.append(pages)
    this.resize()
  }

  setZoom(value){
    if(value!=='width' && value!=='page'){
      const match=value.match(/^(\d+(?:[.,]\d+)?)\s*%?$/)
      const percent=match && Number(match[1].replace(',','.'))
      if(!match || percent<this.levels[0] || percent>this.levels.at(-1)){
        if(this.zoomLabel) return notice('Enter a zoom between 10% and 800%.')
        value='width'
      }else value=Math.round(percent*100)/100+'%'
    }
    this.zoomValue=value
    this.zoom.value=value
    this.zoomLabel=this.zoom.selectedOptions[0]?.text || value
    this.zoomInput.value=this.zoomLabel
    settings.pdfZoom=value
    if(this.active){
      this.resize()
      this.reveal(true)
    }
  }

  resize(){
    const spread=this.layout.value==='spread'
    const root=this.root
    root.dataset.layout=this.layout.value
    root.dataset.zoom=this.zoomValue
    root.style.setProperty('--slot',Math.max(1,(main.clientWidth-32-(spread?16:0))/(spread?2:1))+'px')
    root.style.setProperty('--height',Math.max(1,main.clientHeight-34)+'px')
    const percent=parseFloat(this.zoomValue)
    root.style.setProperty('--scale',percent/100 || 1)
    $('#zoomOut').disabled=percent===this.levels[0]
    $('#zoomIn').disabled=percent===this.levels.at(-1)
  }

  step(dir){
    const points=doc.sections[page][2]
    const percent=parseFloat(this.zoomValue) || this.active.getBoundingClientRect().width*75/points
    const next=dir>0?this.levels.find(n=>n>percent):this.levels.findLast(n=>n<percent)
    this.setZoom((next ?? (dir>0?this.levels.at(-1):this.levels[0]))+'%')
  }

  release(sheet){
    this.queue.delete(sheet)
    if(sheet===this.active) return
    sheet.controller?.abort()
    sheet.controller=null
    if(sheet.url) URL.revokeObjectURL(sheet.url)
    sheet.url=sheet.rows=sheet.ready=null
    sheet.scanned=false
    sheet.replaceChildren()
  }

  loadNearby(){
    while(this.queue.size && this.busy<2){
      const sheet=this.queue.values().next().value
      this.queue.delete(sheet)
      if(sheet===this.active || sheet.controller) continue
      this.busy++
      this.load(sheet).catch(()=>{}).finally(()=>{
        this.busy--
        this.loadNearby()
      })
    }
  }

  load(sheet){
    if(sheet.controller) return sheet.ready
    const controller=sheet.controller=new AbortController()
    const body=JSON.stringify([sheet.key,sheet.index+1])
    const img=new Image()
    img.alt=''
    img.draggable=false
    sheet.append(img)
    const image=api('pdf-image',body,controller.signal).then(blob=>{
      if(controller.signal.aborted) return
      img.src=sheet.url=URL.createObjectURL(blob)
      return img.decode()
    })
    const entries=api('pdf-words',body,controller.signal)
    sheet.ready=Promise.all([entries,image]).then(([words])=>{
      if(!controller.signal.aborted) this.buildLayer(sheet,words)
    }).catch(e=>{
      if(controller.signal.aborted) return
      if(!img.naturalWidth) img.alt='Could not display page '+(sheet.index+1)
      throw e
    })
    return sheet.ready
  }

  // Join adjacent words on a printed line, keeping column gaps and line breaks clear.
  highlightLines(el,boxes,ratio){
    const bands=[]
    for(const [x,y,w,h] of boxes){
      const last=bands.at(-1)
      const overlap=last && Math.min(last.bottom,y+h)-Math.max(last.top,y)
      if(last && overlap>=Math.min(h,last.bottom-last.top)*.45 &&
          x>=last.left && (x-last.right)*ratio<=Math.max(h,last.bottom-last.top)){
        last.right=Math.max(last.right,x+w)
        last.top=Math.min(last.top,y)
        last.bottom=Math.max(last.bottom,y+h)
      }else bands.push({left:x,top:y,right:x+w,bottom:y+h})
    }
    for(const {left,top,right,bottom} of bands){
      const band=document.createElement('i')
      band.className='pdf-highlight'
      const height=bottom-top
      const pad=Math.min(.55,height*.23/ratio)
      band.style.left=(left-pad)+'%'
      band.style.top=(top-height*.24)+'%'
      band.style.width=(right-left+2*pad)+'%'
      band.style.height=(height*1.48)+'%'
      el.append(band)
    }
  }

  buildLayer(sheet,entries){
    const layer=document.createElement('div')
    layer.className='pdf-layer'
    const rows=[]
    let count=0
    for(const {words,start} of passages(entries.map(entry=>entry[0]))){
      const el=document.createElement('span'),i=rows.length
      this.highlightLines(el,entries.slice(start,start+words.length).flatMap(entry=>entry[1]),sheet.ratio)
      const targets=words.map((word,j)=>entries[start+j][1].map(([x,y,w,h],part)=>{
        const b=document.createElement('b')
        if(!part) b.textContent=word
        b.style.cssText='left:'+x+'%;top:'+y+'%;width:'+w+'%;height:'+h+'%'
        b.onclick=()=>{
          if(sheet===this.active && !this.loading) jump(i,j,true)
          else show(sheet.index,true,{line:i,word:j,keepView:true})
        }
        el.append(b)
        return b
      }))
      rows.push({words,el,targets,start:count})
      count+=words.length
      layer.append(el)
    }
    sheet.rows=rows
    sheet.querySelector('.pdf-layer')?.remove()
    sheet.append(layer)
  }

  async select(i,pos){
    const previous=this.active
    previous?.classList.remove('selected')
    previous?.querySelector('.active')?.classList.remove('active')
    for(const b of this.current || []) b.classList.remove('current')
    this.current=null
    const sheet=this.active=this.root.children[i]
    sheet.classList.add('selected')
    if(previous && !previous.near) this.release(previous)
    $('#pageBack').disabled=i===0
    $('#pageForward').disabled=i===this.root.childElementCount-1
    this.empty=false
    const id=this.loading=epoch
    if(!pos.keepView && (!pos.auto || this.follow.checked || this.layout.value==='single'))
      this.pageTop()
    try{
      // Coalesce rapid page jumps before dispatching native render requests.
      if(!sheet.controller){
        await new Promise(resolve=>setTimeout(resolve,35))
        if(id!==epoch) return
      }
      await this.load(sheet)
      if(id!==epoch) return
      if(pos.scan || (!sheet.scanned && (sheet.useOcr || !sheet.rows.length))){
        notice('Scanning page '+(i+1)+' locally…',true)
        let words
        try{
          words=await api('ocr',JSON.stringify([sheet.key,i+1]),sheet.controller.signal)
        }catch(e){
          if(!sheet.rows.length) throw e
          if(id===epoch) notice(e.message)
          return sheet.rows
        }
        if(id!==epoch) return
        notice()
        if(words.length){
          this.buildLayer(sheet,words)
          sheet.useOcr=true
          if(!state().voice) choose(language(words.map(w=>w[0]).join(' ')))
        }else if(sheet.rows.length) notice('OCR found no words. Keeping the PDF text.')
        sheet.scanned=true
      }
      this.empty=!sheet.rows.length
      return sheet.rows
    }finally{
      if(this.loading===id) this.loading=null
    }
  }

  pageTop(){
    const rect=this.active.getBoundingClientRect()
    main.scrollBy({top:rect.top-main.getBoundingClientRect().top-16,
      left:rect.left<0 || rect.left>=main.clientWidth ? rect.left-16 : 0,behavior:'instant'})
  }

  mark(row,j,follow){
    this.current?.[0].parentElement.classList.remove('active')
    for(const b of this.current || []) b.classList.remove('current')
    this.current=row.targets[j]
    row.el.classList.add('active')
    for(const b of this.current) b.classList.add('current')
    if(follow && this.follow.checked) this.reveal(false)
  }

  reveal(instant){
    if(!this.current || (instant && this.zoomValue==='page')) return this.pageTop()
    const rect=this.current[0].getBoundingClientRect()
    const y=rect.top-main.getBoundingClientRect().top
    const top=y<12 || y+rect.height>main.clientHeight*.74 ? y-main.clientHeight*.32 : 0
    const left=rect.left<12 || rect.right>main.clientWidth-12 ? rect.left-main.clientWidth*.22 : 0
    if(top || left){
      const smooth=!instant && Math.abs(top)<main.clientHeight && !matchMedia('(prefers-reduced-motion: reduce)').matches
      main.scrollBy({top,left,behavior:smooth?'smooth':'instant'})
    }
  }
}
