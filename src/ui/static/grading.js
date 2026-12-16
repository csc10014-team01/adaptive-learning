"use strict";

const $ = id => document.getElementById(id);
const state = {token: "", connected: false, busy: false, loadingExam: false, exams: [], editors: [],
  envelope: null, poll: null, epoch: 0, lastBody: "", lastKey: "", approved: null, attemptId: null,
  studentNames: new Map()};
let connecting = false;
let studentNamesPromise = null;
const ENGLISH_RATIONALE_WORDS = new Set([
  "student", "answer", "correctly", "identifies", "problem", "applies", "factorial",
  "formula", "solution", "concise", "directly", "addresses", "mathematical", "requirement",
  "matches", "reference", "reasoning", "valid", "complete", "without", "significant",
  "errors", "recognized", "each", "match", "between", "teams", "calculated", "number",
  "possible", "pairs", "approach", "counts", "twice", "once", "half", "correct", "method",
  "incorrect", "because", "account", "duplication", "leading", "overcount", "partially",
  "lacks", "key", "adjustment",
]);
const ENGLISH_RATIONALE_FALLBACK = "Chưa có nhận xét tiếng Việt cho câu này.";

function clearlyEnglishRationale(text) {
  if (typeof text !== "string") return false;
  const words = new Set((text.toLowerCase().match(/[a-z]+/g) || []));
  let matches = 0;
  for (const word of ENGLISH_RATIONALE_WORDS) if (words.has(word)) matches++;
  return matches >= 2;
}

function node(tag, text, className) {
  const result = document.createElement(tag);
  if (text !== undefined) result.textContent = String(text);
  if (className) result.className = className;
  return result;
}

function notice(message, error = false) {
  $("notice").textContent = message;
  $("notice").className = error ? "error" : "";
  $("notice").hidden = !message;
  $("notice").setAttribute("role", error ? "alert" : "status");
}

function controls() {
  $("connect-form").hidden = connecting || state.connected;
  $("connection").setAttribute("data-connected", String(state.connected));
  $("start").disabled = !state.connected || state.busy || state.loadingExam;
  $("download").disabled = !state.envelope || state.envelope.metadata.state !== "COMPLETED";
  $("output").setAttribute("aria-busy", String(state.busy));
  $("load-approved").disabled = !state.connected || state.busy || state.loadingExam;
  $("start").disabled ||= !state.approved;
  $("approved-picker").disabled = !state.connected || state.busy || state.loadingExam || !state.exams.length;
  $("load-history").disabled = !state.connected;
  if ($("new-attempt")) $("new-attempt").disabled = !state.approved || state.busy || state.loadingExam;
}

async function api(path, body) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch(path, {method: body === undefined ? "GET" : "POST",
      headers: {Authorization: `Bearer ${state.token}`, "Content-Type": "application/json"},
      body: body === undefined ? undefined : JSON.stringify(body), signal: controller.signal});
    const data = await response.json();
    if (!response.ok) {
      const detail = data.error || {};
      throw new Error(`${detail.code || response.status}: ${detail.message || "Không thể xử lý yêu cầu."}` +
        (detail.details || []).map(d => `\n${d.field}: ${d.reason}`).join(""));
    }
    return data;
  } finally { clearTimeout(timer); }
}

function answerEditors(data) {
  const ids = data.questions.map(q => q.question_id);
  const answerIds = data.answers.map(a => a.question_id);
  if (new Set(ids).size !== ids.length || new Set(answerIds).size !== answerIds.length ||
      ids.length !== answerIds.length || ids.some(id => !answerIds.includes(id))) throw new Error("Phải có đúng một bản ghi answer cho mỗi question_id; không thêm, thiếu hoặc trùng câu.");
  const editors = [];
  const container = node("div");
  data.questions.forEach((q, index) => {
    const answer = data.answers.find(a => a.question_id === q.question_id);
    if (typeof answer.student_answer !== "string") throw new Error(`Thiếu student_answer dạng văn bản cho ${q.question_id}.`);
    const section = node("section", undefined, "answer-editor");
    const heading = node("div", undefined, "inline");
    heading.append(node("h3", `Câu ${index + 1}`));
    if (levelLabels[q.cognitive_level]) heading.append(node("span", levelLabels[q.cognitive_level], "badge"));
    if (Number.isFinite(q.max_score)) heading.append(node("span", `Tối đa ${q.max_score.toLocaleString("vi-VN")} điểm`, "badge"));
    section.append(heading, node("p", q.question_text));
    const label = node("label", `Bài làm câu ${index + 1}`);
    const editor = node("textarea");
    editor.id = `answer-${editors.length}`; label.htmlFor = editor.id;
    editor.value = answer.student_answer;
    section.append(label, editor); container.append(section);
    editors.push({question_id: q.question_id, editor});
  });
  state.editors = editors;
  $("answer-editors").replaceChildren(container);
  $("answer-editors").hidden = false;
}

