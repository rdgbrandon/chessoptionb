import { expect, it } from 'vitest'
import { formatChange, formatEvaluation, formatResult, formatTimeControl } from './format'

it.each([
  ['600', '10 min'],
  ['30', '30 sec'],
  ['180+2', '3 | 2'],
  ['20+1', '20 sec | 1'],
  ['1/86400', '1 day'],
  ['1/259200', '3 days'],
])('formats the time control %s as %s', (code, text) => {
  expect(formatTimeControl(code)).toBe(text)
})

it('says how a game ended', () => {
  expect(formatResult('win', 'checkmated')).toBe('Won by checkmate')
  expect(formatResult('draw', '50move')).toBe('Drawn by the 50-move rule')
})

it('leaves out a reason it does not know', () => {
  expect(formatResult('loss', 'lose')).toBe('Lost')
})

it.each([
  [{ cp: 385, mate: null }, '+3.85'],
  [{ cp: -40, mate: null }, '-0.40'],
  [{ cp: 0, mate: null }, '0.00'],
  [{ cp: null, mate: 3 }, 'M3'],
  [{ cp: null, mate: -2 }, '-M2'],
  [{ cp: null, mate: 0 }, '#'],
])('formats the evaluation %j as %s', (evaluation, text) => {
  expect(formatEvaluation(evaluation)).toBe(text)
})

it.each([
  [25, '+25'],
  [-8, '−8'],
  [0, '±0'],
])('formats a change of %i as %s', (change, text) => {
  expect(formatChange(change)).toBe(text)
})
