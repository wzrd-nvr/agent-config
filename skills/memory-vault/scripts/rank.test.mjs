import { test } from 'node:test';
import assert from 'node:assert/strict';
import { tokenize, rankNotes } from './rank.mjs';

const note = (name, description, body) => ({ data: { name, description }, body });

test('tokenize lowercases, splits, drops stopwords and short tokens', () => {
  assert.deepEqual(tokenize('The APR Rounding Bug!'), ['apr', 'rounding', 'bug']);
});

test('rankNotes ranks a matching note above an unrelated one', () => {
  const notes = [
    note('apr', 'APR rounding on clicklane deals', 'effective rate vs base rate'),
    note('nav', 'navigation widget layout', 'stock ticker header'),
  ];
  const ranked = rankNotes(notes, 'apr rounding', { topK: 5, minScore: 0 });
  assert.equal(ranked[0].note.data.name, 'apr');
  assert.ok(ranked[0].score > 0);
});

test('description match outranks a body-only match', () => {
  const notes = [
    note('desc-hit', 'payment idempotency', 'unrelated text here'),
    note('body-hit', 'unrelated title', 'payment idempotency appears deep in body only'),
  ];
  const ranked = rankNotes(notes, 'payment idempotency', { topK: 5, minScore: 0 });
  assert.equal(ranked[0].note.data.name, 'desc-hit');
});

test('topK caps and minScore filters zero-score notes', () => {
  const notes = [
    note('a', 'alpha term', 'x'),
    note('b', 'beta term', 'x'),
    note('c', 'gamma term', 'x'),
  ];
  const ranked = rankNotes(notes, 'alpha', { topK: 5, minScore: 0 });
  assert.equal(ranked.length, 1); // only 'a' scores > 0
});
