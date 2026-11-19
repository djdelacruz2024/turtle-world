import { describe, expect, it } from 'vitest'
import { lightingAt, sunElevation, formatClock } from './clock'
import { wrapAngle } from './math'
import { RUN_SPEED, stepBody, WALK_SPEED, type TurtleBody } from './motion'
import { generateStarterWorld } from './objects'
import { groundY, heightAt, isNearPond, POND, WATER_LEVEL, WORLD_RADIUS } from './terrain'
import { nextWeather, rainAmount, OVERCAST } from './weather'

const still: TurtleBody = { x: 0, z: 0, heading: 0, speed: 0, action: 'idle' }
const noInput = { forward: 0, turn: 0, run: false, target: null }

function simulate(body: TurtleBody, intent: Parameters<typeof stepBody>[1], seconds: number) {
  let b = body
  let arrived = false
  for (let i = 0; i < seconds * 60; i++) {
    const r = stepBody(b, intent, 1 / 60)
    b = r.body
    if (r.arrived) {
      arrived = true
      break
    }
  }
  return { body: b, arrived }
}

describe('clock', () => {
  it('puts the sun overhead at noon and below the horizon at midnight', () => {
    expect(sunElevation(12)).toBeCloseTo(1)
    expect(sunElevation(0)).toBeCloseTo(-1)
    expect(sunElevation(6)).toBeCloseTo(0)
  })

  it('is night at midnight with stars, and day at noon without', () => {
    const night = lightingAt(0, 0)
    const noon = lightingAt(12, 0)
    expect(night.isNight).toBe(true)
    expect(noon.isNight).toBe(false)
    expect(night.starOpacity).toBeGreaterThan(0.9)
    expect(noon.starOpacity).toBe(0)
    expect(noon.lightIntensity).toBeGreaterThan(night.lightIntensity)
  })

  it('dims the sun and thickens fog when overcast', () => {
    const clear = lightingAt(12, 0)
    const rain = lightingAt(12, OVERCAST.rain)
    expect(rain.lightIntensity).toBeLessThan(clear.lightIntensity * 0.6)
    expect(rain.fogFar).toBeLessThan(clear.fogFar)
  })

  it('formats the clock', () => {
    expect(formatClock(3, 7.5)).toBe('Day 3 · 07:30')
  })
})

describe('terrain', () => {
  it('puts the pond bottom under water and keeps home flat', () => {
    expect(heightAt(POND.x, POND.z)).toBeLessThan(WATER_LEVEL - 0.5)
    expect(Math.abs(heightAt(0, 0))).toBeLessThan(0.05)
  })

  it('floats the turtle at the surface instead of sinking', () => {
    expect(groundY(POND.x, POND.z)).toBeCloseTo(WATER_LEVEL - 0.22)
  })
})

describe('weather', () => {
  it('never jumps between clear and rain', () => {
    for (let r = 0; r < 1; r += 0.01) {
      expect(nextWeather('clear', r)).not.toBe('rain')
      expect(nextWeather('rain', r)).not.toBe('clear')
    }
  })

  it('only rains when heavily overcast', () => {
    expect(rainAmount(OVERCAST.clear)).toBe(0)
    expect(rainAmount(OVERCAST.cloudy)).toBe(0)
    expect(rainAmount(OVERCAST.rain)).toBe(1)
  })
})

describe('motion', () => {
  it('walks to a target and arrives', () => {
    const target = { x: 3, z: -2 }
    const { body, arrived } = simulate(still, { ...noInput, target }, 10)
    expect(arrived).toBe(true)
    expect(Math.hypot(body.x - target.x, body.z - target.z)).toBeLessThan(0.2)
  })

  it('turns around in place before walking toward a target behind it', () => {
    const r = stepBody(still, { ...noInput, target: { x: 0, z: -5 } }, 1 / 60)
    expect(r.body.speed).toBe(0)
    expect(r.body.heading).not.toBe(0)
  })

  it('runs when hurried and walks otherwise', () => {
    const walk = simulate(still, { forward: 1, turn: 0, run: false, target: null }, 3).body
    const run = simulate(still, { forward: 1, turn: 0, run: true, target: null }, 3).body
    expect(walk.speed).toBeCloseTo(WALK_SPEED)
    expect(walk.action).toBe('walk')
    expect(run.speed).toBeCloseTo(RUN_SPEED)
    expect(run.action).toBe('run')
  })

  it('stays inside the world', () => {
    const { body } = simulate(still, { forward: 1, turn: 0, run: true, target: null }, 30)
    expect(Math.hypot(body.x, body.z)).toBeLessThanOrEqual(WORLD_RADIUS + 1e-6)
  })

  it('wraps headings', () => {
    expect(wrapAngle(Math.PI * 3)).toBeCloseTo(Math.PI)
    expect(wrapAngle(-Math.PI * 1.5)).toBeCloseTo(Math.PI / 2)
  })
})

describe('starter world', () => {
  const world = generateStarterWorld(42)

  it('is deterministic', () => {
    expect(generateStarterWorld(42)).toEqual(world)
  })

  it('keeps objects out of the pond, off the home spot, and inside the world', () => {
    expect(world.length).toBeGreaterThan(80)
    for (const o of world) {
      expect(isNearPond(o.x, o.z, 0.5)).toBe(false)
      expect(Math.hypot(o.x, o.z)).toBeGreaterThan(3)
      expect(Math.hypot(o.x, o.z)).toBeLessThan(WORLD_RADIUS)
    }
  })

  it('gives every object a unique id', () => {
    expect(new Set(world.map((o) => o.id)).size).toBe(world.length)
  })
})
