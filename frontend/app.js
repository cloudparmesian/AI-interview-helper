/**
 * AI 面试助手 - 前端主流程
 * 仅使用现有 /api/* 接口，不新增后端参数。
 */

const APP_API_BASE_URL = window.APP_API_BASE_URL || '';
const QUESTION_BATCH_SIZE = 3;
const TARGET_QUESTION_COUNT = 9;
const MAX_RESUME_PDF_SIZE = 10 * 1024 * 1024;
const PLAN_DURATION_STORAGE_KEY = 'ai_plan_avg_duration_ms';
const DEFAULT_PLAN_DURATION_MS = 20000;
const MIN_PLAN_DURATION_MS = 12000;
const MAX_PLAN_DURATION_MS = 35000;
const PLAN_LOADING_STATUSES = [
    { end: 0.15, text: '正在理解岗位要求…' },
    { end: 0.3, text: '正在识别个人经历…' },
    { end: 0.5, text: '正在匹配岗位能力…' },
    { end: 0.7, text: '正在生成准备重点…' },
    { end: 0.9, text: '正在生成高频面试题…' },
    { end: 1, text: '正在整理你的准备方案…' },
];
const PLAN_OVERRUN_STATUSES = [
    '正在整理你的准备方案…',
    '正在完善面试重点…',
    '正在生成高频面试题…',
];

let currentQuestions = [];
let currentQuestionIndex = null;
let questionBatchStartIndex = 0;
let questionPracticeStatus = {};
let questionPracticeResults = {};
let historyCache = [];
let selectedHistoryId = null;
let matchScoreAnimationFrame = null;
let parsedResumeText = '';
let planLoadingTimer = null;
let planLoadingStartTime = 0;
let planLoadingEstimatedDuration = DEFAULT_PLAN_DURATION_MS;
let planOverrunStatusIndex = -1;
let planOverrunStatusChangedAt = 0;
let planAbortController = null;
let activePlanRequestId = 0;
let isPlanGenerationCancelled = false;
let activeFlowId = 0;
let currentPlanContext = {
    job_description: '',
    resume_text: '',
    questions_detail: [],
    match_analysis_data: null,
    match_analysis_raw: '',
    record_id: null,
};

function apiUrl(path) {
    return `${APP_API_BASE_URL}${path}`;
}

function normalizePlanQuestions(plan) {
    const raw = plan?.questions_detail || plan?.questions || [];
    const normalized = raw.map(item => {
        if (typeof item === 'string') {
            return { question: item, focus_point: '' };
        }
        return {
            question: item?.question || item?.text || '',
            focus_point: item?.focus_point || item?.focusPoint || '',
        };
    }).filter(item => item.question.trim());

    if (normalized.length) return normalized;

    return (plan?.predicted_questions || [])
        .map(question => ({ question: String(question || '').trim(), focus_point: '' }))
        .filter(item => item.question);
}

function getRecordMatchScore(record) {
    if (record == null) return null;
    const direct = record.match_score ?? record.matchScore;
    if (direct !== null && direct !== undefined && direct !== '') {
        return direct;
    }
    const analysis = record.match_analysis;
    if (analysis && typeof analysis === 'object') {
        const nested = analysis.match_score ?? analysis.score ?? analysis.matchScore;
        if (nested !== null && nested !== undefined && nested !== '') {
            return nested;
        }
    }
    if (typeof analysis === 'string') {
        return normalizeMatchAnalysis(analysis).match_score;
    }
    return null;
}

function parseApiError(data, fallback) {
    const detail = data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map(d => d.msg || d).join('；');
    return data?.error || data?.message || fallback;
}

