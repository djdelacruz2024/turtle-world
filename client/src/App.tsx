import { Canvas } from '@react-three/fiber'
import { Suspense } from 'react'
import { ThoughtBubble } from './turtle/ThoughtBubble'
import { Turtle } from './turtle/Turtle'
import { Feelings } from './ui/Feelings'
import { HUD } from './ui/HUD'
import { Atmosphere, Clouds, Rain } from './world/Atmosphere'
import { Companions } from './world/Companions'
import { FollowCamera } from './world/FollowCamera'
import { Simulation } from './world/Simulation'
import { Surprises } from './world/Surprises'
import { Pond, Terrain } from './world/Terrain'
import { Props } from './world/Props'

export default function App() {
  return (
    <>
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{ fov: 50, near: 0.1, far: 400, position: [3, 2, 4] }}
        gl={{ antialias: true, preserveDrawingBuffer: true }}
      >
        <Suspense fallback={null}>
          <Simulation />
          <Atmosphere />
          <Clouds />
          <Rain />
          <Terrain />
          <Pond />
          <Props />
          <Surprises />
          <Companions />
          <Turtle />
          <ThoughtBubble />
          <FollowCamera />
        </Suspense>
      </Canvas>
      <HUD />
      <Feelings />
    </>
  )
}
