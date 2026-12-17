'use strict'
const test=require('node:test')
const assert=require('node:assert/strict')
const ReadingTime=require('../reading-time.js')

function close(actual,expected){
  assert.ok(Math.abs(actual-expected)<1e-8,actual+' should be close to '+expected)
}
function book(kind,...counts){
  const sections=counts.map((count,i)=>[String(i),'word '.repeat(count)])
  return new ReadingTime({kind,sections,key:'book'})
}
function measure(clock,start,count,duration){
  const words=Array(count),marks=Array.from(words,(_,i)=>i*duration/count)
  clock.record('voice',{start,words},{duration,marks})
}

test('full length and remaining time include later pages, chapters and text sections',()=>{
  for(const kind of ['pdf','epub','txt']){
    const clock=book(kind,165,330,495)
    clock.select(0,165)
    const start=clock.estimate('voice',0,0,null,1)
    close(start.total,360)
    close(start.left,360)
    clock.select(1,330)
    const middle=clock.estimate('voice',150,15,null,2)
    close(middle.total,180)
    close(middle.left,120)
    assert(middle.leftApprox && middle.totalApprox)
    clock.select(2,495)
    close(clock.estimate('voice',0,0,null,1).left,180)
  }
})

test('measured passages replace estimates, including after jumping back',()=>{
  const clock=book('pdf',60,30)
  clock.select(0,60)
  measure(clock,0,30,15)
  measure(clock,0,30,15)
  close(clock.estimate('voice',0,0,null,1).total,45)
  measure(clock,30,30,18)
  clock.select(1,30)
  measure(clock,0,30,9)
  assert.deepEqual(clock.estimate('voice',0,0,3,1),{left:6,total:42,totalApprox:false,leftApprox:false})
  clock.select(0,60)
  close(clock.estimate('voice',0,10,null,1).left,37)
  close(clock.estimate('voice',30,0,8,2).left,9.5)
  assert.equal(clock.estimate('other',0,0,null,1).totalApprox,true)
})

test('OCR estimates missing pages, then replaces them with recognized counts',()=>{
  const clock=book('pdf',0,0,0)
  clock.select(0,165,true)
  close(clock.estimate('voice',0,0,null,1).total,180)
  clock.select(1,330,true)
  close(clock.estimate('voice',0,0,null,1).left,210)
  clock.select(2,0,true)
  close(clock.estimate('voice',0,0,null,1).total,180)
  close(clock.estimate('voice',0,0,null,1).left,0)
})

test('the two introductory languages are separate samples',()=>{
  const clock=new ReadingTime({sections:[['English','a b'],['Norsk','c d']]})
  clock.select(0,2)
  measure(clock,0,2,5)
  close(clock.estimate('voice',0,0,null,1).total,5)
})

test('rounding preserves seconds and includes hours for long books',()=>{
  assert.equal(ReadingTime.format(59.1,true),'≈ 1:00')
  assert.equal(ReadingTime.format(3605,false),'1:00:05')
  assert.equal(ReadingTime.format(7323.4,true),'≈ 2:02:04')
})
