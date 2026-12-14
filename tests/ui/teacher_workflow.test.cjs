// Exercise the MIRA draft footer, W08 handoff and regeneration.
const assert = require('node:assert/strict');
const {harness, draft} = require('./teacher_review.test.cjs');

function setup() {
  const h = harness('qwen', true, true);
  const exam = draft();
  exam.topic_id = 'combinatorics';
  exam.questions.forEach(q => {q.answer.correct_answer = '8';});
  exam.questions[1].answer.correct_answer = '3628800';
  exam.questions[0].answer.explanation = 'Gộp hai nhóm theo quy tắc cộng.';
  exam.questions[0].step_solutions = [
    {step_number: 1, explanation: 'Đếm nhóm thứ nhất.', score: 2},
    {step_number: 2, explanation: 'Cộng số cách của hai nhóm.', score: 3},
  ];
  h.context.fixture = exam;
  h.run("Object.assign(dr, {studentId: 'S', exam: fixture, profile: {student_name: 'Học sinh', grade_level: 10}, topics: []}); renderDraft();");
  h.run("state.view = {current: 'draft'};");
  return {h, exam};
}

async function run() {
  let passed = 0;
  {
    const {h, exam} = setup();
    assert.doesNotMatch(h.get('view-draft').textContent, /Rubric|Kiểm tra đáp án/);
    assert.equal(h.get('dr-questions').children.length, exam.questions.length);
    const card = h.get('dr-questions').children[0];
    assert.equal(card.children[0].children[0].textContent, `Câu ${exam.questions[0].order_index} · Nguồn: ${exam.questions[0].source_ref.id}`);
    assert.notEqual(exam.questions[0].source_ref.id, exam.questions[0].question_id);
    h.context.questionWithoutSource = {...exam.questions[0], source_ref: {kind: 'question'}};
    h.run('dr.exam = fixture;');
    assert.equal(h.run('questionCard(questionWithoutSource, []).children[0].children[0].textContent'), `Câu ${exam.questions[0].order_index}`);
    assert.match(card.children[2].textContent, /Đáp án/);
    const openedAnswer = card.children[3];
    assert.equal(openedAnswer.hidden, true);
    assert.match(openedAnswer.textContent, /8/);
    assert.equal(openedAnswer.children.length, 4);
    assert.equal(openedAnswer.children[3].children.length, exam.questions[0].step_solutions.length);
    assert.doesNotMatch(openedAnswer.textContent, /Rubric|điểm|Reference/);
    h.run(`dr.exam = fixture; drToggleAnswer = function(questionId) { const target = document.getElementById('ans-' + questionId); target.hidden = !target.hidden; }; drToggleAnswer('${exam.questions[0].question_id}');`);
    assert.equal(openedAnswer.hidden, false);
    assert.equal(openedAnswer.children.length, 4);
    assert.equal(openedAnswer.children[1].textContent, exam.questions[0].answer.correct_answer);
    assert.equal(openedAnswer.children[3].children[0].textContent, exam.questions[0].step_solutions[0].explanation);
    assert.equal(openedAnswer.children[3].children[1].textContent, exam.questions[0].step_solutions[1].explanation);
    exam.questions[0].step_solutions = [{step_number: 1, explanation: 'Reference', score: 5}];
    assert.equal(card.children[2].children[1].textContent, 'Thay câu');
    const button = h.get('dr-deliver');
    h.location.hash = '#/students/S/exams/EX_test';
    assert.equal(button.disabled, false);
    assert.equal(h.get('dr-deliver-text').textContent, 'Duyệt & Giao đề');
    assert.equal(h.get('dr-grading-review'), null);
    assert.equal(h.get('dr-reference-1'), null);
    const approved = structuredClone(exam);
    approved.status = 'approved';
    approved.revision = 2;
    approved.questions.forEach(q => { q.grading_context = {reference_answer: '8', rubric: [{id: 'R1', description: 'Reference', skill_ids: ['A001']}]}; });
    let finish;
    h.responses.push(() => new Promise(resolve => { finish = resolve; }));
    const pending = button.fire('click');
    assert.equal(button.disabled, true);
    assert.equal(h.get('dr-deliver-text').textContent, 'Đang duyệt và giao đề…');
    await button.fire('click');
    assert.equal(h.requests.length, 1);
    assert.equal(h.requests[0].url, '/api/v1/exams/EX_test/approve');
    assert.equal(h.requests[0].body.grading_contexts[1].reference_answer, '(3*1000000+628800)');
    assert.deepEqual(h.requests[0].body, {
      expected_revision: 1,
      grading_contexts: ['Q1', 'Q2'].map(question_id => ({
        question_id, reference_answer: question_id === 'Q2' ? '(3*1000000+628800)' : '8',
        rubric: [{id: 'R1', description: 'Reference', skill_ids: ['A001']}],
      })),
    });
    finish({status: 200, body: approved});
    await pending;
    assert.equal(h.location.hash, '#/students/S/exams/EX_test');
    assert.equal(button.hidden, true);
    assert.equal(h.get('dr-delivery-status').textContent, 'Đã duyệt & Giao đề cho học sinh Học sinh (S) ✓');
    assert.equal(h.get('dr-open-grading').hidden, false);
    assert.equal(h.get('dr-open-grading').disabled, false);
    assert.equal(h.get('dr-return-profile').hidden, false);
    assert.equal(h.get('dr-return-profile').href, '#/students/S');
    let navigation;
    h.location.assign = url => { navigation = url; };
    await h.get('dr-open-grading').fire('click');
    assert.equal(navigation, '/grading?exam_id=EX_test&revision=2#token=synthetic-teacher-token');
    passed++;
  }
  {
    const {h} = setup();
    h.responses.push({status: 422, body: {error: {code: 'INVALID_GRADING_REVIEW', message: 'Đáp án tham chiếu không hợp lệ cho Q2', details: [{field: 'grading_contexts.Q2.reference_answer', reason: 'unsupported'}]}}});
    await h.get('dr-deliver').fire('click');
    assert.match(h.get('dr-alert-msg').textContent, /Câu 2/);
    assert.match(h.get('dr-alert-msg').textContent, /mã: Q2/);
    assert.match(h.get('dr-alert-msg').textContent, /Thay câu/);
    assert.equal(h.get('dr-reference-1'), null);
    assert.equal(h.requests[0].body.grading_contexts[1].reference_answer, '(3*1000000+628800)');
    assert.equal(h.get('dr-deliver').disabled, false);
    h.responses.push({status: 409, body: {error: {code: 'EXAM_REVISION_CONFLICT', message: 'Reload latest'}}});
    await h.get('dr-deliver').fire('click');
    assert.equal(h.get('dr-deliver').disabled, true);
    assert.equal(h.get('dr-refresh').hidden, false);
    assert.equal(h.get('dr-open-grading').hidden, true);
    passed++;
  }
  {
    const {h, exam} = setup();
    exam.status = 'approved';
    h.run('renderDraft()');
    assert.equal(h.get('dr-deliver').hidden, true);
    assert.equal(h.get('dr-open-grading').hidden, true);
    assert.equal(h.get('dr-return-profile').hidden, false);
    assert.match(h.get('dr-delivery-status').textContent, /thiếu rubric chấm/);
    assert.equal(h.requests.length, 0);
    passed++;
  }
  {
    const {h} = setup();
    h.responses.push({status: 409, body: {error: {code: 'EXAM_REVISION_CONFLICT', message: 'Reload latest'}}});
    await h.run("drReplace('Q1')");
    assert.equal(h.get('dr-deliver').disabled, true);
    assert.equal(h.get('dr-refresh').hidden, false);
    const count = h.requests.length;
    await h.run("drReplace('Q1')");
    assert.equal(h.requests.length, count);
    passed++;
  }
  {
    const {h, exam} = setup();
    exam.quality_report = {status: 'HARD_FAIL', approval_blocked: true, total_score: null, criteria: []};
    h.run('renderDraft()');
    await h.get('dr-deliver').fire('click');
    assert.equal(h.get('dr-deliver').disabled, true);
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
    assert.equal(h.get('dr-deliver').disabled, false); passed++;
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
