import { useFrame } from '@react-three/fiber'
import { useEffect } from 'react'
import { useWorld } from '../state/world'

const DRIVE_KEYS = new Set([
  'KeyW', 'KeyA', 'KeyS', 'KeyD', 'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'ShiftLeft', 'ShiftRight',
])
/** How often held keys are re-sent. The server stops him if input goes quiet for 0.5s. */
const DRIVE_RESEND_MS = 150

/** Connects to the server, forwards keyboard driving, and smooths motion every frame. */
export function Simulation() {
  useEffect(() => useWorld.getState().connect(), [])

  useEffect(() => {
    const keys = new Set<string>()
    let wasDriving = false

    const sendDrive = () => {
      const forward =
        (keys.has('KeyW') || keys.has('ArrowUp') ? 1 : 0) - (keys.has('KeyS') || keys.has('ArrowDown') ? 1 : 0)
      const turn =
        (keys.has('KeyA') || keys.has('ArrowLeft') ? 1 : 0) - (keys.has('KeyD') || keys.has('ArrowRight') ? 1 : 0)
      const run = keys.has('ShiftLeft') || keys.has('ShiftRight')
      const driving = forward !== 0 || turn !== 0
      if (driving || wasDriving) useWorld.getState().send({ type: 'drive', forward, turn, run })
      wasDriving = driving
    }

    const typing = (e: KeyboardEvent) =>
      e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement
    const down = (e: KeyboardEvent) => {
      if (typing(e)) return
      if (e.code === 'Space') {
        e.preventDefault()
        if (!e.repeat) useWorld.getState().playEmote('hop')
        return
      }
      if (DRIVE_KEYS.has(e.code)) {
        e.preventDefault()
        if (!keys.has(e.code)) {
          keys.add(e.code)
          sendDrive()
        }
      }
    }
    const up = (e: KeyboardEvent) => {
      if (keys.delete(e.code)) sendDrive()
    }
    const blur = () => {
      keys.clear()
      sendDrive()
    }
    const timer = setInterval(sendDrive, DRIVE_RESEND_MS)
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', blur)
    return () => {
      clearInterval(timer)
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      window.removeEventListener('blur', blur)
    }
  }, [])

  useFrame((_, rawDt) => useWorld.getState().interpolate(Math.min(rawDt, 0.1)))

  return null
}
