/**
 * AI 面试助手 - 主应用逻辑
 */

let currentQuestions = [];
let currentQuestionIndex = null;
let currentPlanContext = {
    job_description: '',
    resume_text: '',
    questions_detail: [],
    record_id: null,
};

function parseApiError(data, fallback) {
    const detail = data?.detail;
    if (typeof detail === 'string') return detail;
    if (Array.isArray(detail)) return detail.map(d => d.msg || d).join('；');
    return data?.error || data?.message || fallback;
}

function switchTab(tabName, clickedBtn) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    if (clickedBtn) clickedBtn.classList.add('active');
    const tabId = 'tab' + tabName.charAt(0).toUpperCase() + tabName.slice(1);
    document.getElementById(tabId).classList.add('active');
    if (tabName === 'history') loadHistory();
}

async function uploadResumePdf(clickedBtn) {
    const fileInput = document.getElementById('resume_pdf');
    const file = fileInput.files[0];
    if (!file) {
        alert('请先选择 PDF 文件。');
        return;
    }

    document.getElementById('uploadBtnText').classList.add('hidden');
    document.getElementById('uploadLoading').classList.remove('hidden');
    const btn = clickedBtn || event.target.closest('button');
    btn.disabled = true;

    try {
        const formData = new FormData();
        formData.append('file', file);
        const response = await fetch('/api/upload_pdf', { method: 'POST', body: formData, credentials: 'same-origin' });
        const data = await response.json();
        if (!response.ok) throw new Error(parseApiError(data, 'PDF 解析失败'));
        document.getElementById('resume_text').value = data.resume_text;
        alert('PDF 解析成功，已填入简历文本框。');
    } catch (error) {
        console.error(error);
        alert(error.message || 'PDF 解析失败，请改用手动粘贴。');
    } finally {
        document.getElementById('uploadBtnText').classList.remove('hidden');
        document.getElementById('uploadLoading').classList.add('hidden');
        btn.disabled = false;
    }
}

async function generateInterviewPlan(clickedBtn) {
    const jobDesc = document.getElementById('job_description').value.trim();
    const resume = document.getElementById('resume_text').value.trim();

    if (!jobDesc || !resume) {
        alert('请填写完整的岗位要求和简历背景。');
        return;
    }

    document.getElementById('generateBtnText').classList.add('hidden');
    document.getElementById('generateLoading').classList.remove('hidden');
    const generateBtn = clickedBtn || event.target.closest('button');
    generateBtn.disabled = true;

    try {
        const response = await fetch('/api/generate_plan', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ job_description: jobDesc, resume_text: resume }),
        });
        const data = await response.json();

        if (!response.ok) throw new Error(parseApiError(data, '生成失败'));
        if (!data.success) throw new Error(data.error || '生成失败');

        currentPlanContext = {
            job_description: jobDesc,
            resume_text: resume,
            questions_detail: data.plan.questions_detail || [],
            record_id: data.record_id || null,
        };

        document.getElementById('resultPanel').classList.add('hidden');
        document.getElementById('planResult').classList.remove('hidden');
        document.getElementById('matchAnalysis').innerHTML = data.plan.match_analysis;

        const questionsDetail = currentPlanContext.questions_detail;
        const questionsHtml = questionsDetail.length
            ? questionsDetail.map((q, i) =>
                `<p><strong>${i + 1}.</strong> ${q.question}<br><small style="color:#666;">考察点：${q.focus_point}</small></p>`
            ).join('')
            : data.plan.predicted_questions.map((q, i) => `<p><strong>${i + 1}.</strong> ${q}</p>`).join('');
        document.getElementById('predictedQuestions').innerHTML = questionsHtml;

        currentQuestions = questionsDetail.length
            ? questionsDetail.map(q => q.question)
            : data.plan.predicted_questions;
        renderQuestionList();

        document.getElementById('step2').style.display = 'block';
        document.getElementById('step3').style.display = 'block';
        document.getElementById('feedbackResult').classList.add('hidden');

        // 默认选中第一题，避免用户未点选题目导致无法提交
        if (currentQuestions.length > 0) {
            selectQuestion(0);
        }
    } catch (error) {
        console.error('Error:', error);
        alert(error.message || '网络请求失败，请检查后端服务是否运行。');
    } finally {
        document.getElementById('generateBtnText').classList.remove('hidden');
        document.getElementById('generateLoading').classList.add('hidden');
        generateBtn.disabled = false;
    }
}

function renderQuestionList() {
    const container = document.getElementById('questionList');
    container.innerHTML = '';
    currentQuestions.forEach((q, idx) => {
        const div = document.createElement('div');
        div.className = 'question-item';
        const preview = q.length > 60 ? q.substring(0, 60) + '...' : q;
        div.innerHTML = `<strong>问题 ${idx + 1}:</strong> ${preview}`;
        div.onclick = () => selectQuestion(idx);
        container.appendChild(div);
    });
}

