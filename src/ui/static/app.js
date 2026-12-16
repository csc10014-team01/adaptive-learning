"use strict";

const $ = (id) => document.getElementById(id);
const levels = {recognition: "Nhận biết", understanding: "Thông hiểu", application: "Vận dụng", advanced_application: "Vận dụng cao"};
const strategies = {focused_practice: "Luyện tập kỹ năng cần củng cố", diagnostic_review: "Thăm dò năng lực", advanced_review: "Ôn tập nâng cao", standard: "Đề chuẩn"};
const skillStates = {NO_DATA: "Chưa có dữ liệu", PARTIAL: "Cần thêm evidence", WEAK: "Cần củng cố", ACHIEVED: "Đạt mục tiêu"};
const state = {token: "", connected: false, busy: false, students: [], topics: [], config: null, exam: null, plan: null, tab: "exam", acceptedQuestions: new Set(), reviewStale: false};
const initialExam = $("exam-pane").cloneNode(true);
const initialPlan = $("plan-pane").cloneNode(true);

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function announce(message, kind = "") {
  $("notice").textContent = message;
  $("notice").className = `notice ${kind}`;
  $("notice").hidden = !message;
  $("notice").setAttribute("role", kind === "error" ? "alert" : "status");
}

function setControls() {
  $("nav-grading").href = state.connected ? `/grading#token=${encodeURIComponent(state.token)}` : "/grading";
  $("teacher-token").disabled = state.busy;
  $("connect-button").disabled = state.busy;
  $("download-button").disabled = state.busy || !(state.tab === "exam" ? state.exam : state.plan);
  $("output").setAttribute("aria-busy", String(state.busy));
  document.querySelectorAll(".review-control").forEach((node) => {
    node.disabled = !state.connected || state.busy || (state.reviewStale && node.id !== "refresh-draft-button");
  });
  const approve = $("approve-exam-button");
  if (approve) approve.disabled = !state.connected || state.busy || state.reviewStale ||
    !approvalReady(state.exam);
}

async function api(path, {method = "GET", body, timeout = 15000} = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(path, {method, signal: controller.signal, cache: "no-store", credentials: "omit",
      headers: {Authorization: `Bearer ${state.token}`, ...(body ? {"Content-Type": "application/json"} : {})},
      ...(body ? {body: JSON.stringify(body)} : {})});
    let data;
    try { data = await response.json(); } catch { throw new Error(`Backend trả phản hồi không phải JSON (HTTP ${response.status}).`); }
    if (!response.ok) {
      const code = data.error?.code || `HTTP_${response.status}`;
      const help = {
        TEACHER_ACCESS_NOT_CONFIGURED: "Backend chưa có teacher token. Chạy bằng python -m src.ui hoặc đặt API_TEACHER_TOKEN.",
        TEACHER_ACCESS_DENIED: "Teacher token chưa đúng. Hãy kết nối lại.",
        TEACHER_AUTH_REQUIRED: "Hãy nhập teacher token để tiếp tục.",
        QWEN_UNAVAILABLE: "Không kết nối được Ollama. Hãy kiểm tra Ollama và model Qwen trên máy.",
        QWEN_PROVIDER_ERROR: "Ollama chưa phục vụ được model đã cấu hình. Kiểm tra model và thử lại.",
        QWEN_BUSY: "Qwen đang xử lý một yêu cầu khác. Chờ yêu cầu đó hoàn tất rồi thử lại.",
        QWEN_TIMEOUT: "Qwen đã hết thời gian xử lý. Bạn có thể thử tạo đề ít câu hơn.",
        INSUFFICIENT_QUESTION_BANK: "Ngân hàng chưa đủ câu phù hợp với hồ sơ và giới hạn độ khó. Thử giảm số câu hoặc bổ sung nguồn đã duyệt.",
        INVALID_QWEN_OUTPUT: "Đầu ra Qwen chưa vượt qua kiểm tra. Không có đề dở được lưu.",
        EXAM_QUALITY_HARD_FAIL: "Đề có lỗi nghiêm trọng đã xác nhận nên chưa thể duyệt. Kiểm tra báo cáo chất lượng và tạo lại đề/câu bị lỗi.",
        EXAM_QUALITY_QUALITY_FAIL: "Đề chưa đạt kiểm tra chất lượng hoặc điểm W06 chưa đạt. Kiểm tra các lỗi trong báo cáo trước khi duyệt.",
        EXAM_QUALITY_RETRYABLE_FAIL: "Một kiểm tra chất lượng bắt buộc chưa hoàn tất. Kiểm tra nguồn dữ liệu hoặc kết nối rồi thử lại.",
        EXAM_QUALITY_NOT_READY: "Báo cáo chất lượng chưa hợp lệ hoặc không còn khớp phiên bản đề. Tải lại bản mới nhất trước khi duyệt.",
        EXAM_QUALITY_NEEDS_REVIEW: "Cấu hình hiện tại yêu cầu đánh giá W06 đầy đủ trước khi duyệt đề.",
        INVALID_QUALITY_REVIEW: "Đánh giá W06 gửi lên chưa hợp lệ hoặc thuộc nội dung đề cũ. Kiểm tra lại phiên bản, điểm và bằng chứng.",
        EXAM_REVISION_CONFLICT: "Đề đã thay đổi ở phiên khác. Bấm Tải lại bản mới nhất rồi kiểm tra lại từng câu trước khi duyệt.",
        NO_ELIGIBLE_REPLACEMENT: "Không có câu thay thế phù hợp. Đề hiện tại được giữ nguyên.",
        REGENERATION_UNSUPPORTED: "Backend không hỗ trợ tạo lại câu này.",
        EXAM_NOT_FOUND: "Không tìm thấy mã đề này trong kho đề của server."
      }[code];
      const details = (data.error?.details || []).map((d) => `${d.field}: ${d.reason}`).join("\n");
      const error = new Error([help || data.error?.message || "Yêu cầu chưa thực hiện được.", `[${code}]`, help ? data.error?.message : "", details].filter(Boolean).join("\n"));
      error.code = code;
      throw error;
    }
    return data;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("Chưa nhận được phản hồi trong thời gian chờ. Backend có thể vẫn đang xử lý; hãy chờ trước khi gửi lại.");
    if (error instanceof TypeError) throw new Error("Không kết nối được backend. Kiểm tra server còn chạy và mở UI từ cùng địa chỉ FastAPI.");
    throw error;
  } finally { clearTimeout(timer); }
}

