'use client'

import { useLayoutEffect, useRef, useState, type PointerEvent } from 'react'
import type { Annotation } from '@/app/page'
import { toast } from 'sonner'
import { corners, fromCorners, move, resize, fits, type Pt, type Rect } from './geometry'

// These are the formats for which VisOS writes normalized polygon vertices.
export const supportsObb = (format: string) => /^(generic-images|yolo(v(5|8|9|10|11|12))?)$/i.test(format)

export function asRect(a: Annotation, width: number, height: number) {
  const pts = a.points
  if (a.type !== 'polygon' || pts?.length !== 8) return null
  const norm = a.normalized ?? pts.every(v => v >= 0 && v <= 1)
  return fromCorners([0, 2, 4, 6].map(i => ({
    x: pts[i] * (norm ? width : 1), y: pts[i + 1] * (norm ? height : 1)
  })))
}

type Props = {
  annotations: Annotation[]
  width: number
  height: number
  selected: number | null
  select: (i: number | null) => void
  className: string
  classId: number
  commit: (a: Annotation[], index: number) => void
}
type Drag = {
  kind: 'draw' | 'move' | 'rotate' | 'resize'
  start: Pt
  orig: Rect
  index: number
  corner: number
  pointer: number
  list: Annotation[]
}
const clamp = (n:number, high:number) => Math.max(0, Math.min(high, n))
const label = (r:Rect) => Math.round(Math.atan2(Math.sin(r.angle), Math.cos(r.angle)) * 180 / Math.PI) + '°'

