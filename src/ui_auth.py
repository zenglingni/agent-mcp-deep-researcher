"""手机号登录适配层（变更 20270101-ui-zh-cn-auth）。

职责边界：
    - 只做「UI ↔ 托管认证服务」的适配与会话状态维护（方案 A：凭证仅存 `st.session_state`）；
    - **不构成** `/research` 的服务端鉴权（technical-proposal.md §12 C-03 未立项）；
    - 不写日志、不打印手机号全量、验证码与 token（design.md §8）。

配置（全部懒读，缺失即降级，保证老环境照常启动）：
    AUTH_ISSUER / AUTH_APP_ID —— 任一缺失则 `configured()` 为 False，UI 不出现登录入口；
    AUTH_SESSION_TTL_MIN     —— 本地会话有效期（分钟），默认 120。

【已验证】端点与请求体形状核对自官方文档 supabase.com/docs/guides/auth/phone-login（2026-12-16 版）：
    `POST {issuer}/auth/v1/otp`    body `{"phone": "+8613800000000"}`，头 `apikey`
    `POST {issuer}/auth/v1/verify` body `{"type": "sms", "phone": "...", "token": "123456"}`
    成功响应只含 `access_token / token_type / expires_in / refresh_token`，**不含 user 对象**。
【未验证】大陆 +86 号码能否真正收到短信取决于所选 SMS 供应商（Twilio/Vonage/MessageBird/TextLocal），
    未在真实项目实测；联通性结论登记在 test-plan.md「未验证」区。
"""

import os
import re
import time

import requests
import streamlit as st

# 会话状态键：登录相关键统一以 auth_ 前缀，`reports` / `current_report_id` /
# `next_report_id` / `draft_topic` 四个既有键的语义不受影响（design.md §6）。
_STATE_DEFAULTS = {
    "auth_user": None,
    "auth_token": None,
    "auth_pending_topic": "",
    "auth_error": None,
    "auth_panel_open": False,
    "auth_code_sent_at": 0.0,
    # 最近一次认证请求的 `error_code`（变更 20270101-auth-error-mapping，Q-3 裁决）：
    # 只用于排障与用例断言，**不得**被任何 UI 元素读取，也不写日志。
    "auth_last_error_code": "",
}

_PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
_CODE_PATTERN = re.compile(r"^\d{6}$")

# 默认国家码：本期只放行中国大陆手机号（ui-spec.md §4.3），国际号码属后续扩展
DEFAULT_COUNTRY_CODE = "86"

# 验证码重发冷却（ui-spec.md §4.3：同一手机号 60 秒一次）
CODE_COOLDOWN_SECONDS = 60

# 认证接口超时（秒）：登录是交互路径，不能让 UI 无限等待
REQUEST_TIMEOUT_SECONDS = 10

# 服务端错误 → 中文文案（ui-spec.md §4.5）。键在 UI 侧也是唯一引用入口，避免散落字面量。
ERROR_TEXT = {
    "phone_invalid": "请输入 11 位手机号",
    "code_invalid": "请输入 6 位验证码",
    "terms_required": "请先阅读并同意用户协议与隐私政策",
    "code_wrong": "验证码错误或已过期，请重新获取",
    "too_frequent": "操作过于频繁，请 1 分钟后再试",
    "blocked": "该手机号暂时无法登录，请联系管理员",
    "network": "网络异常，请检查连接后重试",
    "unavailable": "登录服务暂时不可用，请稍后重试",
    "expired": "登录已过期，请重新登录",
    # 20270101-auth-error-mapping 新增：按上游 `error_code` 细分出的三类文案。
    # 措辞按 Q-2「保守口径」定稿：不披露短信通道、供应商、域名等内部信息。
    "sms_unavailable": "验证码发送失败，请联系管理员",
    "account_blocked": "该手机号无法登录，请联系管理员",
    "phone_malformed": "手机号格式不正确，请检查后重试",
}

# 上游 `error_code` → 文案键（变更 20270101-auth-error-mapping）。
# 只做静态查表：未收录的码一律回落到状态码逻辑，保证上游新增错误码时行为退化为现状。
_VERIFY_ERROR_CODES = {
    "otp_expired": "code_wrong",
    "signup_disabled": "account_blocked",
    "user_not_found": "account_blocked",
    "phone_not_confirmed": "account_blocked",
    "validation_failed": "phone_malformed",
    "invalid_phone": "phone_malformed",
    "over_request_rate_limit": "too_frequent",
    "over_sms_send_rate_limit": "too_frequent",
}

_OTP_ERROR_CODES = {
    "sms_send_failed": "sms_unavailable",
    "phone_provider_disabled": "sms_unavailable",
    "sms_provider_disabled": "sms_unavailable",
    "validation_failed": "phone_malformed",
    "invalid_phone": "phone_malformed",
    "over_request_rate_limit": "too_frequent",
    "over_sms_send_rate_limit": "too_frequent",
}


def _issuer() -> str:
    """认证服务基址；末尾斜杠会破坏拼接，故去掉。"""
    return os.environ.get("AUTH_ISSUER", "").strip().rstrip("/")


