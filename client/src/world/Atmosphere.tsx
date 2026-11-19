import { Stars } from '@react-three/drei'
import { useFrame, useThree } from '@react-three/fiber'
import { useLayoutEffect, useMemo, useRef } from 'react'
import {
  BackSide,
  BufferAttribute,
  BufferGeometry,
  Color,
  DirectionalLight,
  Fog,
  Group,
  HemisphereLight,
  LineBasicMaterial,
  LineSegments,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  ShaderMaterial,
  Vector3,
} from 'three'
import { lightingAt, sunDirection } from '../sim/clock'
import { mulberry32 } from '../sim/math'
import { groundY } from '../sim/terrain'
import { rainAmount } from '../sim/weather'
import { useWorld } from '../state/world'

const skyVertex = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = normalize(position);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`
const skyFragment = /* glsl */ `
  uniform vec3 top;
  uniform vec3 bottom;
  uniform vec3 sunDir;
  uniform vec3 sunColor;
  uniform float sunVisible;
  varying vec3 vDir;
  void main() {
    float h = max(vDir.y, 0.0);
    vec3 col = mix(bottom, top, pow(h, 0.55));
    float d = max(dot(normalize(vDir), normalize(sunDir)), 0.0);
    col += sunColor * (pow(d, 600.0) * 1.5 + pow(d, 12.0) * 0.25) * sunVisible;
    gl_FragColor = vec4(col, 1.0);
  }