const levelLabels = {recognition: "Nhận biết", understanding: "Thông hiểu", application: "Vận dụng", advanced_application: "Vận dụng cao"};

function loadStudentNames() {
  if (!studentNamesPromise) {
    studentNamesPromise = (async () => {
      try {
        const {items} = await api("/api/v1/students");
        state.studentNames = new Map(items.map(student => [student.student_id, student.student_name]));
      } catch {
        state.studentNames = new Map();
      }
      return state.studentNames;
    })();
  }
  return studentNamesPromise;
}

function studentLabel(studentId) {
  const name = state.studentNames.get(studentId);
  return name ? `${studentId}_${name}` : studentId;
}

async function loadExamList() {
  await loadStudentNames();
  const {items} = await api("/ui/grading/exams");
  state.exams = items;
  const placeholder = node("option", items.length ? "Chọn đề và học sinh…" : "Chưa có đề sẵn sàng chấm");
  placeholder.value = "";
  $("approved-picker").replaceChildren(placeholder, ...items.map((exam, index) => {
    const option = node("option", `${exam.title} · ${studentLabel(exam.student_id)} · rev ${exam.exam_revision}`);
    option.value = String(index);
    return option;
  }));
  const selected = items.findIndex(exam => exam.exam_id === state.approved?.exam_id && exam.exam_revision === state.approved.exam_revision);
  $("approved-picker").value = selected < 0 ? "" : String(selected);
  controls();
}

async function loadApproved() {
  if (state.loadingExam || state.busy) return;
  const id = $("exam-id").value.trim();
  const revision = Number($("revision").value);
  if (!id || !Number.isInteger(revision) || revision < 1) throw new Error("Nhập mã đề và revision nguyên dương.");
  state.loadingExam = true;
  controls();
  try {
    const data = await api(`/api/v1/exams/${encodeURIComponent(id)}/grading-context?revision=${revision}`);
    await loadStudentNames();
    const sameRevision = state.approved?.exam_id === data.exam_id && state.approved.exam_revision === data.exam_revision;
    if (sameRevision) {
      const existing = new Map(state.editors.map(e => [e.question_id, e.editor.value]));
      data.answers = data.answers.map(a => ({...a, student_answer: existing.get(a.question_id) ?? a.student_answer}));
    }
    answerEditors(data);
    if (state.approved?.exam_id !== data.exam_id || state.approved?.exam_revision !== data.exam_revision) state.attemptId = null;
    state.approved = data;
    if (!sameRevision) {
      state.envelope = null;
      $("progress").max = data.questions.length;
      $("progress").value = 0;
      $("job-id").value = "";
      $("status").textContent = "Chưa bắt đầu";
      $("job-label").textContent = `Đề ${data.exam_id} · revision ${data.exam_revision}`;
      $("time").textContent = "";
      $("retry-hint").textContent = "";
      $("job-history").replaceChildren();
      $("feedback").hidden = true;
      $("results").replaceChildren(node("p", "Kết quả từng câu sẽ xuất hiện ở đây.", "empty"));
    }
    $("exam-title").textContent = data.title || "Đề đã duyệt";
    const summary = [
      ["Mã đề", data.exam_id], ["Revision", data.exam_revision], ["Học sinh", studentLabel(data.student_id)],
      ["Môn học", data.grade_level ? `Toán · Lớp ${data.grade_level}` : "Toán"], ["Số câu", data.questions.length],
    ];
    $("exam-details").replaceChildren(...summary.map(([label, value]) => {
      const group = node("div");
      group.append(node("dt", label), node("dd", value));
      return group;
    }));
    $("exam-summary").hidden = false;
    $("manual-exam").open = false;
    notice(`Đã nạp ${data.questions.length} câu của đề ${id}, revision ${revision}.`);
    updateBackLink();
  } finally {
    state.loadingExam = false;
    controls();
  }
}

