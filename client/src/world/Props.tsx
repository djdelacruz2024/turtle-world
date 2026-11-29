import { Instance, Instances } from '@react-three/drei'
import type { ThreeEvent } from '@react-three/fiber'
import { useMemo } from 'react'
import type { WorldObject } from '../sim/objects'
import { heightAt } from '../sim/terrain'
import { useWorld } from '../state/world'
import { Bench, Dresser, Easel, Shelter } from './Studio'
import { isClick } from './Terrain'

const LEAF_COLORS = ['#5cb85c', '#7ac74f', '#4fa66a', '#8fcf5a']
const PINE_COLORS = ['#2f7d4f', '#3a8a57', '#2b6e48', '#357f52']
const ROCK_COLORS = ['#9aa0a6', '#8b8f94', '#a7a29a', '#7f878c']
const PETAL_COLORS = ['#ff9ec4', '#ffd45c', '#b79cff', '#ffffff']

function useInteract(obj: WorldObject) {
  const visit = useWorld((s) => s.visit)
  return {
    onClick: (e: ThreeEvent<MouseEvent>) => {
      if (!isClick(e)) return
      e.stopPropagation()
      visit(obj)
    },
    onPointerOver: (e: ThreeEvent<PointerEvent>) => {
      e.stopPropagation()
      document.body.style.cursor = 'pointer'
    },
    onPointerOut: () => {
      document.body.style.cursor = 'auto'
    },
  }
}

function Tree({ obj }: { obj: WorldObject }) {
  const events = useInteract(obj)
  const leaf = LEAF_COLORS[obj.variant]
  return (
    <group position={[obj.x, heightAt(obj.x, obj.z), obj.z]} rotation={[0, obj.rotation, 0]} scale={obj.scale} {...events}>
      <mesh position={[0, 0.7, 0]} castShadow>
        <cylinderGeometry args={[0.13, 0.2, 1.4, 10]} />
        <meshStandardMaterial color="#8a5a3b" roughness={0.9} />
      </mesh>
      {[
        [0, 1.75, 0, 0.85],
        [0.45, 1.45, 0.15, 0.55],
        [-0.35, 1.5, -0.25, 0.6],
        [0.05, 2.3, 0.05, 0.55],
      ].map(([x, y, z, r], i) => (
        <mesh key={i} position={[x, y, z]} scale={r} castShadow>
          <sphereGeometry args={[1, 20, 14]} />
          <meshStandardMaterial color={leaf} roughness={0.75} />
        </mesh>
      ))}
    </group>
  )
}

function Pine({ obj }: { obj: WorldObject }) {
  const events = useInteract(obj)
  const color = PINE_COLORS[obj.variant]
  return (
    <group position={[obj.x, heightAt(obj.x, obj.z), obj.z]} rotation={[0, obj.rotation, 0]} scale={obj.scale} {...events}>
      <mesh position={[0, 0.35, 0]} castShadow>
        <cylinderGeometry args={[0.1, 0.14, 0.7, 8]} />
        <meshStandardMaterial color="#7a4e33" roughness={0.9} />
      </mesh>
      {[
        [1.1, 0.75, 1.2],
        [1.75, 0.6, 1.0],
        [2.3, 0.42, 0.8],
      ].map(([y, r, h], i) => (
        <mesh key={i} position={[0, y, 0]} castShadow>
          <coneGeometry args={[r, h, 12]} />
          <meshStandardMaterial color={color} roughness={0.8} />
        </mesh>
      ))}
    </group>
  )
}

function Rock({ obj }: { obj: WorldObject }) {
  const events = useInteract(obj)
  return (
    <mesh
      position={[obj.x, heightAt(obj.x, obj.z) + 0.12 * obj.scale, obj.z]}
      rotation={[0.3, obj.rotation, 0.2]}
      scale={[0.45 * obj.scale, 0.32 * obj.scale, 0.38 * obj.scale]}
      castShadow
      receiveShadow
      {...events}
    >
      <dodecahedronGeometry args={[1, 0]} />
      <meshStandardMaterial color={ROCK_COLORS[obj.variant]} roughness={0.85} flatShading />
    </mesh>
  )
}

function Bush({ obj }: { obj: WorldObject }) {
  const events = useInteract(obj)
  const leaf = LEAF_COLORS[(obj.variant + 1) % 4]
  return (
    <group position={[obj.x, heightAt(obj.x, obj.z), obj.z]} rotation={[0, obj.rotation, 0]} scale={obj.scale * 0.6} {...events}>
      {[
        [0, 0.45, 0, 0.55],
        [0.45, 0.35, 0.1, 0.4],
        [-0.4, 0.33, -0.1, 0.42],
        [0.05, 0.3, 0.42, 0.36],
      ].map(([x, y, z, r], i) => (
        <mesh key={i} position={[x, y, z]} scale={r} castShadow>
          <sphereGeometry args={[1, 16, 12]} />
          <meshStandardMaterial color={leaf} roughness={0.8} />
        </mesh>
      ))}
    </group>
  )
}

