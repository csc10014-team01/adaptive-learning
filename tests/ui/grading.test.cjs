// Execute the shipped grading UI with a minimal DOM, mocked fetch and manual timers.
// These verify actual event handlers, safe text rendering and request/download data.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Node {
  constructor(tag = 'div') {
    this.tagName = tag; this.children = []; this.listeners = {}; this.attributes = {};
    this.value = ''; this.hidden = false; this.disabled = false; this._text = '';
  }
  set textContent(text) { this._text = String(text); this.children = []; }
  get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this._text = ''; this.children = children; }
  setAttribute(key, value) { this.attributes[key] = String(value); }
  addEventListener(event, listener) { (this.listeners[event] ||= []).push(listener); }
  async fire(event) { for (const fn of this.listeners[event] || []) await fn({preventDefault() {}}); }
  click() { this.clicked = true; }
}

const root = path.resolve(__dirname, '../..');
const source = fs.readFileSync(path.join(root, 'src/ui/static/grading.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'src/ui/static/grading.html'), 'utf8');
const snapshot = {exam_id: 'EX_SYN', exam_revision: 2, student_id: 'SYN', grade_level: 10, title: 'Đề đã duyệt',
  questions: [1, 2].map(n => ({question_id: `Q${n}`, question_text: `Đề câu ${n}`, cognitive_level: 'recognition', max_score: 5})),
  answers: [1, 2].map(n => ({question_id: `Q${n}`, student_answer: ''}))};

function harness(location = {}) {
  const nodes = Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m => [m[1], new Node()]));
  const created = [], requests = [], responses = [], timers = new Map(), blobs = [];
  let timerId = 0;
  const context = vm.createContext({
    document: {getElementById: id => nodes[id], createElement: tag => {const n = new Node(tag); created.push(n); return n;}},
    window: {location: {hash: '', pathname: '/grading', search: '', ...location}}, history: {}, URLSearchParams,
    URL: {createObjectURL: b => {blobs.push(b); return 'blob:synthetic';}, revokeObjectURL() {}},
    Blob, AbortController, crypto: {randomUUID: () => `SYN_KEY_${++timerId}`},
    setTimeout: (fn, ms) => {const id = ++timerId; timers.set(id, {fn, ms}); return id;},
    clearTimeout: id => timers.delete(id),
    fetch: async (url, options = {}) => {
      requests.push({url, ...options, body: options.body ? JSON.parse(options.body) : undefined});
      if (!responses.length && url === '/api/v1/students') {
        return {ok: true, status: 200, json: async () => ({items: [{student_id: 'SYN', student_name: 'Demo Student'}]})};
      }
      assert.ok(responses.length, `Unexpected HTTP request ${url}`);
      const data = responses.shift();
      return {ok: data.status < 400, status: data.status, json: async () => structuredClone(data.body)};
    }, console,
  });
  vm.runInContext(source, context);
  const state = vm.runInContext('state', context);
  state.connected = true; state.token = 'synthetic-token';
  return {nodes, state, context, created, requests, responses, blobs,
    async load() {
      nodes['exam-id'].value = snapshot.exam_id; nodes.revision.value = String(snapshot.exam_revision);
      responses.push({status: 200, body: snapshot}); await nodes['load-approved'].fire('click');
      requests.length = 0;
    },
    render: data => {context.fixture = data; vm.runInContext('render(fixture)', context);},
    body: () => vm.runInContext('requestBody()', context),
    async tick() {const next = [...timers].find(([, t]) => t.ms === 1000); assert.ok(next, 'poll timer'); timers.delete(next[0]); await next[1].fn();},
  };
}

function job(state = 'COMPLETED') {
  return {metadata: {job_id: 'G_SYN', state, experimental: false, test_id: 'EX_SYN', exam_revision: 2, completed_questions: state === 'COMPLETED' ? 2 : 0,
    total_questions: 2, definite_questions: 1, uncertain_questions: 1, provider_failures: 1, elapsed_seconds: 1.2,
    questions: [{question_id: 'Q1', seconds: .4, issue: null}, {question_id: 'Q2', seconds: .8, issue: 'provider_failure'}]},
    result: {test_id: 'SYN', student_id: 'SYN', submissions: state === 'COMPLETED' ? [
      {question_id: 'Q1', answer: [{step: 1, description: '<img src=x onerror=alert(1)>', start: 0, end: 4}],
        grading_result: {overall_result: 'CORRECT', errors: []}},
      {question_id: 'Q2', answer: [], grading_result: {overall_result: 'UNCERTAIN', errors: []}},
    ] : [], feedback: state === 'COMPLETED' ? 'Whole-exam feedback.' : null}};
}

