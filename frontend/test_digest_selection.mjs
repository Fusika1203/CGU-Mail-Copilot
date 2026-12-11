// Unit check for selectForDigest() in src/lib/digestSelection.ts, the mirror of `_select_emails`
// in backend/routers/digest.py. No app, no network: `node frontend/test_digest_selection.mjs`
// (Node 23.6+ strips the TypeScript types).
import assert from 'node:assert/strict';
import { selectForDigest } from './src/lib/digestSelection.ts';

const email = (id, priority, extra = {}) => ({
  id, priority, emailType: 'scholarship', receivedTime: '2026-11-30 10:05:00+00:00', deadline: '2026-12-15',
  supersededBy: null, requiredActions: 'Apply', requiredActionsEN: 'Apply', ...extra,
});
const ids = (emails, opts) => selectForDigest(emails, {
  rangeApi: 'All', cguOnly: false, priorities: [], emailTypes: [], includeLowPriority: true, maxEmails: 20, ...opts,
}).map(e => e.id);

// An outdated notice brings its newer notice along, past the priority filter and the cap.
const outdated = email(1, 'High', { supersededBy: 11 });
assert.deepEqual(ids([email(11, 'Low'), outdated], { priorities: ['High'], maxEmails: 1 }), [1, 11]);
// Already selected: not added twice.
assert.deepEqual(ids([email(11, 'High'), outdated]), [11, 1]);
// Newer notice deleted meanwhile: nothing to add.
assert.deepEqual(ids([outdated]), [1]);
console.log('test_digest_selection: 3 passed');
