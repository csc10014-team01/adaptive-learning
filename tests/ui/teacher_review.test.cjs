// Execute the shipped app.js with a minimal DOM and mocked HTTP responses.
// No browser, packages, live Qwen, or production credentials are required.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Node {
  constructor(tag = 'div') {
    this.tagName = tag; this.children = []; this.attributes = {}; this.listeners = {};
    this.value = ''; this.disabled = false; this.checked = false; this.hidden = false;
    this.className = ''; this._text = '';
    this.dataset = {};
    this.style = {};
    this.classList = {
      contains: name => this.className.split(' ').includes(name),
      toggle: (name, force) => {
        const values = new Set(this.className.split(' ').filter(Boolean));
        const add = force === undefined ? !values.has(name) : force;
        if (add) values.add(name); else values.delete(name);
        this.className = [...values].join(' ');
      },
      add: name => this.classList.toggle(name, true),
      remove: name => this.classList.toggle(name, false),
    };
  }
  set textContent(value) { this._text = String(value); this.children = []; }
  get textContent() { return this._text + this.children.map(n => n.textContent).join(''); }
  get childNodes() { return this.children; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this._text = ''; this.children = nodes; }
  cloneNode() { return new Node(this.tagName); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  removeAttribute(name) { delete this.attributes[name]; }
  getAttribute(name) { return this.attributes[name] ?? null; }
  addEventListener(event, listener) { (this.listeners[event] ||= []).push(listener); }
  async fire(event, extra = {}) { for (const listener of this.listeners[event] || []) await listener({preventDefault() {}, target: this, ...extra}); }
  reportValidity() { return true; }
  focus() {}
  get options() { return this.children; }
  closest(selector) {
    if (selector === '[data-act]' && this.dataset?.act) return this;
    if (selector === '.fg-q' && this.tagName === 'article') return this;
    if (selector === '.fg-q' && this.parentElement?.tagName === 'article') return this.parentElement;
    return this;
  }
  querySelectorAll() { return []; }
}

const root = path.resolve(__dirname, '../..');
const source = fs.readFileSync(path.join(root, 'src/ui/static/app.js'), 'utf8');
const html = fs.readFileSync(path.join(root, 'src/ui/static/index.html'), 'utf8');