async function run() {
  let passed = 0;
  {
    const h = harness(); await h.load();
    assert.equal(h.state.editors.length, 2);
    h.state.editors[0].editor.value = 'Edited raw answer\nwith exact spacing.';
    const body = h.body();
    assert.equal(body.answers[0].student_answer, 'Edited raw answer\nwith exact spacing.');
    assert.equal(body.mode, 'approved_snapshot'); assert.equal(body.questions, undefined); passed++;
  }
  {
    const h = harness();
    h.responses.push({status: 200, body: {}},
      {status: 200, body: {items: [{student_id: 'SYN', student_name: 'Le Phuong Linh'}]}},
      {status: 200, body: {items: [snapshot]}});
    await h.nodes['connect-form'].fire('submit');
    assert.deepEqual(h.requests.map(request => request.url), ['/ui/config', '/api/v1/students', '/ui/grading/exams']);
    assert.match(h.nodes['approved-picker'].children[1].textContent, /SYN_Le Phuong Linh/);
    h.nodes['approved-picker'].value = '0';
    h.responses.push({status: 200, body: snapshot});
    await h.nodes['approved-picker'].fire('change');
    assert.equal(h.state.editors.length, 2);
    assert.equal(h.nodes['exam-summary'].hidden, false);
    const student = h.nodes['exam-details'].children.find(group => group.children[0].textContent === 'Học sinh');
    assert.equal(student.children[1].textContent, 'SYN_Le Phuong Linh');
    assert.equal(h.requests.filter(request => request.url === '/api/v1/students').length, 1);
    assert.equal(h.body().student_id, 'SYN');
    assert.match(h.nodes['answer-editors'].textContent, /Câu 1.*Nhận biết.*Tối đa 5 điểm/);
    passed++;
  }
  {
    const h = harness({search: '?exam_id=EX_SYN&revision=2'});
    h.nodes.token.value = 'synthetic-token';
    h.responses.push({status: 200, body: {}}, {status: 200, body: snapshot},
      {status: 200, body: {items: [{student_id: 'SYN', student_name: 'Demo Student'}]}},
      {status: 200, body: {items: [snapshot]}});
    await h.nodes['connect-form'].fire('submit');
    const student = h.nodes['exam-details'].children.find(group => group.children[0].textContent === 'Học sinh');
    assert.equal(student.children[1].textContent, 'SYN_Demo Student');
    assert.equal(h.state.approved.student_id, 'SYN');
    assert.equal(h.body().student_id, 'SYN');
    assert.equal(h.requests.filter(request => request.url === '/api/v1/students').length, 1);
    passed++;
  }
  {
    const h = harness({search: '?exam_id=EX_SYN&revision=2'});
    h.nodes.token.value = 'synthetic-token';
    h.responses.push({status: 200, body: {}}, {status: 200, body: snapshot},
      {status: 503, body: {error: {code: 'STUDENT_LIST_UNAVAILABLE', message: 'Unavailable'}}},
      {status: 200, body: {items: [snapshot]}});
    await h.nodes['connect-form'].fire('submit');
    const student = h.nodes['exam-details'].children.find(group => group.children[0].textContent === 'Học sinh');
    assert.equal(student.children[1].textContent, 'SYN');
    assert.match(h.nodes['approved-picker'].children[1].textContent, /SYN · rev 2/);
    assert.equal(h.state.approved.student_id, 'SYN');
    assert.equal(h.body().student_id, 'SYN');
    passed++;
  }
  {
    const h = harness();
    for (const id of ['mode', 'example', 'input-json', 'import', 'approved-answers']) assert.equal(h.nodes[id], undefined);
    assert.throws(() => h.body(), /Nạp đề đã duyệt/);
    passed++;
  }
  {
    const h = harness(); await h.load(); const a = h.body(); const b = h.body();
    assert.equal(a.idempotency_key, b.idempotency_key);
    h.state.editors[0].editor.value += 'changed'; assert.notEqual(h.body().idempotency_key, a.idempotency_key); passed++;
  }
  {
    const h = harness(); await h.load(); const previous = h.body();
    await h.nodes['new-attempt'].fire('click');
    const next = h.body();
    assert.ok(next.attempt_id);
    assert.notEqual(next.idempotency_key, previous.idempotency_key);
    assert.equal(h.body().attempt_id, next.attempt_id);
    assert.deepEqual(next.answers, previous.answers);
    passed++;
  }
  {
    const h = harness(); const result = job();
    result.metadata.assessment = {state: 'pending'};
    h.render(result); assert.equal(h.state.busy, true);
    result.metadata.assessment = {state: 'applied', used_questions: 1, total_questions: 2};
    result.result.submissions[0].rubric_assessment = {status: 'ASSESSED', observed_level: 3, rationale: 'Lỗi tính cục bộ.'};
    h.render(result); assert.equal(h.state.busy, false);
    assert.match(h.nodes.status.textContent, /Đã cập nhật từ 1\/2 câu/);
    assert.match(h.nodes.results.textContent, /Mức đạt: 3\/4/);
    passed++;
  }
  {
    const h = harness(); await h.load(); h.responses.push({status: 202, body: job('QUEUED')});
    await h.nodes.start.fire('click'); assert.equal(h.requests[0].url, '/api/v1/grading/jobs');
    assert.equal(h.requests[0].headers.Authorization, 'Bearer synthetic-token');
    assert.equal(h.state.busy, true); assert.equal(h.nodes.progress.value, 0);
    h.responses.push({status: 200, body: job()}); await h.tick();
    assert.equal(h.requests[1].url, '/api/v1/grading/jobs/G_SYN');
    assert.equal(h.state.busy, false); assert.equal(h.nodes.progress.value, 2); passed++;
  }
  {
    const h = harness(); h.render(job());
    assert.ok(h.nodes.status.textContent.includes('Đã xử lý hết các câu'));
    assert.ok(h.nodes.status.textContent.includes('1 câu chưa kết luận'));
    assert.ok(!h.nodes.status.textContent.includes('Tất cả câu đã có kết luận xác định'));
    assert.ok(h.nodes.results.textContent.includes('Đúng'));
    assert.ok(h.nodes.results.textContent.includes('Chưa kết luận'));
    assert.ok(h.nodes.results.textContent.includes('Dịch vụ AI không sẵn sàng'));
    const incomplete = job();
    incomplete.result.submissions[0].grading_result = {overall_result: 'INCORRECT', errors: [
      {step: 0, error_type: 'INCOMPLETE_SOLUTION', skill_ids: ['A001'], reason: 'Bài làm tự luận chưa đầy đủ.'},
    ]};
    h.render(incomplete);
    assert.ok(h.nodes.results.textContent.includes('Lỗi đầu tiên · bước 0:'));
    assert.equal(h.nodes.feedback.hidden, false); passed++;
  }
  {
    const h = harness(); h.render(job());
    assert.ok(h.nodes.results.textContent.includes('<img src=x onerror=alert(1)>'));
    assert.ok(!h.created.some(n => n.tagName === 'img' || n.tagName === 'script'));
    assert.ok(!source.includes('innerHTML')); passed++;
  }
  {
    const h = harness(); await h.load(); h.responses.push({status: 409, body: {error: {
      code: 'GRADING_CONTEXT_NOT_READY', message: 'Cần rubric id, description, skill_ids.'}}});
    await h.nodes.start.fire('click');
    assert.ok(h.nodes.notice.textContent.includes('GRADING_CONTEXT_NOT_READY'));
    assert.ok(h.nodes.notice.textContent.includes('skill_ids')); assert.equal(h.state.busy, false); passed++;
  }
  {
    const h = harness(); h.render(job()); await h.nodes.download.fire('click');
    assert.equal(h.blobs.length, 1); const downloaded = JSON.parse(await h.blobs[0].text());
    assert.deepEqual(downloaded, job().result); assert.equal(downloaded.metadata, undefined);
    assert.ok(h.created.some(n => n.tagName === 'a' && n.download === 'G_SYN.json' && n.clicked)); passed++;
  }
  {
    const h = harness(); h.nodes['job-id'].value = 'G_SYN'; h.responses.push({status: 200, body: job()});
    await h.nodes['reopen-form'].fire('submit'); assert.equal(h.requests[0].url, '/api/v1/grading/jobs/G_SYN');
    assert.equal(h.nodes.download.disabled, false); passed++;
  }
  {
    const h = harness();
    const saved = job();
    const translated = 'Học sinh cho rằng có 8 cách chọn nam và 8 cách chọn nữ, rồi nhân để được 64.';
    const english = 'Student claims 8 choices for male and 8 for female, then multiplies them to get 64.';
    saved.result.submissions[0].answer[0].description = translated;
    saved.result.submissions[0].grading_result = {overall_result: 'INCORRECT', errors: [
      {step: 1, error_type: 'METHOD_OR_CONDITION_ERROR', skill_ids: ['A009'], reason: 'Sai điều kiện áp dụng.'},
    ]};
    h.nodes['job-id'].value = 'G_SYN'; h.responses.push({status: 200, body: saved});
    await h.nodes['reopen-form'].fire('submit');
    assert.ok(h.nodes.results.textContent.includes(translated));
    assert.ok(!h.nodes.results.textContent.includes(english));
    assert.ok(h.nodes.results.textContent.includes('Chưa đúng'));
    assert.ok(h.nodes.results.textContent.includes('A009'));
    h.responses.push({status: 200, body: saved});
    await h.nodes['reopen-form'].fire('submit');
    assert.ok(h.nodes.results.textContent.includes(translated));
    assert.ok(!h.nodes.results.textContent.includes(english));
    assert.equal(h.state.envelope.result.submissions[0].grading_result.overall_result, 'INCORRECT');
    passed++;
  }
  {
    const h = harness();
    const saved = job();
    const english3 = 'Student answer correctly identifies the problem and applies the formula.';
    const english4 = 'Student recognized that each match is between two teams and counted the pairs.';
    const viSteps = ['Học sinh xác định dữ kiện của bài toán.', 'Học sinh đếm số cặp đội.'];
    saved.result.submissions[0].answer = [{step: 1, description: viSteps[0], start: 0, end: 8}];
    saved.result.submissions[0].rubric_assessment = {status: 'ASSESSED', observed_level: 4, rationale: english3};
    saved.result.submissions[1].answer = [{step: 1, description: viSteps[1], start: 0, end: 8}];
    saved.result.submissions[1].grading_result = {overall_result: 'INCORRECT', errors: []};
    saved.result.submissions[1].rubric_assessment = {status: 'ASSESSED', observed_level: 2, rationale: english4};
    h.nodes['job-id'].value = 'G_OLD'; h.responses.push({status: 200, body: saved});
    await h.nodes['reopen-form'].fire('submit');
    const rendered = h.nodes.results.textContent;
    assert.equal((rendered.match(/Chưa có nhận xét tiếng Việt cho câu này\./g) || []).length, 2);
    assert.ok(!rendered.includes(english3) && !rendered.includes(english4));
    assert.ok(rendered.includes('Mức đạt: 4/4') && rendered.includes('Mức đạt: 2/4'));
    assert.ok(viSteps.every(text => rendered.includes(text)));
    assert.equal(h.requests.length, 1);
    assert.equal(h.state.envelope.result.submissions[0].rubric_assessment.rationale, english3);
    assert.equal(h.state.envelope.result.submissions[1].rubric_assessment.rationale, english4);
    passed++;
  }
  {
    const h = harness();
    const saved = job();
    const rationale3 = 'Bài làm xác định đúng yêu cầu và áp dụng công thức phù hợp.';
    const rationale4 = 'Bài làm nhận ra mỗi trận gồm hai đội và đếm số cặp.';
    const step3 = 'Học sinh xác định dữ kiện và áp dụng công thức.';
    const step4 = 'Học sinh xác định mỗi trận gồm hai đội.';
    saved.result.submissions[0].answer[0].description = step3;
    saved.result.submissions[0].rubric_assessment = {status: 'ASSESSED', observed_level: 4, rationale: rationale3};
    saved.result.submissions[1].answer = [{step: 1, description: step4, start: 0, end: 8}];
    saved.result.submissions[1].grading_result = {overall_result: 'INCORRECT', errors: []};
    saved.result.submissions[1].rubric_assessment = {status: 'ASSESSED', observed_level: 2, rationale: rationale4};
    h.nodes['job-id'].value = 'G_NEW'; h.responses.push({status: 200, body: saved});
    await h.nodes['reopen-form'].fire('submit');
    const rendered = h.nodes.results.textContent;
    assert.ok(rendered.includes(rationale3) && rendered.includes(rationale4));
    assert.ok(rendered.includes(step3) && rendered.includes(step4));
    assert.ok(rendered.includes('Mức đạt: 4/4') && rendered.includes('Mức đạt: 2/4'));
    assert.equal(h.requests.length, 1);
    passed++;
  }
  {
    const h = harness();
    await h.load();
    const body = h.body();
    assert.equal(body.exam_revision, 2);
    assert.equal(body.answers[0].student_answer, '');
    assert.equal(body.student_id, 'SYN');
    passed++;
  }
  {
    const h = harness();
    h.nodes['job-id'].value = 'G_SYN';
    const oldJob = job(); oldJob.metadata.experimental = true;
    h.responses.push({status: 200, body: oldJob});
    await h.nodes['reopen-form'].fire('submit');
    assert.equal(h.state.envelope, null);
    assert.equal(h.nodes.notice.attributes.role, 'alert');
    passed++;
  }
  {
    const h = harness();
    h.nodes['exam-id'].value = 'EX_SYN'; h.nodes.revision.value = '2';
    h.responses.push({status: 200, body: {exam_id: 'EX_SYN', exam_revision: 2, student_id: 'SERVER_STUDENT',
      questions: [{question_id: 'Q1', question_text: 'Câu hỏi đã duyệt.'}], answers: [{question_id: 'Q1', student_answer: ''}]}});
    await h.nodes['load-approved'].fire('click');
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_SYN/grading-context?revision=2');
    assert.equal(h.state.approved.student_id, 'SERVER_STUDENT');
    h.state.editors[0].editor.value = 'Bài làm nguyên văn.';
    assert.equal(h.body().answers[0].student_answer, 'Bài làm nguyên văn.');
    assert.equal(h.body().questions, undefined);
    h.responses.push({status: 200, body: {exam_id: 'EX_SYN', exam_revision: 2, student_id: 'SERVER_STUDENT',
      questions: [{question_id: 'Q1', question_text: 'Câu hỏi đã duyệt.'}], answers: [{question_id: 'Q1', student_answer: ''}]}});
    await h.nodes['load-approved'].fire('click');
    assert.equal(h.state.editors[0].editor.value, 'Bài làm nguyên văn.');
    h.nodes.revision.value = '3'; assert.throws(() => h.body(), /Nạp lại/); passed++;
  }
  {
    const h = harness();
    await h.load();
    h.nodes['exam-id'].value = 'EX_WRONG';
    h.responses.push({status: 409, body: {error: {code: 'GRADING_CONTEXT_NOT_READY', message: 'Revision thiếu rubric'}}});
    await h.nodes['load-approved'].fire('click');
    assert.equal(h.nodes.notice.attributes.role, 'alert');
    assert.equal(h.state.editors[0].question_id, 'Q1');
    assert.throws(() => h.body(), /Nạp lại/);
    passed++;
  }
  {
    const h = harness(); h.state.approved = {exam_id: 'EX_SYN'};
    h.responses.push({status: 200, body: {items: [{job_id: 'G_SYN', test_id: 'EX_SYN', state: 'COMPLETED', created_at: '2026-11-21'}]}});
    await h.nodes['load-history'].fire('click');
    assert.equal(h.requests[0].url, '/api/v1/grading/jobs?exam_id=EX_SYN');
    const button = h.nodes['job-history'].children[0].children[0];
    h.responses.push({status: 200, body: job()}); await button.fire('click');
    assert.equal(h.nodes['job-id'].value, 'G_SYN'); assert.equal(h.nodes.download.disabled, false); passed++;
  }
  {
    const h = harness({search: '?exam_id=EX_SYN&revision=2'});
    assert.equal(h.nodes['exam-id'].value, 'EX_SYN');
    h.nodes.token.value = 'session-secret';
    h.responses.push({status: 200, body: {}}, {status: 200, body: {exam_id: 'EX_SYN', exam_revision: 2, student_id: 'S',
      questions: [{question_id: 'Q1', question_text: 'Đề.'}], answers: [{question_id: 'Q1', student_answer: ''}]}});
    await h.nodes['connect-form'].fire('submit');
    assert.equal(h.state.editors.length, 1);
    assert.equal(h.nodes['connect-form'].hidden, true);
    assert.equal(h.nodes.connection.attributes['data-connected'], 'true');
    assert.ok(h.nodes['back-to-exam'].href.includes('route=%2Fstudents%2FS%2Fexams%2FEX_SYN'));
    assert.ok(h.nodes['grading-nav-students'].href.includes('route=%2Fstudents'));
    assert.ok(h.requests.every(r => !r.url.includes('session-secret'))); passed++;
  }
  {
    const h = harness({search: '?exam_id=EX_OLD&revision=2'});
    h.nodes.token.value = 'session-secret';
    h.responses.push({status: 200, body: {}}, {status: 409, body: {error: {code: 'GRADING_CONTEXT_NOT_READY', message: 'Snapshot cũ thiếu rubric.'}}});
    await h.nodes['connect-form'].fire('submit');
    assert.equal(h.state.connected, true);
    assert.equal(h.nodes.connection.textContent, 'Đã kết nối');
    assert.ok(h.nodes.notice.textContent.includes('GRADING_CONTEXT_NOT_READY')); passed++;
  }
  console.log(JSON.stringify({passed}));
}

run().catch(error => {console.error(error); process.exitCode = 1;});