`

/** Sky dome, sun/moon light, hemisphere fill, fog, and stars — all driven by the clock. */
export function Atmosphere() {
  const scene = useThree((s) => s.scene)
  const sun = useRef<DirectionalLight>(null)
  const hemi = useRef<HemisphereLight>(null)
  const dome = useRef<Mesh>(null)
  const stars = useRef<Group>(null)
  const moon = useRef<Mesh>(null)
  const target = useMemo(() => new Object3D(), [])

  const skyMat = useMemo(
    () =>
      new ShaderMaterial({
        vertexShader: skyVertex,
        fragmentShader: skyFragment,
        side: BackSide,
        depthWrite: false,
        fog: false,
        uniforms: {
          top: { value: new Color() },
          bottom: { value: new Color() },
          sunDir: { value: new Vector3() },
          sunColor: { value: new Color('#fff3d6') },
          sunVisible: { value: 1 },
        },
      }),
    [],
  )

  useLayoutEffect(() => {
    scene.fog = new Fog('#c4e8ff', 28, 90)
    scene.add(target)
    if (sun.current) sun.current.target = target
    return () => {
      scene.fog = null
      scene.remove(target)
    }
  }, [scene, target])

  useFrame(({ camera }) => {
    const s = useWorld.getState()
    const L = lightingAt(s.timeOfDay, s.overcast)
    const focus = new Vector3(s.body.x, groundY(s.body.x, s.body.z), s.body.z)

    if (sun.current) {
      // Keep the shadow camera centered on the turtle so shadows stay crisp.
      target.position.copy(focus)
      sun.current.position.set(
        focus.x + L.lightDir[0] * 30,
        focus.y + Math.max(L.lightDir[1], 0.08) * 30,
        focus.z + L.lightDir[2] * 30,
      )
      sun.current.intensity = L.lightIntensity
      sun.current.color.set(L.lightColor)
    }
    if (hemi.current) {
      hemi.current.color.set(L.hemiSky)
      hemi.current.groundColor.set(L.hemiGround)
      hemi.current.intensity = L.hemiIntensity
    }
    const fog = scene.fog as Fog | null
    if (fog) {
      fog.color.set(L.fogColor)
      fog.near = L.fogNear
      fog.far = L.fogFar
    }

    skyMat.uniforms.top.value.set(L.skyTop)
    skyMat.uniforms.bottom.value.set(L.skyBottom)
    skyMat.uniforms.sunDir.value.set(...sunDirection(s.timeOfDay))
    skyMat.uniforms.sunVisible.value = 1 - s.overcast * 0.9
    dome.current?.position.copy(camera.position)

    if (stars.current) {
      stars.current.visible = L.starOpacity > 0.05
      stars.current.position.copy(camera.position)
    }
    if (moon.current) {
      const d = sunDirection(s.timeOfDay)
      moon.current.position.set(
        camera.position.x - d[0] * 140,
        camera.position.y - d[1] * 140,
        camera.position.z + d[2] * 140,
      )
      moon.current.visible = L.isNight
    }
  })

  return (
    <>
      <mesh ref={dome} material={skyMat} renderOrder={-1} frustumCulled={false}>
        <sphereGeometry args={[180, 32, 16]} />
      </mesh>
      <group ref={stars}>
        <Stars radius={150} depth={20} count={2500} factor={4} saturation={0.2} fade />
      </group>
      <mesh ref={moon}>
        <sphereGeometry args={[4, 24, 16]} />
        <meshBasicMaterial color="#f4f1de" fog={false} />
      </mesh>
      <hemisphereLight ref={hemi} />
      <directionalLight
        ref={sun}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-camera-left={-16}
        shadow-camera-right={16}
        shadow-camera-top={16}
        shadow-camera-bottom={-16}
        shadow-camera-near={1}
        shadow-camera-far={80}
        shadow-bias={-0.0004}
        shadow-normalBias={0.02}
      />
    </>
  )
}

/** Puffy cartoon clouds that drift and grey out with the weather. */
export function Clouds() {
  const clouds = useMemo(() => {
    const rand = mulberry32(99)
    return Array.from({ length: 16 }, () => {
      const a = rand() * Math.PI * 2
      const r = 12 + rand() * 45
      return {
        x: Math.cos(a) * r,
        z: Math.sin(a) * r,
        y: 16 + rand() * 8,
        scale: 1.5 + rand() * 1.8,
        puffs: Array.from({ length: 4 + Math.floor(rand() * 3) }, (_, i) => ({
          x: (i - 2) * 1.1 + (rand() - 0.5) * 0.6,
          y: (rand() - 0.3) * 0.6,
          z: (rand() - 0.5) * 1.2,
          r: 0.9 + rand() * 0.7,
        })),
      }
    })
  }, [])
  const group = useRef<Group>(null)
  const mat = useMemo(
    () => new MeshStandardMaterial({ color: '#ffffff', roughness: 1, transparent: true, opacity: 0.95 }),
    [],
  )
  const white = useMemo(() => new Color('#ffffff'), [])
  const grey = useMemo(() => new Color('#8d96a0'), [])

  useFrame((_, dt) => {
    const s = useWorld.getState()
    const g = group.current
    if (!g) return
    const visibleCount = Math.round(5 + s.overcast * 11)
    g.children.forEach((c, i) => {
      c.visible = i < visibleCount
      c.position.x += dt * 0.4 // wind
      if (c.position.x > 60) c.position.x = -60
    })
    mat.color.copy(white).lerp(grey, s.overcast)
    const night = lightingAt(s.timeOfDay, s.overcast).isNight
    mat.emissive.set(night ? '#000000' : '#222222')
  })

  return (
    <group ref={group}>
      {clouds.map((c, i) => (
        <group key={i} position={[c.x, c.y, c.z]} scale={c.scale}>
          {c.puffs.map((p, j) => (
            <mesh key={j} position={[p.x, p.y, p.z]} scale={p.r} material={mat}>
              <sphereGeometry args={[1, 16, 12]} />
            </mesh>
          ))}
        </group>
      ))}
    </group>
  )
}

const DROPS = 2500
const BOX = { w: 30, h: 16 }

/** Rain streaks in a box around the turtle. Cheap: one draw call, positions updated in place. */
export function Rain() {
  const lines = useMemo(() => {
    const rand = mulberry32(3)
    const pos = new Float32Array(DROPS * 6)
    for (let i = 0; i < DROPS; i++) {
      const x = (rand() - 0.5) * BOX.w
      const y = rand() * BOX.h
      const z = (rand() - 0.5) * BOX.w
      pos.set([x, y, z, x + 0.03, y + 0.35, z], i * 6)
    }
    const geo = new BufferGeometry()
    geo.setAttribute('position', new BufferAttribute(pos, 3))
    const mat = new LineBasicMaterial({ color: '#cfe3ff', transparent: true, opacity: 0.5 })
    const obj = new LineSegments(geo, mat)
    obj.frustumCulled = false
    return obj
  }, [])

  useFrame((_, rawDt) => {
    const dt = Math.min(rawDt, 0.1)
    const s = useWorld.getState()
    const amount = rainAmount(s.overcast)
    lines.visible = amount > 0.02
    if (!lines.visible) return
    lines.position.set(s.body.x, groundY(s.body.x, s.body.z) - 1, s.body.z)
    ;(lines.material as LineBasicMaterial).opacity = 0.55 * amount
    lines.geometry.setDrawRange(0, Math.floor(DROPS * amount) * 2)
    const attr = lines.geometry.attributes.position as BufferAttribute
    const p = attr.array as Float32Array
    const fall = 14 * dt
    for (let i = 0; i < DROPS; i++) {
      const o = i * 6
      p[o + 1] -= fall
      p[o + 4] -= fall
      if (p[o + 1] < 0) {
        p[o + 1] += BOX.h
        p[o + 4] += BOX.h
      }
    }
    attr.needsUpdate = true
  })

  return <primitive object={lines} />
}
