import { test } from 'node:test'
import assert from 'node:assert/strict'
import { corners, fromCorners, inside, resize, fits, move } from './geometry.ts'

const r = { cx: 100, cy: 80, w: 76, h: 30, angle: Math.PI / 6 }
const close = (a, b, e = 1e-7) => assert.ok(Math.abs(a - b) < e, a + ' != ' + b)
function same(p, q, e) {
  close(p.x, q.x, e)
  close(p.y, q.y, e)
}

test('local top-left, top-right, bottom-right, bottom-left and clockwise rotation', () => {
  assert.deepEqual(corners({ ...r, angle: 0 }), [
    {x:62,y:65}, {x:138,y:65}, {x:138,y:95}, {x:62,y:95},
  ])
  same(corners({ ...r, angle: Math.PI / 2 })[0], {x:115,y:42})
  const pts = corners(r)
  const reversed = fromCorners([pts[0], pts[3], pts[2], pts[1]])
  corners(reversed).forEach((p,i) => same(p, pts[i]))
})

test('six-decimal normalized corners of narrow, square and wide OBBs survive round trips', () => {
  for (const [w,h] of [[80,80],[272,29],[15,409]]) {
    for (let deg = -180; deg <= 180; deg += 5) {
      const pts = corners({ cx: 2000, cy: 1300, angle: deg * Math.PI / 180, w, h })
      const saved = pts.map(({x,y}) => ({
        x: +(x / 7680).toFixed(6) * 7680, y: +(y / 4320).toFixed(6) * 4320,
      }))
      const rect = fromCorners(saved)
      assert.ok(rect)
      corners(rect).forEach((p,i) => same(p, pts[i], 0.015))
    }
  }
})

test('freeform polygons, crossed corners, empty and invalid coordinates are not OBBs', () => {
  const [a,b,c,d] = corners(r)
  for (const points of [[], [a,b,c], [a,b,d,c], [a,a,c,d], [a,b,c,{x:NaN,y:1}],
    [a,b,c,{x:d.x + 1,y:d.y}], [a,b,c,d,a]]) {
    assert.equal(fromCorners(points), null)
  }
})

test('hit test excludes background inside the enclosing horizontal rectangle', () => {
  assert.ok(inside(r,{x:r.cx,y:r.cy}))
  corners(r).forEach(p => assert.ok(inside(r,p)))
  assert.equal(inside(r,{x:62,y:110}), false)
})

test('resize holds the diagonal anchor and clamps both dimensions when crossed', () => {
  const pts = corners(r)
  for (let i=0; i<4; i++) {
    const j=(i+2)%4
    const target={x:2*pts[i].x-pts[j].x,y:2*pts[i].y-pts[j].y}
    const bigger=resize(r,i,target,5)
    same(corners(bigger)[i],target)
    same(corners(bigger)[j],pts[j])
    close(bigger.angle,r.angle)
    const tiny=resize(r,i,{x:2*pts[j].x-pts[i].x,y:2*pts[j].y-pts[i].y},5)
    close(tiny.w,5)
    close(tiny.h,5)
    same(corners(tiny)[j],pts[j])
  }
})

test('moves preserve dimensions and constrain rotated vertices against all four edges', () => {
  assert.ok(fits(r,200,160))
  assert.equal(fits({...r,cx:5},200,160),false)
  assert.equal(fits({...r,w:0},200,160),false)
  assert.deepEqual(move(r,5,-3,200,160),{ ...r,cx:105,cy:77 })
  for(const dx of [-999,999]) for(const dy of [-999,999]){
    const m=move(r,dx,dy,200,160)
    assert.ok(fits(m,200,160))
    assert.ok(!fits({...m,cx:m.cx+Math.sign(dx)},200,160))
    assert.ok(!fits({...m,cy:m.cy+Math.sign(dy)},200,160))
    close(m.w,r.w)
    close(m.h,r.h)
    close(m.angle,r.angle)
  }
})
