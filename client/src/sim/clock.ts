import { Color } from 'three'
import { clamp, lerp, smoothstep } from './math'

/** 1 at noon, 0 at 6:00 and 18:00, -1 at midnight. `t` is hours in [0, 24). */
export function sunElevation(t: number): number {
  return Math.sin(((t - 6) / 12) * Math.PI)
}

/** Unit vector pointing toward the sun. Rises in +x (east), sets in -x (west). */
export function sunDirection(t: number): [number, number, number] {
  const a = ((t - 6) / 12) * Math.PI
  const v: [number, number, number] = [Math.cos(a), Math.sin(a), 0.35]
  const len = Math.hypot(...v)
  return [v[0] / len, v[1] / len, v[2] / len]
}

export interface Lighting {
  isNight: boolean
  lightDir: [number, number, number]
  lightColor: string
  lightIntensity: number
  hemiSky: string
  hemiGround: string
  hemiIntensity: number
  skyTop: string
  skyBottom: string
  fogColor: string
  fogNear: number
  fogFar: number
  starOpacity: number
}

const c = (hex: string) => new Color(hex)
const PAL = {
  night: { top: c('#0a1433'), bottom: c('#1c2a52') },
  dusk: { top: c('#3d4f92'), bottom: c('#f5a06a') },
  day: { top: c('#4aa3f0'), bottom: c('#c4e8ff') },
  storm: { top: c('#6b7684'), bottom: c('#a9b3bd') },
  stormNight: { top: c('#0b0f18'), bottom: c('#1a2130') },
}

function mix(a: Color, b: Color, t: number): Color {
  return a.clone().lerp(b, clamp(t, 0, 1))
}

const hex = (col: Color) => `#${col.getHexString()}`

/** Everything the renderer needs for sky, light, and fog at a time of day and cloudiness. */
export function lightingAt(t: number, overcast: number): Lighting {
  const e = sunElevation(t)
  const dayness = smoothstep(-0.2, 0.35, e)
  const duskness = 1 - Math.abs(clamp(e, -0.3, 0.3)) / 0.3 // peaks at the horizon

  // Clear sky: night -> dusk -> day, with a warm band at sunrise/sunset.
  let top = mix(PAL.night.top, PAL.day.top, dayness)
  let bottom = mix(PAL.night.bottom, PAL.day.bottom, dayness)
  top = mix(top, PAL.dusk.top, duskness * 0.4)
  bottom = mix(bottom, PAL.dusk.bottom, duskness * 0.7)

  // Clouds grey everything out.
  top = mix(top, mix(PAL.stormNight.top, PAL.storm.top, dayness), overcast)
  bottom = mix(bottom, mix(PAL.stormNight.bottom, PAL.storm.bottom, dayness), overcast)

  const isNight = e < -0.05
  const sun = sunDirection(t)
  const lightDir: [number, number, number] = isNight ? [-sun[0], -sun[1], sun[2]] : sun
  const lightColor = isNight ? '#9fb4ff' : hex(mix(c('#ffffff'), c('#ffb070'), duskness))
  const sunPower = Math.sqrt(Math.max(0, e)) * 2.4
  const moonPower = isNight ? 0.35 * smoothstep(-0.05, -0.3, e) : 0

  return {
    isNight,
    lightDir,
    lightColor,
    lightIntensity: (sunPower + moonPower) * (1 - 0.65 * overcast),
    hemiSky: hex(top.clone().lerp(c('#ffffff'), 0.3)),
    hemiGround: hex(mix(c('#1a2418'), c('#5a7a3a'), dayness)),
    hemiIntensity: lerp(0.4, 1.0, dayness) + duskness * 0.25,
    skyTop: hex(top),
    skyBottom: hex(bottom),
    fogColor: hex(bottom),
    fogNear: lerp(28, 10, overcast),
    fogFar: lerp(90, 45, overcast),
    starOpacity: smoothstep(0.05, -0.25, e) * (1 - overcast),
  }
}

export function formatClock(day: number, t: number): string {
  const h = Math.floor(t)
  const m = Math.floor((t - h) * 60)
  return `Day ${day} · ${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}
