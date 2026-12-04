// Exercise the shipped Figma views, including teacher review and grading handoff.
const assert = require('node:assert/strict');
const {harness, draft} = require('./teacher_review.test.cjs');

function setup() {
  const h = harness(); h.loadViews();
  const exam = draft();
  exam.topic_id = 'combinatorics';
  exam.questions.forEach(q => {q.answer.correct_answer = '8';});
  h.context.fixture = exam;
  h.evaluate("Object.assign(dr, {studentId: 'S', exam: fixture, profile: {student_name: 'Học sinh', grade_level: 10}, topics: []}); renderDraft();");
  return {h, exam};
}

async function run() {
  let passed = 0;
  {
    const {h, exam} = setup();
    assert.equal(h.get('dr-approve').disabled, false);
    assert.equal(h.get('dr-deliver').disabled, true);
    h.get('grading-criterion-1-0').value = 'Giáo viên xác nhận cách đếm.';
    const approved = structuredClone(exam);
    approved.status = 'approved'; approved.revision = 2;
    approved.questions.forEach(q => {q.grading_context = {reference_answer: '8', rubric: [{id: 'R1', description: 'Tiêu chí đã duyệt.', skill_ids: ['A001']}]};});
    h.responses.push({status: 200, body: approved});
    await h.get('dr-approve').fire('click');
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/approve');
    assert.equal(h.requests[0].body.expected_revision, 1);
    assert.equal(h.requests[0].body.grading_contexts.length, 2);
    assert.equal(h.requests[0].body.grading_contexts[0].rubric[0].description, 'Giáo viên xác nhận cách đếm.');
    assert.deepEqual(h.requests[0].body.grading_contexts[0].rubric[0].skill_ids, ['A001']);
    assert.equal(h.get('dr-approve').hidden, true);
    assert.equal(h.get('dr-deliver').disabled, false);
    await h.get('dr-deliver').fire('click');
    assert.equal(h.navigation[0], '/grading?exam_id=EX_test&revision=2#token=synthetic-teacher-token'); passed++;
  }
  {
    const {h} = setup();
    h.responses.push({status: 409, body: {error: {code: 'EXAM_REVISION_CONFLICT', message: 'Reload latest'}}});
    await h.get('dr-approve').fire('click');
    assert.equal(h.get('dr-approve').disabled, true);
    assert.equal(h.get('dr-deliver').disabled, true);
    const count = h.requests.length;
    await h.get('dr-approve').fire('click'); assert.equal(h.requests.length, count); passed++;
  }
  {
    const {h, exam} = setup();
    exam.quality_report = {status: 'HARD_FAIL', approval_blocked: true, total_score: null};
    h.context.fixture = exam; h.evaluate('dr.exam = fixture; renderDraft();');
    assert.equal(h.get('dr-approve').disabled, true);
    assert.ok(h.get('dr-quality-status').textContent.includes('Cần xử lý lỗi'));
    await h.get('dr-approve').fire('click'); assert.equal(h.requests.length, 0); passed++;
  }
  {
    const {h, exam} = setup();
    const updated = structuredClone(exam); updated.revision = 2;
    updated.questions[0].question_id = 'Q1_NEW';
    h.responses.push({status: 200, body: updated});
    await h.evaluate("drReplace('Q1')");
    assert.equal(h.requests[0].body.expected_revision, 1);
    assert.equal(h.evaluate('dr.exam.questions[0].question_id'), 'Q1_NEW');
    assert.equal(h.get('dr-deliver').disabled, true); passed++;
  }
  {
    const {h, exam} = setup(); exam.generation_mode = 'adaptive';
    h.context.requestFixture = {student_id: 'S', generation_mode: 'adaptive', selected_topic_ids: ['combinatorics'],
      total_questions: 2, duration_minutes: 30, previous_exam_id: 'STALE_REFERENCE'};
    h.evaluate('Object.assign(draftCtx, {examId: dr.exam.exam_id, request: requestFixture});');
    for (const nextId of ['EX_fresh', 'EX_following']) {
      const displayedId = h.evaluate('dr.exam.exam_id');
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
      h.context.fixture = fresh; h.evaluate('dr.exam = fixture;');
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
    h.context.fixture = exam; h.evaluate('dr.exam = fixture; renderDraft();');
    assert.equal(h.all().filter(n => n.dataset.act === 'replace').length, 2);
    h.responses.push({status: 409, body: {error: {code: 'NO_ELIGIBLE_REPLACEMENT', message: 'Không có nguồn thay thế. Đề hiện tại được giữ nguyên.'}}});
    await h.evaluate("drReplace('Q2')");
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/questions/Q2/regenerate');
    assert.equal(h.requests[0].body.expected_revision, 1);
    assert.equal(h.evaluate('dr.exam.questions[1].source_ref.id'), 'BANK_OLD');
    assert.equal(h.evaluate('dr.exam.revision'), 1);
    assert.ok(h.get('dr-alert-msg').textContent.includes('Đề hiện tại được giữ nguyên')); passed++;
  }
  console.log(JSON.stringify({passed}));
}
run().catch(e => {console.error(e); process.exitCode = 1;});
