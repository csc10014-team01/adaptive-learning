/* ═══════════════════════════════════════════════════════════
   ĐIỀU HƯỚNG KHÔNG GIAN GIÁO VIÊN

     #/ hoặc #/dashboard                 dashboard
     #/students                          students
     #/generator                         config
     #/students/{id}                     profile  → #view-profile  (Màn 1: hồ sơ)
     #/students/{id}/generate            config   → #view-config   (Màn 2: cấu hình sinh đề)
     #/students/{id}/exams/{examId}      draft    → #view-draft    (Màn 3: bản nháp, xem trước)

   Màn hiện tại luôn được ghi ở document.body.dataset.view.
═══════════════════════════════════════════════════════════ */

const el = element;
const AUTH_CODES = ["TEACHER_ACCESS_DENIED", "TEACHER_AUTH_REQUIRED", "TEACHER_ACCESS_NOT_CONFIGURED"];
const MIN_EVIDENCE = 3; // Chính sách planner mặc định, dùng khi tóm tắt dữ liệu hồ sơ.
const LEVEL_KEYS = Object.keys(levels);
const LIMITS = {questions: {min: 1, max: 10}, duration: {min: 1, max: 180}};
const DEFAULTS = {questions: 4, duration: 45};
const VIEW_NAMES = ["dashboard", "students", "profile", "config", "draft", "review", "grading"];

const view = {current: "dashboard", studentId: null};
const draftCtx = {request: null, examId: null}; // body của lần sinh đề gần nhất, dùng cho "Tạo lại toàn bộ đề"

/* ── Tiện ích ── */
const enc = encodeURIComponent;
const isAuthError = (err) => AUTH_CODES.includes(err?.code || "");
const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const genTimeout = () => (Number(state.config?.generation_timeout_seconds) || 180) * 1000 + 20000;

function svgIcon(id, size = 13, cls = "ic") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", cls); svg.setAttribute("width", String(size)); svg.setAttribute("height", String(size)); svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#${id}`); svg.append(use);
  return svg;
}
const skillNameIn = (topics, id) => topics.flatMap((t) => t.skills).find((s) => s.skill_id === id)?.name || id;
const planBody = (studentId, totalQuestions, durationMinutes) => ({
  student_id: studentId, generation_mode: "adaptive", selected_topic_ids: ["combinatorics"],
  total_questions: totalQuestions, duration_minutes: durationMinutes, difficulty_distribution: null, // phân bố do planner quyết định
});

/* Nhãn "Dữ liệu hồ sơ": API không có field này, suy ra từ phân loại kỹ năng của planner */
function dataStatus(classifications) {
  const values = Object.values(classifications || {});
  if (!values.length) return {label: "—", cls: "is-none"};
  if (values.every((v) => v === "NO_DATA")) return {label: "Chưa có", cls: "is-none"};
  if (values.some((v) => v === "NO_DATA" || v === "PARTIAL")) return {label: "Một phần", cls: "is-partial"};
  return {label: "Đầy đủ", cls: "is-full"};
}
function setDataStatus(prefix, classifications) {
  const status = dataStatus(classifications);
  const label = prefix === "cf" && ["is-partial", "is-none"].includes(status.cls) && classifications ? "Cần bổ sung" : status.label;
  $(`${prefix}-data-label`).textContent = `Dữ liệu hồ sơ: ${label}`;
  $(`${prefix}-data-icon`).setAttribute("class", `ic ${status.cls}`);
}

/* Câu đánh giá và khuyến nghị. API không có văn bản này, ghép theo mẫu từ phân loại và chiến lược */
function buildAssessment(plan, topics) {
  const cls = plan.skill_classifications || {};
  const idsOf = (value) => Object.entries(cls).filter(([, v]) => v === value).map(([k]) => k);
  const names = (ids) => ids.map((id) => skillNameIn(topics, id)).join(", ");
  const weak = idsOf("WEAK");
  const lacking = [...idsOf("NO_DATA"), ...idsOf("PARTIAL")];
  const total = Object.keys(cls).length;
  const result = {weakTitle: "[!] Cần cải thiện:", weakText: "", weakMuted: false, recText: ""};

  if (weak.length) {
    result.weakText = `Cần tập trung củng cố: ${names(weak)}.`;
    if (lacking.length) result.weakText += ` Chưa đủ dữ liệu để đánh giá: ${names(lacking)}.`;
  } else if (total && idsOf("NO_DATA").length === total) {
    Object.assign(result, {weakTitle: "Chưa đủ dữ liệu:", weakText: "Học sinh chưa có bài làm nào nên chưa thể đánh giá. Cần thêm bài kiểm tra.", weakMuted: true});
  } else if (lacking.length) {
    Object.assign(result, {weakTitle: "Chưa đủ dữ liệu để đánh giá:", weakText: `Cần từ ${MIN_EVIDENCE} câu đã làm mỗi kỹ năng. Còn thiếu: ${names(lacking)}.`, weakMuted: true});
  } else {
    Object.assign(result, {weakTitle: "Đạt mục tiêu:", weakText: "Học sinh đã đạt mục tiêu ở tất cả kỹ năng có đủ dữ liệu.", weakMuted: true});
  }

  const focus = plan.quota_summary?.requested_groups?.focus;
  if (plan.strategy === "focused_practice") {
    result.recText = weak.length
      ? `Ôn tập tập trung${focus ? ` ${focus} câu` : ""} vào ${names(weak)}. Các câu còn lại ôn lại kỹ năng đã đạt.`
      : "Ôn tập tập trung vào các kỹ năng cần củng cố.";
  } else if (plan.strategy === "diagnostic_review") {
    result.recText = "Đề thăm dò: ưu tiên câu chẩn đoán cho kỹ năng chưa đủ dữ liệu và câu duy trì cho kỹ năng đã đạt.";
  } else if (plan.strategy === "advanced_review") {
    result.recText = "Học sinh đã thành thạo: đề tập trung câu vận dụng và vận dụng cao.";
  } else {
    result.recText = strategies[plan.strategy] ? `Chiến lược: ${strategies[plan.strategy]}.` : "Đề chuẩn.";
  }
  return result;
}

/* Chip trọng tâm, đoạn mô tả, khối "Phù hợp với hồ sơ hiện tại" dùng chung cho màn 2 và màn 3 */
function renderStrategy(prefix, plan, topics, levelCounts) {
  const cls = plan?.skill_classifications || {};
  const weak = Object.entries(cls).filter(([, v]) => v === "WEAK").map(([k]) => skillNameIn(topics, k));
  const chips = $(`${prefix}-focus`);
  chips.replaceChildren();
  if (!plan) { chips.append(el("span", "Chưa có thông tin kế hoạch", "fg-chip is-muted")); $(`${prefix}-strategy-text`).textContent = ""; $(`${prefix}-fit`).hidden = true; return; }
  if (weak.length) for (const name of weak) chips.append(el("span", name, "fg-chip"));
  else chips.append(el("span", strategies[plan.strategy] || "Chưa có kỹ năng yếu đủ dữ liệu", "fg-chip is-muted"));
  $(`${prefix}-strategy-text`).textContent = buildAssessment(plan, topics).recText;

  const warnings = plan.warnings || [];
  $(`${prefix}-fit`).hidden = warnings.length > 0;
  $(`${prefix}-fit-title`).textContent = "Phù hợp với hồ sơ hiện tại";
  const noAdvanced = levelCounts && (levelCounts.advanced_application || 0) === 0;
  $(`${prefix}-fit-text`).textContent = weak.length && noAdvanced
    ? `Chưa đưa câu vận dụng cao vào đề để tập trung củng cố ${weak.join(", ")}.`
    : `Đề được lập theo hồ sơ hiện tại của học sinh (${strategies[plan.strategy] || "đề chuẩn"}).`;
  const list = $(`${prefix}-fit-list`);
  list.replaceChildren();
  list.hidden = true;
}

/* Thanh phân bố 4 mức + danh sách ô. counts = số câu mỗi mức, total = tổng số câu */
function renderBar(bar, counts, total) {
  bar.replaceChildren(...LEVEL_KEYS.map((key, i) => {
    const seg = el("span", null, `s${i + 1}`);
    seg.style.width = total > 0 ? `${(counts[key] / total) * 100}%` : "0%";
    return seg;
  }));
}
const pctOf = (n, total) => (total > 0 ? `${Math.round((n / total) * 100)}%` : "—");