function harness(generator = 'qwen', withConfig = false, withDraft = false) {
  const roots = [...html.matchAll(/id="([^"]+)"/g)].map(match => {
    const node = new Node(); node.id = match[1]; return node;
  });
  for (const id of ['exam-pane', 'plan-pane', 'notice', 'output', 'nav-grading', 'teacher-token', 'connect-button', 'download-button']) {
    if (!roots.some(node => node.id === id)) { const node = new Node(); node.id = id; roots.push(node); }
  }
  function all() {
    const result = [];
    function visit(node) { result.push(node); for (const child of node.children) visit(child); }
    for (const node of roots) visit(node);
    return result;
  }
  const document = {
    addEventListener() {},
    getElementById: id => all().find(n => n.id === id) || null,
    createElement: tag => new Node(tag), createElementNS: (_, tag) => new Node(tag), createDocumentFragment: () => new Node('fragment'),
    querySelectorAll: selector => all().filter(n => n.classList.contains(selector.slice(1))),
  };
  const requests = [], responses = [];
  const location = {hash: ''};
  const context = vm.createContext({document, window: {location, addEventListener() {}, scrollTo() {}}, location,
    history: {}, URLSearchParams, URL, Blob, AbortController, setTimeout, clearTimeout,
    setInterval: (...args) => { const timer = setInterval(...args); timer.unref(); return timer; }, clearInterval, console,
    fetch: async (url, options) => {
      requests.push({url, ...options, body: options.body ? JSON.parse(options.body) : undefined});
      assert.ok(responses.length, `Unexpected HTTP call: ${url}`);
      const entry = responses.shift();
      const value = typeof entry === 'function' ? await entry() : entry;
      return {ok: value.status < 400, status: value.status, json: async () => value.body};
    }});
  vm.runInContext(source, context, {filename: 'app.js'});
  const state = vm.runInContext('state', context);
  state.connected = true; state.token = 'synthetic-teacher-token'; state.config = {backend: generator};
  function present(exam) {
    context.fixture = exam;
    vm.runInContext('acceptExam(fixture)', context);
  }
  const get = id => document.getElementById(id);
  const run = script => vm.runInContext(script, context);
  let viewsLoaded = false;
  if (withConfig || withDraft) {
    document.documentElement = new Node();
    document.body = new Node();
    if (get('theme-toggle')) get('theme-toggle').parentElement = new Node();
  }
  if (withDraft) {
    for (const id of ['dr-name', 'dr-grade', 'dr-meta', 'dr-questions', 'dr-sum-subject', 'dr-sum-qd', 'dr-sum-score',
      'dr-dist-bar', 'dr-dist-list', 'dr-focus', 'dr-strategy-text', 'dr-fit', 'dr-fit-title', 'dr-fit-text', 'dr-fit-list',
      'dr-edit', 'view-draft', 'dr-regen-all', 'dr-save', 'dr-refresh', 'dr-deliver', 'dr-deliver-text',
      'dr-open-grading', 'dr-return-profile', 'dr-delivery-status']) {
      if (!get(id)) { const node = new Node(); node.id = id; roots.push(node); }
    }
    get('view-draft').querySelectorAll = () => [];
  }
  if (get('dr-questions')) {
    get('dr-questions').addEventListener('click', event => {
      const button = event.target.closest ? event.target.closest('[data-act]') : event.target;
      if (!button || button.dataset.act !== 'toggle') return;
      const answer = get(button.getAttribute('aria-controls'));
      answer.hidden = !answer.hidden;
      button.setAttribute('aria-expanded', String(!answer.hidden));
    });
  }
  if (withConfig) {
    state.connected = false;
    get('cf-questions').value = '4';
    get('cf-duration').value = '45';
    get('view-config').querySelectorAll = () => ['adaptive', 'default_blueprint'].map(value => Object.assign(new Node('input'), {value}));
    context.Option = function (name, value) { return Object.assign(new Node('option'), {textContent: name, value}); };
    context.setTimeout = (callback, delay) => delay === 0 ? null : setTimeout(callback, delay);
    vm.runInContext(fs.readFileSync(path.join(root, 'src/ui/static/views.js'), 'utf8'), context);
    state.connected = true;
    viewsLoaded = true;
    state.students = [{student_id: 'S', student_name: 'Học sinh S', grade_level: 10}];
    state.topics = [{topic_id: 'combinatorics', grade_level: 10, skills: [{skill_id: 'A001', name: 'Quy tắc cộng'}]}];
    run('view.current = "config"');
  }
  if (withDraft) {
    if (!viewsLoaded) vm.runInContext(fs.readFileSync(path.join(root, 'src/ui/static/views.js'), 'utf8'), context);
  }
  const buttons = () => all().filter(n => n.tagName === 'button');
  for (const id of ['exam-pane', 'refresh-draft-button']) {
    if (!get(id)) { const node = new Node('button'); node.id = id; roots.push(node); }
  }
  const accepts = () => all().filter(n => n.tagName === 'input' && n.type === 'checkbox');
  const regenerate = () => buttons().find(n => n.attributes['aria-label'] === 'Tạo lại câu 1');
  return {state, requests, responses, present, get, all, buttons, accepts, regenerate, run, location, context};
}

function draft(generator = 'qwen') {
  return {exam_id: 'EX_test', student_id: 'S', grade_level: 10, title: 'Synthetic exam',
    total_questions: 2, duration_minutes: 30, total_score: 10, revision: 1,
    status: 'pending_teacher_review', provenance: {generator, model: generator === 'qwen' ? 'mock' : null},
    questions: [1, 2].map(i => ({question_id: `Q${i}`, order_index: i, max_score: 5,
      content_latex: `Câu hỏi mẫu ${i}`, skill_ids: ['A001'], cognitive_level: 'recognition', generate_type: 'direct',
      source_ref: {kind: generator === 'qwen' ? 'template' : 'question', id: `SOURCE${i}`},
      template_instance: generator === 'qwen' ? {instance_id: `TI${i}`, parameters: {n: 5}, signature: `SIG${i}`} : null,
      answer: {correct_answer: '<img src=x onerror=alert(1)>', explanation: 'Reference'},
      step_solutions: [{step_number: 1, explanation: 'Reference', score: 5}], rubric: [{criteria: 'Reference', sub_score: 5}],
      validation: {auto_status: generator === 'fake' ? 'not_evaluated' : 'needs_review', review_notes: [], teacher_approved: false}}))};
}

async function acceptAll(h) {
  for (const node of h.accepts()) { node.checked = true; await node.fire('change'); }
}