def _app_id() -> str:
    """应用标识（托管认证服务的 anon/public key）。

    它不是用户密钥，会被放进 `apikey` 请求头随前端请求一起发出；
    但仍从环境变量读取，不写死在代码里，便于按环境切换项目。
    """
    return os.environ.get("AUTH_APP_ID", "").strip()


def session_ttl_minutes() -> int:
    """本地会话有效期（分钟）。非法值回退默认值，不让配置错误阻断 UI。"""
    raw = os.environ.get("AUTH_SESSION_TTL_MIN", "").strip()
    if not raw:
        return 120
    try:
        return max(1, int(raw))
    except ValueError:
        return 120


def configured() -> bool:
    """是否已具备登录能力：两个必填配置都齐才启用，否则整体降级。"""
    return bool(_issuer() and _app_id())


def ensure_state() -> None:
    """补齐登录相关会话键（幂等，不改已存在的值）。"""
    for key, default in _STATE_DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = default


def mask_phone(phone: str) -> str:
    """手机号脱敏：`138****0000`。非中国大陆手机号一律回占位符，绝不回显原值。

    真实链路（2027-01-01）：Supabase `verify` 返回的 `user.phone` 是 E.164
    （`+8618588272091`），故先剥离默认国家码再按 11 位规则脱敏；
    若剥离后仍不是合法 CN 手机号（如 `+12025550123`），只回 `***`，防止把境外号码错显。
    """
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == len(DEFAULT_COUNTRY_CODE) + 11 and digits.startswith(DEFAULT_COUNTRY_CODE):
        digits = digits[len(DEFAULT_COUNTRY_CODE):]
    if not valid_phone(digits):
        return "***"
    return f"{digits[:3]}****{digits[-4:]}"


def valid_phone(phone: str) -> bool:
    """是否为合法中国大陆手机号（11 位、1 开头、次位 3-9）。

    只做**形状**校验，不查号段真实性；目的仅是拦住明显的误输入，
    真实有效性由认证服务判断（发不出短信时返回对应错误文案）。
    """
    return bool(_PHONE_PATTERN.match((phone or "").strip()))


def valid_code(code: str) -> bool:
    """是否为 6 位纯数字验证码。

    与 `valid_phone` 同理，只做形状校验，避免把空值/误粘贴内容发给上游。
    """
    return bool(_CODE_PATTERN.match((code or "").strip()))


def to_e164(phone: str) -> str:
    """本地 11 位手机号 → E.164（`+8613800000000`）。

    认证服务只接受带国家码的号码（Supabase 官方文档 phone-login），
    故调用前必须先过 `valid_phone()`；此处不再重复校验，避免出现不可达分支。
    """
    digits = re.sub(r"\D", "", phone or "")
    return f"+{DEFAULT_COUNTRY_CODE}{digits}"


def logged_in() -> bool:
    """是否处于已登录且本地会话未过期。

    过期判定依据是本机记录的 `expires_at`，不依赖服务端；服务端吊销由 401 兜底（`expire_session`）。
    """
    ensure_state()
    if not st.session_state.auth_user:
        return False
    token = st.session_state.auth_token or {}
    expires_at = token.get("expires_at")
    if expires_at and time.time() >= expires_at:
        expire_session()
        return False
    return True


def login_required() -> bool:
    """生成入口是否需要先登录：降级模式下恒 False，行为与改造前一致。"""
    return configured() and not logged_in()


def begin_login(topic: str) -> None:
    """打开登录卡片并记住被拦截的主题（登录成功后回填到表单初值）。"""
    ensure_state()
    st.session_state.auth_pending_topic = topic or ""
    st.session_state.auth_error = None
    st.session_state.auth_panel_open = True


def logout() -> None:
    """退出登录：只清 `auth_*`，不得触碰 `reports` / `current_report_id` 等既有键。"""
    ensure_state()
    for key, default in _STATE_DEFAULTS.items():
        st.session_state[key] = default


def expire_session() -> None:
    """服务端返回 401：清凭证、写过期文案、重新打开登录卡片。"""
    logout()
    st.session_state.auth_error = ERROR_TEXT["expired"]
    st.session_state.auth_panel_open = True


def mark_code_sent() -> None:
    """记录发码时刻，供 60 秒重发冷却计算。"""
    ensure_state()
    st.session_state.auth_code_sent_at = time.time()


def code_cooldown_remaining() -> int:
    """距离下次可发码还剩多少秒（0 表示可发）。"""
    ensure_state()
    sent_at = st.session_state.auth_code_sent_at or 0.0
    if not sent_at:
        return 0
    remaining = CODE_COOLDOWN_SECONDS - int(time.time() - sent_at)
    return max(0, remaining)


def _response_error_code(response) -> str:
    """取响应体里的 `error_code`；无 body / 非 JSON / 非 dict / 非字符串一律回空串。

    只读这一个字段：上游 `msg` 含供应商原文与项目信息，读它就有透出风险（design §4.3）。
    """
    try:
        payload = response.json()
    except ValueError:
        return ""
    code = payload.get("error_code") if isinstance(payload, dict) else None
    return code if isinstance(code, str) else ""


