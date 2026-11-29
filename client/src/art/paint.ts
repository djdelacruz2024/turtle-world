/*
 * Draws one of his paintings from its spec (server/app/inner/art.py compose).
 *
 * The look is deliberately naive: wobbly shapes, thick outlines, flat colors, like a
 * storybook drawn by a turtle holding a brush. `wobble` shrinks as his painting skill grows.
 */

import { mulberry32 } from '../sim/math'

export interface PaintElement {
  type: string
  x: number
  y: number
  s: number
  color: string
}

export interface PaintingSpec {
  w: number
  h: number
  sky: [string, string]
  ground: string
  horizon: number
  elements: PaintElement[]
  wobble: number
  seed: number
  palette: string[]
  dominant: string
}

export interface PaintingView {
  id: string
  day: number
  timeOfDay: number
  title: string
  subject: string
  skill: number
  spec: PaintingSpec
  feelings: { mood: number; emotions: Record<string, number> }
}

type Ctx = CanvasRenderingContext2D

function darker(hex: string, k = 0.6): string {
  const n = parseInt(hex.slice(1), 16)
  const r = Math.round(((n >> 16) & 255) * k)
  const g = Math.round(((n >> 8) & 255) * k)
  const b = Math.round((n & 255) * k)
  return `rgb(${r},${g},${b})`
}

/** Draw everything. Scales the 240x180 spec to fill the canvas. */
export function drawPainting(ctx: Ctx, spec: PaintingSpec): void {
  const { width, height } = ctx.canvas
  const rand = mulberry32(spec.seed)
  const wob = spec.wobble
  ctx.save()
  ctx.scale(width / spec.w, height / spec.h)
  ctx.lineJoin = 'round'
  ctx.lineCap = 'round'

  // Paper
  ctx.fillStyle = '#fbf6ea'
  ctx.fillRect(0, 0, spec.w, spec.h)

  // Sky, painted in loose horizontal strokes
  for (let y = 0; y < spec.horizon + 6; y += 6) {
    const t = y / spec.horizon
    ctx.strokeStyle = t < 0.5 ? spec.sky[0] : spec.sky[1]
    ctx.lineWidth = 9
    ctx.beginPath()
    ctx.moveTo(-4, y + (rand() - 0.5) * 3 * wob)
    for (let x = 0; x <= spec.w + 8; x += 24) ctx.lineTo(x, y + (rand() - 0.5) * 4 * wob)
    ctx.stroke()
  }
  // Ground
  ctx.fillStyle = spec.ground
  ctx.beginPath()
  ctx.moveTo(-4, spec.horizon)
  for (let x = 0; x <= spec.w + 10; x += 20) ctx.lineTo(x, spec.horizon + (rand() - 0.5) * 8 * wob)
  ctx.lineTo(spec.w + 4, spec.h + 4)
  ctx.lineTo(-4, spec.h + 4)
  ctx.closePath()
  ctx.fill()

  for (const el of spec.elements) drawElement(ctx, el, rand, wob)

  // A painted border, like the edge of the paper
  ctx.strokeStyle = 'rgba(80,60,40,0.25)'
  ctx.lineWidth = 3
  ctx.strokeRect(1.5, 1.5, spec.w - 3, spec.h - 3)
  ctx.restore()
}

function blob(ctx: Ctx, x: number, y: number, rx: number, ry: number, rand: () => number, wob: number) {
  const n = 14
  ctx.beginPath()
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * Math.PI * 2
    const j = 1 + (rand() - 0.5) * 0.22 * wob
    const px = x + Math.cos(a) * rx * j
    const py = y + Math.sin(a) * ry * j
    if (i === 0) ctx.moveTo(px, py)
    else ctx.lineTo(px, py)
  }
  ctx.closePath()
}

function fillBlob(
  ctx: Ctx,
  x: number,
  y: number,
  rx: number,
  ry: number,
  color: string,
  rand: () => number,
  wob: number,
  outline = true,
) {
  blob(ctx, x, y, rx, ry, rand, wob)
  ctx.fillStyle = color
  ctx.fill()
  if (outline) {
    ctx.strokeStyle = darker(color)
    ctx.lineWidth = 1.6
    ctx.stroke()
  }
}

function line(ctx: Ctx, x1: number, y1: number, x2: number, y2: number, color: string, w: number) {
  ctx.strokeStyle = color
  ctx.lineWidth = w
  ctx.beginPath()
  ctx.moveTo(x1, y1)
  ctx.lineTo(x2, y2)
  ctx.stroke()
}