async function operation(title, work, isGeneration = false) {
  if (state.busy) return;
  state.busy = true;
  announce("");
  setControls();
  $("loading").hidden = false;
  $("loading-title").textContent = title;
  $("loading-help").textContent = isGeneration ? "Đang chờ đề hoàn chỉnh. Qwen có thể cần vài phút." : "Vui lòng giữ trang mở.";
  const started = Date.now();
  $("elapsed").textContent = "0";
  const timer = setInterval(() => { $("elapsed").textContent = String(Math.floor((Date.now() - started) / 1000)); }, 1000);
  try { await work(); } catch (error) {
    if (error.code === "EXAM_REVISION_CONFLICT") { state.reviewStale = true; state.acceptedQuestions.clear(); renderExam(state.exam); }
    announce(error.message, "error");
  }
  finally { clearInterval(timer); state.busy = false; $("loading").hidden = true; setControls(); }
}

function skillName(id) {
  return state.topics.flatMap((t) => t.skills).find((s) => s.skill_id === id)?.name || id || "—";
}

async function connect() {
  state.token = $("teacher-token").value.trim();
  state.connected = false;
  state.students = [];
  state.studentsUpdatedAt = null;
  clearResults();
  window.dispatchEvent(new Event("teacher-session-change"));
  try {
    const [students, topics, config] = await Promise.all([api("/api/v1/students"), api("/api/v1/topics"), api("/ui/config")]);
    state.students = students.items;
    state.topics = topics.items;
    state.config = config;
    state.studentsUpdatedAt = new Date();
    state.connected = true;
    $("teacher-token").value = "";
    $("connect-form").hidden = true;
    window.dispatchEvent(new Event("teacher-session-change"));
  } catch (error) {
    state.token = "";
    $("connect-form").hidden = false;
    throw error;
  }
}

function switchTab(tab, focus = false) {
  state.tab = tab;
  for (const name of ["exam", "plan"]) {
    const selected = name === tab;
    $(`${name}-pane`).hidden = !selected;
    $(`${name}-tab`).classList.toggle("active", selected);
    $(`${name}-tab`).setAttribute("aria-selected", String(selected));
    $(`${name}-tab`).tabIndex = selected ? 0 : -1;
  }
  if (focus) $(`${tab}-tab`).focus();
  setControls();
}