/* ── Quản lý màn hình ── */
function setLoading(name, on) { $(`view-${name}`).dataset.loading = String(on); }

function showView(name, studentId) {
  clearTimeout(cf.timer);
  clearTimeout(pf.timer);
  pf.timer = null;
  if (name === "profile" && pf.studentId !== studentId) {
    $("pf-name").textContent = "";
    $("pf-grade").textContent = "";
    $("pf-exams").textContent = "";
    $("pf-ratio").textContent = "";
    $("pf-skills").replaceChildren();
    $("pf-weak-text").textContent = "";
    $("pf-rec-text").textContent = "";
    $("pf-summary-name").textContent = "";
    $("pf-summary-id").textContent = "";
    $("pf-summary-status").textContent = "";
    $("pf-data-label").textContent = "Dữ liệu hồ sơ: —";
  }
  if (view.current === "profile") selectHistory(false);
  ++pf.seq;
  ++cf.loadSeq;
  ++cf.seq;
  ++dr.seq;
  view.current = name;
  view.studentId = studentId ?? null;
  document.body.dataset.view = name;
  for (const v of VIEW_NAMES) $(`view-${v}`).hidden = v !== name;
  $("fg-forbidden").hidden = true;
  $("fg-error").hidden = true;
  $("detail-topbar").hidden = !studentId && name !== "config";
  const active = ["dashboard", "grading"].includes(name) ? name : ["students", "profile"].includes(name) ? "track" : "create";
  for (const id of ["dashboard", "track", "create", "grading"]) {
    const link = $(`nav-${id}`);
    if (id === active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  $("teacher-content").scrollTop = 0;
  window.scrollTo(0, 0);
  if ($("detail-topbar").hidden) return;
  const id = enc(studentId ?? "");
  $("fg-steps").hidden = name === "profile";
  $("fg-back").href = name === "profile" || name === "config" ? "#/students" :
    name === "review" ? `#/students/${id}/exams/${enc(state.exam.exam_id)}` : `#/students/${id}`;
  $("fg-back-text").textContent = name === "profile" ? "Quay lại Danh sách học sinh" : "Quay lại Hồ sơ học sinh";
  $("fg-back-text").textContent = name === "review" ? "Quay lại bản nháp" : $("fg-back-text").textContent;
  $("step-1-link").href = name === "config" ? location.hash || "#/generator" : `#/generator?student=${id}`;
}

function showFull(kind, message, retry) {
  for (const v of VIEW_NAMES) $(`view-${v}`).hidden = true;
  $("fg-forbidden").hidden = kind !== "forbidden";
  $("fg-error").hidden = kind !== "error";
  if (kind === "forbidden") {
    $("fg-forbidden-msg").textContent = message;
    $("connect-form").hidden = false;
  } else {
    $("fg-error-msg").textContent = message || "Đã có lỗi xảy ra khi tải dữ liệu.";
    $("fg-error-retry").onclick = retry || handleRoute;
  }
}

function handleLoadError(err) {
  if (isAuthError(err)) showFull("forbidden", err.message);
  else showFull("error", err.message, handleRoute);
}

function setAlert(prefix, kind, message) {
  const box = $(`${prefix}-alert`);
  box.hidden = !message;
  box.classList.toggle("is-error", kind === "error");
  box.classList.toggle("is-ok", kind === "ok");
  $(`${prefix}-alert-msg`).textContent = message || "";
  if (prefix === "cf") $("cf-retry").hidden = kind !== "error";
}

/* ═══════════════════════════════════════════════════════════
   MÀN 1: HỒ SƠ HỌC SINH
═══════════════════════════════════════════════════════════ */
const pf = {seq: 0, timer: null, studentId: null};

function skillRow(name, record, classification) {
  const evidence = record?.evidence_count || 0;
  const hasData = evidence > 0 && record;
  const pct = hasData ? clamp(Math.round((record.mastery_score / 4) * 100), 0, 100) : null;
  const kind = classification || (hasData ? "PARTIAL" : "NO_DATA");
  const evidenceLabel = "Minh chứng";
  const row = el("div", null, `fg-skill${kind === "PARTIAL" ? " is-partial" : kind === "NO_DATA" ? " is-nodata" : ""}`);
  const label = el("div");
  const sub = {
    NO_DATA: "Chưa có dữ liệu",
    PARTIAL: `${evidenceLabel}: ${evidence} · Cần thêm dữ liệu`,
    WEAK: `${evidenceLabel}: ${evidence} · Cần củng cố`,
    ACHIEVED: `${evidenceLabel}: ${evidence} · Đạt mục tiêu`,
  }[kind] || `${evidenceLabel}: ${evidence}`;
  label.append(el("div", `${name}:`, "fg-skill-n"), el("div", sub, "fg-skill-s"));
  const bar = el("div", null, "fg-mbar"); bar.setAttribute("aria-hidden", "true");
  const fill = el("i"); fill.style.width = `${kind === "NO_DATA" ? 0 : pct ?? 0}%`; bar.append(fill);
  row.append(label, bar, el("div", kind === "NO_DATA" || pct === null ? "—" : `${pct}%`, "fg-skill-p"));
  row.setAttribute("role", "group");
  row.setAttribute("aria-label", `${name}: ${kind === "NO_DATA" ? "chưa có dữ liệu" : `${pct}%, ${sub}`}`);
  return row;
}

function renderProfile(profile, topics, plan) {
  const skills = topics.flatMap((t) => t.skills);
  const cls = plan.skill_classifications || {};
  $("pf-name").textContent = profile.student_name;
  $("pf-grade").textContent = `Lớp ${profile.grade_level}`;
  setDataStatus("pf", cls);
  $("pf-exams").textContent = `${profile.learning_history.length} bài`;
  const sufficient = skills.filter((s) => ["WEAK", "ACHIEVED"].includes(cls[s.skill_id])).length;
  $("pf-ratio").textContent = `${sufficient}/${skills.length}`;

  const list = $("pf-skills");
  list.replaceChildren();
  if (Object.values(profile.assessment_details || {}).some(skill => skill.parameter_status === "synthetic")) {
    list.append(el("p", "Ước lượng năng lực mới dùng tham số thử nghiệm; chưa được hiệu chuẩn trên học sinh thực tế.", "fg-empty"));
  }
  const noneHasData = skills.every((s) => (cls[s.skill_id] || "NO_DATA") === "NO_DATA");
  if (noneHasData) list.append(el("p", "Chưa có dữ liệu năng lực. Học sinh cần làm thêm bài kiểm tra để hệ thống đánh giá.", "fg-empty"));
  for (const skill of skills) {
    const record = profile.skill_mastery.find((r) => r.skill_id === skill.skill_id);
    list.append(skillRow(skill.name, record, cls[skill.skill_id]));
  }

  const a = buildAssessment(plan, topics);
  $("pf-weak-title").textContent = a.weakTitle;
  $("pf-weak-text").textContent = a.weakText;
  $("pf-weak").classList.toggle("fg-note-warn", !a.weakMuted);
  $("pf-rec-text").textContent = a.recText;

  $("pf-summary-name").textContent = profile.student_name;
  $("pf-summary-id").textContent = `${profile.student_id}  ·  Lớp ${profile.grade_level}`;
  const full = dataStatus(cls).cls === "is-full";
  $("pf-summary-status").textContent = full ? "Hồ sơ đầy đủ" : "Cần bổ sung";
  $("pf-summary-status").className = `history-chip ${full ? "good" : "pending"}`;
}

async function loadProfileView(studentId) {
  selectHistory(false);
  clearTimeout(pf.timer);
  pf.timer = null;
  pf.studentId = studentId;
  const seq = ++pf.seq;
  setLoading("profile", true);
  try {
    const [profile, topicsResp, plan] = await Promise.all([
      api(`/api/v1/students/${enc(studentId)}/profile`),
      api("/api/v1/topics"),
      api("/api/v1/exams/plan", {method: "POST", body: planBody(studentId, DEFAULTS.questions, DEFAULTS.duration)}),
    ]);
    if (seq !== pf.seq || view.current !== "profile") return;
    renderProfile(profile, topicsResp.items, plan);
    setLoading("profile", false);
    pf.timer = setTimeout(() => refreshOpenProfile(studentId, seq, topicsResp.items), 5000);
  } catch (err) {
    if (seq === pf.seq && view.current === "profile") handleLoadError(err);
  }
}

async function refreshOpenProfile(studentId, seq, topics) {
  if (seq !== pf.seq || view.current !== "profile" || view.studentId !== studentId) return;
  try {
    const [profile, plan] = await Promise.all([
      api(`/api/v1/students/${enc(studentId)}/profile`),
      api("/api/v1/exams/plan", {method: "POST", body: planBody(studentId, DEFAULTS.questions, DEFAULTS.duration)}),
    ]);
    if (seq !== pf.seq || view.current !== "profile" || view.studentId !== studentId) return;
    renderProfile(profile, topics, plan);
  } catch (err) {
    // Keep the last successful profile visible; the next poll retries the API.
    if (seq !== pf.seq || view.current !== "profile" || view.studentId !== studentId) return;
  }
  if (seq === pf.seq && view.current === "profile" && view.studentId === studentId) {
    pf.timer = setTimeout(() => refreshOpenProfile(studentId, seq, topics), 5000);
  }
}
$("pf-generate").addEventListener("click", () => { if (view.studentId) location.hash = `#/generator?student=${enc(view.studentId)}`; });

/* ═══════════════════════════════════════════════════════════
   MÀN 2: CẤU HÌNH SINH ĐỀ
═══════════════════════════════════════════════════════════ */
const cf = {studentId: null, profile: null, topic: null, mode: "adaptive", status: "idle", seq: 0, loadSeq: 0, timer: null, busy: false};
const standardWeights = {recognition: 25, understanding: 25, application: 50, advanced_application: 0};
const configModes = [...$("view-config").querySelectorAll('input[name="cf-mode"]')];

function readInt(inputId, limits, label) {
  const raw = $(inputId).value.trim();
  if (raw === "") return {error: `${label} không được để trống.`};
  if (!/^\d+$/.test(raw)) return {error: `${label} phải là số nguyên.`};
  const value = Number(raw);
  if (value < limits.min || value > limits.max) return {error: `${label} phải từ ${limits.min} đến ${limits.max}.`};
  return {value};
}

/* Trả về {total_questions, duration_minutes} nếu hợp lệ, ngược lại null và hiện lỗi dưới ô sai */
function cfValidate() {
  const q = readInt("cf-questions", LIMITS.questions, "Số câu");
  const d = readInt("cf-duration", LIMITS.duration, "Thời lượng");
  $("cf-questions-err").textContent = q.error || "";
  $("cf-duration-err").textContent = d.error || "";
  $("cf-questions").closest(".fg-stepper").classList.toggle("is-invalid", Boolean(q.error));
  $("cf-duration").closest(".fg-stepper").classList.toggle("is-invalid", Boolean(d.error));
  $("cf-questions").setAttribute("aria-invalid", String(Boolean(q.error)));
  $("cf-duration").setAttribute("aria-invalid", String(Boolean(d.error)));
  return q.error || d.error ? null : {total_questions: q.value, duration_minutes: d.value};
}

function cfBody(values) {
  return {
    ...planBody(cf.studentId, values.total_questions, values.duration_minutes),
    selected_topic_ids: [cf.topic.topic_id],
    generation_mode: cf.mode,
    difficulty_distribution: cf.mode === "adaptive" ? null : standardWeights,
  };
}

function cfUpdate() {
  const valid = cfValidate() !== null;
  $("cf-student").disabled = cf.busy || !state.connected || !state.students.length;
  for (const id of ["cf-questions", "cf-duration", "cf-q-minus", "cf-q-plus", "cf-d-minus", "cf-d-plus"]) $(id).disabled = cf.busy || !cf.profile;
  for (const input of configModes) {
    input.disabled = cf.busy || !cf.profile;
    input.checked = input.value === cf.mode;
    input.closest("label").classList.toggle("is-selected", input.checked);
  }
  $("cf-cancel").disabled = cf.busy;
  $("cf-start").disabled = cf.busy || !valid || cf.status !== "ok";
  $("cf-start-text").textContent = cf.busy ? "Đang tạo đề…" : "Bắt đầu tạo đề";
  $("cf-dist").classList.toggle("is-stale", cf.status !== "ok");
  const q = readInt("cf-questions", LIMITS.questions, ""), d = readInt("cf-duration", LIMITS.duration, "");
  $("cf-sum-q").textContent = q.error ? "—" : `${q.value} câu`;
  $("cf-sum-d").textContent = d.error ? "—" : `${d.value} phút`;
}

function cfRenderDistribution(counts, total) {
  renderBar($("cf-dist-bar"), counts, total);
  $("cf-dist-cells").replaceChildren(...LEVEL_KEYS.map((key) => {
    const cell = el("div", null, "fg-cell");
    const box = el("div", pctOf(counts[key], total), "fg-cell-v");
    cell.append(el("div", levels[key], "fg-cell-l"), box, el("div", total ? `${counts[key]} câu` : "—", "fg-cell-n"));
    return cell;
  }));
}

/* Vẽ phân bố và cột chiến lược. Trả về chuỗi lỗi nếu dữ liệu phân bố không hợp lệ. */
function cfRenderPlan(plan, values) {
  const requested = plan.quota_summary?.requested_levels || {};
  const counts = Object.fromEntries(LEVEL_KEYS.map((k) => [k, Number(requested[k]) || 0]));
  const sum = LEVEL_KEYS.reduce((a, k) => a + counts[k], 0);
  const total = values.total_questions;
  cfRenderDistribution(counts, total);
  if (cf.mode === "adaptive") {
    renderStrategy("cf", plan, [cf.topic], counts);
    setDataStatus("cf", plan.skill_classifications);
  } else {
    $("cf-focus").replaceChildren();
    $("cf-strategy-text").textContent = "Phân bố câu hỏi theo khung chuẩn đã chọn.";
    $("cf-fit-title").textContent = "Sử dụng khung chuẩn";
    $("cf-fit-text").textContent = "Phân bố đề theo tỷ lệ cố định, không điều chỉnh theo hồ sơ.";
    $("cf-fit-text").hidden = false;
    $("cf-fit-list").hidden = true;
  }

  /* Kiểm tra phòng thủ: các mức phải cộng đúng bằng số câu yêu cầu */
  if (sum !== total) {
    $("cf-dist-total").textContent = "Tổng: không hợp lệ";
    return `Dữ liệu phân bố không hợp lệ: các mức cộng lại ${sum} câu, trong khi yêu cầu ${total} câu.`;
  }
  $("cf-dist-total").textContent = "Tổng: 100%";
  return "";
}

async function cfRefreshPlan() {
  if (!cf.profile || !cf.topic) return;
  const values = cfValidate();
  if (!values) { cf.status = "invalid"; $("cf-plan-status").textContent = ""; $("cf-plan-retry").hidden = true; cfUpdate(); return; }
  const seq = ++cf.seq;
  cf.status = "loading";
  $("cf-plan-status").textContent = "Đang cập nhật kế hoạch…";
  $("cf-plan-retry").hidden = true;
  cfUpdate();
  try {
    const plan = cf.mode === "adaptive"
      ? await api("/api/v1/exams/plan", {method: "POST", body: cfBody(values)})
      : {quota_summary: {requested_levels: standardCounts(values.total_questions)}};
    if (seq !== cf.seq) return; // đã có yêu cầu mới hơn, bỏ kết quả cũ
    const problem = cfRenderPlan(plan, values);
    cf.status = problem ? "error" : "ok";
    $("cf-plan-status").textContent = problem;
  } catch (err) {
    if (seq !== cf.seq) return;
    if (isAuthError(err)) { showFull("forbidden", err.message); return; }
    cf.status = "error";
    $("cf-plan-status").textContent = err.message;
    $("cf-plan-retry").hidden = false;
  }
  cfUpdate();
}

function standardCounts(total) {
  const counts = Object.fromEntries(LEVEL_KEYS.map((key) => [key, Math.floor(total * standardWeights[key] / 100)]));
  const order = [...LEVEL_KEYS].sort((a, b) => (total * standardWeights[b] % 100) - (total * standardWeights[a] % 100));
  const remaining = total - Object.values(counts).reduce((sum, count) => sum + count, 0);
  for (const key of order.slice(0, remaining)) counts[key]++;
  return counts;
}

async function loadConfigView(studentId) {
  const loadSeq = ++cf.loadSeq;
  const select = $("cf-student");
  const options = state.students.map((student) => new Option(student.student_name, student.student_id));
  select.replaceChildren(...(options.length ? options : [new Option(state.connected ? "Chưa có học sinh" : "Kết nối để tải học sinh", "")]));
  select.value = studentId ?? "";
  cf.studentId = studentId;
  cf.profile = null;
  cf.topic = null;
  cf.status = studentId ? "loading" : "idle";
  setAlert("cf", "", "");
  $("cf-grade").textContent = "Lớp: —";
  $("cf-sum-subject").textContent = "Toán";
  cfRenderDistribution({}, 0);
  $("cf-dist-total").textContent = "Tổng: —";
  $("cf-focus").replaceChildren();
  $("cf-strategy-text").textContent = "";
  $("cf-fit-title").textContent = "Phù hợp với hồ sơ hiện tại";
  $("cf-fit-text").textContent = "";
  $("cf-fit-list").hidden = true;
  $("cf-plan-retry").hidden = true;
  setDataStatus("cf", null);
  $("cf-plan-status").textContent = studentId ? "Đang tải hồ sơ…" : "";
  cfUpdate();
  if (!studentId) return;
  try {
    const profile = await api(`/api/v1/students/${enc(studentId)}/profile`);
    if (loadSeq !== cf.loadSeq || view.current !== "config") return;
    $("cf-grade").textContent = `Lớp: ${profile.grade_level}`;
    $("cf-sum-subject").textContent = `Toán · Lớp ${profile.grade_level}`;
    cf.topic = state.topics.find((topic) => topic.grade_level === profile.grade_level);
    if (!cf.topic) throw new Error("Chưa có ngân hàng câu hỏi cho khối lớp này.");
    cf.profile = profile;
    const records = new Map(profile.skill_mastery.map((record) => [record.skill_id, record]));
    const full = cf.topic.skills.every((skill) => (records.get(skill.skill_id)?.evidence_count ?? 0) >= MIN_EVIDENCE);
    setDataStatus("cf", {profile: full ? "ACHIEVED" : "PARTIAL"});
    cfUpdate();
    await cfRefreshPlan();
  } catch (err) {
    if (loadSeq !== cf.loadSeq || view.current !== "config") return;
    if (isAuthError(err)) { handleLoadError(err); return; }
    cf.status = "error";
    $("cf-plan-status").textContent = err.message;
    $("cf-plan-retry").hidden = false;
    cfUpdate();
  }
}

/* Bấm "Bắt đầu tạo đề". Lỗi thì giữ nguyên form và cho thử lại */
async function cfStart() {
  if (cf.busy) return; // chống bấm đúp
  const values = cfValidate();
  if (!values || cf.status !== "ok") return;
  const studentId = cf.studentId;
  const body = cfBody(values);
  cf.busy = true;
  setAlert("cf", "", "");
  $("cf-busy").hidden = false;
  $("cf-elapsed").textContent = "0";
  cfUpdate();
  const started = Date.now();
  const timer = setInterval(() => { $("cf-elapsed").textContent = String(Math.floor((Date.now() - started) / 1000)); }, 1000);
  try {
    const exam = await api("/api/v1/exams/generate", {method: "POST", body, timeout: genTimeout()});
    acceptExam(exam);
    Object.assign(draftCtx, {request: body, examId: exam.exam_id});
    if (view.current === "config" && cf.studentId === studentId) location.hash = `#/students/${enc(studentId)}/exams/${enc(exam.exam_id)}`;
  } catch (err) {
    setAlert("cf", "error", err.message); // form giữ nguyên, không reset
  } finally {
    clearInterval(timer);
    cf.busy = false;
    $("cf-busy").hidden = true;
    cfUpdate();
  }
}

function cfStep(inputId, delta, limits, fallback) {
  const current = Number($(inputId).value);
  const base = Number.isInteger(current) && $(inputId).value.trim() !== "" ? current : fallback;
  $(inputId).value = String(clamp(base + delta, limits.min, limits.max));
  cfOnInput();
}

function cfOnInput() {
  clearTimeout(cf.timer);
  ++cf.seq;
  const valid = cfValidate() !== null;
  cf.status = valid ? "loading" : "invalid";
  cfUpdate();
  if (valid) cf.timer = setTimeout(cfRefreshPlan, 400); // chờ người dùng ngừng gõ rồi mới cập nhật kế hoạch
}

$("cf-student").addEventListener("change", () => {
  location.hash = `#/generator?student=${enc($("cf-student").value)}`;
});
for (const input of configModes) input.addEventListener("change", () => {
  cf.mode = input.value;
  cfOnInput();
});

$("cf-q-minus").addEventListener("click", () => cfStep("cf-questions", -1, LIMITS.questions, DEFAULTS.questions));
$("cf-q-plus").addEventListener("click", () => cfStep("cf-questions", 1, LIMITS.questions, DEFAULTS.questions));
$("cf-d-minus").addEventListener("click", () => cfStep("cf-duration", -5, LIMITS.duration, DEFAULTS.duration));
$("cf-d-plus").addEventListener("click", () => cfStep("cf-duration", 5, LIMITS.duration, DEFAULTS.duration));
$("cf-questions").addEventListener("input", cfOnInput);
$("cf-duration").addEventListener("input", cfOnInput);
$("cf-start").addEventListener("click", cfStart);
$("cf-retry").addEventListener("click", cfStart);
$("cf-plan-retry").addEventListener("click", () => {
  if (cf.profile) cfRefreshPlan();
  else loadConfigView(cf.studentId);
});
$("cf-cancel").addEventListener("click", () => { location.hash = "#/students"; });

/* ═══════════════════════════════════════════════════════════
   MÀN 3: BẢN NHÁP & XEM TRƯỚC
═══════════════════════════════════════════════════════════ */
const dr = {studentId: null, exam: null, profile: null, topics: [], seq: 0, busy: false, stale: false, delivering: false};

function questionCard(q, topics) {
  const card = el("article", null, "fg-q");
  card.dataset.questionId = q.question_id;
  const head = el("header", null, "fg-q-head");
  head.append(
    el("span", q.source_ref?.id
      ? `Câu ${q.order_index} · Nguồn: ${q.source_ref.id}`
      : `Câu ${q.order_index}`, "fg-q-n"),
    el("span", levels[q.cognitive_level] || q.cognitive_level, "fg-chip fg-chip-sm"),
  );
  const skillId = q.target_skill_id || q.skill_ids[0];
  if (skillId) head.append(el("span", skillNameIn(topics, skillId), "fg-chip fg-chip-sm"));

  const answerId = `ans-${q.question_id}`;
  const answer = el("div", null, "fg-answer"); answer.id = answerId; answer.hidden = true;
  const finalAnswer = q.answer?.correct_answer?.trim();
  if (finalAnswer) answer.append(el("h5", "Đáp án"), el("p", finalAnswer, "math-text"));
  const steps = (q.step_solutions || []).filter((step) => step.explanation?.trim());
  if (steps.length) {
    answer.append(el("h5", "Các bước giải"));
    const list = el("ol");
    for (const step of steps) list.append(el("li", step.explanation.trim()));
    answer.append(list);
  }

  const toggle = el("button", null, "fg-act"); toggle.type = "button";
  toggle.dataset.act = "toggle"; toggle.setAttribute("aria-expanded", "false"); toggle.setAttribute("aria-controls", answerId);
  toggle.append(el("span", "Đáp án"), svgIcon("i-chevron"));
  const replace = el("button", null, "fg-act"); replace.type = "button"; replace.dataset.act = "replace";
  replace.append(svgIcon("i-refresh"), el("span", "Thay câu"));
  const actions = el("div", null, "fg-q-actions");
  actions.append(toggle);
  if (canReplaceQuestion(dr.exam, q)) actions.append(replace);

  card.append(head, el("p", q.content_latex, "fg-q-body"), actions, answer);
  return card;
}

function renderDraft() {
  const {exam, profile, topics} = dr;
  const plan = exam.planner_summary || null;
  $("dr-name").textContent = profile.student_name;
  $("dr-grade").textContent = `Lớp ${profile.grade_level}`;
  if (plan) setDataStatus("dr", plan.skill_classifications);
  else { $("dr-data-label").textContent = "Dữ liệu hồ sơ: —"; $("dr-data-icon").setAttribute("class", "ic is-none"); }
  $("dr-meta").textContent = [
    exam.status === "approved" ? "Đã duyệt" : "Bản nháp · chờ giáo viên duyệt",
    `Mã đề ${exam.exam_id} · phiên bản ${exam.revision || 1}`,
    exam.provenance?.generator === "qwen" ? `Tạo bởi ${exam.provenance.model}` : "Đề demo: ghép từ câu có sẵn, không gọi AI và chưa cá nhân hóa",
  ].join("  ·  ");

  $("dr-questions").replaceChildren(...exam.questions.map((q) => questionCard(q, topics)));

  /* Tóm tắt: số liệu tính từ chính các câu trong đề, không lấy từ kế hoạch */
  const counts = Object.fromEntries(LEVEL_KEYS.map((k) => [k, exam.questions.filter((q) => q.cognitive_level === k).length]));
  $("dr-sum-subject").textContent = `Toán · Lớp ${exam.grade_level}`;
  $("dr-sum-qd").textContent = `${exam.total_questions} câu · ${exam.duration_minutes} phút`;
  $("dr-sum-score").textContent = `${exam.total_score} điểm`;
  renderBar($("dr-dist-bar"), counts, exam.total_questions);
  $("dr-dist-list").replaceChildren(...LEVEL_KEYS.map((k) => {
    const row = el("div"); row.append(el("dt", levels[k]), el("dd", `${pctOf(counts[k], exam.total_questions)} · ${counts[k]} câu`)); return row;
  }));
  renderStrategy("dr", plan, topics, counts);
  $("dr-edit").href = `#/generator?student=${enc(exam.student_id)}`;
  updateDraftControls();
}

function gradingReady(exam) {
  return exam?.status === "approved" && exam.questions.length > 0 && exam.questions.every((question) => question.grading_context);
}

function updateDraftControls() {
  const approved = dr.exam?.status === "approved";
  const ready = gradingReady(dr.exam);
  const eligible = approvalReady(dr.exam);
  const locked = dr.busy || dr.stale;
  for (const button of $("view-draft").querySelectorAll('[data-act="replace"]')) button.disabled = dr.busy || dr.stale;
  for (const id of ["dr-regen-all", "dr-save"]) $(id).disabled = locked;
  $("dr-save").hidden = approved;
  $("dr-refresh").hidden = !dr.stale;
  $("dr-refresh").disabled = dr.busy;
  $("dr-deliver").hidden = approved;
  $("dr-deliver").disabled = locked || !eligible || !state.connected;
  $("dr-deliver-text").textContent = dr.delivering ? "Đang duyệt và giao đề…" : "Duyệt & Giao đề";
  $("dr-open-grading").hidden = !ready;
  $("dr-open-grading").disabled = locked || !state.connected;
  const back = $("dr-return-profile");
  back.hidden = !approved;
  if (approved) back.href = `#/students/${enc(dr.exam.student_id)}`;
  const status = $("dr-delivery-status");
  status.classList.toggle("is-ready", ready);
  if (ready) {
    status.textContent = `Đã duyệt & Giao đề cho học sinh ${dr.profile.student_name} (${dr.exam.student_id}) ✓`;
  } else if (approved) {
    status.textContent = "Phiên bản này đã duyệt nhưng thiếu rubric chấm. Chọn Tạo lại toàn bộ đề để duyệt bản nháp mới.";
  } else {
    status.textContent = eligible ? "" : "Đề chưa đủ điều kiện duyệt. Kiểm tra báo cáo chất lượng hoặc tạo lại đề.";
  }
  status.hidden = !status.textContent;
}

function drBusy(on, message) {
  dr.busy = on;
  updateDraftControls();
  if (on) setAlert("dr", "ok", message);
}

async function loadDraftView(studentId, examId) {
  const seq = ++dr.seq;
  dr.studentId = studentId;
  setAlert("dr", "", "");
  setLoading("draft", true);
  try {
    const [exam, profile, topicsResp] = await Promise.all([
      api(`/api/v1/exams/${enc(examId)}`),
      api(`/api/v1/students/${enc(studentId)}/profile`),
      api("/api/v1/topics"),
    ]);
    if (seq !== dr.seq || view.current !== "draft") return;
    if (exam.student_id !== studentId) throw new Error("Mã đề này không thuộc học sinh đang xem.");
    acceptExam(exam);
    Object.assign(dr, {exam, profile, topics: topicsResp.items, stale: false});
    renderDraft();
    setLoading("draft", false);
  } catch (err) {
    if (seq === dr.seq && view.current === "draft") handleLoadError(err);
  }
}

async function drReplace(questionId) {
  if (dr.busy || dr.stale) return;
  const number = dr.exam.questions.find((q) => q.question_id === questionId)?.order_index;
  drBusy(true, `Đang thay câu ${number}… Qwen có thể cần vài phút.`);
  try {
    const exam = await api(`/api/v1/exams/${enc(dr.exam.exam_id)}/questions/${enc(questionId)}/regenerate`, {method: "POST", body: {expected_revision: dr.exam.revision}, timeout: genTimeout()});
    acceptExam(exam); dr.exam = exam;
    renderDraft();
    setAlert("dr", "ok", `Đã thay câu ${number}. Đề quay về trạng thái chờ giáo viên duyệt (phiên bản ${exam.revision}).`);
  } catch (err) {
    if (isAuthError(err)) { showFull("forbidden", err.message); return; }
    if (err.code === "EXAM_REVISION_CONFLICT") dr.stale = true;
    setAlert("dr", "error", err.message);
  } finally { drBusy(false); }
}

async function drRegenerateAll() {
  if (dr.busy || dr.stale) return;
  const exam = dr.exam;
  const standardDistribution = exam.generation_mode === "default_blueprint"
    ? Object.fromEntries(LEVEL_KEYS.map((level) => [level,
      100 * exam.questions.filter((question) => question.cognitive_level === level).length / exam.total_questions]))
    : null;
  const config = draftCtx.examId === exam.exam_id
    ? draftCtx.request
    : {...planBody(exam.student_id, exam.total_questions, exam.duration_minutes), generation_mode: exam.generation_mode, selected_topic_ids: [exam.topic_id],
      difficulty_distribution: exam.quality_report?.request_snapshot?.difficulty_distribution ?? standardDistribution};
  const body = exam.generation_mode === "adaptive"
    ? {...config, previous_exam_id: exam.exam_id, previous_exam_revision: exam.revision}
    : config;
  drBusy(true, "Đang tạo lại toàn bộ đề… Qwen có thể cần vài phút.");
  try {
    const fresh = await api("/api/v1/exams/generate", {method: "POST", body, timeout: genTimeout()});
    acceptExam(fresh);
    Object.assign(draftCtx, {request: config, examId: fresh.exam_id});
    if (view.current === "draft") location.hash = `#/students/${enc(fresh.student_id)}/exams/${enc(fresh.exam_id)}`;
  } catch (err) {
    if (isAuthError(err)) { showFull("forbidden", err.message); return; }
    if (err.code === "EXAM_REVISION_CONFLICT") dr.stale = true;
    setAlert("dr", "error", gradingErrorForDisplay(err, exam));
  } finally { drBusy(false); }
}

$("dr-questions").addEventListener("click", (e) => {
  const button = e.target.closest("[data-act]");
  if (!button) return;
  const card = button.closest(".fg-q");
  if (button.dataset.act === "toggle") {
    const answer = $(button.getAttribute("aria-controls"));
    answer.hidden = !answer.hidden;
    button.setAttribute("aria-expanded", String(!answer.hidden));
  } else if (button.dataset.act === "replace") drReplace(card.dataset.questionId);
});
$("dr-regen-all").addEventListener("click", drRegenerateAll);
$("dr-refresh").addEventListener("click", () => {
  if (!dr.busy && dr.exam) loadDraftView(dr.studentId, dr.exam.exam_id);
});
async function deliverDraft() {
  if (dr.busy || dr.stale || !state.connected || !approvalReady(dr.exam)) return;
  const exam = dr.exam;
  const seq = dr.seq;
  dr.delivering = true;
  drBusy(true, "Đang duyệt và giao đề…");
  try {
    const approved = await approveWithGrading(exam);
    if (seq !== dr.seq) return;
    dr.exam = approved;
    acceptExam(approved);
    renderDraft();
    setAlert("dr", "", "");
  } catch (err) {
    if (seq !== dr.seq) return;
    if (isAuthError(err)) { showFull("forbidden", err.message); return; }
    if (err.code === "EXAM_REVISION_CONFLICT") dr.stale = true;
    const message = gradingErrorForDisplay(err, exam);
    setAlert("dr", "error", message);
    $("dr-delivery-status").textContent = message;
  } finally {
    dr.delivering = false;
    drBusy(false);
    if (seq === dr.seq && view.current === "draft" && gradingReady(dr.exam)) $("dr-open-grading").focus();
  }
}

$("dr-deliver").addEventListener("click", deliverDraft);
$("dr-open-grading").addEventListener("click", () => {
  if (dr.busy || dr.stale || !state.connected || !gradingReady(dr.exam)) return;
  const {exam_id, revision} = dr.exam;
  window.location.assign(`/grading?exam_id=${enc(exam_id)}&revision=${revision}#token=${enc(state.token)}`);
});
$("dr-save").addEventListener("click", () => {
  if (dr.exam) setAlert("dr", "ok", `Bản nháp đã được lưu tự động khi tạo đề. Mở lại bất cứ lúc nào bằng mã ${dr.exam.exam_id} (phiên bản ${dr.exam.revision || 1}).`);
});

/* ═══════════════════════════════════════════════════════════
   ROUTER
═══════════════════════════════════════════════════════════ */
function parseRoute() {
  const raw = location.hash;
  const [path, query] = raw.split("?");
  const grading = /^#\/grading(?:\/([^/]+))?\/?$/.exec(path);
  if (grading) return {name: "grading", submissionId: grading[1] ? decodeURIComponent(grading[1]) : null};
  if (path === "#/generator" || path === "#/create") return {name: "config", studentId: new URLSearchParams(query).get("student")};
  if (raw === "#/review" && state.exam) return {name: "review", studentId: state.exam.student_id};
  if (raw === "#/students" || raw === "#/students/") return {name: "students"};
  const parts = raw.slice(1).split("/"); // ["", "students", id, "generate" | "exams", examId]
  if (parts[1] === "students" && parts[2]) {
    const studentId = decodeURIComponent(parts[2]);
    if (!parts[3]) return {name: "profile", studentId};
    if (parts[3] === "generate") return {name: "config", studentId};
    if (parts[3] === "exams" && parts[4]) return {name: "draft", studentId, examId: decodeURIComponent(parts[4])};
  }
  return {name: "dashboard"};
}

function handleRoute() {
  let route;
  try { route = parseRoute(); }
  catch (error) {
    if (!(error instanceof URIError)) throw error;
    route = {name: "dashboard"};
  }
  const openSupport = roster.openSupport && route.name === "students" && view.current === "dashboard";
  roster.openSupport = false;
  if (view.current !== route.name && !openSupport) resetDashboard();
  showView(route.name, route.studentId);
  if (route.name === "config") {
    const selected = state.students.find((student) => student.student_id === (route.studentId || cf.studentId));
    loadConfigView(selected?.student_id ?? state.students[0]?.student_id ?? null);
    return;
  }
  if (route.name === "review") return;
  if (!route.studentId) {
    if (route.name === "students") openRoster(openSupport);
    if (route.name === "dashboard") loadDashboard();
    return;
  }
  if (!state.connected) { showFull("forbidden", "Hãy kết nối bằng teacher token để tiếp tục."); return; }
  if (route.name === "profile") loadProfileView(route.studentId);
  else loadDraftView(route.studentId, route.examId);
}

window.addEventListener("hashchange", handleRoute);
setTimeout(handleRoute, 0);

const roster = {openSupport: false, tab: "all", page: 1, pageSize: 10, details: new Map(), pending: 0};
const dashboardState = {seq: 0, data: null, loading: false, error: "", key: null};
const tabLabels = {all: "Tất cả học sinh", support: "Cần hỗ trợ", incomplete: "Chưa đủ dữ liệu"};
const abilityLabels = {support: "Cần hỗ trợ", achieved: "Đạt yêu cầu", unknown: "Chưa đánh giá"};
const foldSearch = (value) => value.toLocaleLowerCase("vi").normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d").trim();

function resetDashboard() {
  ++dashboardState.seq;
  Object.assign(dashboardState, {data: null, loading: false, error: "", key: null});
}

function renderSummary() {
  if (view.current === "students") renderRoster();
  else renderDashboard();
}

async function loadDashboard() {
  if (!state.connected) return;
  const query = new URLSearchParams({period: $("dashboard-period").value || "this_week"});
  const grade = $(view.current === "students" ? "student-grade" : "dashboard-grade").value;
  if (grade) query.set("grade_level", grade);
  const key = query.toString();
  if (dashboardState.loading && dashboardState.key === key) return;
  const seq = ++dashboardState.seq;
  if (dashboardState.key !== key) dashboardState.data = null;
  Object.assign(dashboardState, {loading: true, error: "", key});
  renderSummary();
  try {
    const data = await api(`/api/v1/dashboard?${query}`);
    if (seq !== dashboardState.seq) return;
    dashboardState.data = data;
  } catch (err) {
    if (seq !== dashboardState.seq) return;
    if (isAuthError(err)) { handleLoadError(err); return; }
    dashboardState.error = `Không tải được dashboard. ${err.message} Bấm Làm mới để thử lại.`;
  } finally {
    if (seq === dashboardState.seq) {
      dashboardState.loading = false;
      renderSummary();
    }
  }
}

function studentMetrics(student, support) {
  const profile = roster.details.get(student.student_id);
  if (!profile) {
    const full = student.data_status == null ? null : student.data_status === "sufficient";
    return {full, ability: support ? "support" : "unknown", completed: null};
  }
  const skills = state.topics.filter((topic) => topic.grade_level === student.grade_level).flatMap((topic) => topic.skills);
  const records = new Map(profile.skill_mastery.map((skill) => [skill.skill_id, skill]));
  const assessed = skills.filter((skill) => {
    const record = records.get(skill.skill_id);
    return record?.evidence_count >= MIN_EVIDENCE && Number.isFinite(record.mastery_score);
  });
  const full = skills.length ? assessed.length === skills.length : student.data_status === "sufficient";
  const ability = support ? "support" : dashboardState.data && full && assessed.length ? "achieved" : "unknown";
  return {full, ability, completed: profile.learning_history.length};
}

async function loadRosterDetails(students) {
  if (!state.connected) return;
  const cache = roster.details;
  const queue = students.filter(({student_id}) => !cache.has(student_id));
  if (!queue.length) return;
  for (const {student_id} of queue) cache.set(student_id, undefined);
  roster.pending += queue.length;
  renderRoster();

  async function worker() {
    while (queue.length && cache === roster.details) {
      const {student_id} = queue.shift();
      try { cache.set(student_id, await api(`/api/v1/students/${enc(student_id)}/profile`)); }
      catch { cache.set(student_id, null); }
      if (cache === roster.details) roster.pending -= 1;
    }
  }
  await Promise.all(Array.from({length: Math.min(queue.length, 5)}, worker));
  if (cache === roster.details) renderRoster();
}

function rosterRow(student, metrics, dashboard) {
  const row = el("tr");
  const identity = el("td");
  identity.append(el("strong", student.student_name), el("small", student.student_id, "muted"));
  row.append(identity, el("td", `Lớp ${student.grade_level}`));
  if (dashboard) {
    row.append(el("td", metrics.weak.map((skill) => skill.name).join(", ") || "—"));
  } else {
    const badge = el("td");
    badge.append(el("span", abilityLabels[metrics.ability], `badge is-${metrics.ability}`));
    const completeness = metrics.full === null ? "—" : metrics.full ? "Đầy đủ" : "Cần bổ sung";
    row.append(el("td", metrics.completed ?? "—"), badge, el("td", completeness));
  }
  const actions = el("td");
  const link = el("a", "Xem hồ sơ →", "inline-link");
  link.href = `#/students/${enc(student.student_id)}`;
  link.setAttribute("aria-label", `Xem hồ sơ ${student.student_name}`);
  actions.append(link);
  row.append(actions);
  return row;
}

function renderDashboard() {
  const data = dashboardState.data;
  $("dashboard-total").textContent = data?.total_students ?? "--";
  $("dashboard-completed").textContent = data ? `${data.completed_students} / ${data.assigned_students}` : "-- / --";
  $("dashboard-support").textContent = data?.support_students ?? "--";
  $("dashboard-refresh").disabled = !state.connected || dashboardState.loading;
  $("view-dashboard").setAttribute("aria-busy", String(dashboardState.loading));
  const status = $("dashboard-status");
  status.textContent = dashboardState.error || (dashboardState.loading ? "Đang cập nhật dashboard…" : "");
  status.hidden = !status.textContent;
  status.setAttribute("role", dashboardState.error ? "alert" : "status");
  $("dashboard-assessment-note").hidden = !data || data.automatic_assessment;

  const rows = $("dashboard-rows");
  rows.replaceChildren(...(data?.attention_students || []).slice(0, 4).map((student) =>
    rosterRow(student, {weak: student.weak_skills}, true)));
  if (!rows.children.length) {
    const row = el("tr");
    const cell = el("td", data ? "Chưa có học sinh cần hỗ trợ theo dữ liệu đánh giá hiện tại." :
      dashboardState.loading ? "Đang tải dữ liệu đánh giá…" : state.connected ? "Chưa tải được dữ liệu đánh giá." : "Kết nối để tải dashboard.", "muted");
    cell.colSpan = 4; row.append(cell); rows.append(row);
  }
  const progress = $("dashboard-progress");
  progress.replaceChildren();
  const counts = data?.daily_completions || [];
  const maximum = Math.max(1, ...counts.map((day) => day.students));
  const labels = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "CN"];
  counts.forEach((day, index) => {
    const column = el("div", null, "dashboard-day");
    column.setAttribute("role", "listitem");
    column.setAttribute("aria-label", `${labels[index]}, ${day.date}: ${day.students} học sinh`);
    const track = el("div", null, "dashboard-column");
    track.setAttribute("aria-hidden", "true");
    const fill = el("i"); fill.style.height = `${day.students / maximum * 100}%`; track.append(fill);
    column.append(el("strong", day.students), track, el("span", labels[index]), el("small", day.date.slice(5).split("-").reverse().join("/")));
    progress.append(column);
  });
  $("dashboard-week").textContent = data
    ? `Số học sinh có bài được chấm xong mỗi ngày · ${data.start_date} – ${data.end_date}`
    : "Số học sinh có bài được chấm xong mỗi ngày";
  const skills = $("dashboard-skills");
  skills.replaceChildren();
  for (const skill of data?.weak_skills || []) {
    const row = el("div", null, "dashboard-skill");
    const bar = el("div", null, "fg-mbar");
    bar.setAttribute("aria-hidden", "true");
    const percent = data.total_students ? skill.students / data.total_students * 100 : 0;
    const fill = el("i"); fill.style.width = `${percent}%`; bar.append(fill);
    row.append(el("span", `${skill.name} · ${skill.students} học sinh (${percent.toLocaleString("vi-VN", {maximumFractionDigits: 1})}%)`), bar); skills.append(row);
  }
  if (data && !data.weak_skills.length) skills.append(el("p", "Chưa ghi nhận kỹ năng cần củng cố có đủ bằng chứng.", "muted"));
  const updated = $("dashboard-updated");
  const date = data ? new Date(data.updated_at) : null;
  updated.hidden = !date;
  if (!date) return;
  const timeZone = "Asia/Ho_Chi_Minh";
  const time = date.toLocaleTimeString("vi-VN", {timeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23"});
  const day = date.toLocaleDateString("vi-VN", {timeZone, day: "2-digit", month: "2-digit", year: "numeric"});
  updated.textContent = `Cập nhật gần nhất: ${time} · ${day}`;
}

function renderPagination(total) {
  const last = Math.max(1, Math.ceil(total / roster.pageSize));
  const page = roster.page = Math.min(roster.page, last);
  const start = (page - 1) * roster.pageSize;
  $("student-range").textContent = `Hiển thị ${total ? start + 1 : 0}–${Math.min(start + roster.pageSize, total)} trong ${total} học sinh`;
  const pages = $("student-pages");
  function pageButton(label, target, disabled = false) {
    const button = el("button", label);
    button.type = "button";
    button.disabled = disabled;
    button.addEventListener("click", () => {
      roster.page = target;
      renderRoster();
      pages.querySelector("[aria-current]").focus();
    });
    return button;
  }
  pages.replaceChildren(pageButton("‹ Trước", page - 1, page === 1));
  const visible = new Set([1, page - 1, page, page + 1, last].filter((number) => number >= 1 && number <= last));
  let previous = 0;
  for (const number of visible) {
    if (number > previous + 1) pages.append(el("span", "…"));
    const button = pageButton(number, number);
    if (number === page) button.setAttribute("aria-current", "page");
    pages.append(button);
    previous = number;
  }
  pages.append(pageButton("Sau ›", page + 1, page === last));
  return start;
}

function renderRoster() {
  const grade = $("student-grade").value;
  const attention = dashboardState.data?.attention_students || [];
  const supportIds = new Set(attention.map(student => student.student_id));
  const items = state.students.filter(student => !grade || grade === String(student.grade_level))
    .map(student => ({student, metrics: studentMetrics(student, supportIds.has(student.student_id))}));
  const counts = {
    all: items.length,
    full: items.filter(({metrics}) => metrics.full === true).length,
    incomplete: items.filter(({metrics}) => metrics.full === false).length,
    support: dashboardState.data?.support_students ?? "--",
  };
  const completenessReady = state.connected && counts.full + counts.incomplete === counts.all;
  $("students-total").textContent = state.connected ? counts.all : "--";
  $("students-full").textContent = completenessReady ? counts.full : "--";
  $("students-incomplete").textContent = completenessReady ? counts.incomplete : "--";
  const status = $("roster-status");
  const failed = [...roster.details.values()].includes(null);
  status.hidden = !roster.pending && !failed && !dashboardState.loading && !dashboardState.error;
  status.textContent = dashboardState.error ? "Không tải được danh sách cần hỗ trợ. " :
    dashboardState.loading ? "Đang tải dữ liệu đánh giá…" :
    roster.pending ? "Đang tải dữ liệu hồ sơ…" : "Một số hồ sơ chưa tải được.";
  if (dashboardState.error) {
    const retry = el("button", "Thử lại");
    retry.type = "button";
    retry.addEventListener("click", loadDashboard);
    status.append(retry);
  }

  for (const tab of $("student-tabs").querySelectorAll("button")) {
    const key = tab.dataset.filter;
    tab.textContent = `${tabLabels[key]} (${counts[key]})`;
    tab.setAttribute("aria-pressed", String(roster.tab === key));
  }
  const query = foldSearch($("student-search").value);
  const ability = $("student-ability").value;
  const completeness = $("student-completeness").value;
  const source = roster.tab === "support"
    ? attention.map(student => ({student, metrics: studentMetrics(student, true)})) : items;
  const matches = source.filter(({student, metrics}) =>
    (roster.tab !== "incomplete" || metrics.full === false) &&
    (!ability || ability === metrics.ability) &&
    (!completeness || metrics.full === (completeness === "full")) &&
    (!query || [student.student_name, student.student_id].some((text) => foldSearch(text).includes(query))));
  $("student-count-filtered").textContent = `${matches.length} học sinh`;
  const start = renderPagination(matches.length);
  const tbody = $("student-rows");
  tbody.replaceChildren(...matches.slice(start, start + roster.pageSize).map(({student, metrics}) => rosterRow(student, metrics, false)));
  if (!matches.length) {
    const waiting = roster.tab === "support" && !dashboardState.data && state.connected;
    const cell = el("td", waiting ? (dashboardState.loading ? "Đang tải…" : "Chưa tải được dữ liệu.") :
      state.connected ? "Không có học sinh phù hợp." : "Kết nối để tải danh sách học sinh.", "muted");
    cell.colSpan = 6;
    const row = el("tr");
    row.append(cell);
    tbody.append(row);
  }
}

function openRoster(openSupport = false) {
  roster.tab = openSupport ? "support" : "all";
  $("student-grade").value = openSupport ? $("dashboard-grade").value : "";
  for (const id of ["student-search", "student-ability", "student-completeness"]) $(id).value = "";
  roster.details = new Map();
  roster.pending = 0;
  roster.page = 1;
  if (!openSupport || (!dashboardState.data && !dashboardState.loading)) loadDashboard();
  renderRoster();
  loadRosterDetails(state.students);
}

function resetRoster() {
  resetDashboard();
  roster.openSupport = false;
  roster.details = new Map();
  roster.pending = 0;
  roster.page = 1;
  const grades = [...new Set(state.students.map((student) => student.grade_level))].sort((a, b) => a - b);
  for (const id of ["dashboard-grade", "student-grade"]) {
    const control = $(id);
    const previous = control.value;
    while (control.options.length > 1) control.remove(1);
    for (const grade of grades) control.add(new Option(`Lớp ${grade}`, String(grade)));
    control.value = grades.includes(Number(previous)) ? previous : "";
  }
  renderDashboard();
  if (view.current === "students") openRoster();
  else if (view.current === "dashboard") loadDashboard();
}

function applyFilters() {
  roster.page = 1;
  renderRoster();
}
$("student-tabs").addEventListener("click", (event) => {
  const tab = event.target.closest("[data-filter]");
  if (!tab) return;
  roster.tab = tab.dataset.filter;
  applyFilters();
});
$("student-search").addEventListener("input", applyFilters);
$("student-grade").addEventListener("change", () => {
  roster.page = 1;
  return loadDashboard();
});
for (const id of ["student-ability", "student-completeness"]) $(id).addEventListener("change", applyFilters);
for (const id of ["dashboard-grade", "dashboard-period"]) $(id).addEventListener("change", loadDashboard);
$("dashboard-refresh").addEventListener("click", loadDashboard);
$("dashboard-all-support").addEventListener("click", () => {
  roster.openSupport = true;
});
function refreshVisibleDashboard() {
  if (view.current === "dashboard" && !document.hidden && state.connected) loadDashboard();
}
window.addEventListener("focus", refreshVisibleDashboard);
document.addEventListener("visibilitychange", refreshVisibleDashboard);
setInterval(refreshVisibleDashboard, 30000);
window.addEventListener("teacher-session-change", () => {
  resetRoster();
  if (view.studentId || view.current === "config") handleRoute();
});
resetRoster();

const historyLabels = {
  QUEUED: ["Đã nộp · Đang chấm", "pending"],
  RUNNING: ["Đã nộp · Đang chấm", "pending"],
  INTERRUPTED: ["Chấm lỗi hoặc gián đoạn", "failed"],
  FAILED: ["Chấm lỗi hoặc gián đoạn", "failed"],
  COMPLETED: ["Đã chấm", "good"],
  CORRECT: ["Đúng", "good"],
  INCORRECT: ["Chưa đúng", "bad"],
  UNCERTAIN: ["UNCERTAIN · Cần xem lại", "pending"],
};

function historyChip(code) {
  const [label, tone] = historyLabels[code] || ["Chưa làm", "bad"];
  return el("span", label, `history-chip ${tone}`);
}

function historyDetail(exam) {
  const detail = el("div", null, "history-detail");
  const intro = el("div");
  if (!exam.state) {
    intro.className = "history-line";
    intro.append(el("strong", "Nội dung đề đã giao"), el("small", `${exam.questions.length} câu`));
  } else if (exam.state === "COMPLETED") {
    intro.className = "history-note";
    intro.append(el("strong", "Nhận xét chung"), el("p", exam.feedback || "Chưa có nhận xét.", "math-text"));
  } else {
    const waiting = ["QUEUED", "RUNNING"].includes(exam.state);
    intro.className = waiting ? "history-note pending" : "history-note failed";
    intro.append(el("strong", waiting ? "Bài đã nộp, đang chấm" :
      exam.state === "FAILED" ? "Quá trình chấm bị lỗi" : "Quá trình chấm bị gián đoạn"),
    el("p", waiting ? "Kết quả từng câu sẽ xuất hiện khi quá trình chấm hoàn tất." :
      "Bài làm đã nộp vẫn được lưu. Chưa có kết quả chấm."));
  }
  detail.append(intro);
  exam.questions.forEach((q, i) => {
    const card = el("article");
    const heading = el("h3", `Câu ${i + 1}`);
    if (q.overall_result) heading.append(historyChip(q.overall_result));
    card.append(heading);
    if (q.reason) card.append(el("small", q.reason, "math-text"));
    const prompt = el("p", q.content_latex, "math-text");
    if (exam.state) {
      const columns = el("div", null, "history-columns");
      const question = el("div");
      question.append(el("small", "Đề bài"), prompt);
      const answer = el("div");
      const blank = !q.student_answer.trim();
      answer.append(el("small", "Bài làm"), el("p", blank ? "Bỏ trống" : q.student_answer,
        blank ? "history-blank" : "math-text"));
      columns.append(question, answer);
      card.append(columns);
    } else card.append(prompt);
    detail.append(card);
  });
  return detail;
}

function historyRow(exam) {
  const item = el("li");
  const button = el("button", null, "history-toggle");
  button.type = "button";
  button.setAttribute("aria-expanded", "false");
  const title = el("span", exam.title);
  const date = new Date(exam.approved_at).toLocaleDateString("en-GB", {timeZone: "Asia/Ho_Chi_Minh"});
  title.append(el("small", `Ngày giao: ${date}`));
  const icon = el("span", null, "history-exam");
  icon.setAttribute("aria-hidden", "true");
  button.append(icon, title, historyChip(exam.state));
  button.onclick = () => {
    const opened = $("pf-log-list").querySelector('[aria-expanded="true"]');
    if (opened) {
      opened.setAttribute("aria-expanded", "false");
      opened.nextElementSibling.remove();
    }
    if (opened !== button) {
      item.append(historyDetail(exam));
      button.setAttribute("aria-expanded", "true");
      button.scrollIntoView({block: "nearest"});
    }
  };
  item.append(button);
  return item;
}

let historyRequest = 0;
async function selectHistory(active) {
  const request = ++historyRequest;
  $("pf-overview").setAttribute("aria-pressed", String(!active));
  $("pf-history").setAttribute("aria-pressed", String(active));
  $("pf-log").hidden = !active;
  $("pf-history-header").hidden = !active;
  $("detail-topbar").hidden = active;
  for (const part of $("pf-body").querySelectorAll(".fg-headcard, .fg-panels, .fg-footer")) part.hidden = active;
  const list = $("pf-log-list");
  $("pf-log-count").textContent = "";
  list.replaceChildren();
  if (!active) return;
  $("teacher-content").scrollTop = 0;
  list.append(el("li", "Đang tải lịch sử…"));
  try {
    const {items} = await api(`/api/v1/students/${enc(view.studentId)}/exam-history`);
    if (request !== historyRequest) return;
    $("pf-log-count").textContent = `${items.length} đề đã giao  ·  Mới nhất trước`;
    list.replaceChildren(...(items.length ? items.map(historyRow) : [el("li", "Chưa có đề được giao.")]));
  } catch (err) {
    if (request !== historyRequest) return;
    if (isAuthError(err)) return handleLoadError(err);
    const message = el("li", "Không thể tải lịch sử bài kiểm tra. ");
    const retry = el("button", "Thử lại");
    retry.onclick = () => selectHistory(true);
    message.append(retry);
    list.replaceChildren(message);
  }
}
$("pf-overview").onclick = () => selectHistory(false);
$("pf-history").onclick = () => selectHistory(true);
