import type { ThreeEvent } from '@react-three/fiber'
import { useFrame } from '@react-three/fiber'
import { useMemo, useRef } from 'react'
import { CircleGeometry, Color, Float32BufferAttribute, Group, PlaneGeometry } from 'three'
import { mulberry32, smoothstep } from '../sim/math'
import { heightAt, POND, WATER_LEVEL } from '../sim/terrain'
import { useWorld } from '../state/world'

const SIZE = 90
const SEGMENTS = 180

/** A click that wasn't really a camera drag. */
export const isClick = (e: ThreeEvent<MouseEvent>) => e.delta < 6

export function Terrain() {
  const geometry = useMemo(() => {
    const g = new PlaneGeometry(SIZE, SIZE, SEGMENTS, SEGMENTS)
    g.rotateX(-Math.PI / 2)
    const pos = g.attributes.position
    const colors: number[] = []
    const grass = new Color('#7cc35b')
    const grassDeep = new Color('#5fa648')
    const grassLight = new Color('#9bd66a')
    const sand = new Color('#e9d59c')
    const mud = new Color('#a89466')
    const col = new Color()
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i)
      const z = pos.getZ(i)
      const h = heightAt(x, z)
      pos.setY(i, h)
      const n = 0.5 + 0.5 * Math.sin(x * 0.9 + Math.sin(z * 0.7) * 2) * Math.cos(z * 1.1)
      col.copy(grassDeep).lerp(grassLight, n).lerp(grass, 0.4)
      const dPond = Math.hypot(x - POND.x, z - POND.z)
      const shore = 1 - smoothstep(POND.radius - 1.6, POND.radius + 0.4, dPond)
      col.lerp(sand, shore)
      if (h < WATER_LEVEL) col.lerp(mud, smoothstep(WATER_LEVEL, WATER_LEVEL - 0.5, h))
      colors.push(col.r, col.g, col.b)
    }
    g.setAttribute('color', new Float32BufferAttribute(colors, 3))
    g.computeVertexNormals()
    return g
  }, [])

  const walkTo = useWorld((s) => s.walkTo)

  return (
    <mesh
      geometry={geometry}
      receiveShadow
      onClick={(e) => {
        if (!isClick(e)) return
        e.stopPropagation()
        walkTo({ x: e.point.x, z: e.point.z })
      }}
    >
      <meshStandardMaterial vertexColors roughness={0.95} />
    </mesh>
  )
}

export function Pond() {
  const pads = useMemo(() => {
    const rand = mulberry32(7)
    return Array.from({ length: 7 }, () => {
      const a = rand() * Math.PI * 2
      const r = 0.6 + rand() * 2.2
      return {
        x: POND.x + Math.cos(a) * r,
        z: POND.z + Math.sin(a) * r,
        rot: rand() * Math.PI * 2,
        s: 0.22 + rand() * 0.18,
        phase: rand() * 10,
        flower: rand() < 0.35,
      }
    })
  }, [])
  const padGeo = useMemo(() => new CircleGeometry(1, 24, 0.4, Math.PI * 2 - 0.8), [])
  const group = useRef<Group>(null)

  useFrame(({ clock }) => {
    group.current?.children.forEach((c, i) => {
      c.position.y = WATER_LEVEL + 0.012 + Math.sin(clock.elapsedTime * 1.3 + pads[i].phase) * 0.012
    })
  })

  return (
    <>
      <mesh position={[POND.x, WATER_LEVEL, POND.z]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[POND.radius, 64]} />
        <meshPhysicalMaterial
          color="#4fb7e0"
          roughness={0.08}
          metalness={0.1}
          clearcoat={1}
          transparent
          opacity={0.82}
        />
      </mesh>
      <group ref={group}>
        {pads.map((p, i) => (
          <group key={i} position={[p.x, WATER_LEVEL, p.z]} rotation={[0, p.rot, 0]}>
            <mesh geometry={padGeo} rotation={[-Math.PI / 2, 0, 0]} scale={p.s} receiveShadow>
              <meshStandardMaterial color="#4f9e45" roughness={0.6} side={2} />
            </mesh>
            {p.flower && (
              <mesh position={[0, 0.04, 0]} scale={[0.07, 0.05, 0.07]}>
                <sphereGeometry args={[1, 12, 8]} />
                <meshStandardMaterial color="#ffc2d6" roughness={0.5} />
              </mesh>
            )}
          </group>
        ))}
      </group>
    </>
  )
}
