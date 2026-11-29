import { useEffect, useMemo } from 'react'
import { CanvasTexture, SRGBColorSpace } from 'three'
import { drawPainting, type PaintingView } from '../art/paint'
import type { WorldObject } from '../sim/objects'
import { heightAt } from '../sim/terrain'
import { useWorld } from '../state/world'

const WOOD = '#b07a4a'
const WOOD_DARK = '#8a5a35'

/** His dresser: a little wooden chest of drawers with a round mirror. */
export function Dresser({ obj, events }: { obj: WorldObject; events: object }) {
  return (
    <group position={[obj.x, heightAt(obj.x, obj.z), obj.z]} rotation={[0, obj.rotation, 0]} {...events}>
      <mesh position={[0, 0.32, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.8, 0.64, 0.42]} />
        <meshStandardMaterial color={WOOD} roughness={0.7} />
      </mesh>
      {[0.16, 0.42].map((y) => (
        <group key={y}>
          <mesh position={[0, y, 0.215]}>
            <boxGeometry args={[0.7, 0.2, 0.02]} />
            <meshStandardMaterial color={WOOD_DARK} roughness={0.7} />
          </mesh>
          <mesh position={[0, y, 0.235]}>
            <sphereGeometry args={[0.025, 10, 8]} />
            <meshStandardMaterial color="#e8c070" metalness={0.5} roughness={0.3} />
          </mesh>
        </group>
      ))}
      <mesh position={[0, 0.95, -0.12]}>
        <torusGeometry args={[0.2, 0.03, 10, 28]} />
        <meshStandardMaterial color={WOOD_DARK} roughness={0.6} />
      </mesh>
      <mesh position={[0, 0.95, -0.125]}>
        <circleGeometry args={[0.19, 28]} />
        <meshStandardMaterial color="#cfe6f5" metalness={0.7} roughness={0.08} />
      </mesh>
      <mesh position={[0, 0.7, -0.12]}>
        <boxGeometry args={[0.05, 0.12, 0.04]} />
        <meshStandardMaterial color={WOOD_DARK} />
      </mesh>
    </group>
  )
}

/** His easel, showing the latest thing he painted. */
export function Easel({ obj, events }: { obj: WorldObject; events: object }) {
  const latest = useWorld((s) => s.latestPainting)
  const texture = useMemo(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 240
    canvas.height = 180
    const ctx = canvas.getContext('2d')
    if (ctx) {
      ctx.fillStyle = '#fbf6ea'
      ctx.fillRect(0, 0, 240, 180)
    }
    const t = new CanvasTexture(canvas)
    t.colorSpace = SRGBColorSpace
    return t
  }, [])

  useEffect(() => {
    if (!latest) return
    let alive = true
    fetch('/api/paintings?limit=1')
      .then((r) => r.json())
      .then(([p]: PaintingView[]) => {
        const ctx = (texture.image as HTMLCanvasElement).getContext('2d')
        if (alive && p && ctx) {
          drawPainting(ctx, p.spec)
          texture.needsUpdate = true
        }
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [latest, texture])

  return (
    <group position={[obj.x, heightAt(obj.x, obj.z), obj.z]} rotation={[0, obj.rotation, 0]} {...events}>
      {[-0.25, 0.25].map((x) => (
        <mesh key={x} position={[x, 0.55, 0.05]} rotation={[0.12, 0, x > 0 ? -0.08 : 0.08]} castShadow>
          <cylinderGeometry args={[0.025, 0.03, 1.15, 6]} />
          <meshStandardMaterial color={WOOD} roughness={0.8} />
        </mesh>
      ))}
      <mesh position={[0, 0.5, -0.2]} rotation={[-0.35, 0, 0]} castShadow>
        <cylinderGeometry args={[0.022, 0.026, 1.05, 6]} />
        <meshStandardMaterial color={WOOD} roughness={0.8} />
      </mesh>
      <mesh position={[0, 0.48, 0.1]}>
        <boxGeometry args={[0.62, 0.04, 0.08]} />
        <meshStandardMaterial color={WOOD_DARK} />
      </mesh>
      <group position={[0, 0.74, 0.1]} rotation={[-0.12, 0, 0]}>
        <mesh castShadow>
          <boxGeometry args={[0.66, 0.5, 0.03]} />
          <meshStandardMaterial color="#efe6d2" roughness={0.9} />
        </mesh>
        <mesh position={[0, 0, 0.017]}>
          <planeGeometry args={[0.6, 0.45]} />
          <meshStandardMaterial map={texture} roughness={0.85} />
        </mesh>
      </group>
    </group>
  )
}
