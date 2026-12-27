// Each input tick already includes any held drawings in the original exposure sheet.
import { argv, exit, stderr, stdout } from 'node:process'
import { once } from 'node:events'

const usage = 'node scripts/compare-holds.mjs --fps 20 --frames 105 --a 37 --b 56 --extra 6'
const fields = ['fps', 'frames', 'a', 'b', 'extra']
const values = new Map()
function invalid(message) {
  stderr.write(message + '\n' + usage + '\n')
  exit(2)
}
if (argv[2] === '--help') {
  stdout.write(usage + '\nZero-based, constant-rate input ticks. Extra is the number of added ticks per version.\n')
  exit(0)
}
for (let i = 2; i < argv.length; i += 2) {
  const key = argv[i].slice(2)
  const raw = argv[i + 1] ?? ''
  if (!argv[i].startsWith('--') || !fields.includes(key) || values.has(key)) invalid('Unknown or duplicate flag')
  if (!/^\d+(?:\.\d+)?$/.test(raw)) invalid('Expected a non-negative number for ' + key)
  const val = Number(raw)
  if (key === 'fps' ? !Number.isFinite(val) || val <= 0 : !Number.isSafeInteger(val)) invalid('Invalid ' + key)
  values.set(key, val)
}
if (values.size !== fields.length) invalid('Missing argument')
const { fps, frames, a, b, extra } = Object.fromEntries(values)
const ticks = frames + extra
if (a >= frames || b >= frames) invalid('Hold must be within the original timeline')
if (!Number.isSafeInteger(ticks) || !Number.isFinite(ticks / fps)) invalid('Timeline exceeds numeric range')

function source(t, hold) {
  if (t < hold) return t
  return Math.max(hold, t - extra)
}
stdout.write('tick,start_seconds,source_a,source_b\n')
for (let t = 0; t < ticks; t++) {
  const row = [t, (t / fps).toFixed(9), source(t, a), source(t, b)].join(',')
  if (!stdout.write(row + '\n')) await once(stdout, 'drain')
}