def _map_otp_error(status_code: int, error_code: str) -> str:
    """发码失败 → 中文文案；成功（`status_code < 400`）返回空串。

    错误码优先、状态码兜底：未收录的码不会抛错，最坏退化为改造前的文案。
    """
    if status_code < 400:
        return ""
    if error_code in _OTP_ERROR_CODES:
        return ERROR_TEXT[_OTP_ERROR_CODES[error_code]]
    if status_code == 429:
        return ERROR_TEXT["too_frequent"]
    return ERROR_TEXT["unavailable"]


def _map_verify_error(status_code: int, error_code: str) -> str:
    """校验失败 → 中文文案；成功返回空串。

    注意 429 的两种走法（design §4.1）：带限流错误码走「操作过于频繁」，
    不带错误码仍走改造前的「该手机号暂时无法登录」，保证既有行为不倒退。
    """
    if status_code < 400:
        return ""
    if error_code in _VERIFY_ERROR_CODES:
        return ERROR_TEXT[_VERIFY_ERROR_CODES[error_code]]
    if status_code == 429:
        return ERROR_TEXT["blocked"]
    if status_code >= 500:
        return ERROR_TEXT["unavailable"]
    if status_code in (400, 401, 403, 422):
        return ERROR_TEXT["code_wrong"]
    return ERROR_TEXT["blocked"]


def _record_error_code(response) -> str:
    """把本次请求的 `error_code` 记进会话并返回，供文案映射与排障复用。"""
    code = _response_error_code(response)
    st.session_state.auth_last_error_code = code
    return code


def _auth_post(path: str, payload: dict):
    """统一认证请求：`apikey` 头承载应用中标识（非密钥），超时受控。"""
    headers = {"apikey": _app_id(), "Content-Type": "application/json"}
    return requests.post(
        f"{_issuer()}{path}",
        json=payload,
        headers=headers,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )


def send_code(phone: str) -> str | None:
    """请求短信验证码。返回 None 表示已受理，否则返回可直接展示的中文错误。"""
    if not valid_phone(phone):
        return ERROR_TEXT["phone_invalid"]
    try:
        # 请求体形状以官方文档为准：仅 phone（勿夹带 create_user 一类未文档化字段）
        response = _auth_post("/auth/v1/otp", {"phone": to_e164(phone)})
    except requests.exceptions.RequestException:
        return ERROR_TEXT["network"]
    return _map_otp_error(response.status_code, _record_error_code(response)) or None


def verify_code(phone: str, code: str) -> str | None:
    """校验验证码并建立本地会话。返回 None 表示登录成功。"""
    if not valid_phone(phone):
        return ERROR_TEXT["phone_invalid"]
    if not valid_code(code):
        return ERROR_TEXT["code_invalid"]
    try:
        response = _auth_post("/auth/v1/verify", {"phone": to_e164(phone), "token": code, "type": "sms"})
    except requests.exceptions.RequestException:
        return ERROR_TEXT["network"]
    error = _map_verify_error(response.status_code, _record_error_code(response))
    if error:
        return error
    try:
        payload = response.json()
    except ValueError:
        return ERROR_TEXT["unavailable"]
    start_session(phone, payload)
    return None


def start_session(phone: str, payload: dict) -> None:
    """写入本地会话（方案 A：只存 `st.session_state`，刷新即退出）。

    参数：
        phone: 用户输入的 11 位手机号。仅在上游响应**没有** `user.phone` 时作为兜底来源。
        payload: `verify` 接口的响应体。按官方文档，成功时只含
            `access_token / token_type / expires_in / refresh_token`，
            **不含 `user` 对象**；真实链路下 `user` 可能为空 dict。

    写入三块内容：
        - `auth_user`：只放 id、脱敏手机号、昵称、登录方式（**不存明文手机号**）；
        - `auth_token`：访问/刷新令牌 + 本地过期时刻（`expires_at`，由 TTL 换算）；
        - 清空 `auth_error`、发码冷却计时与登录卡片开关。

    注意：`expires_at` 用本机时钟计算，不做服务端校验；服务端提前吊销时
    由 `/research` 返回 401 触发 `expire_session()` 兜底。
    """
    ensure_state()
    user = payload.get("user") or {}
    st.session_state.auth_user = {
        "id": str(user.get("id", "")),
        "phone_masked": mask_phone(user.get("phone") or phone),
        "nickname": user.get("user_metadata", {}).get("nickname", "") if isinstance(user.get("user_metadata"), dict) else "",
        "provider": "phone",
    }
    st.session_state.auth_token = {
        "access": payload.get("access_token", ""),
        "refresh": payload.get("refresh_token", ""),
        "expires_at": time.time() + session_ttl_minutes() * 60,
    }
    st.session_state.auth_error = None
    st.session_state.auth_code_sent_at = 0.0
    st.session_state.auth_panel_open = False
