import { Html } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useEffect, useRef, useState } from 'react'
import { Group } from 'three'
import { groundY } from '../sim/terrain'
import { useWorld } from '../state/world'

const SHOW_SECONDS = 14

/** His latest thought, floating above his head for a little while after he has it. */
export function ThoughtBubble() {
  const group = useRef<Group>(null)
  const thought = useWorld((s) => s.thought)
  const thinking = useWorld((s) => s.inner?.thinking ?? false)
  const [visible, setVisible] = useState<string | null>(null)

  useEffect(() => {
    if (!thought?.text) return
    setVisible(thought.text)
    const t = setTimeout(() => setVisible(null), SHOW_SECONDS * 1000)
    return () => clearTimeout(t)
  }, [thought?.seq, thought?.text])

  useFrame(() => {
    const b = useWorld.getState().body
    group.current?.position.set(b.x, groundY(b.x, b.z) + 1.35, b.z)
  })

  const text = visible ?? (thinking ? '…' : null)
  return (
    <group ref={group}>
      {text && (
        <Html center zIndexRange={[10, 0]} style={{ pointerEvents: 'none' }}>
          <div className={`bubble ${visible ? '' : 'thinking'}`}>{text}</div>
        </Html>
      )}
    </group>
  )
}