function drawElement(ctx: Ctx, el: PaintElement, rand: () => number, wob: number) {
  const { x, y, s, color } = el
  switch (el.type) {
    case 'sun': {
      for (let i = 0; i < 9; i++) {
        const a = (i / 9) * Math.PI * 2 + rand() * 0.2
        line(ctx, x + Math.cos(a) * s * 1.2, y + Math.sin(a) * s * 1.2, x + Math.cos(a) * s * 1.7, y + Math.sin(a) * s * 1.7, '#f5b82e', 2)
      }
      fillBlob(ctx, x, y, s, s, color, rand, wob)
      break
    }
    case 'moon':
      fillBlob(ctx, x, y, s, s, color, rand, wob)
      fillBlob(ctx, x + s * 0.45, y - s * 0.2, s * 0.85, s * 0.85, '#1c2a52', rand, wob * 0.5, false)
      break
    case 'star': {
      ctx.fillStyle = color
      ctx.beginPath()
      for (let i = 0; i < 10; i++) {
        const r = i % 2 ? s * 0.45 : s
        const a = (i / 10) * Math.PI * 2 - Math.PI / 2
        ctx.lineTo(x + Math.cos(a) * r * (1 + (rand() - 0.5) * 0.3 * wob), y + Math.sin(a) * r)
      }
      ctx.closePath()
      ctx.fill()
      break
    }
    case 'cloud':
      for (const [dx, dy, k] of [[-0.8, 0.1, 0.7], [0, -0.2, 1], [0.8, 0.1, 0.75]] as const)
        fillBlob(ctx, x + dx * s, y + dy * s, s * k, s * k * 0.75, color, rand, wob, false)
      break
    case 'raindrop':
      line(ctx, x, y, x - 2, y + 7, color, 1.6)
      break
    case 'pond':
      fillBlob(ctx, x, y, s, s * 0.35, color, rand, wob)
      line(ctx, x - s * 0.5, y, x - s * 0.2, y, '#ffffff', 1.2)
      break
    case 'lily':
      fillBlob(ctx, x, y, s, s * 0.45, color, rand, wob)
      break
    case 'flower': {
      line(ctx, x, y, x, y + s * 1.4, '#4e9a3c', 1.8)
      for (let i = 0; i < 5; i++) {
        const a = (i / 5) * Math.PI * 2
        fillBlob(ctx, x + Math.cos(a) * s * 0.5, y + Math.sin(a) * s * 0.5, s * 0.38, s * 0.38, color, rand, wob)
      }
      fillBlob(ctx, x, y, s * 0.3, s * 0.3, '#ffb02e', rand, wob)
      break
    }
    case 'tree':
      ctx.fillStyle = '#8a5a3b'
      ctx.fillRect(x - s * 0.1, y - s * 0.8, s * 0.2, s * 0.85)
      fillBlob(ctx, x, y - s * 1.05, s * 0.6, s * 0.55, color, rand, wob)
      break
    case 'turtle': {
      // Him! Shell, head, little legs.
      for (const dx of [-0.45, 0.45]) fillBlob(ctx, x + dx * s, y + s * 0.18, s * 0.14, s * 0.12, '#a6d870', rand, wob)
      fillBlob(ctx, x + s * 0.62, y - s * 0.05, s * 0.24, s * 0.22, '#a6d870', rand, wob)
      fillBlob(ctx, x, y - s * 0.05, s * 0.55, s * 0.36, color, rand, wob)
      fillBlob(ctx, x - s * 0.1, y - s * 0.12, s * 0.18, s * 0.14, darker(color, 1.25), rand, wob, false)
      ctx.fillStyle = '#1b120a'
      ctx.beginPath()
      ctx.arc(x + s * 0.68, y - s * 0.1, Math.max(1.2, s * 0.05), 0, Math.PI * 2)
      ctx.fill()
      break
    }
    case 'frog':
      fillBlob(ctx, x, y, s * 0.55, s * 0.35, '#6fbf4a', rand, wob)
      for (const dx of [-0.25, 0.25]) {
        fillBlob(ctx, x + dx * s, y - s * 0.32, s * 0.14, s * 0.14, '#7ccc55', rand, wob)
        ctx.fillStyle = '#1b120a'
        ctx.beginPath()
        ctx.arc(x + dx * s, y - s * 0.32, s * 0.06, 0, Math.PI * 2)
        ctx.fill()
      }
      line(ctx, x - s * 0.15, y + s * 0.02, x + s * 0.15, y + s * 0.02, '#2f5f22', 1.4)
      break
    case 'bird':
      fillBlob(ctx, x, y, s * 0.45, s * 0.32, color, rand, wob)
      fillBlob(ctx, x + s * 0.38, y - s * 0.22, s * 0.2, s * 0.2, color, rand, wob)
      ctx.fillStyle = '#f2b33d'
      ctx.beginPath()
      ctx.moveTo(x + s * 0.56, y - s * 0.24)
      ctx.lineTo(x + s * 0.72, y - s * 0.2)
      ctx.lineTo(x + s * 0.56, y - s * 0.14)
      ctx.fill()
      fillBlob(ctx, x - s * 0.05, y - s * 0.05, s * 0.25, s * 0.14, darker(color, 0.8), rand, wob, false)
      break
    case 'rabbit':
      for (const dx of [-0.12, 0.08])
        fillBlob(ctx, x + s * (0.3 + dx), y - s * 0.75, s * 0.08, s * 0.3, '#cfbca2', rand, wob)
      fillBlob(ctx, x, y, s * 0.45, s * 0.33, '#c9b49a', rand, wob)
      fillBlob(ctx, x + s * 0.32, y - s * 0.3, s * 0.22, s * 0.2, '#cfbca2', rand, wob)
      fillBlob(ctx, x - s * 0.45, y - s * 0.05, s * 0.1, s * 0.1, '#ffffff', rand, wob)
      break
    case 'butterfly':
      for (const dx of [-1, 1]) {
        fillBlob(ctx, x + dx * s * 0.3, y - s * 0.15, s * 0.28, s * 0.3, color, rand, wob)
        fillBlob(ctx, x + dx * s * 0.22, y + s * 0.2, s * 0.18, s * 0.2, darker(color, 1.15), rand, wob)
      }
      line(ctx, x, y - s * 0.35, x, y + s * 0.35, '#3b2a20', 2)
      break
    case 'fireflies':
      for (let i = 0; i < 12; i++) {
        ctx.fillStyle = 'rgba(255,240,140,0.9)'
        ctx.beginPath()
        ctx.arc(x + (rand() - 0.5) * s * 2.5, y + (rand() - 0.5) * s * 1.4, 1.5 + rand() * 1.5, 0, Math.PI * 2)
        ctx.fill()
      }
      break
    default:
      fillBlob(ctx, x, y, s * 0.4, s * 0.4, color, rand, wob)
  }
}
