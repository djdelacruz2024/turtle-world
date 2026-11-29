import { useFrame } from '@react-three/fiber'
import { useRef } from 'react'
import { Group, Mesh } from 'three'
import { useShallow } from 'zustand/react/shallow'
import type { CompanionView } from '../net/connection'
import { lerp, wrapAngle } from '../sim/math'
import { groundY } from '../sim/terrain'
import { useWorld } from '../state/world'

/** Smoothly follows the server's position for one companion and reports how it's moving. */
function useFollow(id: string) {
  const group = useRef<Group>(null)
  const anim = useRef({ x: 0, z: 0, y: 0, heading: 0, speed: 0, phase: 0, init: false })

  const update = (dt: number, lift: (c: CompanionView) => number) => {
    const c = useWorld.getState().companions.find((x) => x.id === id)
    const g = group.current
    if (!c || !g) return null
    const a = anim.current
    if (!a.init) Object.assign(a, { x: c.x, z: c.z, y: lift(c), init: true })
    const k = 1 - Math.exp(-dt * 6)
    const dx = c.x - a.x
    const dz = c.z - a.z
    const dist = Math.hypot(dx, dz)
    a.x += dx * k
    a.z += dz * k
    a.y = lerp(a.y, lift(c), k)
    a.speed = lerp(a.speed, (dist * k) / Math.max(dt, 1e-3), 0.2)
    if (dist > 0.02) a.heading += wrapAngle(Math.atan2(dx, dz) - a.heading) * k
    a.phase += dt * (2 + a.speed * 4)
    g.position.set(a.x, groundY(a.x, a.z) + a.y, a.z)
    g.rotation.y = a.heading
    g.visible = c.state !== 'hidden'
    return { c, a }
  }
  return { group, update }
}

function Frog({ id }: { id: string }) {
  const { group, update } = useFollow(id)
  const throat = useRef<Mesh>(null)
  useFrame(({ clock }, dt) => {
    const r = update(Math.min(dt, 0.1), () => 0)
    if (!r || !group.current) return
    const hop = r.a.speed > 0.2 ? Math.abs(Math.sin(r.a.phase * 1.5)) * 0.18 : 0
    group.current.position.y += hop
    if (throat.current) throat.current.scale.setScalar(0.07 + Math.max(0, Math.sin(clock.elapsedTime * 3)) * 0.02)
  })
  return (
    <group ref={group} scale={1.1}>
      <mesh position={[0, 0.1, 0]} scale={[0.17, 0.11, 0.2]} castShadow>
        <sphereGeometry args={[1, 20, 14]} />
        <meshStandardMaterial color="#6fbf4a" roughness={0.45} />
      </mesh>
      <mesh ref={throat} position={[0, 0.07, 0.15]}>
        <sphereGeometry args={[1, 12, 8]} />
        <meshStandardMaterial color="#e6f2b0" roughness={0.6} />
      </mesh>
      {[1, -1].map((s) => (
        <group key={s} position={[s * 0.08, 0.2, 0.1]}>
          <mesh scale={0.055} castShadow>
            <sphereGeometry args={[1, 14, 10]} />
            <meshStandardMaterial color="#7ccc55" roughness={0.4} />
          </mesh>
          <mesh position={[0, 0.012, 0.035]} scale={0.03}>
            <sphereGeometry args={[1, 12, 8]} />
            <meshStandardMaterial color="#1a1208" roughness={0.2} />
          </mesh>
          <mesh position={[0.008, 0.024, 0.058]} scale={0.009}>
            <sphereGeometry args={[1, 8, 6]} />
            <meshBasicMaterial color="#ffffff" />
          </mesh>
          <mesh position={[s * 0.06, -0.15, -0.1]} scale={[0.07, 0.03, 0.1]} castShadow>
            <sphereGeometry args={[1, 10, 8]} />
            <meshStandardMaterial color="#5aa83c" />
          </mesh>
        </group>
      ))}
    </group>
  )
}

const BIRD_COLORS: Record<string, [string, string]> = {
  'bird-1': ['#5b9be6', '#f7e3c0'],
  'bird-2': ['#ef8a5a', '#fbe8c8'],
}

