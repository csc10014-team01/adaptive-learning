// Exercise the shipped Figma views, including the MIRA review entry point and regeneration.
const assert = require('node:assert/strict');
const {harness, draft} = require('./teacher_review.test.cjs');

function setup() {
  const h = harness('qwen', true);
  const exam = draft();
  exam.topic_id = 'combinatorics';
  exam.questions.forEach(q => {q.answer.correct_answer = '8';});
  h.context.fixture = exam;
  h.run("Object.assign(dr, {studentId: 'S', exam: fixture, profile: {student_name: 'Học sinh', grade_level: 10}, topics: []}); renderDraft();");
  return {h, exam};
}

async function run() {
  let passed = 0;
  {
    const {h} = setup();
    await h.get('dr-review').fire('click');
    assert.equal(h.location.hash, '#/review');
    assert.equal(h.state.exam.exam_id, 'EX_test');
    assert.equal(h.requests.length, 0);
    passed++;
  }
  {
    const {h} = setup();
    h.responses.push({status: 409, body: {error: {code: 'EXAM_REVISION_CONFLICT', message: 'Reload latest'}}});
    await h.run("drReplace('Q1')");
    assert.equal(h.get('dr-review').disabled, true);
    assert.equal(h.get('dr-refresh').hidden, false);
    const count = h.requests.length;
    await h.run("drReplace('Q1')");
    assert.equal(h.requests.length, count);
    passed++;
  }
  {
    const {h, exam} = setup();
    exam.quality_report = {status: 'HARD_FAIL', approval_blocked: true, total_score: null, criteria: []};
    await h.get('dr-review').fire('click');
    assert.equal(h.get('approve-exam-button').disabled, true);
    assert.equal(h.requests.length, 0);
    passed++;
  }
  {
    const {h, exam} = setup();
    const updated = structuredClone(exam); updated.revision = 2;
    updated.questions[0].question_id = 'Q1_NEW';
    h.responses.push({status: 200, body: updated});
    await h.run("drReplace('Q1')");
    assert.equal(h.requests[0].body.expected_revision, 1);
    assert.equal(h.run('dr.exam.questions[0].question_id'), 'Q1_NEW');
    assert.equal(h.get('dr-review').disabled, false); passed++;
  }
  {
    const {h, exam} = setup(); exam.generation_mode = 'adaptive';
    h.context.requestFixture = {student_id: 'S', generation_mode: 'adaptive', selected_topic_ids: ['combinatorics'],
      total_questions: 2, duration_minutes: 30, previous_exam_id: 'STALE_REFERENCE'};
    h.run('Object.assign(draftCtx, {examId: dr.exam.exam_id, request: requestFixture});');
    for (const nextId of ['EX_fresh', 'EX_following']) {
      const displayedId = h.run('dr.exam.exam_id');
      const fresh = {...structuredClone(exam), exam_id: nextId};
      h.responses.push({status: 200, body: fresh});
      await h.get('dr-regen-all').fire('click');
      const sent = h.requests.at(-1);
      assert.equal(sent.url, '/api/v1/exams/generate');
      assert.equal(sent.body.previous_exam_id, displayedId);
      assert.equal(sent.body.previous_exam_revision, 1);
      assert.equal(sent.body.previous_template_ids, undefined);
      assert.equal(sent.body.previous_question_ids, undefined);
      // Simulate the router opening the just-created exam before the next click.
      h.context.fixture = fresh; h.run('dr.exam = fixture;');
    }
    passed++;
  }
  {
    const {h, exam} = setup(); exam.generation_mode = 'adaptive'; exam.revision = 3;
    h.responses.push({status: 200, body: {...structuredClone(exam), exam_id: 'EX_reopened'}});
    await h.get('dr-regen-all').fire('click');
    assert.equal(h.requests[0].body.previous_exam_id, 'EX_test');
    assert.equal(h.requests[0].body.previous_exam_revision, 3);
    passed++;
  }
  {
    const {h, exam} = setup(); exam.generation_mode = 'default_blueprint';
    exam.quality_report = {request_snapshot: {difficulty_distribution: {recognition: 25, understanding: 35, application: 30, advanced_application: 10}}};
    h.responses.push({status: 200, body: {...structuredClone(exam), exam_id: 'EX_standard'}});
    await h.get('dr-regen-all').fire('click');
    assert.equal(h.requests[0].body.previous_exam_id, undefined);
    assert.equal(h.requests[0].body.previous_exam_revision, undefined);
    assert.equal(h.requests[0].body.generation_mode, 'default_blueprint');
    passed++;
  }
  {
    const {h, exam} = setup(); exam.generation_mode = 'adaptive';
    exam.questions[1].source_ref = {kind: 'question', id: 'BANK_OLD'};
    exam.questions[1].template_instance = null;
    h.context.fixture = exam; h.run('dr.exam = fixture; renderDraft();');
    assert.equal(h.all().filter(n => n.dataset.act === 'replace').length, 2);
    h.responses.push({status: 409, body: {error: {code: 'NO_ELIGIBLE_REPLACEMENT', message: 'Không có nguồn thay thế. Đề hiện tại được giữ nguyên.'}}});
    await h.run("drReplace('Q2')");
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/questions/Q2/regenerate');
    assert.equal(h.requests[0].body.expected_revision, 1);
    assert.equal(h.run('dr.exam.questions[1].source_ref.id'), 'BANK_OLD');
    assert.equal(h.run('dr.exam.revision'), 1);
    assert.ok(h.get('dr-alert-msg').textContent.includes('Đề hiện tại được giữ nguyên')); passed++;
  }
  console.log(JSON.stringify({passed}));
}
run().catch(e => {console.error(e); process.exitCode = 1;});