function updateBackLink() {
  const route = state.approved ? `/students/${encodeURIComponent(state.approved.student_id)}/exams/${encodeURIComponent(state.approved.exam_id)}` : "/";
  $("back-to-exam").href = `/#token=${encodeURIComponent(state.token)}&route=${encodeURIComponent(route)}`;
  $("back-to-exam").textContent = state.approved ? "◄ Quay lại đề đã duyệt" : "◄ Về MIRA";
  for (const [id, route] of [
    ["grading-brand", "/dashboard"], ["grading-nav-dashboard", "/dashboard"],
    ["grading-nav-students", "/students"], ["grading-nav-generator", "/generator"],
  ]) {
    $(id).href = `/#token=${encodeURIComponent(state.token)}&route=${encodeURIComponent(route)}`;
  }
}

function requestBody() {
  if (!state.approved) throw new Error("Nạp đề đã duyệt trước khi bắt đầu chấm.");
  const {exam_id, exam_revision, student_id} = state.approved;
  if ($("exam-id").value.trim() !== exam_id || Number($("revision").value) !== exam_revision) {
    throw new Error("Thông tin đề đã đổi. Nạp lại đúng phiên bản trước khi chấm.");
  }
  const body = {
    mode: "approved_snapshot", exam_id, exam_revision, student_id,
    answers: state.editors.map(e => ({question_id: e.question_id, student_answer: e.editor.value})),
  };
  if (state.attemptId) body.attempt_id = state.attemptId;
  const serialized = JSON.stringify(body);
  if (serialized !== state.lastBody) {
    state.lastBody = serialized; state.lastKey = crypto.randomUUID();
  }
  // A transport failure may hide successful admission. Retrying the same input
  // reuses this key; changing any input starts a new grading job.
  return {...body, idempotency_key: state.lastKey};
}