function Bird({ id }: { id: string }) {
  const { group, update } = useFollow(id)
  const wings = useRef<(Group | null)[]>([])
  const [body, belly] = BIRD_COLORS[id] ?? ['#9b7bd6', '#efe4ff']
  useFrame(({ clock }, dt) => {
    const r = update(Math.min(dt, 0.1), (c) => c.perch)
    if (!r || !group.current) return
    const flying = r.a.speed > 0.4
    const t = clock.elapsedTime
    if (flying) group.current.position.y += Math.sin(r.a.phase) * 0.15
    else group.current.rotation.y += Math.sin(t * 0.7 + id.length) * 0.4 // looking around
    wings.current.forEach((w, i) => {
      if (!w) return
      const side = i === 0 ? 1 : -1
      w.rotation.z = side * (flying ? 0.3 + Math.sin(t * 24) * 0.9 : 0.15)
    })
  })
  return (
    <group ref={group} scale={0.9}>
      <mesh position={[0, 0.08, 0]} scale={[0.07, 0.07, 0.1]} castShadow>
        <sphereGeometry args={[1, 16, 12]} />
        <meshStandardMaterial color={body} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.06, 0.03]} scale={[0.055, 0.05, 0.07]}>
        <sphereGeometry args={[1, 12, 8]} />
        <meshStandardMaterial color={belly} roughness={0.6} />
      </mesh>
      <mesh position={[0, 0.15, 0.07]} scale={0.05} castShadow>
        <sphereGeometry args={[1, 14, 10]} />
        <meshStandardMaterial color={body} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.15, 0.125]} rotation={[Math.PI / 2, 0, 0]}>
        <coneGeometry args={[0.012, 0.035, 8]} />
        <meshStandardMaterial color="#f2b33d" />
      </mesh>
      {[1, -1].map((s) => (
        <mesh key={s} position={[s * 0.022, 0.165, 0.11]} scale={0.009}>
          <sphereGeometry args={[1, 8, 6]} />
          <meshStandardMaterial color="#111" />
        </mesh>
      ))}
      {[1, -1].map((s, i) => (
        <group key={s} ref={(g) => void (wings.current[i] = g)} position={[s * 0.06, 0.1, 0]}>
          <mesh position={[s * 0.05, 0, -0.01]} scale={[0.07, 0.015, 0.06]}>
            <sphereGeometry args={[1, 10, 6]} />
            <meshStandardMaterial color={body} roughness={0.5} />
          </mesh>
        </group>
      ))}
      <mesh position={[0, 0.08, -0.12]} rotation={[-0.3, 0, 0]} scale={[0.04, 0.01, 0.06]}>
        <sphereGeometry args={[1, 8, 6]} />
        <meshStandardMaterial color={body} />
      </mesh>
    </group>
  )
}

function Rabbit({ id }: { id: string }) {
  const { group, update } = useFollow(id)
  const ears = useRef<Group>(null)
  useFrame(({ clock }, dt) => {
    const r = update(Math.min(dt, 0.1), () => 0)
    if (!r || !group.current) return
    const hop = r.a.speed > 0.2 ? Math.abs(Math.sin(r.a.phase * 1.2)) * 0.2 : 0
    group.current.position.y += hop
    if (ears.current) ears.current.rotation.x = -0.15 + Math.sin(clock.elapsedTime * 1.7) * 0.08
  })
  return (
    <group ref={group}>
      <mesh position={[0, 0.14, -0.03]} scale={[0.15, 0.14, 0.2]} castShadow>
        <sphereGeometry args={[1, 18, 14]} />
        <meshStandardMaterial color="#c9b49a" roughness={0.8} />
      </mesh>
      <mesh position={[0, 0.25, 0.15]} scale={[0.1, 0.095, 0.11]} castShadow>
        <sphereGeometry args={[1, 16, 12]} />
        <meshStandardMaterial color="#cfbca2" roughness={0.8} />
      </mesh>
      <group ref={ears} position={[0, 0.32, 0.12]}>
        {[1, -1].map((s) => (
          <group key={s} position={[s * 0.04, 0, 0]} rotation={[0, 0, s * -0.12]}>
            <mesh position={[0, 0.1, 0]} scale={[0.028, 0.1, 0.014]} castShadow>
              <sphereGeometry args={[1, 10, 8]} />
              <meshStandardMaterial color="#cfbca2" roughness={0.8} />
            </mesh>
            <mesh position={[0, 0.1, 0.008]} scale={[0.016, 0.075, 0.008]}>
              <sphereGeometry args={[1, 8, 6]} />
              <meshStandardMaterial color="#f2c4c4" roughness={0.8} />
            </mesh>
          </group>
        ))}
      </group>
      {[1, -1].map((s) => (
        <mesh key={s} position={[s * 0.045, 0.27, 0.24]} scale={0.016}>
          <sphereGeometry args={[1, 8, 6]} />
          <meshStandardMaterial color="#1a120c" roughness={0.2} />
        </mesh>
      ))}
      <mesh position={[0, 0.235, 0.26]} scale={0.012}>
        <sphereGeometry args={[1, 8, 6]} />
        <meshStandardMaterial color="#e48a9a" />
      </mesh>
      <mesh position={[0, 0.16, -0.23]} scale={0.05}>
        <sphereGeometry args={[1, 10, 8]} />
        <meshStandardMaterial color="#ffffff" roughness={0.9} />
      </mesh>
    </group>
  )
}

/** The creatures who share his world. */
export function Companions() {
  const list = useWorld(useShallow((s) => s.companions.map((c) => `${c.id}:${c.species}`)))
  return (
    <>
      {list.map((key) => {
        const [id, species] = key.split(':')
        if (species === 'frog') return <Frog key={id} id={id} />
        if (species === 'bird') return <Bird key={id} id={id} />
        if (species === 'rabbit') return <Rabbit key={id} id={id} />
        return null
      })}
    </>
  )
}