export function ObbLayer({annotations, width, height, selected, select, className, classId, commit}: Props) {
  const svg = useRef<SVGSVGElement>(null)
  const drag = useRef<Drag | null>(null)
  const [preview, setPreview] = useState<Rect | null>(null)
  const [unit, setUnit] = useState(1)
  function cancel() {
    const id = drag.current?.pointer
    drag.current = null
    setPreview(null)
    if (id !== undefined && svg.current?.hasPointerCapture(id)) svg.current.releasePointerCapture(id)
  }
  useLayoutEffect(() => {
    const target = svg.current!
    const update = () => setUnit(width / Math.max(1, target.getBoundingClientRect().width))
    update()
    const ro = new ResizeObserver(update)
    ro.observe(target)
    const key = (e:KeyboardEvent) => {
      if (e.key === 'Escape' && drag.current) {
        e.preventDefault()
        e.stopImmediatePropagation()
        cancel()
      }
    }
    window.addEventListener('keydown', key, true)
    window.addEventListener('blur', cancel)
    return () => {
      ro.disconnect()
      window.removeEventListener('keydown', key, true)
      window.removeEventListener('blur', cancel)
    }
  }, [width, height])
  useLayoutEffect(() => { if (drag.current && drag.current.list !== annotations) cancel() }, [annotations])

  function pos(e:PointerEvent<SVGSVGElement>) {
    const b = e.currentTarget.getBoundingClientRect()
    return {x: (e.clientX-b.left)*width/b.width, y: (e.clientY-b.top)*height/b.height}
  }
  const rects = annotations.map(a => asRect(a,width,height))
  const current = preview || (selected === null ? null : rects[selected])
  function down(e:PointerEvent<SVGSVGElement>) {
    if (e.button !== 0 || drag.current || !e.isPrimary) return
    e.preventDefault()
    const node = (e.target as SVGElement).dataset
    const p = pos(e)
    const index = node.index === undefined ? -1 : Number(node.index)
    const kind = index === -1 ? 'draw' : node.rotate !== undefined ? 'rotate' : node.corner !== undefined ? 'resize' : 'move'
    if (kind === 'draw' && (!className || classId < 0)) {
      toast.error('先选择或添加一个标注类别')
      return
    }
    const orig = index === -1 ? {cx:p.x,cy:p.y,w:0,h:0,angle:0} : rects[index]
    if (!orig) return
    select(index < 0 ? null : index)
    drag.current = {kind,index,orig,start:p,corner:Number(node.corner),pointer:e.pointerId,list:annotations}
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  function candidate(d:Drag,p:Pt,snap:boolean):Rect {
    const r = d.orig, a = d.start
    if (d.kind === 'draw') {
      const x=clamp(p.x,width), y=clamp(p.y,height)
      return {cx:(x+a.x)/2, cy:(y+a.y)/2, w:Math.abs(x-a.x), h:Math.abs(y-a.y), angle:0}
    }
    if (d.kind === 'move') return move(r,p.x-a.x,p.y-a.y,width,height)
    if (d.kind === 'resize') return resize(r,d.corner,p,Math.min(r.w,r.h,Math.max(2,4*unit)))
    const diff = Math.atan2(p.y-r.cy,p.x-r.cx)-Math.atan2(a.y-r.cy,a.x-r.cx)
    const angle = r.angle+diff
    return {...r,angle:snap ? Math.round(angle*12/Math.PI)*Math.PI/12 : angle}
  }

  function change(e:PointerEvent<SVGSVGElement>,end:boolean) {
    const d = drag.current
    if (!d || d.pointer !== e.pointerId) return
    const p=pos(e), r=candidate(d,p,e.shiftKey)
    if (!end) { setPreview(r); return }
    cancel()
    if (d.list !== annotations || Math.hypot(p.x-d.start.x,p.y-d.start.y)<1.5*unit) return
    if (d.kind==='draw' && Math.min(r.w,r.h)<Math.max(2,3*unit)) return
    if (!fits(r,width,height)) { toast.error('旋转框超出图片边界，本次操作已取消'); return }
    const points = corners(r).flatMap(p=>[clamp(p.x/width,1),clamp(p.y/height,1)])
    const next=annotations.slice()
    const index=d.index<0 ? next.length : d.index
    next[index] = {...(next[index] || {class_name:className,class_id:classId}),type:'polygon',normalized:true,points}
    commit(next,index)
  }

  function handles(r:Rect,index:number) {
    const pts=corners(r)
    const sides=pts.map((a,i)=>{
      const b=pts[(i+1)%4],x=(a.x+b.x)/2,y=(a.y+b.y)/2
      const dist=Math.hypot(x-r.cx,y-r.cy)||1
      return {x,y,hx:x+30*unit*(x-r.cx)/dist,hy:y+30*unit*(y-r.cy)/dist}
    })
    const {x,y,hx,hy}=sides.find(s=>s.hx>9*unit && s.hy>9*unit && s.hx<width-9*unit && s.hy<height-9*unit) || sides[0]
    return <g stroke="#102329" strokeWidth={1.5*unit}>
      <line x1={x} y1={y} x2={hx} y2={hy} stroke="#ffdb47" strokeWidth={2*unit} pointerEvents="none"/>
      {pts.map((p,i)=><rect key={i} data-index={index} data-corner={i} x={p.x-5*unit} y={p.y-5*unit}
        width={10*unit} height={10*unit} rx={2*unit} fill="white" style={{cursor:'move'}}><title>拖动调整大小</title></rect>)}
      <circle data-index={index} data-rotate="1" cx={hx} cy={hy} r={7*unit} fill="#ffdb47" style={{cursor:'grab'}}>
        <title>旋转 · 按住 Shift 每次 15°</title>
      </circle>
    </g>
  }
  function box(r:Rect,i:number,active:boolean) {
    const color = active ? (fits(r,width,height) ? '#ffdb47' : '#ff5e50') : '#00e7be'
    return <polygon key={i} data-index={i} points={corners(r).map(p=>p.x+','+p.y).join(' ')}
      fill={color} fillOpacity={active?.12:.06} stroke={color} strokeWidth={unit*(active?2.5:1.7)}
      style={{cursor:'move'}}><title>{annotations[i]?.class_name || className} · {label(r)}</title></polygon>
  }
  return <>
    <svg ref={svg} aria-label="旋转框标注画布" className="absolute inset-0 w-full h-full"
      viewBox={'0 0 '+width+' '+height} preserveAspectRatio="none"
      style={{touchAction:'none',cursor:'crosshair',overflow:'visible',userSelect:'none'}}
      onPointerDown={down} onPointerMove={e=>change(e,false)} onPointerUp={e=>change(e,true)}
      onPointerCancel={cancel} onLostPointerCapture={cancel}>
      {rects.map((r,i)=>r && i!==selected ? box(r,i,false) : null)}
      {current && box(current,selected ?? -1,true)}
      {current && selected!==null && handles(current,selected)}
    </svg>
    {current && <div className="absolute bottom-1 left-1 rounded bg-black/75 text-white text-xs px-2 py-1 pointer-events-none font-mono">
      {Math.round(current.w)} × {Math.round(current.h)} px · {label(current)}
    </div>}
  </>
}
