import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import {
  AdditiveBlending,
  CircleGeometry,
  Color,
  DoubleSide,
  Group,
  InstancedMesh,
  Mesh,
  MeshBasicMaterial,
  Object3D,
  Vector3,
} from 'three'
import { useShallow } from 'zustand/react/shallow'
import type { SurpriseView } from '../net/connection'
import { mulberry32 } from '../sim/math'
import { groundY } from '../sim/terrain'
import { useWorld } from '../state/world'

/** Stable per-id randomness, so a butterfly keeps its colors and flight path. */
function seeded(id: string) {
  let h = 0
  for (const ch of id) h = (Math.imul(h, 31) + ch.charCodeAt(0)) | 0
  return mulberry32(h)
}

const WING_COLORS = ['#ff9ec4', '#ffd45c', '#9fd8ff', '#c7a6ff', '#ffb36b']
const wingGeo = new CircleGeometry(1, 16)

function Butterfly({ s }: { s: SurpriseView }) {
  const group = useRef<Group>(null)
  const left = useRef<Group>(null)
  const right = useRef<Group>(null)
  const { color, phase, radius } = useMemo(() => {
    const r = seeded(s.id)
    return {
      color: WING_COLORS[Math.floor(r() * WING_COLORS.length)],
      phase: r() * 10,
      radius: 0.8 + r() * 0.8,
    }
  }, [s.id])

  useFrame(({ clock }) => {
    const t = clock.elapsedTime + phase
    const g = group.current
    if (!g) return
    const x = s.x + Math.sin(t * 0.7) * radius
    const z = s.z + Math.cos(t * 0.5) * radius
    g.position.set(x, groundY(x, z) + 0.7 + Math.sin(t * 2.3) * 0.18, z)
    g.rotation.y = Math.atan2(Math.cos(t * 0.7) * 0.7, -Math.sin(t * 0.5) * 0.5)
    const flap = Math.sin(t * 22) * 1.1
    if (left.current) left.current.rotation.y = flap
    if (right.current) right.current.rotation.y = -flap
  })

  return (
    <group ref={group} scale={0.1}>
      {[left, right].map((ref, i) => (
        <group key={i} ref={ref}>
          <mesh geometry={wingGeo} position={[i === 0 ? 0.9 : -0.9, 0.3, 0]} scale={[1, 1.3, 1]}>
            <meshStandardMaterial color={color} side={DoubleSide} roughness={0.5} />
          </mesh>
          <mesh geometry={wingGeo} position={[i === 0 ? 0.7 : -0.7, -0.7, 0]} scale={0.7}>
            <meshStandardMaterial color={color} side={DoubleSide} roughness={0.5} />
          </mesh>
        </group>
      ))}
      <mesh scale={[0.15, 0.15, 0.9]} rotation={[Math.PI / 2, 0, 0]}>
        <capsuleGeometry args={[1, 1, 4, 8]} />
        <meshStandardMaterial color="#3b2a20" />
      </mesh>
    </group>
  )
}

const FLIES = 36

function Fireflies({ s }: { s: SurpriseView }) {
  const mesh = useRef<InstancedMesh>(null)
  const flies = useMemo(() => {
    const r = seeded(s.id)
    return Array.from({ length: FLIES }, () => ({
      a: r() * Math.PI * 2,
      rad: 0.5 + r() * 3,
      h: 0.3 + r() * 1.4,
      speed: 0.2 + r() * 0.4,
      blink: r() * 10,
    }))
  }, [s.id])
  const dummy = useMemo(() => new Object3D(), [])

  useFrame(({ clock }) => {
    const m = mesh.current
    if (!m) return
    const t = clock.elapsedTime
    flies.forEach((f, i) => {
      const a = f.a + t * f.speed
      const x = s.x + Math.cos(a) * f.rad
      const z = s.z + Math.sin(a) * f.rad
      dummy.position.set(x, groundY(x, z) + f.h + Math.sin(t * 1.3 + f.blink) * 0.2, z)
      const glow = Math.max(0, Math.sin(t * 2.2 + f.blink)) ** 3
      dummy.scale.setScalar(0.025 + glow * 0.035)
      dummy.updateMatrix()
      m.setMatrixAt(i, dummy.matrix)
    })
    m.instanceMatrix.needsUpdate = true
  })

  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, FLIES]} frustumCulled={false}>
      <sphereGeometry args={[1, 8, 6]} />
      <meshBasicMaterial color="#fff38a" toneMapped={false} fog={false} />
    </instancedMesh>
  )
}

/** A bright streak across the sky, positioned relative to wherever you're looking from. */
function ShootingStar({ s }: { s: SurpriseView }) {
  const mesh = useRef<Mesh>(null)
  const born = useRef<number | null>(null)
  const path = useMemo(() => {
    const r = seeded(s.id)
    const az = r() * Math.PI * 2
    const dir = new Vector3(Math.cos(az), 0, Math.sin(az))
    return {
      start: dir.clone().multiplyScalar(90).add(new Vector3(0, 70 + r() * 20, 0)),
      velocity: new Vector3(-dir.z, -0.35, dir.x).multiplyScalar(70),
    }
  }, [s.id])
  const mat = useMemo(
    () =>
      new MeshBasicMaterial({
        color: new Color('#fffbe6'),
        transparent: true,
        blending: AdditiveBlending,
        depthWrite: false,
        fog: false,
      }),
    [],
  )

  useFrame(({ clock, camera }) => {
    const m = mesh.current
    if (!m) return
    born.current ??= clock.elapsedTime
    const age = clock.elapsedTime - born.current
    const life = 1.3
    m.visible = age < life
    const p = path.start.clone().addScaledVector(path.velocity, age / life).add(camera.position)
    m.position.copy(p)
    m.lookAt(p.clone().add(path.velocity))
    mat.opacity = Math.sin(Math.min(1, age / life) * Math.PI)
  })

  return (
    <mesh ref={mesh} material={mat} frustumCulled={false}>
      <boxGeometry args={[0.35, 0.35, 14]} />
    </mesh>
  )
}

/** Everything the world is offering right now. Seeds render with the other objects. */
export function Surprises() {
  // Re-render only when the set of surprises changes, not every snapshot.
  const ids = useWorld(useShallow((st) => st.surprises.map((x) => `${x.id}:${x.kind}`)))
  const byId = useWorld.getState().surprises
  return (
    <>
      {ids.map((key) => {
        const s = byId.find((x) => `${x.id}:${x.kind}` === key)
        if (!s) return null
        switch (s.kind) {
          case 'butterfly':
            return <Butterfly key={s.id} s={s} />
          case 'fireflies':
            return <Fireflies key={s.id} s={s} />
          case 'shooting_star':
            return <ShootingStar key={s.id} s={s} />
          default:
            return null
        }
      })}
    </>
  )
}
