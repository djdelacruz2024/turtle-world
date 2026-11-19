export type Expression = 'content' | 'happy' | 'curious' | 'sleepy' | 'surprised'

export const EXPRESSIONS: Expression[] = ['content', 'happy', 'curious', 'sleepy', 'surprised']

/** Face parameters the turtle's animation blends toward. */
export interface FaceParams {
  /** Eyelid openness: 0 closed, 1 fully open, >1 wide. */
  lid: number
  /** Pupil scale. Big pupils read as cute and curious. */
  pupil: number
  /** Smile curvature, 0..1. */
  smile: number
  /** Open "O" mouth, 0..1. */
  oMouth: number
  /** Blush strength, 0..1. */
  blush: number
  /** Head tilt in radians. */
  tilt: number
}

export const FACES: Record<Expression, FaceParams> = {
  content: { lid: 0.9, pupil: 1.0, smile: 0.6, oMouth: 0, blush: 0.45, tilt: 0 },
  happy: { lid: 0.7, pupil: 1.1, smile: 1.0, oMouth: 0, blush: 0.9, tilt: 0.08 },
  curious: { lid: 1.0, pupil: 1.25, smile: 0.25, oMouth: 0, blush: 0.4, tilt: 0.28 },
  sleepy: { lid: 0.3, pupil: 0.9, smile: 0.3, oMouth: 0, blush: 0.5, tilt: -0.1 },
  surprised: { lid: 1.15, pupil: 0.75, smile: 0, oMouth: 1, blush: 0.6, tilt: 0 },
}

export type EmoteKind = 'hop' | 'sniff' | 'lookUp' | 'nod'

export const EMOTE_DURATION: Record<EmoteKind, number> = {
  hop: 0.7,
  sniff: 2.0,
  lookUp: 2.2,
  nod: 1.4,
}
