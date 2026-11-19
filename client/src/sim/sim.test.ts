import parityJson from '../../../shared/parity.json'
import { describe, expect, it } from 'vitest'
import { formatClock, lightingAt, sunElevation } from './clock'
import { mulberry32 } from './math'
import { groundY, heightAt } from './terrain'
import { rainAmount } from './weather'

/*
 * Movement, weather changes, and world generation are server-side now (server/tests).
 * These tests cover what the client computes for rendering, plus parity with the server.
 */

const parity = parityJson as {
  terrain: [number, number, number, number][]
  sun: [number, number][]
  mulberry32_seed42: number[]
}

describe('parity with the server', () => {
  it('draws the same terrain the server walks on', () => {
    for (const [x, z, h, g] of parity.terrain) {
      expect(heightAt(x, z)).toBeCloseTo(h, 9)
      expect(groundY(x, z)).toBeCloseTo(g, 9)
    }
  })

  it('agrees on where the sun is', () => {
    for (const [t, e] of parity.sun) expect(sunElevation(t)).toBeCloseTo(e, 9)
  })

  it('generates the same random sequence', () => {
    const rand = mulberry32(42)
    for (const v of parity.mulberry32_seed42) expect(rand()).toBe(v)
  })
})

describe('lighting', () => {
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
    const rain = lightingAt(12, 0.85)
    expect(rain.lightIntensity).toBeLessThan(clear.lightIntensity * 0.6)
    expect(rain.fogFar).toBeLessThan(clear.fogFar)
  })

  it('formats the clock', () => {
    expect(formatClock(3, 7.5)).toBe('Day 3 · 07:30')
  })
})

describe('rain', () => {
  it('only rains when heavily overcast', () => {
    expect(rainAmount(0)).toBe(0)
    expect(rainAmount(0.45)).toBe(0)
    expect(rainAmount(0.85)).toBe(1)
  })
})