function render(envelope) {
  state.envelope = envelope;
  const m = envelope.metadata;
  $("job-id").value = m.job_id;
  $("job-label").textContent = `Đề ${m.test_id || envelope.result.test_id} · revision ${m.exam_revision} · ${m.job_id}`;
  $("progress").max = m.total_questions; $("progress").value = m.completed_questions;
  const processing = {QUEUED: "Đang chờ xử lý", RUNNING: "Đang xử lý", COMPLETED: "Đã xử lý hết các câu",
    FAILED: "Xử lý bị lỗi kỹ thuật", INTERRUPTED: "Xử lý bị gián đoạn; kết quả đã lưu được giữ lại"};
  $("status").textContent = `${processing[m.state] || m.state} · ${m.completed_questions}/${m.total_questions} câu. ` +
    `${m.definite_questions} câu đã có kết luận, ${m.uncertain_questions} câu chưa kết luận.` +
    (m.state === "COMPLETED" && m.uncertain_questions === 0 ? " Tất cả câu đã có kết luận xác định." : "") +
    (m.provider_failures ? ` ${m.provider_failures} câu gặp lỗi dịch vụ AI.` : "") + (m.error_code ? ` ${m.error_code}` : "");
  $("time").textContent = `Thời gian xử lý đã lưu: ${Number(m.elapsed_seconds).toFixed(1)} giây.`;
  const update = m.assessment || {};
  if (update.state === "applied" || update.state === "no_eligible_evidence") {
    $("status").textContent += ` Đã cập nhật từ ${update.used_questions}/${update.total_questions} câu; ` +
      `${update.total_questions - update.used_questions} câu chưa đủ căn cứ.`;
    if (Object.values(update.skills || {}).some(skill => skill.parameter_status === "synthetic")) {
      $("status").textContent += " Ước lượng năng lực dùng tham số thử nghiệm.";
    }
  } else if (update.state === "pending") $("status").textContent += " Đang cập nhật năng lực…";
  else if (update.state === "failed") $("status").textContent += " Kết quả chấm đã lưu; cập nhật năng lực gặp lỗi.";
  else if (update.state === "not_configured") $("status").textContent += " Chưa cấu hình cập nhật năng lực tự động.";
  const results = node("div");
  const issues = {provider_timeout: "Dịch vụ AI hết thời gian chờ. Chưa kết luận về bài làm.",
    provider_failure: "Dịch vụ AI không sẵn sàng hoặc trả kết quả lỗi. Chưa kết luận về bài làm.",
    invalid_model_output: "Đầu ra AI không hợp lệ sau giới hạn xử lý. Chưa kết luận.",
    unresolved_judgment: "Chưa đủ cơ sở kết luận từ kết quả AI và kiểm tra bằng chứng.",
    unsupported_reference: "Đáp án tham chiếu của câu này chưa được bộ chấm hỗ trợ. Chưa cập nhật năng lực từ câu này.",
    missing_primary_skill: "Câu này chưa xác định kỹ năng chính để đánh giá. Chưa cập nhật năng lực từ câu này."};
  for (const submission of envelope.result.submissions) {
    const grade = submission.grading_result;
    const section = node("article", undefined, "question-result");
    const currentExam = state.approved && state.approved.exam_id === m.test_id && state.approved.exam_revision === m.exam_revision;
    const index = currentExam ? state.approved.questions.findIndex(q => q.question_id === submission.question_id) : -1;
    const verdicts = {CORRECT: "Đúng", INCORRECT: "Chưa đúng", UNCERTAIN: "Chưa kết luận"};
    section.append(node("h3", index < 0 ? submission.question_id : `Câu ${index + 1}`),
      node("span", verdicts[grade.overall_result], `verdict ${grade.overall_result}`));
    const level = submission.rubric_assessment;
    if (level) {
      section.append(node("p", level.status === "ASSESSED" ?
        `Mức đạt: ${level.observed_level}/4` : "Chưa xác định được mức đạt."));
      if (level.rationale) section.append(node("p", clearlyEnglishRationale(level.rationale) ?
        ENGLISH_RATIONALE_FALLBACK : level.rationale));
    }
    const progress = m.questions.find(q => q.question_id === submission.question_id);
    if (progress) {
      section.append(node("p", `${Number(progress.seconds).toFixed(1)} giây`, "hint"));
      if (progress.issue) section.append(node("p", issues[progress.issue], "issue"));
    }
    if (submission.answer.length) {
      const steps = node("ol");
      for (const step of submission.answer) steps.append(node("li", step.description));
      section.append(steps);
    } else section.append(node("p", "Không có bước được công bố là đã đánh giá."));
    for (const error of grade.errors) {
      section.append(node("p", `Lỗi đầu tiên · bước ${error.step}: ${error.reason}`));
      if (error.skill_ids.length) section.append(node("p", `Kỹ năng có lỗi: ${error.skill_ids.join(", ")}`));
    }
    results.append(section);
  }
  $("results").replaceChildren(results);
  $("feedback").hidden = !envelope.result.feedback;
  $("feedback").textContent = envelope.result.feedback || "";
  state.busy = ["QUEUED", "RUNNING"].includes(m.state) || update.state === "pending"; controls();
}

function stopPolling() {
  state.epoch += 1;
  clearTimeout(state.poll); state.poll = null;
}

function poll(jobId, epoch) {
  state.poll = setTimeout(async () => {
    try {
      const envelope = await api(`/api/v1/grading/jobs/${encodeURIComponent(jobId)}`);
      if (epoch !== state.epoch) return;
      render(envelope);
      if (state.busy) poll(jobId, epoch);
    } catch (error) {
      if (epoch !== state.epoch) return;
      notice(`${error.message}\nJob vẫn được backend lưu; mở lại bằng mã job để tiếp tục xem.`, true);
      state.busy = false; controls();
    }
  }, 1000);
}