async function run() {
  let passed = 0;
  {
    const h = harness(); const exam = draft(); h.present(exam);
    assert.ok(h.get('exam-pane').textContent.includes('Direct (trực tiếp)'));
    assert.equal(h.get('approve-exam-button').disabled, false);
    assert.equal(h.state.acceptedQuestions.size, 0);
    const approved = {...exam, revision: 2, status: 'approved', teacher_review: {notes: 'Checked'}};
    h.responses.push({status: 200, body: approved});
    await h.get('approve-exam-button').fire('click');
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/approve');
    assert.deepEqual(h.requests[0].body, {expected_revision: 1});
    assert.equal(h.requests[0].headers.Authorization, 'Bearer synthetic-teacher-token');
    assert.equal(h.state.exam.revision, 2); assert.equal(h.accepts().length, 0);
    assert.ok(h.get('exam-pane').textContent.includes('Giáo viên đã duyệt đề.'));
    assert.ok(h.state.exam.questions.every(q => !q.validation.teacher_approved));
    passed++;
  }
  {
    const h = harness(); const exam = draft(); h.present(exam); await acceptAll(h);
    const updated = {...exam, revision: 2, questions: [{...exam.questions[0], question_id: 'Q1_NEW', content_latex: 'New wording', generate_type: 'indirect',
      template_presentation: {presentation_id: 'experimental_indirect', verification_status: 'experimental'}}, exam.questions[1]]};
    h.responses.push({status: 200, body: updated});
    await h.regenerate().fire('click');
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/questions/Q1/regenerate');
    assert.deepEqual(h.requests[0].body, {expected_revision: 1});
    assert.equal(h.state.exam.questions[0].question_id, 'Q1_NEW');
    assert.ok(h.get('exam-pane').textContent.includes('Indirect (gián tiếp)'));
    assert.ok(h.get('exam-pane').textContent.includes('chưa kiểm chứng đầy đủ về ngữ nghĩa toán học'));
    assert.deepEqual(h.state.exam.questions[1], exam.questions[1]);
    assert.equal(h.state.acceptedQuestions.size, 0);
    assert.equal(h.get('approve-exam-button').disabled, false);
    passed++;
  }
  {
    const h = harness(); const exam = draft(); h.present(exam); await acceptAll(h);
    h.responses.push({status: 502, body: {error: {code: 'INVALID_QWEN_OUTPUT', message: 'Failed'}}});
    await h.regenerate().fire('click');
    assert.equal(h.state.exam, exam); assert.equal(h.state.acceptedQuestions.size, 2);
    assert.ok(h.get('notice').textContent.includes('INVALID_QWEN_OUTPUT'));
    passed++;
  }
  {
    const h = harness(); const exam = draft(); h.present(exam); await acceptAll(h);
    h.responses.push({status: 409, body: {error: {code: 'EXAM_REVISION_CONFLICT', message: 'Stale'}}});
    await h.get('approve-exam-button').fire('click');
    assert.deepEqual(h.requests[0].body, {expected_revision: 1, accepted_question_ids: ['Q1', 'Q2']});
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/approve');
    passed++;
  }
  {
    const h = harness(); const exam = draft(); h.present(exam);
    let resolve;
    h.responses.push(() => new Promise(done => { resolve = done; }));
    const pending = h.regenerate().fire('click');
    assert.equal(h.state.busy, true); assert.equal(h.regenerate().disabled, true);
    assert.equal(h.get('refresh-draft-button').disabled, true);
    resolve({status: 200, body: {...exam, revision: 2}});
    await pending;
    assert.equal(h.state.busy, false); assert.equal(h.regenerate().disabled, false);
    passed++;
  }
  {
    const h = harness('fake'); h.present(draft('fake'));
    assert.equal(h.regenerate(), undefined); await acceptAll(h);
    assert.equal(h.get('approve-exam-button').disabled, false);
    passed++;
  }
  {
    const h = harness(); const exam = draft(); exam.status = 'approved'; exam.revision = 2;
    exam.questions[0].generate_type = 'indirect';
    exam.questions[0].template_presentation = {presentation_id: 'experimental_indirect', verification_status: 'experimental'};
    h.present(exam);
    assert.ok(h.get('exam-pane').textContent.includes('chưa kiểm chứng đầy đủ về ngữ nghĩa toán học'));
    assert.equal(h.get('approve-exam-button'), null); assert.equal(h.accepts().length, 0);
    h.responses.push({status: 200, body: {...draft(), revision: 3}});
    await h.regenerate().fire('click');
    assert.equal(h.requests[0].body.expected_revision, 2);
    assert.equal(h.state.exam.status, 'pending_teacher_review');
    assert.equal(h.get('approve-exam-button').disabled, false);
    passed++;
  }
  {
    const h = harness(); h.present(draft());
    assert.ok(h.get('exam-pane').textContent.includes('<img src=x onerror=alert(1)>'));
    assert.equal(h.all().some(n => n.tagName === 'img'), false);
    passed++;
  }
  {
    const h = harness();
    for (const id of ['exam-form', 'topic', 'question-count', 'duration', 'plan-button', 'retrieve-form', 'connection-settings']) {
      assert.equal(h.get(id), null, `Legacy generator control remains: ${id}`);
    }
    for (const id of ['view-config', 'cf-student', 'cf-questions', 'cf-duration', 'cf-dist-bar', 'cf-start', 'view-review']) {
      assert.ok(h.get(id), `Expected Frame 4 or review control: ${id}`);
    }
    passed++;
  }
  {
    const h = harness(); const exam = draft();
    exam.questions[0].source_ref.kind = 'question';
    exam.questions[0].template_instance = null;
    h.present(exam);
    assert.equal(h.buttons().filter(n => n.attributes['aria-label'] === 'Tạo lại câu 1').length, 0);
    assert.equal(h.buttons().filter(n => n.attributes['aria-label'] === 'Tạo lại câu 2').length, 1);
    passed++;
  }
  {
    const h = harness('fake'); const exam = draft('fake');
    exam.questions[0].source_ref.kind = 'template';
    exam.questions[0].template_instance = {instance_id: 'DEMO_TI', parameters: {n: 4}};
    h.present(exam);
    assert.equal(h.buttons().filter(n => n.attributes['aria-label'] === 'Tạo lại câu 1').length, 1);
    assert.equal(h.buttons().filter(n => n.attributes['aria-label'] === 'Tạo lại câu 2').length, 0);
    passed++;
  }
  {
    const h = harness(); const exam = draft(); h.present(exam);
    const first = h.accepts()[0]; first.checked = true; await first.fire('change');
    assert.equal(h.get('approve-exam-button').disabled, false);
    h.responses.push({status: 200, body: {...exam, revision: 2, status: 'approved'}});
    await h.get('approve-exam-button').fire('click');
    assert.deepEqual(h.requests[0].body, {expected_revision: 1, accepted_question_ids: ['Q1']});
    passed++;
  }
  {
    for (const mutate of [e => e.questions.pop(), e => e.questions[0].answer.correct_answer = '',
      e => e.questions[0].validation.blocking_errors = ['Unresolved generation error'],
      e => e.questions[0].validation.auto_status = 'not_evaluated']) {
      const h = harness(); const exam = draft(); mutate(exam); h.present(exam);
      assert.equal(h.get('approve-exam-button').disabled, true);
      await h.get('approve-exam-button').fire('click');
      assert.equal(h.requests.length, 0);
    }
    passed++;
  }
  {
    for (const status of ['HARD_FAIL', 'QUALITY_FAIL', 'RETRYABLE_FAIL']) {
      const h = harness(); const exam = draft();
      exam.quality_report = {status, approval_blocked: true, total_score: null, criteria: [], warnings: []};
      h.present(exam);
      assert.equal(h.get('approve-exam-button').disabled, true);
      await h.get('approve-exam-button').fire('click');
      assert.equal(h.requests.length, 0);
      assert.ok(h.get('exam-pane').textContent.includes('Chưa đủ bằng chứng để tính điểm W06.'));
    }
    passed++;
  }
  {
    const h = harness(); const exam = draft();
    exam.quality_report = {status: 'NEEDS_REVIEW', approval_blocked: false, total_score: null, criteria: [], warnings: []};
    h.present(exam);
    assert.equal(h.get('approve-exam-button').disabled, false);
    assert.ok(h.get('exam-pane').textContent.includes('Cần giáo viên đánh giá'));
    passed++;
  }
  const profile = {student_id: 'S', student_name: 'Học sinh S', grade_level: 10,
    skill_mastery: [{skill_id: 'A001', evidence_count: 3, mastery_score: 1}], learning_history: []};
  const quotas = {recognition: 1, understanding: 1, application: 2, advanced_application: 0};
  const plan = {strategy: 'focused_practice', skill_classifications: {A001: 'WEAK'}, quota_summary: {requested_levels: quotas}};
  const respond = (h, body) => h.responses.push({status: 200, body});
  {
    const h = harness('fake', true);
    respond(h, profile);
    respond(h, {...plan, warnings: ['cảnh báo thử nghiệm']});
    await h.run('loadConfigView("S")');
    assert.equal(h.get('cf-student').value, 'S');
    assert.equal(h.get('cf-start').disabled, false);
    assert.ok(h.get('cf-focus').textContent.includes('Quy tắc cộng'));
    assert.equal(h.get('cf-fit').hidden, true);
    assert.equal(h.get('cf-fit-list').children.length, 0);
    assert.ok(h.get('cf-strategy-text').textContent.length > 0);
    assert.equal(h.get('cf-dist-total').textContent, 'Tổng: 100%');
    assert.equal(h.requests[1].body.difficulty_distribution, null);
    passed++;
  }
  {
    const h = harness('fake', true);
    respond(h, profile);
    respond(h, plan);
    await h.run('loadConfigView("S")');
    respond(h, draft('fake'));
    await h.run('cfStart()');
    assert.equal(h.requests[2].url, '/api/v1/exams/generate');
    assert.deepEqual(h.requests[2].body, h.requests[1].body);
    assert.equal(h.location.hash, '#/students/S/exams/EX_test');
    const generatedWithWarnings = draft('fake');
    generatedWithWarnings.planner_summary = {...plan, warnings: ['cảnh báo thử nghiệm']};
    h.context.draft = generatedWithWarnings;
    h.run('dr.exam = draft; dr.profile = {student_name: "Học sinh S", grade_level: 10}; dr.topics = []; renderDraft();');
    assert.equal(h.get('dr-fit').hidden, true);
    assert.equal(h.get('dr-fit-list').children.length, 0);
    assert.ok(h.get('dr-strategy-text').textContent.length > 0);
    assert.ok(generatedWithWarnings.planner_summary.warnings.length);
    passed++;
  }
  {
    const h = harness('fake', true);
    h.run('cf.mode = "default_blueprint"');
    respond(h, profile);
    await h.run('loadConfigView("S")');
    assert.equal(h.requests.length, 1);
    assert.deepEqual(h.get('cf-dist-cells').children.map(node => node.children[1].textContent), ['25%', '25%', '50%', '0%']);
    respond(h, draft('fake'));
    await h.run('cfStart()');
    assert.equal(h.requests[1].body.generation_mode, 'default_blueprint');
    assert.deepEqual(h.requests[1].body.difficulty_distribution, {recognition: 25, understanding: 25, application: 50, advanced_application: 0});
    passed++;
  }
  {
    const h = harness('fake', true);
    respond(h, profile);
    respond(h, plan);
    await h.run('loadConfigView("S")');
    await h.get('cf-q-plus').fire('click');
    await h.get('cf-d-plus').fire('click');
    h.run('clearTimeout(cf.timer)');
    assert.equal(h.get('cf-sum-q').textContent, '5 câu');
    assert.equal(h.get('cf-sum-d').textContent, '50 phút');
    assert.equal(h.get('cf-start').disabled, true);
    passed++;
  }
  {
    const h = harness('fake', true);
    respond(h, {...profile, skill_mastery: []});
    respond(h, {...plan, skill_classifications: {A001: 'NO_DATA'}});
    await h.run('loadConfigView("S")');
    assert.equal(h.get('cf-data-label').textContent, 'Dữ liệu hồ sơ: Cần bổ sung');
    h.get('cf-questions').value = '11';
    await h.get('cf-questions').fire('input');
    assert.equal(h.get('cf-start').disabled, true);
    assert.match(h.get('cf-questions-err').textContent, /1.*10/);
    passed++;
  }
  {
    const h = harness('fake', true);
    const skills = [
      {skill_id: 'A001', name: 'Quy tắc cộng'},
      {skill_id: 'A002', name: 'Quy tắc nhân'},
      {skill_id: 'A003', name: 'Hoán vị'},
    ];
    h.state.topics = [{topic_id: 'combinatorics', grade_level: 10, skills}];
    h.run('view.current = "profile"; view.studentId = "ST009"');
    const before = {...profile, student_id: 'ST009', student_name: 'Học sinh ST009',
      learning_history: [{test_id: 'TA0010'}],
      skill_mastery: [
        {skill_id: 'A001', mastery_score: 2, evidence_count: 1},
        {skill_id: 'A002', mastery_score: 0.5, evidence_count: 1},
        {skill_id: 'A003', mastery_score: 2, evidence_count: 1},
      ],
      assessment_details: {A001: {source: 'initial_profile'}, A002: {source: 'initial_profile'},
        A003: {source: 'initial_profile'}}};
    const after = {...before, learning_history: [{test_id: 'TA0010'}, {test_id: 'G_ST009'}],
      skill_mastery: before.skill_mastery.map(skill => ['A001', 'A003'].includes(skill.skill_id)
        ? {...skill, mastery_score: 3, evidence_count: 2} : skill),
      assessment_details: {A001: {source: 'pcm_accumulated'}, A002: {source: 'initial_profile'},
        A003: {source: 'pcm_accumulated'}}};
    const response = body => { respond(h, body); respond(h, {items: [{topic_id: 'combinatorics', grade_level: 10, skills}]});
      respond(h, {...plan, skill_classifications: {A001: 'PARTIAL', A002: 'PARTIAL', A003: 'PARTIAL'}}); };
    response(before);
    await h.run('loadProfileView("ST009")');
    const beforeRows = h.get('pf-skills').children.map(node => node.textContent);
    assert.ok(beforeRows[0].includes('Minh chứng: 1 · Cần thêm dữ liệu'));
    assert.ok(beforeRows[0].includes('50%'));
    assert.ok(beforeRows[1].includes('Minh chứng: 1 · Cần thêm dữ liệu'));
    assert.ok(beforeRows[1].includes('13%'));
    assert.ok(beforeRows[2].includes('Minh chứng: 1 · Cần thêm dữ liệu'));
    assert.ok(beforeRows[2].includes('50%'));

    respond(h, after);
    respond(h, {...plan, skill_classifications: {A001: 'PARTIAL', A002: 'PARTIAL', A003: 'PARTIAL'}});
    assert.equal(h.run('JSON.stringify({current: view.current, studentId: view.studentId, seq: pf.seq})'), '{"current":"profile","studentId":"ST009","seq":1}');
    await h.run('refreshOpenProfile("ST009", pf.seq, [{topic_id: "combinatorics", skills: state.topics[0].skills}])');
    const afterRows = h.get('pf-skills').children.map(node => node.textContent);
    assert.ok(afterRows[0].includes('Minh chứng: 2 · Cần thêm dữ liệu'));
    assert.ok(afterRows[0].includes('75%'), JSON.stringify({afterRows, requests: h.requests.map(r => r.url)}));
    assert.ok(afterRows[1].includes('Minh chứng: 1 · Cần thêm dữ liệu'));
    assert.ok(afterRows[1].includes('13%'));
    assert.ok(afterRows[2].includes('Minh chứng: 2 · Cần thêm dữ liệu'));
    assert.ok(afterRows[2].includes('75%'));
    assert.equal(h.get('pf-exams').textContent, '2 bài');
    assert.deepEqual(h.requests.filter(request => request.url === '/api/v1/students/ST009/profile').length, 2);

    h.run('showView("students")');
    const renderedBeforeLeave = h.get('pf-skills').children.length;
    await h.run('refreshOpenProfile("ST009", pf.seq - 1, [{topic_id: "combinatorics", skills: state.topics[0].skills}])');
    assert.equal(h.get('pf-skills').children.length, renderedBeforeLeave);
    h.run('showView("profile", "ST010")');
    assert.equal(h.get('pf-skills').children.length, 0);
    h.run('clearTimeout(pf.timer)');
    passed++;
  }
  {
    const h = harness('fake', true);
    h.state.token = 'synthetic+token';
    h.run('setControls()');
    assert.equal(h.get('nav-grading').href, '/grading#token=synthetic%2Btoken');
    h.state.connected = false;
    h.run('setControls()');
    assert.equal(h.get('nav-grading').href, '/grading');
    for (const hash of ['#/grading', '#/grading/submission%201']) {
      h.location.hash = hash;
      const route = h.run('parseRoute()');
      assert.equal(route.name, 'grading');
      assert.equal(route.submissionId, hash.endsWith('1') ? 'submission 1' : null);
      h.run('handleRoute()');
      assert.equal(h.get('view-grading').hidden, false);
      assert.equal(h.get('detail-topbar').hidden, true);
      assert.equal(h.get('nav-grading').attributes['aria-current'], 'page');
    }
    assert.equal(h.requests.length, 0);
    passed++;
  }
  return {passed, description: 'Teacher review, configuration and grading routes with actual UI scripts and mocked HTTP'};
}

module.exports = Object.assign(run, {harness, draft});
if (require.main === module) run().then(result => console.log(JSON.stringify(result))).catch(error => {
  console.error(error); process.exitCode = 1;
});