function selectQuestion(index) {
    currentQuestionIndex = index;
    document.querySelectorAll('.question-item').forEach((item, idx) => {
        idx === index ? item.classList.add('active') : item.classList.remove('active');
    });
    document.getElementById('currentQuestionText').innerText =
        `问题 ${index + 1}: ${currentQuestions[index]}`;
    document.getElementById('userAnswer').value = '';

    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    document.querySelector('.tab-container .tab:first-child').classList.add('active');
    document.getElementById('tabPractice').classList.add('active');

    document.getElementById('feedbackResult').classList.add('hidden');
    document.getElementById('planResult').classList.remove('hidden');
}

function showFeedbackPanel(feedback) {
    document.getElementById('resultPanel').classList.add('hidden');
    document.getElementById('planResult').classList.add('hidden');
    document.getElementById('feedbackResult').classList.remove('hidden');
    document.getElementById('scoreDisplay').innerText = `${feedback.score}/100`;
    document.getElementById('diagnosisFeedback').innerHTML = feedback.diagnosis;
    document.getElementById('suggestionFeedback').innerHTML = feedback.suggestion;
    document.getElementById('feedbackResult').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function submitAnswer(clickedBtn) {
    if (currentQuestionIndex === null) {
        alert('请先在步骤 2 中选择一道要回答的问题。');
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
    submitBtn.disabled = true;

    try {
        const response = await fetch('/api/submit_answer', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                question_index: currentQuestionIndex,
                answer,
                job_target: currentPlanContext.job_description,
                resume: currentPlanContext.resume_text,
                questions: currentPlanContext.questions_detail,
            }),
        });
        const data = await response.json();

        if (!response.ok) throw new Error(parseApiError(data, '提交失败'));
        if (!data.success) throw new Error(data.error || '提交失败');

        showFeedbackPanel(data.feedback);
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
    document.getElementById('planResult').classList.remove('hidden');
    document.getElementById('userAnswer').value = '';
}

async function loadHistory() {
    try {
        const response = await fetch('/api/get_history', { credentials: 'same-origin' });
        const data = await response.json();
        const container = document.getElementById('historyList');

        if (data.success && data.history.length > 0) {
            container.innerHTML = data.history.map(rec => `
                <div class="history-item" style="cursor:pointer;" onclick="viewHistoryDetail(${rec.id})">
                    <div>
                        <strong>${new Date(rec.time).toLocaleString()}</strong>
                        - 评分: <span style="color: #28a745; font-weight: bold;">${rec.score ?? '未评分'}</span>
                    </div>
                    <div style="color: #666; margin-top: 5px;">${rec.question_preview}</div>
                    <div style="color: #999; font-size: 0.9em; margin-top: 3px;">${rec.title || ''}</div>
                </div>
            `).join('');
        } else {
            container.innerHTML = '<p style="text-align: center; color: #6c757d;">暂无练习记录，登录并完成一次练习后会自动保存。</p>';
        }
    } catch (error) {
        console.error('加载历史记录失败:', error);
        document.getElementById('historyList').innerHTML =
            '<p style="color: #dc3545;">加载失败，请稍后重试。</p>';
    }
}

async function viewHistoryDetail(recordId) {
    try {
        const response = await fetch(`/api/history/${recordId}`, { credentials: 'same-origin' });
        const data = await response.json();
        if (!response.ok) throw new Error(parseApiError(data, '加载失败'));

        const rec = data.record;
        document.getElementById('resultPanel').classList.add('hidden');
        document.getElementById('planResult').classList.remove('hidden');

        const match = rec.match_analysis;
        document.getElementById('matchAnalysis').innerHTML = `
            <p><strong>综合匹配度：</strong>${match.match_score}%</p>
            <p>${match.summary}</p>
        `;
        document.getElementById('predictedQuestions').innerHTML = (rec.questions || [])
            .map((q, i) => `<p><strong>${i + 1}.</strong> ${q.question}</p>`).join('');

        if (rec.answer_eval) {
            showFeedbackPanel({
                score: rec.answer_eval.score,
                diagnosis: '<ul>' + rec.answer_eval.diagnosis.map(d => `<li>${d}</li>`).join('') + '</ul>',
                suggestion: `<p>${rec.answer_eval.optimized_answer || ''}</p>`,
            });
        } else {
            document.getElementById('feedbackResult').classList.add('hidden');
        }
    } catch (error) {
        alert(error.message || '加载历史详情失败');
    }
}
