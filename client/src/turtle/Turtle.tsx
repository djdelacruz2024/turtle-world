import { useFrame } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  CylinderGeometry,
  Group,
  Mesh,
  MeshPhysicalMaterial,
  MeshStandardMaterial,
  Quaternion,
  SphereGeometry,
  Vector3,
} from 'three'
import { FACES, type FaceParams, type Pose } from '../sim/expressions'
import { lerp, smoothstep } from '../sim/math'
import { groundY } from '../sim/terrain'
import { useWorld } from '../state/world'
import { HeadWear, NeckWear } from './Outfit'

/*
 * A procedural cartoon turtle. Everything is built from primitives so there
 * are no asset files; a rigged GLB can replace this component later as long
 * as it reads the same store state.
 *
 * Local space: +z is forward, +y is up, the feet rest on y = 0.
 */

const SKIN = new MeshStandardMaterial({ color: '#a6d870', roughness: 0.55 })
const SKIN_DARK = new MeshStandardMaterial({ color: '#8cc35a', roughness: 0.6 })
const SHELL = new MeshPhysicalMaterial({
  color: '#3f8f5a',
  roughness: 0.45,
  clearcoat: 0.7,
  clearcoatRoughness: 0.35,
})
const SCUTE = new MeshPhysicalMaterial({
  color: '#6dbb72',
  roughness: 0.4,
  clearcoat: 0.8,
  clearcoatRoughness: 0.3,
})
const SCUTE_EDGE = new MeshStandardMaterial({ color: '#2c6a43', roughness: 0.6 })
const RIM = new MeshStandardMaterial({ color: '#d8b46a', roughness: 0.5 })
const BELLY = new MeshStandardMaterial({ color: '#f3e4b5', roughness: 0.6 })
const EYE_WHITE = new MeshPhysicalMaterial({ color: '#ffffff', roughness: 0.15, clearcoat: 1 })
const IRIS = new MeshStandardMaterial({ color: '#6b4221', roughness: 0.3 })
const PUPIL = new MeshStandardMaterial({ color: '#140b06', roughness: 0.2 })
const GLINT = new MeshStandardMaterial({ color: '#ffffff', emissive: '#ffffff', emissiveIntensity: 1 })
const CHEEK = new MeshStandardMaterial({
  color: '#ff8fa6',
  roughness: 0.7,
  transparent: true,
  opacity: 0.5,
  depthWrite: false,
})
const MOUTH = new MeshStandardMaterial({ color: '#3b2216', roughness: 0.6 })

// Shell ellipsoid (semi-axes) and center.
const SHELL_A = 0.5
const SHELL_B = 0.36
const SHELL_C = 0.58
const SHELL_Y = 0.38

interface Scute {
  position: Vector3
  quaternion: Quaternion
  radius: number
}

/** Hexagonal plates laid over the shell surface in rings. */
function buildScutes(): Scute[] {
  const rings: { theta: number; count: number; radius: number; offset: number }[] = [
    { theta: 0, count: 1, radius: 0.15, offset: 0 },
    { theta: 0.72, count: 6, radius: 0.13, offset: 0 },
    { theta: 1.22, count: 10, radius: 0.1, offset: 0.3 },
  ]
  const up = new Vector3(0, 1, 0)
  const out: Scute[] = []
  for (const ring of rings) {
    for (let i = 0; i < ring.count; i++) {
      const phi = (i / ring.count) * Math.PI * 2 + ring.offset
      const d = new Vector3(
        Math.sin(ring.theta) * Math.cos(phi),
        Math.cos(ring.theta),
        Math.sin(ring.theta) * Math.sin(phi),
      )
      const position = new Vector3(d.x * SHELL_A, d.y * SHELL_B + SHELL_Y, d.z * SHELL_C)
      const normal = new Vector3(d.x / SHELL_A, d.y / SHELL_B, d.z / SHELL_C).normalize()
      out.push({
        position: position.addScaledVector(normal, 0.004),
        quaternion: new Quaternion().setFromUnitVectors(up, normal),
        radius: ring.radius,
      })
    }
  }
  return out
}

