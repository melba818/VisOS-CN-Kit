// Geometry is always in original image pixels, with positive y pointing down.
// A positive angle rotates the local x-axis clockwise from the screen x-axis.
export type Pt = { x: number; y: number }
export type Rect = { cx: number; cy: number; w: number; h: number; angle: number }

const EPS = 1e-7
const SIGNS = [[-1, -1], [1, -1], [1, 1], [-1, 1]] as const

export function corners(r: Rect): Pt[] {
  const cos = Math.cos(r.angle), sin = Math.sin(r.angle)
  return SIGNS.map(([sx, sy]) => ({
    x: r.cx + (sx * r.w * cos - sy * r.h * sin) / 2,
    y: r.cy + (sx * r.w * sin + sy * r.h * cos) / 2,
  }))
}

// Only accept a rectangle in cyclic order. Preserve the first vertex and
// normalize the winding so handles always correspond to corners(r).
export function fromCorners(points: Pt[]): Rect | null {
  if (points.length !== 4 || !points.every(p => Number.isFinite(p.x) && Number.isFinite(p.y))) return null
  const [a, p1, c, p3] = points
  const cross = (p1.x - a.x) * (p3.y - a.y) - (p1.y - a.y) * (p3.x - a.x)
  const [b, d] = cross < 0 ? [p3, p1] : [p1, p3]

  // Average opposite edges, taking orientation from the longer axis so
  // rounding a narrow side in six-decimal YOLO files has little effect.
  const ux = (b.x - a.x + c.x - d.x) / 2, uy = (b.y - a.y + c.y - d.y) / 2
  const vx = (d.x - a.x + c.x - b.x) / 2, vy = (d.y - a.y + c.y - b.y) / 2
  const w = Math.hypot(ux, uy), h = Math.hypot(vx, vy)
  if (!(w > EPS && h > EPS) || !Number.isFinite(w + h)) return null
  const r = {
    cx: (a.x + b.x + c.x + d.x) / 4,
    cy: (a.y + b.y + c.y + d.y) / 4,
    w, h, angle: w >= h ? Math.atan2(uy, ux) : Math.atan2(-vx, vy),
  }
  const ordered = [a, b, c, d]
  const tolerance = Math.min(0.025, 0.05 * Math.min(w, h))
  return corners(r).every((p, i) =>
    Math.hypot(p.x - ordered[i].x, p.y - ordered[i].y) <= tolerance
  ) ? r : null
}

export function inside(r: Rect, p: Pt): boolean {
  const cos = Math.cos(r.angle), sin = Math.sin(r.angle)
  const x = p.x - r.cx, y = p.y - r.cy
  return Math.abs(x * cos + y * sin) <= r.w / 2 + EPS &&
    Math.abs(y * cos - x * sin) <= r.h / 2 + EPS
}

// Clamp in local coordinates to prevent flipping past the fixed opposite corner.
export function resize(r: Rect, corner: number, p: Pt, minSize: number): Rect {
  if (!Number.isInteger(corner) || corner < 0 || corner > 3) return r
  const [sx, sy] = SIGNS[corner]
  const anchor = corners(r)[(corner + 2) % 4]
  const dx = p.x - anchor.x, dy = p.y - anchor.y
  const cos = Math.cos(r.angle), sin = Math.sin(r.angle)
  const w = Math.max(minSize, EPS, sx * (dx * cos + dy * sin))
  const h = Math.max(minSize, EPS, sy * (dy * cos - dx * sin))
  return {
    cx: anchor.x + (sx * w * cos - sy * h * sin) / 2,
    cy: anchor.y + (sx * w * sin + sy * h * cos) / 2,
    w, h, angle: r.angle,
  }
}

export function fits(r: Rect, width: number, height: number): boolean {
  return r.w > 0 && r.h > 0 && corners(r).every(p =>
    p.x >= -EPS && p.x <= width + EPS && p.y >= -EPS && p.y <= height + EPS
  )
}

export function move(r: Rect, dx: number, dy: number, width: number, height: number): Rect {
  const cos = Math.abs(Math.cos(r.angle)), sin = Math.abs(Math.sin(r.angle))
  const ex = (r.w * cos + r.h * sin) / 2, ey = (r.w * sin + r.h * cos) / 2
  if (2 * ex > width + EPS || 2 * ey > height + EPS) return r
  return {
    ...r,
    cx: Math.max(ex, Math.min(width - ex, r.cx + dx)),
    cy: Math.max(ey, Math.min(height - ey, r.cy + dy)),
  }
}