$("connect-form").addEventListener("submit", async event => {
  event.preventDefault(); state.token = $("token").value;
  connecting = true;
  $("connection").textContent = "Đang kết nối…";
  controls();
  try {
    await api("/ui/config"); state.connected = true; $("token").value = "";
    $("connection").textContent = "Đã kết nối"; notice("");
    updateBackLink();
    if ($("exam-id").value.trim()) {
      try { await loadApproved(); } catch (error) { notice(error.message, true); }
    }
    try { await loadExamList(); } catch (error) {
      if (!state.approved && $("notice").hidden) notice(error.message, true);
    }
  } catch (error) { state.connected = false; $("connection").textContent = "Chưa kết nối"; notice(error.message, true); }
  finally { connecting = false; controls(); }
});
$("approved-picker").addEventListener("change", async () => {
  const selected = $("approved-picker").value;
  if (!selected) return;
  const exam = state.exams[Number(selected)];
  $("exam-id").value = exam.exam_id;
  $("revision").value = String(exam.exam_revision);
  try { await loadApproved(); } catch (error) { notice(error.message, true); }
});
$("load-approved").addEventListener("click", async () => {
  try { await loadApproved(); } catch (error) { notice(error.message, true); }
});
$("load-history").addEventListener("click", async () => {
  try {
    const query = state.approved ? `?exam_id=${encodeURIComponent(state.approved.exam_id)}` : "";
    const data = await api(`/api/v1/grading/jobs${query}`);
    const list = node("div");
    const jobs = data.items.filter(job => !job.experimental);
    for (const job of jobs) {
      const button = node("button", `${job.test_id} · ${job.state} · ${job.created_at}`, "secondary");
      button.type = "button";
      button.addEventListener("click", async () => {
        try {
          stopPolling(); const epoch = state.epoch;
          const result = await api(`/api/v1/grading/jobs/${encodeURIComponent(job.job_id)}`);
          if (epoch !== state.epoch) return;
          if (result.metadata.experimental) throw new Error("Kết quả này không thuộc đề đã duyệt.");
          render(result); notice(""); if (state.busy) poll(job.job_id, epoch);
        } catch (error) { notice(error.message, true); }
      });
      list.append(button);
    }
    if (!jobs.length) list.append(node("p", "Chưa có lần chấm nào được lưu."));
    $("job-history").replaceChildren(list);
  } catch (error) { notice(error.message, true); }
});
$("start").addEventListener("click", async () => {
  if (!state.connected || state.busy || state.loadingExam) return;
  try {
    const body = requestBody(); stopPolling(); const epoch = state.epoch;
    state.busy = true; controls(); notice("");
    $("retry-hint").textContent = "Gửi lại cùng nội dung sẽ mở cùng job để tránh chấm trùng.";
    const envelope = await api("/api/v1/grading/jobs", body);
    if (epoch !== state.epoch) return;
    render(envelope);
    if (state.busy) poll(envelope.metadata.job_id, state.epoch);
  } catch (error) { notice(error.message, true); state.busy = false; controls(); }
});
if ($("new-attempt")) $("new-attempt").addEventListener("click", () => {
  if (state.busy || !state.approved) return;
  state.attemptId = crypto.randomUUID();
  state.lastBody = ""; state.lastKey = "";
  notice("Đã bắt đầu lượt làm mới. Khi chấm, lượt này sẽ tạo minh chứng mới dù đáp án giống lượt trước.");
});
$("reopen-form").addEventListener("submit", async event => {
  event.preventDefault(); stopPolling(); const epoch = state.epoch;
  try {
    const envelope = await api(`/api/v1/grading/jobs/${encodeURIComponent($("job-id").value.trim())}`);
    if (epoch !== state.epoch) return;
    if (envelope.metadata.experimental) throw new Error("Kết quả này không thuộc đề đã duyệt.");
    render(envelope); notice(""); if (state.busy) poll(envelope.metadata.job_id, epoch);
  } catch (error) { notice(error.message, true); state.busy = false; controls(); }
});
$("download").addEventListener("click", () => {
  if (!state.envelope || state.envelope.metadata.state !== "COMPLETED") return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(state.envelope.result, null, 2)], {type: "application/json"}));
  const link = node("a"); link.href = url; link.download = `${state.envelope.metadata.job_id}.json`; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

const entry = new URLSearchParams(window.location.search || "");
if (entry.has("exam_id")) {
  $("exam-id").value = entry.get("exam_id"); $("revision").value = entry.get("revision") || "";
}
const fragment = new URLSearchParams(window.location.hash.slice(1));
if (fragment.has("token")) {
  $("token").value = fragment.get("token");
  history.replaceState(null, "", window.location.pathname + window.location.search);
  $("connect-form").requestSubmit();
}
controls();