function clearResults() {
  state.exam = null; state.plan = null;
  state.acceptedQuestions.clear(); state.reviewStale = false;
  $("exam-pane").replaceChildren(...Array.from(initialExam.childNodes, (n) => n.cloneNode(true)));
  $("plan-pane").replaceChildren(...Array.from(initialPlan.childNodes, (n) => n.cloneNode(true)));
  setControls();
}

function badges(values) { const row = element("div", null, "badges"); for (const value of values) row.append(element("span", value, "badge")); return row; }
function warnings(items) {
  if (!items?.length) return document.createDocumentFragment();
  const details = element("details", null, "warnings");
  details.append(element("summary", `${items.length} lưu ý từ hệ thống`));
  const list = element("ul"); for (const item of items) list.append(element("li", item)); details.append(list); return details;
}

function canReplaceQuestion(exam, question) {
  return exam.generation_mode === "adaptive" || (question.source_ref.kind === "template" && Boolean(question.template_instance));
}

function gradingReference(answer) {
  // W08 limits integer literals to 1,000,000. Split a larger integer losslessly.
  const match = /^([+-]?)([1-9]\d{6,17})$/.exec(answer);
  if (!match || match[2] === "1000000") return answer;
  const [, sign, digits] = match;
  const chunks = digits.match(/\d{1,6}(?=(?:\d{6})*$)/g);
  const expression = chunks.slice(1).reduce((prefix, chunk) => `(${prefix}*1000000+${Number(chunk)})`, chunks[0]);
  return sign === "-" ? `-${expression}` : expression;
}

function gradingContexts(exam) {
  return exam.questions.map((question) => {
    const label = `Câu ${question.order_index}`;
    const reference = question.grading_context?.reference_answer?.trim()
      || question.answer.correct_answer.trim();
    if (!reference || reference.length > 180) throw new Error(`${label}: nhập đáp án chấm dài từ 1 đến 180 ký tự.`);
    const skills = question.skill_ids;
    const primary = question.target_skill_id ?? (skills.length === 1 ? skills[0] : null);
    if (!primary || !skills.includes(primary)) throw new Error(`${label}: đề thiếu kỹ năng chính cho rubric chấm.`);
    const rubric = question.grading_context?.rubric ?? question.step_solutions.map((step, index) => ({
      id: `R${index + 1}`, description: step.explanation.trim(), skill_ids: [primary],
    }));
    if (!rubric.length || rubric.length > 32 || rubric.some((step) => !step.description || step.description.length > 16000)) {
      throw new Error(`${label}: lời giải nguồn chưa đủ để lập rubric chấm.`);
    }
    return {question_id: question.question_id, reference_answer: gradingReference(reference), rubric};
  });
}

function gradingErrorForDisplay(error, exam) {
  const message = [error?.message, ...(error?.details || []).map((detail) => `${detail.field || ""}: ${detail.reason || ""}`)]
    .filter(Boolean).join("\n") || "Không thể duyệt đề.";
  let mapped = false;
  const friendly = exam.questions.reduce((text, question) => {
    const id = question.question_id;
    const pattern = new RegExp(`(^|[^A-Za-z0-9_])${id.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?=$|[^A-Za-z0-9_])`, "g");
    if (!id || !pattern.test(text)) return text;
    mapped = true;
    return text.replace(pattern, `$1Câu ${question.order_index} (mã: ${id})`);
  }, message);
  return mapped ? `${friendly} Hãy bấm “Thay câu” để tạo câu hỏi khác.` : friendly;
}

function approveWithGrading(exam) {
  return api(`/api/v1/exams/${encodeURIComponent(exam.exam_id)}/approve`, {
    method: "POST",
    body: {expected_revision: exam.revision, grading_contexts: gradingContexts(exam)},
  });
}

