export type Weather = 'clear' | 'cloudy' | 'rain'

export const WEATHERS: Weather[] = ['clear', 'cloudy', 'rain']

/** How grey the sky is, 0..1. The scene blends smoothly toward this value. */
export const OVERCAST: Record<Weather, number> = { clear: 0, cloudy: 0.45, rain: 0.85 }

const TRANSITIONS: Record<Weather, [Weather, number][]> = {
  clear: [
    ['clear', 0.6],
    ['cloudy', 0.4],
  ],
  cloudy: [
    ['clear', 0.35],
    ['cloudy', 0.35],
    ['rain', 0.3],
  ],
  rain: [
    ['cloudy', 0.6],
    ['rain', 0.4],
  ],
}

/** Markov step: weather never jumps straight from clear to rain or back. `r` is uniform in [0, 1). */
export function nextWeather(current: Weather, r: number): Weather {
  let acc = 0
  for (const [w, p] of TRANSITIONS[current]) {
    acc += p
    if (r < acc) return w
  }
  return current
}

export function rainAmount(overcast: number): number {
  return Math.min(1, Math.max(0, (overcast - 0.6) / 0.25))
}
