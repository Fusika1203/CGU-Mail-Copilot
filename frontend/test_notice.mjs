// Unit check for dueOf() and the inbox sort orders in src/lib/notice.ts. No app, no network: `node frontend/test_notice.mjs`
// (Node 23.6+ strips the TypeScript types).
import assert from 'node:assert/strict';
import { checkOf, convertRoc, dueOf, laneOf, requiresAction, sortByDue, sortByNewest } from './src/lib/notice.ts';

const today = new Date(2026, 11, 11); // 2026-12-11
const due = deadline => dueOf({ deadline, supersededBy: null, latestDeadline: null }, today)?.iso;

// Main date written first wins over an earlier side date (email #40 shape).
assert.equal(due('2026-12-14, event from 14:00 to 16:00. The online meeting link is expected on 2026-12-13.'), '2026-12-14');
// Past start of a range is skipped: first upcoming in written order.
assert.equal(due('2026-11-02 to 2026-12-11, course withdrawal application period'), '2026-12-11');
// All dates passed: the latest one, whatever the order.
assert.equal(due('- 2026-12-05 interview\n- 2026-11-20 application deadline'), '2026-12-05');
assert.equal(due('Not specified'), undefined);

const email = (id, deadline, receivedTime, priority = 'Medium') => ({ id, deadline, receivedTime, priority, supersededBy: null, latestDeadline: null });
const inbox = [
  email(1, '2026-05-21', '2026-05-01 09:00:00+00:00', 'High'), // long overdue
  email(2, '2026-12-10', '2026-12-01 09:00:00+00:00'),         // just missed
  email(3, null, '2026-12-11 09:00:00+00:00'),
  email(4, '2026-12-20', '2026-11-01 09:00:00+00:00'),
  email(5, '2026-12-14', '', 'Low'),                           // no received time
  email(6, '2026-12-20', '2026-10-01 09:00:00+00:00', 'High'),
];
const order = sort => [...inbox].sort(sort).map(e => e.id);
// Newest received first, unknown received time last.
assert.deepEqual(order(sortByNewest), [3, 2, 4, 6, 1, 5]);
// Dates ahead (then priority), undated, passed with the most recent first.
assert.deepEqual(order((a, b) => sortByDue(a, b, today)), [5, 6, 4, 3, 2, 1]);
// convertRoc: ROC years get +1911; a 4-digit year is already Gregorian (it used to become 21937).
assert.equal(convertRoc('115年12月15日'), '2026-12-15');
assert.equal(convertRoc('民國115年12月15日'), '民國2026-12-15');
assert.equal(convertRoc('繳費至115年12月15日止'), '繳費至2026-12-15止');
assert.equal(convertRoc('2026年12月15日'), '2026-12-15');
assert.equal(convertRoc('99年1月2日'), '2010-01-02');
assert.equal(convertRoc('115 年 9 月 30 日'), '2026-09-30');
assert.equal(dueOf({ deadline: '2026年12月15日', supersededBy: null, latestDeadline: null }, today)?.iso, '2026-12-15');
// The to-do check reads the English copy and accepts the model's ways of saying "nothing to do".
const todo = requiredActionsEN => requiresAction({ requiredActions: 'Không có hành động bắt buộc.', requiredActionsEN });
assert.equal(todo('No mandatory action is required; registration is optional.'), false);
assert.equal(todo('No required action. Registration is optional.'), false);
assert.equal(todo('Submit the form by 2026-12-14.'), true);
// UI-1: an urgent task without a date starts in This week, and leaves it after 14 days.
const undated = (over = {}) => laneOf({
  deadline: 'Not specified', supersededBy: null, latestDeadline: null, priority: 'High',
  requiredActions: 'Submit the form.', requiredActionsEN: 'Submit the form.', receivedTime: '2026-12-09 09:00:00+00:00', ...over,
}, false, today);
assert.equal(undated(), 'week');
assert.equal(undated({ receivedTime: '2026-11-27 09:00:00+00:00' }), 'week');
assert.equal(undated({ receivedTime: '2026-11-20 09:00:00+00:00' }), 'later');
assert.equal(undated({ receivedTime: '' }), 'later');
assert.equal(undated({ priority: 'Medium' }), 'later');
assert.equal(undated({ requiredActions: 'No action required', requiredActionsEN: 'No action required' }), 'later');
// The check shown is the one of the date on the card; none for old emails or a replaced date.
const checks = [{ date: '2026-12-15', status: 'verified', source: 'body', quote: '至12月15日止' }];
const check = (over, iso = '2026-12-15') => checkOf({ deadlineCheck: checks, supersededBy: null, ...over }, { iso, days: 4, count: 1 });
assert.equal(check()?.status, 'verified');
assert.equal(check({}, '2026-12-20'), null);
assert.equal(check({ deadlineCheck: [] }), null);
assert.equal(check({ supersededBy: 11 }), null);
console.log('test_notice: 10 passed');