function approvalReady(exam) {
  return exam?.status === "pending_teacher_review" && !exam.quality_report?.approval_blocked && exam.questions?.length === exam.total_questions &&
    exam.questions.length > 0 && exam.questions.every(q => q.content_latex?.trim() && q.answer?.correct_answer?.trim() &&
      q.step_solutions?.length > 0 && q.rubric?.length > 0 && q.validation &&
      !q.validation.blocking_errors?.length &&
      (exam.provenance.generator === "fake" || ["pass", "needs_review"].includes(q.validation.auto_status)) &&
      (q.source_ref.kind !== "template" || q.template_instance));
}

function renderExam(exam) {
  const body = element("div", null, "result-body");
  const heading = element("div", null, "exam-heading");
  heading.append(element("h3", exam.title));
  const student = state.students.find((s) => s.student_id === exam.student_id);
  heading.append(element("p", `${student?.student_name || exam.student_id} · ${exam.student_id} · Lớp ${exam.grade_level}`));
  heading.append(badges([`${exam.total_questions} câu`, `${exam.duration_minutes} phút`, `${exam.total_score} điểm`, exam.provenance.generator === "qwen" ? exam.provenance.model : (exam.provenance.generator === "question_bank" ? "Ngân hàng câu hỏi · Không gọi AI" : "Demo · Không gọi AI")]));
  heading.append(element("p", `${exam.exam_id} · Phiên bản ${exam.revision || 1}`, "source-id"));
  const status = element("div", exam.status === "approved" ? "Giáo viên đã duyệt đề." : "Bản nháp chờ giáo viên kiểm tra câu hỏi, đáp án và rubric.", "notice warning");
  status.setAttribute("role", "status");
  if (exam.status === "approved") status.classList.remove("warning");
  body.append(heading, status);
  if (exam.quality_report) {
    const report = exam.quality_report;
    const labels = {PASS: "Đủ đánh giá", QUALITY_FAIL: "Chưa đạt chất lượng", HARD_FAIL: "Có lỗi nghiêm trọng",
      NEEDS_REVIEW: "Cần giáo viên đánh giá", RETRYABLE_FAIL: "Cần thử đánh giá lại", NOT_APPLICABLE: "Không áp dụng"};
    const quality = element("details", null, "notice warning");
    quality.append(element("summary", `Chất lượng đề: ${labels[report.status] || report.status}`));
    quality.append(element("p", report.total_score == null ? "Chưa đủ bằng chứng để tính điểm W06." : `Điểm W06: ${report.total_score}/100`));
    for (const criterion of report.criteria) {
      quality.append(element("p", `${criterion.criterion_id}: ${labels[criterion.status] || criterion.status}${criterion.score == null ? "" : ` · ${criterion.score}/${criterion.max_score}`}`));
      quality.append(warnings(criterion.warnings));
    }
    quality.append(warnings(report.warnings));
    body.append(quality);
  }
  const reviewActions = element("div", null, "review-actions");
  const refresh = element("button", "Tải lại bản mới nhất", "secondary review-control");
  refresh.type = "button"; refresh.id = "refresh-draft-button";
  refresh.addEventListener("click", () => operation("Đang tải bản mới nhất…", async () => {
    acceptExam(await api(`/api/v1/exams/${encodeURIComponent(state.exam.exam_id)}`));
    announce("Đã tải bản mới nhất. Hãy kiểm tra lại các câu trước khi duyệt.");
  }));
  reviewActions.append(refresh);
  if (exam.status === "pending_teacher_review") {
    const approve = element("button", "Duyệt toàn bộ đề", "primary review-control");
    approve.id = "approve-exam-button"; approve.type = "button";
    approve.addEventListener("click", () => operation("Đang duyệt đề…", async () => {
      if (state.reviewStale || !approvalReady(state.exam)) throw new Error("Cần bản nháp đầy đủ, hợp lệ và mới nhất để duyệt đề.");
      const current = state.exam;
      const body = {expected_revision: current.revision || 1};
      if (state.acceptedQuestions.size) body.accepted_question_ids = [...state.acceptedQuestions];
      try {
        acceptExam(await api(`/api/v1/exams/${encodeURIComponent(current.exam_id)}/approve`, {method: "POST", body}));
      } catch (err) {
        throw new Error(gradingErrorForDisplay(err, current), {cause: err});
      }
      announce("Đã duyệt đề. Trạng thái và phiên bản đã được cập nhật.");
    }));
    reviewActions.append(approve);
  }
  body.append(reviewActions);
  if (exam.status === "pending_teacher_review") body.append(element("p", "Có thể duyệt toàn bộ đề sau khi xem; đánh dấu kiểm tra từng câu là tùy chọn.", "field-help"));
  if (state.reviewStale) body.append(element("p", "Phiên bản đã cũ. Tải lại bản mới nhất để tiếp tục.", "notice warning"));
  if (exam.teacher_review?.notes) body.append(element("p", exam.teacher_review.notes, "field-help"));
  for (const question of exam.questions) {
    const article = element("article", null, "question");
    const top = element("div", null, "question-top");
    top.append(element("strong", `Câu ${question.order_index}`), element("span", `${question.max_score} điểm`));
    article.append(top, badges([levels[question.cognitive_level] || question.cognitive_level, ...question.skill_ids.map(skillName)]), element("p", question.content_latex, "math-text"));
    article.append(element("p", `Nguồn: ${question.source_ref.kind} · ${question.source_ref.id}`, "source-id"));
    if (question.source_ref.kind === "template") article.append(element("p",
      `Cách trình bày: ${question.generate_type === "indirect" ? "Indirect (gián tiếp)" : "Direct (trực tiếp)"}`, "source-id"));
    if (question.template_presentation?.verification_status === "experimental") article.append(element("p",
      "Diễn đạt Indirect thử nghiệm — chưa kiểm chứng đầy đủ về ngữ nghĩa toán học.", "notice warning"));
    if (question.template_instance) article.append(element("p", `Tham số: ${JSON.stringify(question.template_instance.parameters)}`, "source-id"));
    const details = element("details"); details.append(element("summary", "Xem đáp án, lời giải và rubric"));
    const answer = element("div", null, "answer-block");
    answer.append(element("h4", "Đáp án"), element("p", question.answer.correct_answer, "math-text"), element("h4", "Giải thích"), element("p", question.answer.explanation, "math-text"));
    answer.append(element("h4", "Các bước giải"));
    const steps = element("ol");
    for (const step of question.step_solutions) steps.append(element("li", `${step.explanation} (${step.score} điểm)`));
    answer.append(steps, element("h4", "Rubric"));
    const rubric = element("ul"); for (const item of question.rubric) rubric.append(element("li", `${item.criteria} (${item.sub_score} điểm dự kiến)`));
    answer.append(rubric, warnings(question.validation.review_notes)); details.append(answer); article.append(details);
    const actions = element("div", null, "review-actions");
    if (exam.status === "pending_teacher_review") {
      const label = element("label", null, "check-row review-accept");
      const checkbox = element("input", null, "review-control"); checkbox.type = "checkbox";
      checkbox.checked = state.acceptedQuestions.has(question.question_id);
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) state.acceptedQuestions.add(question.question_id);
        else state.acceptedQuestions.delete(question.question_id);
        setControls();
      });
      label.append(checkbox, element("span", "Đã kiểm tra câu hỏi, đáp án và rubric (tùy chọn)")); actions.append(label);
    }
    if (canReplaceQuestion(exam, question)) {
      const regenerate = element("button", "Tạo lại câu này", "secondary review-control");
      regenerate.type = "button";
      regenerate.setAttribute("aria-label", `Tạo lại câu ${question.order_index}`);
      regenerate.addEventListener("click", () => operation(`Đang tạo lại câu ${question.order_index}…`, async () => {
        if (state.reviewStale) throw new Error("Tải lại bản mới nhất trước khi tạo lại câu.");
        const current = state.exam;
        const timeout = (Number(state.config?.generation_timeout_seconds) || 180) * 1000 + 20000;
        acceptExam(await api(`/api/v1/exams/${encodeURIComponent(current.exam_id)}/questions/${encodeURIComponent(question.question_id)}/regenerate`,
          {method: "POST", body: {expected_revision: current.revision || 1}, timeout}));
        announce("Đã tạo lại câu và tải bản nháp mới. Hãy kiểm tra lại các câu trước khi duyệt.");
      }, true));
      actions.append(regenerate);
    }
    article.append(actions); body.append(article);
  }
  $("exam-pane").replaceChildren(body);
}

