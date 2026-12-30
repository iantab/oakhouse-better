import { expect, test } from 'vitest';
import { floorLabel, roomName } from '../src/lib/format';
import { translator } from '../src/lib/i18n';

test('floors', () => {
  expect([3, 1, -1, 0, null, undefined].map(floorLabel)).toEqual(['3F', '1F', 'B1F', '—', '—', '—']);
});

test.each([
  ['302', '302'],
  ['-', 'Whole house'],
  ['2号室', '2'],
  ['管理人室', "Manager's room"],
  ['ダブル', 'Double'],
  ['デラックスツイン（キッチンなし）', 'Deluxe twin (no kitchen)'],
  ['1ベッドルームダブル（キッチンあり）', '1-bedroom double (with kitchen)'],
  ['サイド バイ サイド（スタジオツイン）', 'Side by side (studio twin)'],
  ['和室ツイン', '和室ツイン'], // not half in English
])('room %s in English', (number, name) => {
  expect(roomName(number, translator('en'))).toBe(name);
});

test('room names stay as they are in Japanese', () => {
  expect(roomName('ダブル', translator('ja'))).toBe('ダブル');
});
