export type Expression =
  | 'content'
  | 'happy'
  | 'curious'
  | 'sleepy'
  | 'surprised'
  | 'sad'
  | 'proud'
  | 'bored'
  | 'frustrated'
  | 'sleeping'

/** Faces you can try from the panel. ("sleeping" only happens when he's actually asleep.) */
export const EXPRESSIONS: Expression[] = [
  'content',
  'happy',
  'curious',
  'sleepy',
  'surprised',
  'sad',
  'proud',
  'bored',
  'frustrated',
]

/** Face parameters the turtle's animation blends toward. */
export interface FaceParams {
  /** Eyelid openness: 0 closed, 1 fully open, >1 wide. */
  lid: number
  /** Pupil scale. Big pupils read as cute and curious (and, with a frown, as sad). */
  pupil: number
  /** Mouth curve: 1 big smile, 0 flat, negative frown. */
  smile: number
  /** Open "O" mouth, 0..1. */
  oMouth: number
  /** Blush strength, 0..1. Also reads as flushed when frustrated. */
  blush: number
  /** Head tilt (roll) in radians. */
  tilt: number
  /** Head droop in radians: positive hangs low, negative is chin-up. */
  droop: number
}

export const FACES: Record<Expression, FaceParams> = {
  content: { lid: 0.9, pupil: 1.0, smile: 0.6, oMouth: 0, blush: 0.45, tilt: 0, droop: 0 },
  happy: { lid: 0.7, pupil: 1.1, smile: 1.0, oMouth: 0, blush: 0.9, tilt: 0.08, droop: -0.05 },
  curious: { lid: 1.0, pupil: 1.25, smile: 0.25, oMouth: 0, blush: 0.4, tilt: 0.28, droop: 0 },
  sleepy: { lid: 0.3, pupil: 0.9, smile: 0.3, oMouth: 0, blush: 0.5, tilt: -0.1, droop: 0.1 },
  surprised: { lid: 1.15, pupil: 0.75, smile: 0, oMouth: 1, blush: 0.6, tilt: 0, droop: -0.05 },
  sad: { lid: 0.72, pupil: 1.25, smile: -0.6, oMouth: 0, blush: 0.25, tilt: 0.14, droop: 0.22 },
  proud: { lid: 0.68, pupil: 1.0, smile: 0.9, oMouth: 0, blush: 0.75, tilt: -0.06, droop: -0.18 },
  bored: { lid: 0.48, pupil: 0.9, smile: 0.05, oMouth: 0, blush: 0.25, tilt: 0.06, droop: 0.12 },
  frustrated: { lid: 0.55, pupil: 0.85, smile: -0.45, oMouth: 0, blush: 1.0, tilt: 0, droop: 0.04 },
  sleeping: { lid: 0, pupil: 1.0, smile: 0.35, oMouth: 0, blush: 0.5, tilt: 0, droop: 0.28 },
}

export type EmoteKind = 'hop' | 'sniff' | 'lookUp' | 'nod'

/** Body poses for longer activities. */
export type Pose = 'look_up' | 'sit' | 'sleep' | 'swim'