function table(headers, rows) {
  const wrapper = element("div", null, "table-wrap"); const node = element("table");
  const head = element("thead"); const tr = element("tr");
  for (const header of headers) tr.append(element("th", header)); head.append(tr); node.append(head);
  const body = element("tbody");
  for (const row of rows) { const tr = element("tr"); for (const value of row) tr.append(element("td", value)); body.append(tr); }
  node.append(body); wrapper.append(node); return wrapper;
}

function renderPlan(plan) {
  const body = element("div", null, "result-body");
  const grid = element("div", null, "summary-grid");
  for (const [label, value] of [["Chiến lược", strategies[plan.strategy] || plan.strategy], ["Phân bố độ khó", "Tự động theo mastery và evidence của từng kỹ năng"]]) {
    const box = element("div", null, "summary-box"); box.append(element("small", label), element("strong", value)); grid.append(box);
  }
  body.append(grid, element("h3", "Phân bố câu hỏi"));
  body.append(table(["Mức độ", "Kế hoạch", "Đạt được"], Object.entries(levels).map(([key, name]) => [name, plan.quota_summary.requested_levels[key] || 0, plan.quota_summary.achieved_levels[key] || 0])));
  body.append(element("h3", "Đánh giá dữ liệu kỹ năng"));
  body.append(table(["Kỹ năng", "Trạng thái"], Object.entries(plan.skill_classifications).map(([key, value]) => [skillName(key), skillStates[value] || value])));
  if (plan.questions?.length) {
    body.append(element("h3", "Các câu nguồn được chọn"));
    body.append(table(["Câu", "Loại nguồn", "Nguồn", "Kỹ năng chính", "Mức độ", "Trạng thái"], plan.questions.map((q, i) => [i + 1, q.source_kind || "question", q.source_id, skillName(q.target_skill_id), levels[q.cognitive_level], q.source_status === "pending_wording" ? "Chờ sinh lời văn" : "Đã có nội dung"])));
    const reasons = plan.questions.flatMap((q, i) => (q.reasons || []).map((r) => `Câu ${i + 1}: ${r}`));
    body.append(warnings(reasons));
  }
  body.append(warnings(plan.warnings), element("p", `Policy: ${plan.policy_version}. Kế hoạch không tự xác nhận tính đúng toán học của câu nguồn.`, "field-help"));
  $("plan-pane").replaceChildren(body);
}

