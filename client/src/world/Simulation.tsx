import { useFrame } from '@react-three/fiber'
import { useEffect, useRef } from 'react'
import { useWorld } from '../state/world'

const DRIVE_KEYS = new Set([
  'KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ShiftLeft', 'ShiftRight',
])

/** Advances the world each frame and reads the keyboard for manual driving. */
export function Simulation() {
  const keys = useRef(new Set<string>())

  useEffect(() => {
    const typing = (e: KeyboardEvent) =>
      e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement
    const down = (e: KeyboardEvent) => {
      if (typing(e)) return
      if (e.code === 'Space') {
        e.preventDefault()
        useWorld.getState().playEmote('hop')
        return
      }
      if (DRIVE_KEYS.has(e.code)) {
        e.preventDefault()
        keys.current.add(e.code)
      }
    }
    const up = (e: KeyboardEvent) => keys.current.delete(e.code)
    const clear = () => keys.current.clear()
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', clear)
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      window.removeEventListener('blur', clear)
    }
  }, [])

  useFrame((_, rawDt) => {
    const k = keys.current
    const forward = (k.has('KeyW') || k.has('ArrowUp') ? 1 : 0) - (k.has('KeyS') || k.has('ArrowDown') ? 1 : 0)
    const turn = (k.has('KeyA') || k.has('ArrowLeft') ? 1 : 0) - (k.has('KeyD') || k.has('ArrowRight') ? 1 : 0)
    const run = k.has('ShiftLeft') || k.has('ShiftRight')
    useWorld.getState().tick(Math.min(rawDt, 0.1), { forward, turn, run })
  })

  return null
}
