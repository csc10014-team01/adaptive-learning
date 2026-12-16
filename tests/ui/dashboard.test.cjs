// Dashboard rendering, filters, retries and stale response protection with shipped scripts.
const assert = require('node:assert/strict');
const {harness} = require('./teacher_review.test.cjs');

function fixture(total = 20) {
  return {updated_at: '2026-12-16T16:00:00+07:00', start_date: '2026-12-14', end_date: '2026-12-20',
    total_students: total, assigned_students: 5, completed_students: 3, support_students: 1,
    automatic_assessment: true,
    daily_completions: Array.from({length: 7}, (_, i) => ({date: `2026-12-${14 + i}`, students: i === 2 ? 3 : 0})),
    weak_skills: [{skill_id: 'A001', name: 'Quy tắc cộng', students: 1}],
    attention_students: [{student_id: 'ST020', student_name: '<img src=x>', grade_level: 10,
      weak_skills: [{skill_id: 'A001', name: 'Quy tắc cộng'}]}]};
}

async function run() {
  const h = harness('fake', true);
  h.run('view.current = "dashboard"');
  h.responses.push({status: 200, body: fixture()});
  await h.run('loadDashboard()');
  assert.equal(h.requests.at(-1).url, '/api/v1/dashboard?period=this_week');
  assert.equal(h.get('dashboard-total').textContent, '20');
  assert.equal(h.get('dashboard-completed').textContent, '3 / 5');
  assert.equal(h.get('dashboard-support').textContent, '1');
  assert.equal(h.get('dashboard-progress').children.length, 7);
  assert.match(h.get('dashboard-rows').textContent, /<img src=x>/);
  assert.equal(h.get('dashboard-rows').children[0].children.at(-1).children[0].href, '#/students/ST020');
  assert.match(h.get('dashboard-skills').textContent, /Quy tắc cộng · 1 học sinh/);

  // Changing the filter invalidates an in-flight response from the older filter.
  let finishOld;
  h.responses.push(() => new Promise(resolve => {finishOld = resolve;}));
  const old = h.run('loadDashboard()');
  h.get('dashboard-grade').value = '10';
  h.get('dashboard-period').value = 'last_week';
  h.responses.push({status: 200, body: fixture(8)});
  await h.get('dashboard-period').fire('change');
  assert.match(h.requests.at(-1).url, /period=last_week&grade_level=10/);
  finishOld({status: 200, body: fixture(999)});
  await old;
  assert.equal(h.get('dashboard-total').textContent, '8');

  h.responses.push({status: 500, body: {error: {code: 'INTERNAL_ERROR', message: 'Tải lỗi'}}});
  await h.get('dashboard-refresh').fire('click');
  assert.match(h.get('dashboard-status').textContent, /Không tải được dashboard/);
  assert.equal(h.get('dashboard-refresh').disabled, false);

  const empty = {...fixture(0), assigned_students: 0, completed_students: 0, support_students: 0,
    weak_skills: [], attention_students: [], automatic_assessment: false};
  h.responses.push({status: 200, body: empty});
  await h.get('dashboard-refresh').fire('click');
  assert.equal(h.get('dashboard-completed').textContent, '0 / 0');
  assert.equal(h.get('dashboard-assessment-note').hidden, false);
  assert.match(h.get('dashboard-rows').textContent, /Chưa có học sinh cần hỗ trợ/);
  assert.equal(h.get('dashboard-status').hidden, true);
  console.log(JSON.stringify({passed: 4, description: 'Dashboard data, filters, race protection and retry'}));
}
run().catch(e => {console.error(e); process.exitCode = 1;});