function acceptExam(exam) {
  state.exam = exam;
  state.acceptedQuestions.clear(); state.reviewStale = false;
  renderExam(exam);
  state.plan = exam.planner_summary ? {...exam.planner_summary, questions: exam.questions.map((q) => ({source_id: q.source_ref.id, source_kind: q.source_ref.kind, source_status: "stored", target_skill_id: q.target_skill_id, cognitive_level: q.cognitive_level}))} : null;
  if (state.plan) renderPlan(state.plan);
  else $("plan-pane").replaceChildren(element("div", "Đề này không kèm kế hoạch.", "result-body"));
  switchTab("exam");
}

$("connect-form").addEventListener("submit", (event) => { event.preventDefault(); operation("Đang kết nối và tải hồ sơ…", connect); });
for (const tab of ["exam", "plan"]) {
  $(`${tab}-tab`).addEventListener("click", () => switchTab(tab));
  $(`${tab}-tab`).addEventListener("keydown", (event) => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) { event.preventDefault(); switchTab(event.key === "Home" ? "exam" : event.key === "End" ? "plan" : tab === "exam" ? "plan" : "exam", true); } });
}
$("download-button").addEventListener("click", () => {
  const data = state.tab === "exam" ? state.exam : state.plan; if (!data) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json;charset=utf-8"}));
  const link = element("a"); link.href = url; link.download = `${state.tab === "exam" ? state.exam.exam_id : "exam-plan"}.json`;
  document.body.append(link); link.click(); link.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
});

const bootstrapToken = new URLSearchParams(window.location.hash.slice(1)).get("token");
const bootstrapRoute = new URLSearchParams(window.location.hash.slice(1)).get("route");
if (bootstrapToken) history.replaceState(null, "", window.location.pathname + window.location.search);
setControls();
if (bootstrapToken) { $("teacher-token").value = bootstrapToken; operation("Đang kết nối phiên local…", connect).then(() => {
  if (state.connected && bootstrapRoute && /^\/(?:dashboard|students(?:\/[^/]+(?:\/exams\/[^/]+)?)?|generator)$/.test(bootstrapRoute)) window.location.hash = bootstrapRoute;
}); }
