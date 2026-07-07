/**
 * auth_guard.js — index.html 최상단 <script>에 추가하세요.
 * JWT 토큰이 없거나 만료됐으면 로그인 페이지로 리디렉션합니다.
 */
(function () {
    const token = localStorage.getItem("access_token");
    if (!token) { window.location.href = "/"; return; }
    try {
        const payload = JSON.parse(atob(token.split(".")[1]));
        if (payload.exp && Date.now() / 1000 > payload.exp) {
            localStorage.removeItem("access_token");
            localStorage.removeItem("username");
            window.location.href = "/";
        }
    } catch { window.location.href = "/"; }
})();

/**
 * authFetch — 기존 fetch 대신 사용하세요.
 * Authorization 헤더를 자동으로 추가하고 401 시 로그인 페이지로 이동합니다.
 */
async function authFetch(url, options = {}) {
    const token = localStorage.getItem("access_token");
    const headers = {
        "Content-Type": "application/json",
        ...(options.headers || {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
    const res = await fetch(url, { ...options, headers });
    if (res.status === 401) {
        localStorage.removeItem("access_token");
        localStorage.removeItem("username");
        window.location.href = "/";
    }
    return res;
}