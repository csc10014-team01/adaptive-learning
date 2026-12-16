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
  const requestsBeforeFocus = h.requests.length;
  h.run('refreshVisibleDashboard()');
  assert.equal(h.requests.length, requestsBeforeFocus);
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
    daily_completions: fixture().daily_completions.map(day => ({...day, students: 0})),
    weak_skills: [], attention_students: [], automatic_assessment: false};
  h.responses.push({status: 200, body: empty});
  await h.get('dashboard-refresh').fire('click');
  assert.equal(h.get('dashboard-completed').textContent, '0 / 0');
  assert.ok(h.get('dashboard-progress').children.every(day => day.children[1].children[0].style.height === '0%'));
  assert.equal(h.get('dashboard-assessment-note').hidden, false);
  assert.match(h.get('dashboard-rows').textContent, /Chưa có học sinh cần hỗ trợ/);
  assert.equal(h.get('dashboard-status').hidden, true);
  const students = ['Z', 'A', 'C', 'B', 'D'].map(id => ({
    ...fixture().attention_students[0], student_id: id, student_name: 'HS ' + id,
  }));
  h.state.students = [...students].reverse();
  const ranked = {...fixture(5), attention_students: students, support_students: 5,
    updated_at: '2026-12-16T17:05:00Z'};
  ranked.daily_completions[1].students = 1;
  h.responses.push({status: 200, body: ranked});
  await h.get('dashboard-refresh').fire('click');
  assert.match(h.get('dashboard-updated').textContent, /00:05.*17\/12\/2026/);
  assert.match(h.get('dashboard-skills').textContent, /20%/);
  const days = h.get('dashboard-progress').children;
  assert.deepEqual(days.map(day => day.children[3].textContent),
    ['14/12', '15/12', '16/12', '17/12', '18/12', '19/12', '20/12']);
  const height = i => days[i].children[1].children[0].style.height;
  assert.equal(height(0), '0%');
  assert.equal(height(2), '100%');
  assert.ok(Math.abs(parseFloat(height(1)) - 100 / 3) < 0.001);
  const ids = table => h.get(table).children.map(row => row.children[0].children[1].textContent);
  assert.deepEqual(ids('dashboard-rows'), ['Z', 'A', 'C', 'B']);
  const calls = h.requests.length;
  for (const student of students) h.responses.push({status: 200, body: {skill_mastery: [], learning_history: []}});
  await h.get('dashboard-all-support').fire('click');
  h.run('location.hash = "#/students"; handleRoute()');
  assert.equal(h.run('roster.tab'), 'support');
  assert.equal(h.get('student-grade').value, '10');
  assert.equal(h.requests.length, calls + students.length);
  assert.deepEqual(ids('student-rows'), ['Z', 'A', 'C', 'B', 'D']);
  assert.match(h.get('student-count-filtered').textContent, /^5 /);

  h.get('student-grade').value = '11';
  h.responses.push(() => new Promise(resolve => {finishOld = resolve;}));
  const pending = h.get('student-grade').fire('change');
  assert.match(h.requests.at(-1).url, /grade_level=11/);
  h.get('student-grade').value = '';
  h.responses.push({status: 200, body: {...ranked, support_students: 1, attention_students: [students[4]]}});
  await h.get('student-grade').fire('change');
  finishOld({status: 200, body: empty});
  await pending;
  assert.deepEqual(ids('student-rows'), ['D']);
  const switchTab = filter => h.get('student-tabs').fire('click', {target: {closest: () => ({dataset: {filter}})}});
  await switchTab('all');
  assert.deepEqual(ids('student-rows'), ['D', 'B', 'C', 'A', 'Z']);
  await switchTab('support');
  assert.deepEqual(ids('student-rows'), ['D']);
  h.responses.push({status: 200, body: empty});
  h.run('location.hash = "#/dashboard"; handleRoute()');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(h.get('dashboard-support').textContent, '0');
  assert.match(h.requests.at(-1).url, /period=last_week&grade_level=10/);
  h.state.students = [];
  h.responses.push({status: 200, body: empty});
  h.run('location.hash = "#/students"; handleRoute()');
  assert.equal(h.run('roster.tab'), 'all');
  assert.equal(h.get('student-grade').value, '');
  console.log(JSON.stringify({passed: 7, description: 'Dashboard, chart, local time, support ranking, filters, races and retry'}));
}
run().catch(e => {console.error(e); process.exitCode = 1;});