const HIP_Y = 0.3
const LEGS: { x: number; z: number; pair: 0 | 1 }[] = [
  { x: 0.34, z: 0.32, pair: 0 }, // front left
  { x: -0.34, z: 0.32, pair: 1 }, // front right
  { x: 0.34, z: -0.3, pair: 1 }, // back left
  { x: -0.34, z: -0.3, pair: 0 }, // back right
]

/** Eyelid rotation for an openness value (0 closed .. 1 open). */
const lidAngle = (open: number) => lerp(1.5, -1.35, open)

export function Turtle() {
  const root = useRef<Group>(null)
  const body = useRef<Group>(null)
  const shell = useRef<Group>(null)
  const head = useRef<Group>(null)
  const tail = useRef<Mesh>(null)
  const legs = useRef<(Group | null)[]>([])
  const lids = useRef<(Mesh | null)[]>([])
  const gazes = useRef<(Group | null)[]>([])
  const pupils = useRef<(Group | null)[]>([])
  const cheeks = useRef<(Mesh | null)[]>([])
  const smile = useRef<Mesh>(null)
  const oMouth = useRef<Mesh>(null)
  const zzz = useRef<Group>(null)
  const glints = useRef<(Mesh | null)[]>([])

  const scutes = useMemo(buildScutes, [])
  const geo = useMemo(
    () => ({
      hex: new CylinderGeometry(1, 1, 0.035, 6),
      hexEdge: new CylinderGeometry(1, 1, 0.03, 6),
      sphere: new SphereGeometry(1, 32, 24),
      lid: new SphereGeometry(1, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2),
    }),
    [],
  )

  const anim = useRef({
    phase: 0,
    blinkIn: 2,
    blink: 0,
    face: { ...FACES.content } as FaceParams,
    lookYaw: 0,
    lookTarget: 0,
    lookTimer: 2,
    // How far into each pose he is, 0..1, so poses ease in and out.
    pose: { look_up: 0, sit: 0, sleep: 0, swim: 0 } as Record<Pose, number>,
  })

  useLayoutEffect(() => {
    root.current?.traverse((o) => {
      const m = o as Mesh
      if (m.isMesh && !(m.material as MeshStandardMaterial).transparent) {
        o.castShadow = true
        o.receiveShadow = true
      }
    })
  }, [])

  useFrame((state, rawDt) => {
    const dt = Math.min(rawDt, 0.1)
    const s = useWorld.getState()
    const a = anim.current
    const t = state.clock.elapsedTime
    const b = s.body
    if (!root.current || !body.current || !head.current || !shell.current) return

    // --- Placement: follow the ground and tilt to the slope.
    const fx = Math.sin(b.heading) * 0.4
    const fz = Math.cos(b.heading) * 0.4
    const pitch = Math.atan2(groundY(b.x + fx, b.z + fz) - groundY(b.x - fx, b.z - fz), 0.8)
    root.current.position.set(b.x, groundY(b.x, b.z), b.z)
    root.current.rotation.set(-pitch, b.heading, 0, 'YXZ')

    // --- Poses ease in and out.
    const pk = 1 - Math.exp(-dt * 3)
    for (const p of Object.keys(a.pose) as Pose[]) a.pose[p] = lerp(a.pose[p], s.pose === p ? 1 : 0, pk)
    const { sleep, sit, swim } = a.pose
    const lookUp = a.pose.look_up
    const settled = Math.max(sleep, sit * 0.7) // how low he's tucked down

    // --- Gait: diagonal leg pairs, body bob, shell sway. Paddling when swimming.
    const speed = Math.abs(b.speed)
    const moving = smoothstep(0.02, 0.4, speed)
    const running = smoothstep(1.8, 2.8, speed)
    a.phase += dt * (speed * 6 + swim * 3)
    const swing = Math.sin(a.phase)
    const stride = Math.max(moving, swim * 0.6)
    legs.current.forEach((leg, i) => {
      if (!leg) return
      const sign = LEGS[i].pair === 0 ? 1 : -1
      leg.rotation.x = sign * swing * lerp(0.55, 0.8, running) * stride
      // Tucked: legs splay out flat beside the shell.
      leg.rotation.z = Math.sign(LEGS[i].x) * (0.15 + 0.9 * settled)
      leg.position.y = HIP_Y + Math.max(0, sign * Math.cos(a.phase)) * 0.07 * moving
    })
    const breathRate = lerp(2.2, 1.1, sleep)
    const breathe = Math.sin(t * breathRate) * lerp(0.012, 0.022, sleep)
    body.current.position.y =
      Math.abs(swing) * lerp(0.025, 0.06, running) * moving - 0.13 * settled + Math.sin(t * 1.6) * 0.015 * swim
    body.current.rotation.z = swing * 0.05 * moving
    body.current.rotation.x = running * 0.12 - lookUp * 0.08 // lean into a run, lean back to look up
    shell.current.scale.set(1 + breathe, 1 + breathe * 1.5, 1 + breathe)
    if (tail.current) tail.current.rotation.y = Math.sin(a.phase * 2) * 0.5 * stride

    // --- Floating Z's while he sleeps.
    if (zzz.current) {
      zzz.current.visible = sleep > 0.5
      zzz.current.children.forEach((z, i) => {
        const p = (t * 0.35 + i / 3) % 1
        z.position.set(0.25 + p * 0.25, 0.75 + p * 0.7, 0.55)
        z.scale.setScalar(0.5 + p * 0.6)
        z.rotation.z = Math.sin(t + i) * 0.2
        const opacity = Math.sin(p * Math.PI) * 0.9
        z.traverse((o) => {
          if ((o as Mesh).isMesh) ((o as Mesh).material as MeshStandardMaterial).opacity = opacity
        })
      })
    }

    // --- Head: bob while walking, look around while idle.
    a.lookTimer -= dt
    if (a.lookTimer <= 0) {
      a.lookTarget = moving < 0.1 ? (Math.random() - 0.5) * 1.1 : 0
      a.lookTimer = 1.5 + Math.random() * 3
    }
    a.lookYaw = lerp(a.lookYaw, a.lookTarget, 1 - Math.exp(-dt * 3))
    const awake = 1 - sleep
    let headPitch =
      Math.sin(a.phase * 2) * 0.06 * moving + a.face.droop - lookUp * (0.65 + Math.sin(t * 0.4) * 0.05)
    let headYaw = a.lookYaw * awake * (1 - lookUp * 0.6) + lookUp * Math.sin(t * 0.25) * 0.35
    let headForward = 0
    let hop = 0
    let squash = 1

    // --- Emotes layer on top.
    const e = s.emote
    if (e) {
      const p = e.elapsed / e.duration
      switch (e.kind) {
        case 'hop': {
          const air = smoothstep(0.15, 0.25, p) * (1 - smoothstep(0.85, 0.95, p))
          const q = (p - 0.2) / 0.7
          hop = air * Math.max(0, 4 * q * (1 - q)) * 0.4
          squash = p < 0.2 ? 1 - Math.sin((p / 0.2) * Math.PI) * 0.15 : 1 + air * 0.06
          break
        }
        case 'sniff':
          headPitch = 0.4 + Math.sin(t * 20) * 0.05
          headForward = 0.06
          headYaw = Math.sin(t * 2) * 0.15
          break
        case 'lookUp':
          headPitch = -0.55 * Math.sin(Math.min(1, p * 3) * (Math.PI / 2))
          headYaw = Math.sin(p * Math.PI * 2) * 0.3
          break
        case 'nod':
          headPitch = Math.sin(p * Math.PI * 4) * 0.25
          break
      }
    }
    root.current.position.y += hop
    root.current.scale.set(1 / Math.sqrt(squash), squash, 1 / Math.sqrt(squash))

    // --- Face: blend toward the current expression, then blink.
    const expr = s.expression
    const target = FACES[expr]
    const k = 1 - Math.exp(-dt * 6)
    const f = a.face
    for (const key of Object.keys(f) as (keyof FaceParams)[]) {
      f[key] = lerp(f[key], target[key], k)
    }
    a.blinkIn -= dt
    if (a.blinkIn <= 0) {
      a.blink = 1
      a.blinkIn = 2 + Math.random() * 3.5
    }
    a.blink = Math.max(0, a.blink - dt * 7)
    const closing = a.blink > 0 ? Math.sin((1 - a.blink) * Math.PI) : 0

    head.current.rotation.set(headPitch, headYaw, f.tilt)
    head.current.position.z = 0.5 + headForward
    const lidOpen = f.lid * (1 - closing)
    lids.current.forEach((lid) => lid && (lid.rotation.x = lidAngle(lidOpen)))
    // Closed eyes can't catch the light.
    glints.current.forEach((g) => g && (g.visible = lidOpen > 0.3))
    pupils.current.forEach((p) => p && p.scale.setScalar(f.pupil))
    // Eyes glance the way the head is turning, which reads as intention.
    gazes.current.forEach((g) => g && (g.rotation.y = headYaw * 0.4))
    cheeks.current.forEach((c) => c && ((c.material as MeshStandardMaterial).opacity = f.blush * 0.6))
    if (smile.current) {
      // Negative smile flips the arc into a frown, nudged down so it sits where the smile was.
      const curve = Math.sign(f.smile || 1) * Math.max(0.05, Math.abs(f.smile)) * (1 - f.oMouth)
      smile.current.scale.set(1, curve, 1)
      smile.current.position.y = -0.072 - Math.max(0, -f.smile) * 0.05
    }
    if (oMouth.current) oMouth.current.scale.setScalar(Math.max(0.001, f.oMouth))
  })

  return (
    <group ref={root}>
      <group ref={body}>
        {/* Shell */}
        <group ref={shell}>
          <mesh
            geometry={geo.sphere}
            material={SHELL}
            position={[0, SHELL_Y, 0]}
            scale={[SHELL_A, SHELL_B, SHELL_C]}
          />
          {scutes.map((sc, i) => (
            <group key={i} position={sc.position} quaternion={sc.quaternion}>
              <mesh
                geometry={geo.hexEdge}
                material={SCUTE_EDGE}
                scale={[sc.radius * 1.12, 1, sc.radius * 1.12]}
              />
              <mesh
                geometry={geo.hex}
                material={SCUTE}
                position={[0, 0.006, 0]}
                scale={[sc.radius, 1, sc.radius]}
              />
            </group>
          ))}
          <mesh position={[0, SHELL_Y - 0.03, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[1, SHELL_C / SHELL_A, 1]} material={RIM}>
            <torusGeometry args={[SHELL_A * 0.99, 0.055, 12, 48]} />
          </mesh>
          <mesh
            geometry={geo.sphere}
            material={BELLY}
            position={[0, 0.3, 0]}
            scale={[0.47, 0.12, 0.55]}
          />
        </group>

        {/* Neck + head. The head group pivots at the base of the neck. */}
        <mesh position={[0, 0.43, 0.46]} rotation={[Math.PI / 2.6, 0, 0]} material={SKIN}>
          <capsuleGeometry args={[0.12, 0.12, 6, 16]} />
        </mesh>
        <group ref={head} position={[0, 0.45, 0.5]}>
          <group position={[0, 0.14, 0.2]}>
            <mesh geometry={geo.sphere} material={SKIN} scale={[0.29, 0.267, 0.2755]} />
            {[1, -1].map((side, i) => (
              <group key={side} position={[side * 0.125, 0.07, 0.2]}>
                <mesh geometry={geo.sphere} material={EYE_WHITE} scale={0.1} />
                <group ref={(g) => void (gazes.current[i] = g)}>
                  <group ref={(g) => void (pupils.current[i] = g)} position={[0, 0, 0.074]}>
                    <mesh geometry={geo.sphere} material={IRIS} scale={[0.074, 0.078, 0.034]} />
                    <mesh
                      geometry={geo.sphere}
                      material={PUPIL}
                      position={[0, 0, 0.016]}
                      scale={[0.05, 0.054, 0.026]}
                    />
                  </group>
                </group>
                {/* Catchlights reflect the light, so they stay put while the eye looks around. */}
                <mesh
                  ref={(m) => void (glints.current[i * 2] = m)}
                  geometry={geo.sphere}
                  material={GLINT}
                  position={[0.028, 0.034, 0.104]}
                  scale={0.022}
                />
                <mesh
                  ref={(m) => void (glints.current[i * 2 + 1] = m)}
                  geometry={geo.sphere}
                  material={GLINT}
                  position={[-0.024, -0.026, 0.104]}
                  scale={0.01}
                />
                <mesh
                  ref={(m) => void (lids.current[i] = m)}
                  geometry={geo.lid}
                  material={SKIN_DARK}
                  scale={0.107}
                />
              </group>
            ))}
            {[1, -1].map((side, i) => (
              <mesh
                key={side}
                ref={(m) => void (cheeks.current[i] = m)}
                geometry={geo.sphere}
                material={CHEEK.clone()}
                position={[side * 0.2, -0.045, 0.19]}
                rotation={[0, side * 0.75, 0]}
                scale={[0.055, 0.035, 0.02]}
              />
            ))}
            {[1, -1].map((side) => (
              <mesh key={side} geometry={geo.sphere} material={PUPIL} position={[side * 0.035, -0.005, 0.27]} scale={0.009} />
            ))}
            <mesh ref={smile} position={[0, -0.072, 0.262]} rotation={[0, 0, Math.PI]} material={MOUTH}>
              <torusGeometry args={[0.05, 0.011, 8, 24, Math.PI]} />
            </mesh>
            <mesh ref={oMouth} position={[0, -0.09, 0.255]} material={MOUTH}>
              <torusGeometry args={[0.028, 0.012, 8, 20]} />
            </mesh>
            <HeadWear />
          </group>
        </group>

        {/* Legs: each group pivots at the hip. */}
        {LEGS.map((leg, i) => (
          <group
            key={i}
            ref={(g) => void (legs.current[i] = g)}
            position={[leg.x, HIP_Y, leg.z]}
            rotation={[0, 0, Math.sign(leg.x) * 0.15]}
          >
            <mesh position={[0, -0.12, 0]} material={SKIN}>
              <capsuleGeometry args={[0.095, 0.1, 6, 12]} />
            </mesh>
            <mesh geometry={geo.sphere} material={SKIN} position={[0, -0.245, 0.035]} scale={[0.12, 0.065, 0.15]} />
            {[-0.05, 0, 0.05].map((tx) => (
              <mesh key={tx} geometry={geo.sphere} material={BELLY} position={[tx, -0.25, 0.165]} scale={0.022} />
            ))}
          </group>
        ))}

        <NeckWear />

        {/* Z's while sleeping */}
        <group ref={zzz} visible={false}>
          {[0, 1, 2].map((i) => (
            <group key={i}>
              <Zee />
            </group>
          ))}
        </group>

        {/* Tail */}
        <mesh ref={tail} position={[0, 0.3, -0.56]} rotation={[-Math.PI / 2 - 0.3, 0, 0]} material={SKIN}>
          <coneGeometry args={[0.06, 0.18, 12]} />
        </mesh>
      </group>
    </group>
  )
}

const Z_MAT = new MeshStandardMaterial({
  color: '#ffffff',
  emissive: '#cfd8ff',
  emissiveIntensity: 0.6,
  transparent: true,
  opacity: 0,
  depthWrite: false,
})

/** A little "Z" from three bars. Shares one material per Z so each can fade on its own. */
function Zee() {
  const mat = useMemo(() => Z_MAT.clone(), [])
  return (
    <group scale={0.12}>
      <mesh material={mat} position={[0, 0.5, 0]}>
        <boxGeometry args={[1, 0.18, 0.12]} />
      </mesh>
      <mesh material={mat} rotation={[0, 0, Math.atan2(1, 1) * 1.05]}>
        <boxGeometry args={[1.35, 0.18, 0.12]} />
      </mesh>
      <mesh material={mat} position={[0, -0.5, 0]}>
        <boxGeometry args={[1, 0.18, 0.12]} />
      </mesh>
    </group>
  )
}
