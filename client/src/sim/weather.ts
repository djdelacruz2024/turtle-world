/* Weather is decided by the server; the client only needs to know how to draw it. */

export type Weather = 'clear' | 'cloudy' | 'rain'

export const WEATHERS: Weather[] = ['clear', 'cloudy', 'rain']

/** How much rain to draw for a given sky greyness (0..1). */
export function rainAmount(overcast: number): number {
  return Math.min(1, Math.max(0, (overcast - 0.6) / 0.25))
}