function escapeHtml(value) {
    return String(value ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
}

function toPlainText(html) {
    const element = document.createElement('div');
    element.innerHTML = html || '';
    return element.textContent || element.innerText || '';
}

function getTextList(value) {
    if (!Array.isArray(value)) return [];
    return value.map(item => String(item || '').trim()).filter(Boolean);
}

function normalizeMatchAnalysis(matchAnalysis) {
    if (!matchAnalysis) {
        return {
            match_score: null,
            summary: '',
            strengths: [],
            weaknesses: [],
            suggestions: [],
            preparation_focus: [],
            raw_html: '',
        };
    }

    if (typeof matchAnalysis === 'object') {
        return {
            match_score: matchAnalysis.match_score ?? matchAnalysis.score ?? matchAnalysis.matchScore ?? null,
            summary: matchAnalysis.summary || matchAnalysis.conclusion || '',
            strengths: getTextList(matchAnalysis.strengths || matchAnalysis.advantages),
            weaknesses: getTextList(matchAnalysis.weaknesses || matchAnalysis.risks),
            suggestions: getTextList(matchAnalysis.suggestions || matchAnalysis.preparation_suggestions),
            preparation_focus: getTextList(matchAnalysis.preparation_focus || matchAnalysis.focus_points),
            raw_html: '',
        };
    }

    const html = String(matchAnalysis);
    const wrapper = document.createElement('div');
    wrapper.innerHTML = html;
    const matchData = {
        match_score: extractMatchScore(html),
        summary: '',
        strengths: [],
        weaknesses: [],
        suggestions: [],
        preparation_focus: [],
        raw_html: html,
    };

    let currentList = '';
    Array.from(wrapper.children).forEach(child => {
        const text = (child.textContent || '').trim();
        if (!text) return;

        if (child.tagName === 'P') {
            if (text.includes('简要说明')) {
                matchData.summary = text.replace(/^简要说明[：:\s]*/, '').trim();
            }
            if (text.includes('优势')) currentList = 'strengths';
            if (text.includes('短板') || text.includes('风险')) currentList = 'weaknesses';
            if (text.includes('建议')) currentList = 'suggestions';
        }

        if (child.tagName === 'UL' && currentList) {
            matchData[currentList].push(
                ...Array.from(child.querySelectorAll('li'))
                    .map(li => (li.textContent || '').trim())
                    .filter(Boolean),
            );
            currentList = '';
        }
    });

    return matchData;
}

function normalizeScoreValue(rawScore) {
    if (rawScore === null || rawScore === undefined || rawScore === '') return null;
    const scoreText = String(rawScore).trim();
    const hasPercentSign = scoreText.includes('%');
    const parsed = Number.parseFloat(scoreText.replace('%', '').trim());
    if (!Number.isFinite(parsed)) return null;

    const score = !hasPercentSign && parsed >= 0 && parsed <= 1 ? parsed * 100 : parsed;
    return Math.round(Math.min(Math.max(score, 0), 100));
}

function setMatchScoreRing(score) {
    const ring = document.getElementById('matchScoreRing');
    if (!ring) return;
    const angle = Math.min(Math.max(score, 0), 100) * 3.6;
    ring.style.setProperty('--score-angle', `${angle}deg`);
    ring.setAttribute('aria-label', `综合匹配度 ${Math.round(score)}%`);
}

function animateMatchScore(targetScore) {
    const scoreElement = document.getElementById('matchScoreText');
    if (!scoreElement) return;

    if (matchScoreAnimationFrame) {
        cancelAnimationFrame(matchScoreAnimationFrame);
        matchScoreAnimationFrame = null;
    }

    if (targetScore === null) {
        setMatchScoreRing(0);
        scoreElement.textContent = '待生成';
        document.getElementById('matchScoreRing')?.setAttribute('aria-label', '综合匹配度待生成');
        return;
    }

    const duration = 1200;
    const startTime = performance.now();
    const prefersReducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    if (prefersReducedMotion) {
        setMatchScoreRing(targetScore);
        scoreElement.textContent = `${targetScore}%`;
        return;
    }

    const easeOutCubic = progress => 1 - Math.pow(1 - progress, 3);

    function step(now) {
        const progress = Math.min((now - startTime) / duration, 1);
        const currentScore = Math.round(targetScore * easeOutCubic(progress));
        setMatchScoreRing(currentScore);
        scoreElement.textContent = `${currentScore}%`;

        if (progress < 1) {
            matchScoreAnimationFrame = requestAnimationFrame(step);
        } else {
            matchScoreAnimationFrame = null;
        }
    }

    setMatchScoreRing(0);
    scoreElement.textContent = '0%';
    matchScoreAnimationFrame = requestAnimationFrame(step);
}

function buildMatchAnalysisHtml(matchData) {
    if (matchData.raw_html) return matchData.raw_html;

    const sections = [];
    if (matchData.summary) {
        sections.push(`<p><strong>简要说明：</strong>${escapeHtml(matchData.summary)}</p>`);
    }
    [
        ['优势', matchData.strengths],
        ['短板风险', matchData.weaknesses],
        ['准备建议', matchData.suggestions],
    ].forEach(([title, items]) => {
        const cleanItems = getTextList(items);
        if (cleanItems.length) {
            sections.push(`<p><strong>${title}：</strong></p><ul>${cleanItems.map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`);
        }
    });

    return sections.join('') || '<p>暂无完整匹配分析。</p>';
}

function getMatchLevel(score) {
    if (score === null) return '待生成';
    if (score < 40) return '低匹配';
    if (score < 70) return '中等匹配';
    return '较高匹配';
}

function getDashboardLabelFromText(text, type, maxLength) {
    const plain = toPlainText(text)
        .replace(/[【】「」"'“”]/g, '')
        .replace(/^[\s\d、.。:：-]+/, '')
        .trim();
    if (!plain) return '';

    const strengthRules = [
        [/excel|表格|数据整理/i, '数据整理'],
        [/数据分析|指标|复盘|量化/i, '数据分析'],
        [/活动|执行|落地|推进/i, '活动执行'],
        [/沟通|协作|协调|跨部门/i, '沟通协作'],
        [/内容|文案|资料|梳理/i, '内容梳理'],
        [/社群|用户运营|运营/i, '社群运营'],
        [/需求|产品|用户研究/i, '需求分析'],
        [/项目|管理|统筹/i, '项目管理'],
        [/表达|汇报|呈现/i, '表达清晰'],
    ];
    const weaknessRules = [
        [/行业|业务场景|实践/i, '行业经验不足'],
        [/复盘|总结|沉淀/i, '复盘深度不足'],
        [/项目|案例|作品/i, '项目案例不足'],
        [/流程|标准|规范/i, '标准流程经验弱'],
        [/数据|指标|量化|excel/i, '数据分析不足'],
        [/业务|岗位理解|产品理解/i, '业务理解不足'],
        [/表达|结构|逻辑/i, '表达结构不足'],
        [/实习|经验|经历/i, '实践经验不足'],
    ];

    const rules = type === 'weakness' ? weaknessRules : strengthRules;
    const matched = rules.find(([pattern]) => pattern.test(plain));
    if (matched) return matched[1];

    const firstPhrase = plain
        .split(/[，。；;、,.]/)
        .find(Boolean)
        ?.replace(/^(具备|拥有|体现出|说明|建议|需要|缺少|不足|待提升|可以|能够)/, '')
        .trim() || plain;
    return firstPhrase.slice(0, maxLength);
}

function buildDashboardLabels(items, type, fallback, limit, maxLength) {
    const labels = [];
    getTextList(items).forEach(item => {
        const label = getDashboardLabelFromText(item, type, maxLength);
        if (label && !labels.includes(label)) labels.push(label);
    });
    return labels.length ? labels.slice(0, limit) : [fallback];
}

function renderInsightSummary(elementId, labels, type) {
    const element = document.getElementById(elementId);
    if (!element) return;
    const usefulLabels = labels.filter(label => !label.startsWith('暂无'));

    if (!usefulLabels.length) {
        element.textContent = type === 'weakness'
            ? '建议补充更具体的项目复盘和指标分析案例。'
            : '补充更具体的经历后，优势判断会更准确。';
        return;
    }

    const topics = usefulLabels
        .slice(0, 2)
        .map(label => label.replace(/不足|偏弱|经验弱/g, ''))
        .filter(Boolean);
    element.textContent = type === 'weakness'
        ? `建议补充更具体的${topics.join('、')}案例。`
        : `你的经历与岗位中的${topics.join('、')}要求有一定贴合。`;
}

function renderChipList(elementId, items, fallback, limit) {
    const container = document.getElementById(elementId);
    if (!container) return;

    const cleanItems = getTextList(items).slice(0, limit);
    container.innerHTML = cleanItems.length
        ? cleanItems.map(item => `<span>${escapeHtml(item)}</span>`).join('')
        : `<span>${escapeHtml(fallback)}</span>`;
}

function renderMatchInsight(matchData, matchScore) {
    const levelBadge = document.getElementById('matchLevelBadge');
    if (levelBadge) levelBadge.textContent = getMatchLevel(matchScore);

    const strengthLabels = buildDashboardLabels(matchData.strengths, 'strength', '暂无明确优势', 3, 8);
    const weaknessLabels = buildDashboardLabels(matchData.weaknesses, 'weakness', '暂无明确短板', 3, 10);
    renderChipList('matchStrengthsList', strengthLabels, '暂无明确优势', 3);
    renderChipList('matchWeaknessesList', weaknessLabels, '暂无明确短板', 3);
    renderInsightSummary('matchStrengthSummary', strengthLabels, 'strength');
    renderInsightSummary('matchWeaknessSummary', weaknessLabels, 'weakness');

    const suggestionElement = document.getElementById('matchSuggestionText');
    if (!suggestionElement) return;
    const suggestion = [
        ...getTextList(matchData.suggestions),
        ...getTextList(matchData.preparation_focus),
    ][0] || '补充更具体的项目经历后，分析会更准确';
    suggestionElement.textContent = suggestion;
}

function formatDate(value) {
    if (!value) return '未知时间';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return value;
    return date.toLocaleString('zh-CN', {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
    });
}

function setActiveNav(viewName) {
    const isHistory = viewName === 'history';
    const isJobs = viewName === 'jobs';
    document.getElementById('sideMaterialBtn')?.classList.toggle('active', !isHistory && !isJobs);
    document.getElementById('sideHistoryBtn')?.classList.toggle('active', isHistory);
    document.getElementById('sideJobsBtn')?.classList.toggle('active', isJobs);
}

function updateStageNav(stage) {
    const stageOrder = ['input', 'analysis', 'practice', 'feedback'];
    const activeIndex = stageOrder.indexOf(stage);
    const safeActiveIndex = activeIndex >= 0 ? activeIndex : -1;
    const panel = document.getElementById('stagePanel');

    panel?.classList.toggle('muted', stage === 'history');
    document.querySelectorAll('.stage-step').forEach(step => {
        const stepName = step.dataset.stageStep;
        const stepIndex = stageOrder.indexOf(stepName);
        const isDone = safeActiveIndex > stepIndex && stage !== 'history';
        const isActive = safeActiveIndex === stepIndex && stage !== 'history';

        step.classList.toggle('done', isDone);
        step.classList.toggle('active', isActive);
    });
}

function showView(viewId) {
    if (planLoadingTimer) stopPlanLoading();
    document.querySelectorAll('.view').forEach(view => view.classList.add('hidden'));
    document.getElementById(viewId)?.classList.remove('hidden');
}

function showMaterialView() {
    showView('materialView');
    setActiveNav('material');
    updateStageNav('input');
}

function returnToMaterialDraft() {
    showMaterialView();
}

function resetCurrentInterviewState() {
    activeFlowId += 1;
    isPlanGenerationCancelled = true;
    activePlanRequestId += 1;
    if (planAbortController) {
        planAbortController.abort();
        planAbortController = null;
    }
    stopPlanLoading();
    document.querySelector('.ready-panel .btn.primary')?.removeAttribute('disabled');

    const jobInput = document.getElementById('job_description');
    const resumeInput = document.getElementById('resume_text');
    const fileInput = document.getElementById('resume_pdf');
    if (jobInput) jobInput.value = '';
    if (resumeInput) resumeInput.value = '';
    if (fileInput) fileInput.value = '';
    document.getElementById('manualMaterialPanel')?.removeAttribute('open');
    parsedResumeText = '';
    setResumeUploadState('');

    currentQuestions = [];
    currentQuestionIndex = null;
    questionBatchStartIndex = 0;
    questionPracticeStatus = {};
    questionPracticeResults = {};
    selectedHistoryId = null;
    currentPlanContext = {
        job_description: '',
        resume_text: '',
        questions_detail: [],
        match_analysis_data: null,
        match_analysis_raw: '',
        record_id: null,
    };

    if (matchScoreAnimationFrame) {
        cancelAnimationFrame(matchScoreAnimationFrame);
        matchScoreAnimationFrame = null;
    }
    setMatchScoreRing(0);
    document.getElementById('matchScoreText') && (document.getElementById('matchScoreText').textContent = '待生成');
    document.getElementById('matchScoreRing')?.setAttribute('aria-label', '综合匹配度待生成');
    document.getElementById('matchLevelBadge') && (document.getElementById('matchLevelBadge').textContent = '待生成');
    document.getElementById('practiceTarget') && (document.getElementById('practiceTarget').textContent = '未命名面试准备');
    document.getElementById('practiceMeta') && (document.getElementById('practiceMeta').textContent = '请先完成素材上传并生成面试准备方案。');
    document.getElementById('planSummaryText') && (document.getElementById('planSummaryText').textContent = '待生成');
    document.getElementById('matchStrengthsList') && (document.getElementById('matchStrengthsList').innerHTML = '<span>待生成</span>');
    document.getElementById('matchWeaknessesList') && (document.getElementById('matchWeaknessesList').innerHTML = '<span>待生成</span>');
    document.getElementById('matchStrengthSummary') && (document.getElementById('matchStrengthSummary').textContent = '待生成');
    document.getElementById('matchWeaknessSummary') && (document.getElementById('matchWeaknessSummary').textContent = '待生成');
    document.getElementById('matchSuggestionText') && (document.getElementById('matchSuggestionText').textContent = '补充更具体的项目经历后，分析会更准确');
    document.getElementById('matchAnalysis') && (document.getElementById('matchAnalysis').innerHTML = '');
    document.getElementById('preparationFocusList') && (document.getElementById('preparationFocusList').innerHTML = '<li>待生成</li>');
    document.querySelector('.analysis-detail')?.removeAttribute('open');
    document.getElementById('feedbackDetailBlock')?.removeAttribute('open');
    renderQuestionList();

    document.querySelector('#practiceView .practice-layout')?.classList.remove('practice-focused');
    document.getElementById('planOverviewView')?.classList.remove('hidden');
    document.getElementById('questionPracticeView')?.classList.add('hidden');
    document.getElementById('feedbackResult')?.classList.add('hidden');
    document.getElementById('currentQuestionBadge') && (document.getElementById('currentQuestionBadge').textContent = '当前题目');
    document.getElementById('currentQuestionText') && (document.getElementById('currentQuestionText').textContent = '请选择一道题开始回答');
    document.getElementById('userAnswer') && (document.getElementById('userAnswer').value = '');
    updateAnswerStats();
    document.getElementById('submitBtnText')?.classList.remove('hidden');
    document.getElementById('submitLoading')?.classList.add('hidden');
    setAnswerReviewMode(false);
    document.querySelector('#answerPanel .btn.primary')?.removeAttribute('disabled');
}

function startNewInterview() {
    resetCurrentInterviewState();
    showMaterialView();
}

function showPracticeView() {
    showView('practiceView');
    setActiveNav('material');
    updateStageNav('practice');
    showPlanOverview(false);
    loadRecentPracticeRecords();
}

function showHistoryView() {
    showView('historyView');
    setActiveNav('history');
    updateStageNav('history');
    loadHistory();
}

function showJobsView() {
    showView('jobsView');
    setActiveNav('jobs');
    updateStageNav('history');
    refreshJobsResumeHint();
}

function switchTab(tabName) {
    if (tabName === 'history') {
        showHistoryView();
    } else {
        showPracticeView();
    }
}

function getJobDescriptionPayload() {
    return document.getElementById('job_description').value.trim();
}

function getResumePayload() {
    const manualText = document.getElementById('resume_text').value.trim();
    return [parsedResumeText, manualText].filter(Boolean).join('\n\n补充材料：\n').trim();
}

function getJobTitleDisplay() {
    const jobDescription = getJobDescriptionPayload();
    if (!jobDescription) return '未命名面试准备';
    const firstLine = jobDescription.split(/\r?\n/).find(line => line.trim()) || jobDescription;
    return firstLine.length > 30 ? `${firstLine.slice(0, 30)}...` : firstLine;
}

function setUploadedFileName(message) {
    const fileNameEl = document.getElementById('uploadedFileName');
    if (!fileNameEl) return;
    fileNameEl.textContent = message || '';
    fileNameEl.classList.toggle('hidden', !message);
}

function setResumeUploadState(state, fileName = '') {
    const uploadBox = document.getElementById('resumeUploadBox');
    const title = document.getElementById('uploadStatusTitle');
    const subtitle = document.getElementById('uploadStatusSubtitle');
    const uploadText = document.getElementById('uploadBtnText');
    const loadingText = document.getElementById('uploadLoading');
    const trigger = document.getElementById('resumeUploadTrigger');
    const removeBtn = document.getElementById('removeResumeBtn');

    uploadBox?.classList.remove('is-uploading', 'is-success', 'is-error');
    if (state) uploadBox?.classList.add(`is-${state}`);

    const isUploading = state === 'uploading';
    uploadText?.classList.toggle('hidden', isUploading);
    loadingText?.classList.toggle('hidden', !isUploading);
    if (trigger) trigger.disabled = isUploading;
    removeBtn?.classList.toggle('hidden', state !== 'success');

    if (state === 'uploading') {
        if (title) title.textContent = '正在识别简历...';
        if (subtitle) subtitle.textContent = '';
        setUploadedFileName(fileName);
        return;
    }

    if (state === 'success') {
        if (title) title.textContent = '简历已识别';
        if (subtitle) subtitle.textContent = '';
        if (uploadText) uploadText.textContent = '重新选择';
        setUploadedFileName(fileName);
        return;
    }

    if (state === 'error') {
        if (title) title.textContent = '识别失败，可手动粘贴个人背景';
        if (subtitle) subtitle.textContent = '';
        if (uploadText) uploadText.textContent = '重新选择';
        setUploadedFileName(fileName);
        document.getElementById('manualMaterialPanel')?.setAttribute('open', '');
        return;
    }

    if (title) title.textContent = '';
    if (subtitle) subtitle.textContent = '支持 PDF，最大 10MB';
    if (uploadText) uploadText.textContent = '选择简历';
    setUploadedFileName('');
}

function openResumePicker() {
    const fileInput = document.getElementById('resume_pdf');
    if (!fileInput) return;
    fileInput.value = '';
    fileInput.click();
}

function handlePdfFileChange() {
    const file = document.getElementById('resume_pdf')?.files[0];
    if (!file) {
        setResumeUploadState('');
        return;
    }
    if (file.size > MAX_RESUME_PDF_SIZE) {
        parsedResumeText = '';
        setResumeUploadState('error', file.name);
        refreshJobsResumeHint();
        return;
    }
    uploadResumePdf();
}

function removeResumePdf() {
    const fileInput = document.getElementById('resume_pdf');
    if (fileInput) fileInput.value = '';
    parsedResumeText = '';
    setResumeUploadState('');
    refreshJobsResumeHint();
}

function clampPlanDuration(durationMs) {
    return Math.min(Math.max(durationMs, MIN_PLAN_DURATION_MS), MAX_PLAN_DURATION_MS);
}

function getStoredPlanDuration() {
    try {
        const stored = Number.parseFloat(localStorage.getItem(PLAN_DURATION_STORAGE_KEY));
        return Number.isFinite(stored) && stored > 0 ? stored : null;
    } catch (error) {
        return null;
    }
}

function getEstimatedPlanDuration() {
    return clampPlanDuration(getStoredPlanDuration() || DEFAULT_PLAN_DURATION_MS);
}

function savePlanDuration(durationMs) {
    if (!Number.isFinite(durationMs) || durationMs <= 0) return;
    const oldAvg = getStoredPlanDuration();
    const newAvg = oldAvg ? oldAvg * 0.7 + durationMs * 0.3 : durationMs;
    try {
        localStorage.setItem(PLAN_DURATION_STORAGE_KEY, String(Math.round(newAvg)));
    } catch (error) {
        // localStorage may be unavailable in private or restricted browser contexts.
    }
}

function setPlanLoadingStatus(text = '', type = 'info') {
    const status = document.getElementById('generateStatusText');
    if (!status) return;
    if (status.textContent !== text) status.textContent = text;
    status.classList.toggle('hidden', !text);
    status.classList.toggle('error', type === 'error');
}

function getPlanLoadingStatusForElapsed(elapsedMs, estimatedMs) {
    if (elapsedMs <= estimatedMs) {
        const ratio = estimatedMs ? elapsedMs / estimatedMs : 1;
        return PLAN_LOADING_STATUSES.find(item => ratio <= item.end)?.text
            || PLAN_LOADING_STATUSES[PLAN_LOADING_STATUSES.length - 1].text;
    }

    const now = performance.now();
    if (!planOverrunStatusChangedAt || now - planOverrunStatusChangedAt >= 2500) {
        planOverrunStatusChangedAt = now;
        planOverrunStatusIndex = (planOverrunStatusIndex + 1) % PLAN_OVERRUN_STATUSES.length;
    }
    return PLAN_OVERRUN_STATUSES[planOverrunStatusIndex];
}

function updatePlanLoadingStatus() {
    if (!planLoadingStartTime) return;
    const elapsed = performance.now() - planLoadingStartTime;
    setPlanLoadingStatus(getPlanLoadingStatusForElapsed(elapsed, planLoadingEstimatedDuration));
}

function stopPlanLoading(statusText = '', type = 'info') {
    if (planLoadingTimer) {
        clearInterval(planLoadingTimer);
        planLoadingTimer = null;
    }
    planLoadingStartTime = 0;
    document.querySelector('.ready-panel .btn.primary')?.classList.remove('hidden');
    document.getElementById('generateBtnText')?.classList.remove('hidden');
    document.getElementById('generateLoading')?.classList.add('hidden');
    document.getElementById('generateArrow')?.classList.remove('hidden');
    document.getElementById('generateLoadingPill')?.classList.add('hidden');
    document.getElementById('stopGenerateBtn')?.classList.add('hidden');
    setPlanLoadingStatus(statusText, type);
}

function startPlanLoading() {
    stopPlanLoading();
    planLoadingStartTime = performance.now();
    planLoadingEstimatedDuration = getEstimatedPlanDuration();
    planOverrunStatusIndex = -1;
    planOverrunStatusChangedAt = 0;

    document.querySelector('.ready-panel .btn.primary')?.classList.add('hidden');
    document.getElementById('generateBtnText')?.classList.add('hidden');
    document.getElementById('generateLoading')?.classList.remove('hidden');
    document.getElementById('generateArrow')?.classList.add('hidden');
    document.getElementById('generateLoadingPill')?.classList.remove('hidden');
    document.getElementById('stopGenerateBtn')?.classList.remove('hidden');
    updatePlanLoadingStatus();
    planLoadingTimer = setInterval(updatePlanLoadingStatus, 500);
}

function wait(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

async function uploadResumePdf(clickedBtn) {
    const fileInput = document.getElementById('resume_pdf');
    const file = fileInput.files[0];
    if (!file) {
        setResumeUploadState('');
        return;
    }

    parsedResumeText = '';
    setResumeUploadState('uploading', file.name);
    const btn = clickedBtn || document.getElementById('resumeUploadTrigger');
    if (btn) btn.disabled = true;

    try {
        const formData = new FormData();
        formData.append('file', file);
        const response = await fetch(apiUrl('/api/upload_pdf'), {
            method: 'POST',
            body: formData,
            credentials: 'include',
        });
        const data = await response.json();
        if (!response.ok) throw new Error(parseApiError(data, 'PDF 解析失败'));
        parsedResumeText = data.resume_text || '';
        if (!parsedResumeText) throw new Error('未识别到简历文本');
        setResumeUploadState('success', file.name);
        refreshJobsResumeHint();
    } catch (error) {
        console.error(error);
        parsedResumeText = '';
        setResumeUploadState('error', file.name);
    } finally {
        if (btn) btn.disabled = false;
    }
}

async function generateInterviewPlan(clickedBtn) {
    const jobDesc = getJobDescriptionPayload();
    const resume = getResumePayload();

    if (!jobDesc) {
        alert('请先填写岗位要求');
        return;
    }
    if (!resume) {
        alert('请上传简历或输入个人背景后再生成准备方案。');
        return;
    }

    if (planAbortController) {
        planAbortController.abort();
    }
    const requestId = activePlanRequestId + 1;
    activePlanRequestId = requestId;
    activeFlowId += 1;
    isPlanGenerationCancelled = false;
    planAbortController = new AbortController();

    startPlanLoading();
    const generateBtn = clickedBtn || event.target.closest('button');
    generateBtn.disabled = true;
    const requestStartTime = performance.now();

    try {
        const response = await fetch(apiUrl('/api/generate_plan'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            signal: planAbortController.signal,
            body: JSON.stringify({ job_description: jobDesc, resume_text: resume }),
        });
        const data = await response.json();

        if (isPlanGenerationCancelled || requestId !== activePlanRequestId) return;
        if (!response.ok) throw new Error(parseApiError(data, '生成失败'));
        if (!data.success) throw new Error(data.error || '生成失败');

        const plan = data.plan || {};
        const planQuestions = normalizePlanQuestions(plan);
        const structuredMatch = plan.match_analysis_data
            ? normalizeMatchAnalysis(plan.match_analysis_data)
            : normalizeMatchAnalysis(plan.match_analysis);
        currentPlanContext = {
            job_description: jobDesc,
            resume_text: resume,
            questions_detail: planQuestions,
            match_analysis_data: structuredMatch,
            match_analysis_raw: plan.match_analysis || '',
            record_id: data.record_id || null,
        };

        currentQuestions = planQuestions.map(q => q.question);

        currentQuestionIndex = null;
        questionBatchStartIndex = 0;
        questionPracticeStatus = {};
        questionPracticeResults = {};
        renderPracticePlan(plan.match_analysis);
        renderQuestionList();
        updatePracticeHero();

        savePlanDuration(performance.now() - requestStartTime);
        stopPlanLoading('准备方案已生成');
        await wait(300);
        if (isPlanGenerationCancelled || requestId !== activePlanRequestId) return;
        showPracticeView();
        setPlanLoadingStatus('');
    } catch (error) {
        if (error.name === 'AbortError' || isPlanGenerationCancelled || requestId !== activePlanRequestId) return;
        console.error('Error:', error);
        stopPlanLoading(error.message || '生成失败，请稍后重试。', 'error');
    } finally {
        if (requestId === activePlanRequestId) {
            planAbortController = null;
            generateBtn.disabled = false;
        }
    }
}

function stopGeneratePlan() {
    isPlanGenerationCancelled = true;
    activePlanRequestId += 1;
    if (planAbortController) {
        planAbortController.abort();
        planAbortController = null;
    }
    document.querySelector('.ready-panel .btn.primary')?.removeAttribute('disabled');
    stopPlanLoading('已停止生成，可修改材料后重新生成。');
}

function updatePracticeHero() {
    const target = currentPlanContext.job_description ? getJobTitleDisplay() : '未命名面试准备';
    const jobStatus = currentPlanContext.job_description ? '岗位要求已识别' : '材料已提交';
    const resumeStatus = currentPlanContext.resume_text ? '个人背景已补充' : '材料已提交';
    const questionStatus = currentQuestions.length ? `共生成 ${currentQuestions.length} 道题` : '已生成面试题';

    document.getElementById('practiceTarget').textContent = target;
    document.getElementById('practiceMeta').textContent = `${jobStatus}｜${resumeStatus}｜${questionStatus}`;
}

function renderPracticePlan(matchAnalysis) {
    const matchData = currentPlanContext.match_analysis_data || normalizeMatchAnalysis(matchAnalysis);
    currentPlanContext.match_analysis_data = matchData;
    const matchScore = normalizeScoreValue(matchData.match_score);
    const scoreNote = document.getElementById('matchScoreNote');
    const summaryElement = document.getElementById('planSummaryText');

    animateMatchScore(matchScore);
    renderMatchInsight(matchData, matchScore);

    if (matchScore !== null) {
        if (scoreNote) scoreNote.textContent = '当前背景与岗位要求的贴合度';
        if (summaryElement) summaryElement.textContent = matchData.summary || '已生成本次面试准备方案。';
    } else {
        if (scoreNote) scoreNote.textContent = '当前背景与岗位要求的贴合度';
        if (summaryElement) summaryElement.textContent = '待生成';
    }

    document.getElementById('matchAnalysis').innerHTML = buildMatchAnalysisHtml(matchData);
    renderPreparationFocus(matchData);
}

function extractMatchScore(html) {
    const plain = toPlainText(html);
    const targetMatch = plain.match(/综合匹配度[：:\s]*([0-9]{1,3}(?:\.[0-9]+)?)\s*%/);
    if (targetMatch) return targetMatch[1];

    const match = plain.match(/([0-9]{1,3}(?:\.[0-9]+)?)\s*%/);
    return match ? match[1] : '';
}

function renderQuestionList() {
    const container = document.getElementById('questionList');
    if (!container) return;

    if (!currentQuestions.length) {
        container.innerHTML = '<div class="empty-card">暂无推荐题目，请先生成面试准备方案。</div>';
        updateQuestionBatchButton();
        return;
    }

    const batchQuestions = currentQuestions.slice(
        questionBatchStartIndex,
        questionBatchStartIndex + QUESTION_BATCH_SIZE,
    );

    container.innerHTML = batchQuestions.map((question, batchIndex) => {
        const index = questionBatchStartIndex + batchIndex;
        const statusText = getQuestionPracticeStatusText(index);
        const actionText = getQuestionPracticeResult(index)?.feedback ? '查看反馈' : '开始回答';
        return `
            <button class="question-card ${index === currentQuestionIndex ? 'active' : ''}" onclick="selectQuestion(${index})">
                <span class="question-meta">
                    <span>Q${index + 1}</span>
                    <em>${statusText}</em>
                </span>
                <strong>${escapeHtml(question)}</strong>
                <small>${actionText}</small>
            </button>
        `;
    }).join('');
    updateQuestionBatchButton();
}

function updateQuestionBatchButton() {
    const nextButton = document.getElementById('questionBatchBtn');
    const prevButton = document.getElementById('questionPrevBatchBtn');
    const countText = document.getElementById('questionCountText');
    if (countText) {
        countText.textContent = currentQuestions.length
            ? `共 ${currentQuestions.length} 道题`
            : '待生成';
    }

    const currentEnd = Math.min(questionBatchStartIndex + QUESTION_BATCH_SIZE, currentQuestions.length);
    if (prevButton) prevButton.disabled = questionBatchStartIndex === 0 || currentQuestions.length <= QUESTION_BATCH_SIZE;
    if (nextButton) nextButton.disabled = currentEnd >= currentQuestions.length;
}

function renderPreparationFocus(matchData) {
    const list = document.getElementById('preparationFocusList');
    if (!list) return;

    const items = [
        ...getTextList(matchData.preparation_focus),
        ...getTextList(matchData.suggestions),
        ...getTextList(matchData.weaknesses),
    ].slice(0, 3);

    list.innerHTML = items.length
        ? items.map(item => `<li>${escapeHtml(item)}</li>`).join('')
        : '<li>待生成</li>';
}

function getQuestionTag(detail) {
    return detail.tag || detail.category || detail.type || detail.focus_type || '';
}

function getQuestionPracticeStatusText(index) {
    if (getQuestionPracticeResult(index)?.feedback) return '已评分';
    const status = questionPracticeStatus[index] || 'not_started';
    if (status === 'answered') return '已作答';
    return '未开始';
}

function getQuestionPracticeResult(index) {
    const result = questionPracticeResults[index];
    return result && Number(result.questionIndex) === Number(index) ? result : null;
}

function showNextQuestionBatch() {
    if (!currentQuestions.length) return;

    const nextStartIndex = questionBatchStartIndex + QUESTION_BATCH_SIZE;
    if (nextStartIndex >= currentQuestions.length) return;

    questionBatchStartIndex = nextStartIndex;
    renderQuestionList();
}

function showPreviousQuestionBatch() {
    if (!currentQuestions.length) return;
    questionBatchStartIndex = Math.max(questionBatchStartIndex - QUESTION_BATCH_SIZE, 0);
    renderQuestionList();
}

function showPlanOverview(shouldScroll = true) {
    document.querySelector('#practiceView .practice-layout')?.classList.remove('practice-focused');
    document.getElementById('planOverviewView')?.classList.remove('hidden');
    document.getElementById('questionPracticeView')?.classList.add('hidden');
    document.getElementById('feedbackResult')?.classList.add('hidden');
    updateStageNav('practice');
    renderQuestionList();
    if (shouldScroll) {
        document.getElementById('planOverviewView')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

function showSingleQuestionPractice() {
    document.querySelector('#practiceView .practice-layout')?.classList.add('practice-focused');
    document.getElementById('planOverviewView')?.classList.add('hidden');
    document.getElementById('questionPracticeView')?.classList.remove('hidden');
    updateStageNav('practice');
    document.getElementById('questionPracticeView')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function setCurrentQuestion(index) {
    if (index < questionBatchStartIndex || index >= questionBatchStartIndex + QUESTION_BATCH_SIZE) {
        questionBatchStartIndex = Math.floor(index / QUESTION_BATCH_SIZE) * QUESTION_BATCH_SIZE;
    }

    currentQuestionIndex = index;
    const question = currentQuestions[index];
    document.getElementById('currentQuestionBadge').textContent = `第 ${index + 1} / ${currentQuestions.length} 题`;
    document.getElementById('currentQuestionText').textContent = question || '请选择一道题开始回答';
    updatePracticeQuestionNav();
}

function updatePracticeQuestionNav() {
    const previousButton = document.getElementById('practicePrevBtn');
    const nextButton = document.getElementById('practiceNextBtn');
    const isFirstQuestion = currentQuestionIndex === null || currentQuestionIndex <= 0;
    const isLastQuestion = currentQuestionIndex !== null && currentQuestionIndex >= currentQuestions.length - 1;

    if (previousButton) previousButton.disabled = isFirstQuestion;
    if (nextButton) nextButton.textContent = isLastQuestion ? '完成练习' : '继续下一题 ›';
}

function setAnswerReviewMode(isReviewing) {
    const answerInput = document.getElementById('userAnswer');
    const answerPanel = document.getElementById('answerPanel');
    const submitButton = document.getElementById('submitAnswerBtn');
    if (answerInput) answerInput.readOnly = isReviewing;
    answerPanel?.classList.toggle('is-reviewing', isReviewing);
    submitButton?.classList.toggle('hidden', isReviewing);
}

function setSavedAnswerStats() {
    const text = document.getElementById('userAnswer')?.value || '';
    document.getElementById('answerStats').textContent = `已保存回答 | 当前字数：${text.trim().length} 字`;
}

function resetFeedbackDetailState() {
    document.getElementById('feedbackDetailBlock')?.removeAttribute('open');
}

function selectQuestion(index) {
    resetFeedbackDetailState();
    setCurrentQuestion(index);

    const savedResult = getQuestionPracticeResult(index);
    if (savedResult?.feedback) {
        document.getElementById('userAnswer').value = savedResult.answer || '';
        setAnswerReviewMode(true);
        setSavedAnswerStats();
        showSingleQuestionPractice();
        showFeedbackPanel(savedResult.feedback, {
            answer: savedResult.answer || '',
            showRetry: true,
        });
        renderQuestionList();
        return;
    }

    document.getElementById('userAnswer').value = savedResult?.answer || '';
    updateAnswerStats();
    setAnswerReviewMode(false);
    document.getElementById('feedbackResult').classList.add('hidden');
    showSingleQuestionPractice();
    updateStageNav('practice');
    renderQuestionList();
}

function updateAnswerStats() {
    const text = document.getElementById('userAnswer')?.value || '';
    document.getElementById('answerStats').textContent = `当前字数：${text.trim().length} 字`;
}

function getPlainTextFromHtml(html) {
    const wrapper = document.createElement('div');
    wrapper.innerHTML = html || '';
    return (wrapper.textContent || wrapper.innerText || '').trim();
}

function parseFeedbackHtml(html, defaultKey) {
    const wrapper = document.createElement('div');
    wrapper.innerHTML = html || '';
    const sections = {
        [defaultKey]: [],
        risks: [],
        details: [],
        optimizedAnswer: '',
        rawText: getPlainTextFromHtml(html),
    };
    let currentKey = defaultKey;

    Array.from(wrapper.children).forEach(child => {
        const text = (child.textContent || '').trim();
        if (!text) return;

        if (child.tagName === 'P') {
            if (text.includes('追问风险')) {
                currentKey = 'risks';
                return;
            }
            if (text.includes('优化后的回答') || text.includes('参考回答')) {
                currentKey = 'optimizedAnswer';
                return;
            }
            if (text.includes('建议补充') || text.includes('真实细节')) {
                currentKey = 'details';
                return;
            }
            if (currentKey === 'optimizedAnswer') {
                sections.optimizedAnswer = [sections.optimizedAnswer, text].filter(Boolean).join('\n');
            }
        }

        if (child.tagName === 'UL') {
            const items = Array.from(child.querySelectorAll('li'))
                .map(li => (li.textContent || '').trim())
                .filter(Boolean);
            if (currentKey === 'risks') sections.risks.push(...items);
            else if (currentKey === 'details') sections.details.push(...items);
            else sections[defaultKey].push(...items);
        }
    });

    return sections;
}

function renderFeedbackList(elementId, items, fallback) {
    const element = document.getElementById(elementId);
    if (!element) return;
    const cleanItems = getTextList(items).slice(0, 4);
    element.innerHTML = cleanItems.length
        ? `<ul>${cleanItems.map(item => `<li>${escapeHtml(item)}</li>`).join('')}</ul>`
        : `<p>${escapeHtml(fallback)}</p>`;
}

function toggleFeedbackBlock(blockId, shouldShow) {
    document.getElementById(blockId)?.classList.toggle('hidden', !shouldShow);
}

function getFeedbackConclusion(score, diagnosisItems) {
    const firstIssue = diagnosisItems[0] || '';
    if (firstIssue) return firstIssue.length > 48 ? `${firstIssue.slice(0, 48)}...` : firstIssue;
    if (Number(score) >= 80) return '这次回答整体清晰，可以继续补充更具体的案例细节。';
    if (Number(score) >= 60) return '这次回答已有基本方向，建议加强结构和关键证据。';
    return '这次回答还需要展开思路，补充具体方法、案例和结构化表达。';
}

function getFeedbackScoreLevel(score) {
    if (score === null) return { text: '待生成', className: '' };
    if (score < 40) return { text: '基础不足', className: '' };
    if (score < 70) return { text: '需要加强', className: 'is-mid' };
    return { text: '表现较好', className: 'is-good' };
}

function getFeedbackScoreColor(score) {
    if (score === null) return '#2563eb';
    if (score < 40) return '#b45309';
    if (score < 70) return '#d97706';
    return score >= 85 ? '#16a34a' : '#2563eb';
}

function setFeedbackScoreRing(rawScore) {
    const score = normalizeScoreValue(rawScore);
    const ring = document.getElementById('feedbackScoreRing');
    const scoreDisplay = document.getElementById('scoreDisplay');
    const levelBadge = document.getElementById('feedbackLevelBadge');
    const level = getFeedbackScoreLevel(score);

    if (ring) {
        const angle = (score ?? 0) * 3.6;
        ring.style.setProperty('--feedback-score-angle', `${angle}deg`);
        ring.style.setProperty('--feedback-score-color', getFeedbackScoreColor(score));
        ring.setAttribute('aria-label', score === null ? '回答评分待生成' : `回答评分 ${score}/100`);
    }
    if (scoreDisplay) scoreDisplay.textContent = score === null ? '--' : `${score}/100`;
    if (levelBadge) {
        levelBadge.textContent = level.text;
        levelBadge.classList.remove('is-mid', 'is-good');
        if (level.className) levelBadge.classList.add(level.className);
    }
    return score;
}

function renderFocusTags(text) {
    const container = document.getElementById('focusFeedback');
    if (!container) return;
    const plain = toPlainText(text || '')
        .replace(/^考察点[：:\s]*/, '')
        .trim();
    const tags = plain
        ? plain.split(/[、，,；;。]/).map(item => item.trim()).filter(Boolean).slice(0, 4)
        : ['结构化表达', '经历匹配'];
    container.innerHTML = tags.map(tag => `<span>${escapeHtml(tag)}</span>`).join('');
}

function showFeedbackPanel(feedback, options = {}) {
    resetFeedbackDetailState();
    document.getElementById('feedbackResult').classList.remove('hidden');
    updateStageNav('feedback');
    if (currentQuestionIndex !== null) {
        questionPracticeStatus[currentQuestionIndex] = 'scored';
    }
    const detail = currentPlanContext.questions_detail[currentQuestionIndex] || {};
    const diagnosisData = parseFeedbackHtml(feedback.diagnosis, 'diagnosis');
    const suggestionData = parseFeedbackHtml(feedback.suggestion, 'suggestions');
    const score = feedback.score ?? '--';
    const savedAnswer = options.answer ?? getQuestionPracticeResult(currentQuestionIndex)?.answer ?? document.getElementById('userAnswer')?.value.trim() ?? '';
    document.getElementById('userAnswerFeedback').innerHTML = savedAnswer
        ? `<p>${escapeHtml(savedAnswer)}</p>`
        : '<p>暂无已保存回答。</p>';
    toggleFeedbackBlock('userAnswerFeedbackBlock', Boolean(savedAnswer));
    renderFocusTags(detail.focus_point || '岗位理解、表达结构、经历匹配度');
    const normalizedScore = setFeedbackScoreRing(score);
    document.getElementById('feedbackConclusion').textContent = getFeedbackConclusion(normalizedScore ?? score, diagnosisData.diagnosis);
    renderFeedbackList('diagnosisFeedback', diagnosisData.diagnosis, '暂无主要问题。');
    renderFeedbackList('suggestionFeedback', suggestionData.suggestions, '暂无优化建议。');
    renderFeedbackList('riskFeedback', diagnosisData.risks.slice(0, 2), '暂无追问风险。');
    renderFeedbackList('detailsFeedback', suggestionData.details, '暂无建议补充的真实细节。');

    const optimizedAnswer = suggestionData.optimizedAnswer.trim();
    document.getElementById('optimizedAnswerFeedback').innerHTML = optimizedAnswer
        ? `<p>${escapeHtml(optimizedAnswer)}</p>`
        : '';
    document.getElementById('feedbackDetailContent').innerHTML = `
        <section><h4>完整诊断</h4><p>${escapeHtml(diagnosisData.rawText || '暂无完整诊断。')}</p></section>
        <section><h4>完整建议</h4><p>${escapeHtml(suggestionData.rawText || '暂无完整建议。')}</p></section>
    `;
    toggleFeedbackBlock('riskFeedbackBlock', diagnosisData.risks.length > 0);
    toggleFeedbackBlock('optimizedAnswerBlock', Boolean(optimizedAnswer));
    toggleFeedbackBlock('detailsFeedbackBlock', suggestionData.details.length > 0);
    document.getElementById('retryAnswerBtn')?.classList.toggle('hidden', options.showRetry === false);
    renderQuestionList();
    document.getElementById('feedbackResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function submitAnswer(clickedBtn) {
    if (currentQuestionIndex === null) {
        alert('请先选择一道要回答的问题。');
        return;
    }

    if (!currentPlanContext.questions_detail.length) {
        alert('请先生成面试准备方案。');
        return;
    }

    const answer = document.getElementById('userAnswer').value.trim();
    if (!answer) {
        alert('请输入您的回答。');
        return;
    }

    document.getElementById('submitBtnText').classList.add('hidden');
    document.getElementById('submitLoading').classList.remove('hidden');
    const submitBtn = clickedBtn || event.target.closest('button');
    const flowId = activeFlowId;
    const submittedQuestionIndex = currentQuestionIndex;
    submitBtn.disabled = true;

    try {
        const response = await fetch(apiUrl('/api/submit_answer'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({
                question_index: submittedQuestionIndex,
                answer,
                job_target: currentPlanContext.job_description,
                resume: currentPlanContext.resume_text,
                questions: currentPlanContext.questions_detail,
                match_analysis: currentPlanContext.match_analysis_data,
            }),
        });
        const data = await response.json();

        if (!response.ok) throw new Error(parseApiError(data, '提交失败'));
        if (!data.success) throw new Error(data.error || '提交失败');
        if (flowId !== activeFlowId) return;

        questionPracticeResults[submittedQuestionIndex] = {
            questionIndex: submittedQuestionIndex,
            answer,
            feedback: data.feedback,
        };
        questionPracticeStatus[submittedQuestionIndex] = 'scored';
        if (currentQuestionIndex !== submittedQuestionIndex) return;
        setAnswerReviewMode(true);
        setSavedAnswerStats();
        showFeedbackPanel(data.feedback, { answer, showRetry: true });
        loadRecentPracticeRecords();
    } catch (error) {
        console.error('Error:', error);
        alert(error.message || '提交失败，请稍后重试。');
    } finally {
        document.getElementById('submitBtnText').classList.remove('hidden');
        document.getElementById('submitLoading').classList.add('hidden');
        submitBtn.disabled = false;
    }
}

function backToQuestions() {
    document.getElementById('feedbackResult').classList.add('hidden');
    document.getElementById('answerPanel').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function retryCurrentQuestion() {
    if (currentQuestionIndex === null) return;
    const savedResult = getQuestionPracticeResult(currentQuestionIndex);
    if (savedResult?.answer) {
        document.getElementById('userAnswer').value = savedResult.answer;
    }
    document.getElementById('feedbackResult').classList.add('hidden');
    setAnswerReviewMode(false);
    updateAnswerStats();
    updateStageNav('practice');
    document.getElementById('answerPanel').scrollIntoView({ behavior: 'smooth', block: 'start' });
    document.getElementById('userAnswer')?.focus();
}

function practicePreviousQuestion() {
    if (!currentQuestions.length) return;
    if (currentQuestionIndex === null || currentQuestionIndex <= 0) {
        updatePracticeQuestionNav();
        return;
    }
    const previousIndex = currentQuestionIndex - 1;
    selectQuestion(previousIndex);
}

function practiceNextQuestion() {
    if (!currentQuestions.length) return;
    if (currentQuestionIndex !== null && currentQuestionIndex >= currentQuestions.length - 1) {
        showPlanOverview();
        return;
    }
    const nextIndex = currentQuestionIndex === null ? 0 : currentQuestionIndex + 1;
    selectQuestion(nextIndex);
}

async function fetchHistory() {
    const response = await fetch(apiUrl('/api/get_history'), { credentials: 'include' });
    const data = await response.json();
    if (!response.ok) throw new Error(parseApiError(data, '加载历史记录失败'));
    return data.success ? data.history : [];
}

async function loadRecentPracticeRecords() {
    const list = document.getElementById('recentPracticeList');
    const count = document.getElementById('recentHistoryCount');
    if (!list || !count) return;

    try {
        const records = await fetchHistory();
        count.textContent = `已保存 ${records.length} 次`;
        list.innerHTML = records.slice(0, 3).map(record => `
            <button onclick="showHistoryViewFromRecord(${record.id})">
                <span>${formatDate(record.time)}</span>
                <strong>${escapeHtml(record.question_preview || record.title || '未作答')}</strong>
            </button>
        `).join('') || '<p class="muted">暂无练习记录。</p>';
    } catch (error) {
        count.textContent = '未登录或暂无记录';
        list.innerHTML = '<p class="muted">登录后可查看最近练习记录。</p>';
    }
}

async function loadHistory() {
    const container = document.getElementById('historyList');
    if (!container) return;

    showHistoryListOnly();
    container.innerHTML = '<div class="empty-card">正在加载历史记录...</div>';
    try {
        historyCache = await fetchHistory();
        selectedHistoryId = null;
        renderHistoryList();
        await enrichHistoryMatchScores();
    } catch (error) {
        console.error('加载历史记录失败:', error);
        historyCache = [];
        container.innerHTML = '<div class="empty-card danger">加载失败，请确认已登录后重试。</div>';
    }
}

async function enrichHistoryMatchScores() {
    const pending = historyCache.filter(record => getRecordMatchScore(record) == null);
    if (!pending.length) return;

    await Promise.all(pending.slice(0, 10).map(async record => {
        try {
            const response = await fetch(apiUrl(`/api/history/${record.id}`), { credentials: 'include' });
            const data = await response.json();
            if (!response.ok || !data.record?.match_analysis) return;
            const index = historyCache.findIndex(item => Number(item.id) === Number(record.id));
            if (index < 0) return;
            historyCache[index].match_score = data.record.match_analysis.match_score;
            historyCache[index].match_analysis = data.record.match_analysis;
        } catch (error) {
            console.error('补全历史匹配度失败:', error);
        }
    }));

    renderHistoryList();
}

function showHistoryListOnly() {
    document.getElementById('historyListView')?.classList.remove('hidden');
    document.getElementById('historyDetailView')?.classList.add('hidden');
    selectedHistoryId = null;
    renderHistoryList();
}

function showHistoryDetailPage() {
    document.getElementById('historyListView')?.classList.add('hidden');
    document.getElementById('historyDetailView')?.classList.remove('hidden');
}

function renderHistoryList() {
    const container = document.getElementById('historyList');
    const keyword = (document.getElementById('historySearchInput')?.value || '').trim().toLowerCase();
    const records = historyCache.filter(record => {
        return !keyword
            || String(record.title || '').toLowerCase().includes(keyword)
            || String(record.question_preview || '').toLowerCase().includes(keyword);
    });

    if (!records.length) {
        container.innerHTML = '<div class="empty-card">没有找到匹配的历史记录。</div>';
        return;
    }

    container.innerHTML = records.map(record => {
        const matchScore = getRecordMatchScore(record);
        const matchLabel = formatHistoryMetric(matchScore, '%');
        const answerScore = record.score ?? record.answer_eval?.score ?? '未评分';
        const hasMatch = matchLabel !== '--';
        return `
        <button class="history-record ${record.id === selectedHistoryId ? 'active' : ''}" onclick="viewHistoryDetail(${record.id})">
            <span class="record-icon">▣</span>
            <span class="record-main">
                <div class="record-title-row">
                    <strong>${escapeHtml(record.title || '面试准备')}</strong>
                    <span class="record-inline-metrics">
                        <span class="record-match-metric ${hasMatch ? '' : 'is-empty'}">匹配度 ${escapeHtml(matchLabel)}</span>
                        <span class="record-answer-metric">回答 ${escapeHtml(String(answerScore))}</span>
                    </span>
                </div>
                <small>${formatDate(record.time)}</small>
                <em>${escapeHtml(record.question_preview || '未作答')}</em>
            </span>
            <span class="record-metrics">
                <span class="record-match-metric ${hasMatch ? '' : 'is-empty'}">匹配度 ${escapeHtml(matchLabel)}</span>
                <span class="record-answer-metric">回答 ${escapeHtml(String(answerScore))}</span>
            </span>
            <span class="record-arrow">›</span>
        </button>
    `;
    }).join('');
}

function formatHistoryMetric(value, suffix = '') {
    if (value === null || value === undefined || value === '' || value === '--') return '--';
    const text = String(value);
    return suffix && !text.includes(suffix) ? `${text}${suffix}` : text;
}

async function showHistoryViewFromRecord(recordId) {
    showView('historyView');
    setActiveNav('history');
    updateStageNav('history');
    try {
        if (!historyCache.length) {
            historyCache = await fetchHistory();
            renderHistoryList();
        }
        await viewHistoryDetail(recordId);
    } catch (error) {
        showHistoryDetailPage();
        renderEmptyHistoryDetail(error.message || '加载历史详情失败');
    }
}

async function viewHistoryDetail(recordId) {
    selectedHistoryId = Number(recordId);
    showHistoryDetailPage();
    renderEmptyHistoryDetail('正在加载历史详情...');
    renderHistoryList();

    try {
        const response = await fetch(apiUrl(`/api/history/${recordId}`), { credentials: 'include' });
        const data = await response.json();
        if (!response.ok) throw new Error(parseApiError(data, '加载失败'));
        const record = data.record;
        const cacheIndex = historyCache.findIndex(item => Number(item.id) === Number(recordId));
        const matchScore = record?.match_analysis?.match_score;
        if (cacheIndex >= 0 && matchScore != null) {
            historyCache[cacheIndex].match_score = matchScore;
            historyCache[cacheIndex].match_analysis = record.match_analysis;
            renderHistoryList();
        }
        renderHistoryDetail(record);
    } catch (error) {
        renderEmptyHistoryDetail(error.message || '加载历史详情失败');
    }
}

function renderHistoryDetail(record) {
    const match = record.match_analysis || {};
    const questions = Array.isArray(record.questions) ? record.questions : [];
    const answerEval = record.answer_eval || {};
    const score = record.score ?? answerEval.score ?? '未评分';
    const strengths = getTextList(match.strengths);
    const weaknesses = getTextList(match.weaknesses);
    const suggestions = getTextList(match.suggestions || match.preparation_focus);

    document.getElementById('historyDetail').innerHTML = `
        <div class="summary-header">
            <span class="summary-label">历史详情</span>
            <span class="summary-date">${formatDate(record.created_at)}</span>
        </div>
        <h2>${escapeHtml(record.title || '面试准备')}</h2>
        <p class="summary-meta">${escapeHtml(record.job_target || '')}</p>
        <div class="summary-metrics">
            <div>
                <span>岗位匹配度</span>
                <strong>${escapeHtml(formatHistoryMetric(match.match_score, '%'))}</strong>
            </div>
            <div>
                <span>回答评分</span>
                <strong>${escapeHtml(score)}</strong>
            </div>
        </div>
        <div class="history-detail-grid">
            <section class="summary-section summary-section-wide">
                <h3>匹配度分析</h3>
                <p>${escapeHtml(match.summary || '暂无匹配度摘要。')}</p>
            </section>
            <section class="summary-section">
                <h3>核心优势</h3>
                <div class="tag-row">${strengths.map(item => `<span>${escapeHtml(item)}</span>`).join('') || '<span>暂无</span>'}</div>
            </section>
            <section class="summary-section">
                <h3>待提升点</h3>
                <ul>${weaknesses.map(item => `<li>${escapeHtml(item)}</li>`).join('') || '<li>暂无</li>'}</ul>
            </section>
            <section class="summary-section summary-section-wide">
                <h3>准备建议</h3>
                <ul>${suggestions.map(item => `<li>${escapeHtml(item)}</li>`).join('') || '<li>暂无准备建议。</li>'}</ul>
            </section>
            <section class="summary-section summary-section-wide">
                <h3>面试题记录</h3>
                <div class="history-question-list">
                    ${questions.map((item, index) => `
                        <div>
                            <strong>Q${index + 1}. ${escapeHtml(item.question || item)}</strong>
                            <span>${escapeHtml(item.focus_point || '')}</span>
                        </div>
                    `).join('') || '<p>暂无题目。</p>'}
                </div>
            </section>
            <section class="summary-section">
                <h3>用户回答</h3>
                <p>${escapeHtml(record.user_answer || '暂无回答。')}</p>
            </section>
            <section class="ai-advice">
                <strong>回答反馈</strong>
                <p>${renderAnswerEvalText(answerEval)}</p>
            </section>
        </div>
    `;
}

function renderAnswerEvalText(answerEval) {
    if (!answerEval || Object.keys(answerEval).length === 0) return '暂无 AI 反馈。';
    const pieces = [];
    if (Array.isArray(answerEval.diagnosis)) pieces.push(`诊断：${answerEval.diagnosis.join('；')}`);
    if (Array.isArray(answerEval.optimization_suggestions)) pieces.push(`建议：${answerEval.optimization_suggestions.join('；')}`);
    if (answerEval.optimized_answer) pieces.push(`优化回答：${answerEval.optimized_answer}`);
    return escapeHtml(pieces.join('\n') || '暂无 AI 反馈。');
}

function renderEmptyHistoryDetail(message) {
    document.getElementById('historyDetail').innerHTML = `<div class="history-detail-empty">${escapeHtml(message)}</div>`;
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 120000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
        return await fetch(url, { ...options, signal: controller.signal });
    } catch (error) {
        if (error.name === 'AbortError') {
            throw new Error('请求超时，请检查网络后重试。');
        }
        throw error;
    } finally {
        clearTimeout(timer);
    }
}

async function readJsonResponse(response, fallback) {
    const text = await response.text();
    if (!text) return {};
    try {
        return JSON.parse(text);
    } catch (error) {
        throw new Error(fallback || '服务器返回格式异常，请稍后重试。');
    }
}

function showJobStatus(message, type = 'info') {
    const box = document.getElementById('jobRecommendStatus');
    if (!box) return;
    const cls = type === 'error' ? 'job-status-error' : type === 'success' ? 'job-status-success' : 'job-status-info';
    box.className = `job-status ${cls}`;
    box.textContent = message;
    box.classList.remove('hidden');
}

function refreshJobsResumeHint() {
    const hint = document.getElementById('jobsResumeHint');
    if (!hint) return;
    const resume = getResumePayload();
    if (resume) {
        hint.textContent = `已检测到简历材料（约 ${resume.length} 字），可直接搜索。`;
        hint.classList.add('is-ready');
    } else {
        hint.textContent = '当前尚未检测到简历材料，请先在「开始新面试」页面上传 PDF 或手动粘贴个人背景。';
        hint.classList.remove('is-ready');
    }
}

async function resolveResumeForJobs() {
    const existing = getResumePayload();
    if (existing) return existing;

    const fileInput = document.getElementById('resume_pdf');
    const file = fileInput?.files?.[0];
    if (!file) return '';

    showJobStatus('检测到 PDF 文件，正在自动解析简历...', 'info');
    const formData = new FormData();
    formData.append('file', file);
    const response = await fetchWithTimeout(apiUrl('/api/upload_pdf'), {
        method: 'POST',
        body: formData,
        credentials: 'include',
    }, 60000);
    const data = await readJsonResponse(response, 'PDF 解析失败');
    if (!response.ok) throw new Error(parseApiError(data, 'PDF 解析失败'));
    if (!data.resume_text?.trim()) throw new Error('PDF 解析结果为空，请改用手动粘贴简历。');
    parsedResumeText = data.resume_text.trim();
    setResumeUploadState('success', file.name);
    refreshJobsResumeHint();
    return getResumePayload();
}

function renderJobRecommend(data) {
    const profile = data.capability_profile || {};
    document.getElementById('capabilityProfile').innerHTML = `
        <h3>能力画像</h3>
        <p>${escapeHtml(profile.summary || '')}</p>
        <p><strong>核心技能：</strong>${escapeHtml((profile.core_skills || []).join('、'))}</p>
        <p><strong>经历亮点：</strong>${escapeHtml((profile.experience_highlights || []).join('；'))}</p>
        <p><strong>搜索关键词：</strong>${escapeHtml((data.search_keywords || []).join('、'))}</p>
    `;

    const jobsHtml = (data.jobs || []).map((job, i) => `
        <article class="job-card">
            <div class="job-card-head">
                <h3>${i + 1}. ${escapeHtml(job.job_title)}</h3>
                <span class="job-company">${escapeHtml(job.company_name || '见来源链接')}</span>
            </div>
            <p class="job-score"><strong>匹配度</strong> ${escapeHtml(String(job.match_score ?? '--'))}%</p>
            <p>${escapeHtml(job.recommendation_reason || '')}</p>
            <div class="job-tags">
                ${(job.match_points || []).map(point => `<span>${escapeHtml(point)}</span>`).join('')}
            </div>
            ${(job.gaps || []).length ? `<p class="job-gaps"><strong>待确认：</strong>${escapeHtml(job.gaps.join('；'))}</p>` : ''}
            <a class="text-link" href="${escapeHtml(job.source_url)}" target="_blank" rel="noopener noreferrer">查看来源链接 ↗</a>
        </article>
    `).join('');
    document.getElementById('recommendedJobsList').innerHTML = jobsHtml || '<div class="empty-card">暂无推荐岗位</div>';
    document.getElementById('jobRecommendResult')?.classList.remove('hidden');
}

async function recommendJobs(clickedBtn) {
    const btn = clickedBtn || document.getElementById('recommendJobsBtn');
    if (!btn) return;

    let resume = '';
    try {
        resume = await resolveResumeForJobs();
    } catch (error) {
        console.error(error);
        showJobStatus(error.message || 'PDF 解析失败，请改用手动粘贴。', 'error');
        return;
    }

    if (!resume) {
        showJobStatus('请先在「开始新面试」页面上传 PDF 或填写个人背景。', 'error');
        return;
    }

    document.getElementById('recommendJobsBtnText')?.classList.add('hidden');
    document.getElementById('recommendJobsLoading')?.classList.remove('hidden');
    btn.disabled = true;
    document.getElementById('jobRecommendResult')?.classList.add('hidden');
    showJobStatus('正在提取能力画像并搜索国内招聘网站，约需 20-60 秒...', 'info');

    try {
        const response = await fetchWithTimeout(apiUrl('/api/recommend_jobs'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'include',
            body: JSON.stringify({ resume_text: resume }),
        }, 120000);
        const data = await readJsonResponse(response, '岗位推荐返回异常，请稍后重试。');
        if (!response.ok) throw new Error(parseApiError(data, '岗位推荐失败'));
        if (!data.success) throw new Error(data.error || '岗位推荐失败');

        renderJobRecommend(data);
        showJobStatus('已成功推荐 3 个匹配岗位。', 'success');
        document.getElementById('jobRecommendResult')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (error) {
        console.error(error);
        showJobStatus(error.message || '岗位推荐失败，请稍后重试。', 'error');
    } finally {
        document.getElementById('recommendJobsBtnText')?.classList.remove('hidden');
        document.getElementById('recommendJobsLoading')?.classList.add('hidden');
        btn.disabled = false;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    showMaterialView();
    loadRecentPracticeRecords();
    refreshJobsResumeHint();
    document.getElementById('userAnswer')?.addEventListener('input', updateAnswerStats);
    document.getElementById('recommendJobsBtn')?.addEventListener('click', (e) => {
        e.preventDefault();
        recommendJobs(e.currentTarget);
    });
    document.getElementById('resume_text')?.addEventListener('input', refreshJobsResumeHint);
});
