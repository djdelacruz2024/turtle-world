import { useWorld } from '../state/world'

/*
 * What he's wearing. Positioned in the head's local space (head center at the origin,
 * radius ~0.28, eyes at (±0.125, 0.07, 0.2)). The scarf goes on the body, around the neck.
 */

const FLOWER_COLORS = ['#ff9ec4', '#ffd45c', '#b79cff', '#ffffff', '#ff7e6b']

function StrawHat() {
  return (
    <group position={[0, 0.2, -0.02]} rotation={[-0.18, 0, 0.06]}>
      <mesh castShadow>
        <cylinderGeometry args={[0.32, 0.33, 0.018, 28]} />
        <meshStandardMaterial color="#e8c872" roughness={0.9} />
      </mesh>
      <mesh position={[0, 0.07, 0]} castShadow>
        <cylinderGeometry args={[0.15, 0.18, 0.13, 22]} />
        <meshStandardMaterial color="#e8c872" roughness={0.9} />
      </mesh>
      <mesh position={[0, 0.03, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.178, 0.014, 8, 28]} />
        <meshStandardMaterial color="#d9534f" roughness={0.6} />
      </mesh>
    </group>
  )
}

function Beanie() {
  return (
    <group position={[0, 0.06, -0.02]} rotation={[-0.25, 0, 0]}>
      <mesh castShadow>
        <sphereGeometry args={[0.285, 26, 14, 0, Math.PI * 2, 0, Math.PI / 2.2]} />
        <meshStandardMaterial color="#3fa7a0" roughness={0.95} />
      </mesh>
      <mesh position={[0, 0.03, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.27, 0.03, 8, 30]} />
        <meshStandardMaterial color="#2e7f79" roughness={0.95} />
      </mesh>
      <mesh position={[0, 0.3, 0]} castShadow>
        <sphereGeometry args={[0.055, 12, 10]} />
        <meshStandardMaterial color="#f4f1de" roughness={1} />
      </mesh>
    </group>
  )
}

function RainHood() {
  return (
    <group position={[0, 0.04, -0.05]} rotation={[-0.45, 0, 0]}>
      <mesh castShadow>
        <sphereGeometry args={[0.31, 26, 14, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial color="#ffd23f" roughness={0.35} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.305, 0.018, 8, 30]} />
        <meshStandardMaterial color="#e8b520" roughness={0.4} />
      </mesh>
    </group>
  )
}

function FlowerCrown() {
  return (
    <group position={[0, 0.19, -0.01]} rotation={[-0.2, 0, 0]}>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.2, 0.014, 8, 30]} />
        <meshStandardMaterial color="#4e9a3c" />
      </mesh>
      {Array.from({ length: 9 }, (_, i) => {
        const a = (i / 9) * Math.PI * 2
        return (
          <mesh key={i} position={[Math.cos(a) * 0.2, 0.015, Math.sin(a) * 0.2]} scale={[0.045, 0.03, 0.045]}>
            <sphereGeometry args={[1, 10, 8]} />
            <meshStandardMaterial color={FLOWER_COLORS[i % FLOWER_COLORS.length]} roughness={0.6} />
          </mesh>
        )
      })}
    </group>
  )
}

function PartyHat() {
  return (
    <group position={[0.04, 0.3, -0.02]} rotation={[-0.15, 0, -0.2]}>
      <mesh castShadow>
        <coneGeometry args={[0.11, 0.28, 20]} />
        <meshStandardMaterial color="#ff7eb3" roughness={0.6} />
      </mesh>
      {[-0.06, 0.03].map((y) => (
        <mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.11 * (0.5 - y * 2.4), 0.01, 6, 20]} />
          <meshStandardMaterial color="#ffd45c" />
        </mesh>
      ))}
      <mesh position={[0, 0.15, 0]}>
        <sphereGeometry args={[0.035, 10, 8]} />
        <meshStandardMaterial color="#ffd45c" />
      </mesh>
    </group>
  )
}

function RoundGlasses() {
  return (
    <group position={[0, 0.07, 0.305]}>
      {[1, -1].map((s) => (
        <mesh key={s} position={[s * 0.125, 0, 0]}>
          <torusGeometry args={[0.07, 0.009, 8, 24]} />
          <meshStandardMaterial color="#3b2a20" metalness={0.3} roughness={0.4} />
        </mesh>
      ))}
      <mesh rotation={[0, 0, Math.PI / 2]}>
        <cylinderGeometry args={[0.007, 0.007, 0.11, 6]} />
        <meshStandardMaterial color="#3b2a20" />
      </mesh>
    </group>
  )
}

/** Hat and glasses, worn on the head. */
export function HeadWear() {
  const hat = useWorld((s) => s.outfit.hat)
  const face = useWorld((s) => s.outfit.face)
  return (
    <>
      {hat === 'straw_hat' && <StrawHat />}
      {hat === 'beanie' && <Beanie />}
      {hat === 'rain_hood' && <RainHood />}
      {hat === 'flower_crown' && <FlowerCrown />}
      {hat === 'party_hat' && <PartyHat />}
      {face === 'round_glasses' && <RoundGlasses />}
    </>
  )
}

/** The scarf, worn around the neck (in body space). */
export function NeckWear() {
  const neck = useWorld((s) => s.outfit.neck)
  if (neck !== 'scarf') return null
  return (
    <group position={[0, 0.44, 0.44]} rotation={[Math.PI / 2.4, 0, 0]}>
      <mesh castShadow>
        <torusGeometry args={[0.135, 0.045, 10, 26]} />
        <meshStandardMaterial color="#d9534f" roughness={0.95} />
      </mesh>
      <mesh position={[0.08, -0.05, 0.12]} rotation={[0.4, 0, 0.3]} castShadow>
        <boxGeometry args={[0.07, 0.02, 0.2]} />
        <meshStandardMaterial color="#f4f1de" roughness={0.95} />
      </mesh>
    </group>
  )
}