function Furniture({ obj }: { obj: WorldObject }) {
  const events = useInteract(obj)
  switch (obj.kind) {
    case 'dresser':
      return <Dresser obj={obj} events={events} />
    case 'easel':
      return <Easel obj={obj} events={events} />
    case 'bench':
      return <Bench obj={obj} events={events} />
    default:
      return <Shelter obj={obj} events={events} />
  }
}

/** A mysterious seed washed up by the pond. It glows faintly so he (and you) can spot it. */
function Seed({ obj }: { obj: WorldObject }) {
  const events = useInteract(obj)
  return (
    <group position={[obj.x, heightAt(obj.x, obj.z), obj.z]} rotation={[0.2, obj.rotation, 0.1]} {...events}>
      <mesh position={[0, 0.09, 0]} scale={[0.08, 0.1, 0.08]} castShadow>
        <sphereGeometry args={[1, 16, 12]} />
        <meshStandardMaterial color="#a0673a" emissive="#ffcf6b" emissiveIntensity={0.35} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.17, 0]} scale={[0.085, 0.04, 0.085]}>
        <sphereGeometry args={[1, 16, 8]} />
        <meshStandardMaterial color="#5e3b22" roughness={0.9} />
      </mesh>
      <mesh position={[0, 0.22, 0]} scale={[0.012, 0.04, 0.012]}>
        <cylinderGeometry args={[1, 1, 1, 6]} />
        <meshStandardMaterial color="#5e3b22" />
      </mesh>
    </group>
  )
}

/** Flowers are instanced: dozens of them cost three draw calls. */
function Flowers({ flowers }: { flowers: WorldObject[] }) {
  const visit = useWorld((s) => s.visit)
  const placed = useMemo(
    () => flowers.map((f) => ({ f, y: heightAt(f.x, f.z), s: f.scale * 1.3 })),
    [flowers],
  )
  return (
    <>
      <Instances limit={placed.length} castShadow>
        <cylinderGeometry args={[0.015, 0.02, 1, 5]} />
        <meshStandardMaterial color="#4e9a3c" />
        {placed.map(({ f, y, s }) => (
          <Instance key={f.id} position={[f.x, y + 0.15 * s, f.z]} scale={[s, 0.3 * s, s]} />
        ))}
      </Instances>
      <Instances limit={placed.length * 5} castShadow>
        <sphereGeometry args={[1, 10, 8]} />
        <meshStandardMaterial roughness={0.55} />
        {placed.flatMap(({ f, y, s }) =>
          Array.from({ length: 5 }, (_, k) => {
            const a = f.rotation + (k / 5) * Math.PI * 2
            return (
              <Instance
                key={`${f.id}-${k}`}
                color={PETAL_COLORS[f.variant]}
                position={[f.x + Math.cos(a) * 0.055 * s, y + 0.31 * s, f.z + Math.sin(a) * 0.055 * s]}
                scale={[0.05 * s, 0.02 * s, 0.05 * s]}
                onClick={(e) => {
                  if (!isClick(e)) return
                  e.stopPropagation()
                  visit(f)
                }}
              />
            )
          }),
        )}
      </Instances>
      <Instances limit={placed.length}>
        <sphereGeometry args={[1, 10, 8]} />
        <meshStandardMaterial color="#ffb02e" roughness={0.5} />
        {placed.map(({ f, y, s }) => (
          <Instance
            key={f.id}
            position={[f.x, y + 0.32 * s, f.z]}
            scale={0.035 * s}
            onClick={(e) => {
              if (!isClick(e)) return
              e.stopPropagation()
              visit(f)
            }}
          />
        ))}
      </Instances>
    </>
  )
}

export function Props() {
  const objects = useWorld((s) => s.objects)
  const flowers = useMemo(() => objects.filter((o) => o.kind === 'flower'), [objects])
  return (
    <>
      {objects.map((o) => {
        switch (o.kind) {
          case 'tree':
            return <Tree key={o.id} obj={o} />
          case 'pine':
            return <Pine key={o.id} obj={o} />
          case 'rock':
            return <Rock key={o.id} obj={o} />
          case 'bush':
            return <Bush key={o.id} obj={o} />
          case 'seed':
            return <Seed key={o.id} obj={o} />
          case 'dresser':
            return <Furniture key={o.id} obj={o} />
          case 'easel':
          case 'bench':
          case 'shelter':
            return <Furniture key={o.id} obj={o} />
          default:
            return null
        }
      })}
      <Flowers flowers={flowers} />
    </>
  )
}
