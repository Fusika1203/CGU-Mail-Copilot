// Unit check for dueOf() in src/lib/notice.ts. No app, no network: `node frontend/test_notice.mjs`
// (Node 23.6+ strips the TypeScript types).
import assert from 'node:assert/strict';
import { dueOf } from './src/lib/notice.ts';

const today = new Date(2026, 11, 11); // 2026-12-11
const due = deadline => dueOf({ deadline, supersededBy: null, latestDeadline: null }, today)?.iso;

// Main date written first wins over an earlier side date (email #40 shape).
assert.equal(due('2026-12-14, event from 14:00 to 16:00. The online meeting link is expected on 2026-12-13.'), '2026-12-14');
// Past start of a range is skipped: first upcoming in written order.
assert.equal(due('2026-11-02 to 2026-12-11, course withdrawal application period'), '2026-12-11');
// All dates passed: the latest one, whatever the order.
assert.equal(due('- 2026-12-05 interview\n- 2026-11-20 application deadline'), '2026-12-05');
assert.equal(due('Not specified'), undefined);
console.log('test_notice: 4 passed');
