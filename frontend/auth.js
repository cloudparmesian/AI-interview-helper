/**
 * AI 面试助手 - 用户认证逻辑
 * 负责：登录、注册表单处理与状态管理
 */

// ========================
// 注册 - 表单验证与提交
// ========================
async function handleRegister(event) {
    event.preventDefault();

    const username = document.getElementById('username').value.trim();
    const email    = document.getElementById('email').value.trim();
    const password = document.getElementById('password').value;
    const confirm  = document.getElementById('confirm_password').value;
    const alertBox = document.getElementById('alertBox');

    // 清空之前的提示
    alertBox.innerHTML = '';

    // 前端校验
    if (!username || !email || !password || !confirm) {
        showAlert('请填写所有字段。', 'error');
        return;
    }

    if (password.length < 6) {
        showAlert('密码长度不能少于 6 位。', 'error');
        return;
    }

    if (password !== confirm) {
        showAlert('两次输入的密码不一致。', 'error');
        return;
    }

    // 提交到后端
    try {
        const response = await fetch('/api/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, email, password })
        });
        const data = await response.json();

        if (data.success) {
            showAlert('注册成功！正在跳转到登录页...', 'success');
            setTimeout(() => { window.location.href = '/login'; }, 1500);
        } else {
            showAlert(data.error || '注册失败，请稍后重试。', 'error');
        }
    } catch (error) {
        console.error('注册请求失败:', error);
        showAlert('网络请求失败，请检查后端服务。', 'error');
    }
}

// ========================
// 登录 - 表单验证与提交
// ========================
async function handleLogin(event) {
    event.preventDefault();

    const username = document.getElementById('username').value.trim();
    const password = document.getElementById('password').value;
    const alertBox = document.getElementById('alertBox');

    alertBox.innerHTML = '';

    if (!username || !password) {
        showAlert('请输入用户名和密码。', 'error');
        return;
    }

    try {
        const response = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username, password })
        });
        const data = await response.json();

        if (data.success) {
            showAlert('登录成功！正在跳转...', 'success');
            setTimeout(() => { window.location.href = '/'; }, 1000);
        } else {
            showAlert(data.error || '登录失败，请检查用户名或密码。', 'error');
        }
    } catch (error) {
        console.error('登录请求失败:', error);
        showAlert('网络请求失败，请检查后端服务。', 'error');
    }
}

// ========================
// 登出
// ========================
async function handleLogout() {
    try {
        await fetch('/api/logout', { method: 'POST' });
    } catch (e) {
        // 即使请求失败也跳转
    }
    window.location.href = '/login';
}

// ========================
// 工具：显示提示信息
// ========================
function showAlert(message, type) {
    const alertBox = document.getElementById('alertBox');
    if (!alertBox) return;
    const cssClass = type === 'error' ? 'alert-error' : 'alert-success';
    alertBox.innerHTML = `<div class="alert ${cssClass}">${message}</div>`;
}

// ========================
// 页面加载时检查登录状态
// ========================
document.addEventListener('DOMContentLoaded', function () {
    // 在主应用页面时，检查用户是否已登录
    const navUserInfo = document.getElementById('navUserInfo');
    if (navUserInfo) {
        fetch('/api/check_auth')
            .then(r => r.json())
            .then(data => {
                if (data.logged_in) {
                    navUserInfo.innerHTML = `
                        <span>欢迎，${data.username}</span>
                        <a href="#" onclick="handleLogout()">退出登录</a>
                    `;
                } else {
                    navUserInfo.innerHTML = `
                        <a href="/login">登录</a>
                        <a href="/register">注册</a>
                    `;
                }
            })
            .catch(() => {});
    }
});