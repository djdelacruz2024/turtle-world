import { OrbitControls } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { type ComponentRef, useRef } from 'react'
import { Vector3 } from 'three'
import { groundY } from '../sim/terrain'
import { useWorld } from '../state/world'

/**
 * Third-person camera: you orbit freely with the mouse, and the orbit
 * center glides after the turtle so he stays in frame.
 */
export function FollowCamera() {
  const controls = useRef<ComponentRef<typeof OrbitControls>>(null)
  const initialized = useRef(false)
  const desired = useRef(new Vector3())
  const delta = useRef(new Vector3())

  useFrame(({ camera }, rawDt) => {
    const c = controls.current
    if (!c) return
    const dt = Math.min(rawDt, 0.1)
    const { body } = useWorld.getState()
    desired.current.set(body.x, groundY(body.x, body.z) + 0.55, body.z)

    if (!initialized.current) {
      c.target.copy(desired.current)
      camera.position.set(body.x + 3.2, desired.current.y + 1.6, body.z + 4.2)
      initialized.current = true
    }

    delta.current.copy(desired.current).sub(c.target).multiplyScalar(1 - Math.exp(-dt * 4))
    c.target.add(delta.current)
    camera.position.add(delta.current)

    // Never let the camera dip under a hill.
    const floor = groundY(camera.position.x, camera.position.z) + 0.4
    if (camera.position.y < floor) camera.position.y = floor
    c.update()
  })

  return (
    <OrbitControls
      ref={controls}
      makeDefault
      enablePan={false}
      enableDamping
      dampingFactor={0.08}
      minDistance={2}
      maxDistance={20}
      maxPolarAngle={Math.PI * 0.48}
    />
  )
}
