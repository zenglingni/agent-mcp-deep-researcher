r"""容器编排集成检查（真实 Docker，默认不执行）。

运行方式：
    .venv/bin/python -m pytest -q -m integration --no-cov tests/test_container_compose.py

前置条件（不满足直接 fail，**不用 skip**——skip 会让退出码变绿，重演"门禁看起来存在、实际是空"）：
    1. Docker daemon 可用
    2. 三个镜像已构建：docker compose build
    3. 本用例使用的宿主端口空闲（默认 8000/8080/8501，可用环境变量覆盖）

================================================================================
为什么要单独做「容器层」测试：容器里的 127.0.0.1 不是宿主机的 127.0.0.1
================================================================================

Docker 用 Linux 的 namespace + cgroups 给进程造了一个"假装的独立机器"，不是虚拟机：

    维度        虚拟机                 容器
    隔离手段    硬件虚拟化 + 完整内核   namespace + cgroups（共享宿主内核）
    启动耗时    数十秒                  毫秒~秒级
    里面跑什么  整个操作系统            通常一个进程（本项目只有 uvicorn）

每个容器拥有独立的 **network namespace**，即独立的网卡、独立的 loopback、独立的端口空间：

    宿主机 127.0.0.1  ≠  research-server 容器的 127.0.0.1  ≠  client-server 容器的 127.0.0.1

三者完全不通。服务端 bind(host, port) 的 host 决定"哪些网卡上的连接会被接受"：

    绑定 127.0.0.1   只有本 namespace 内的进程连得上（容器自己的 lo）
    绑定 0.0.0.0     所有网卡（lo + eth0），即通配"监听我所有接口"
    绑定 172.18.0.x  只有指向该 IP 的连接

本轮真实缺陷（2026-12-31，T22）就是踩在这里：

    research_server.py 的 FastMCP(...) 未传 host，默认绑 127.0.0.1
    → 日志显示 "Uvicorn running on http://127.0.0.1:8000"
    → client-server 执行 s.connect(('research-server', 8000))，
      DNS 解析到容器 eth0 的 172.18.0.2，内核发现该地址无监听 → 回 RST
    → ConnectionRefusedError [Errno 111]

修复：host=os.environ.get("MCP_HOST", "127.0.0.1")，compose 为 research-server 注入
MCP_HOST=0.0.0.0。默认值仍是 127.0.0.1，保持本机行为与最小暴露面——0.0.0.0 意味着
同网络内任何容器都能连，不能无脑写死。

端口映射 -p 8000:8000 做的事是"宿主 8000 收到的包 DNAT 到容器 eth0:8000"，
因此容器内必须监听 0.0.0.0（或至少 eth0），宿主才访问得到。

================================================================================
测试分层：三层各自能抓到不同问题，缺一层就会漏
================================================================================

    第 1 层 镜像层（静态，不需要起服务）
        - 依赖是否齐全        → 本轮 posthog 缺失即在此层暴露
        - 密钥是否进了镜像层  → /app 出现 .env 即 P0 级密钥泄漏
    第 2 层 容器层（服务能否起来并对外服务）
        - 容器是否假活        → ps 显示 Up 但日志可能是重启后的假象，必须查日志与 HTTP
        - 监听地址是否正确    → 绑定 127.0.0.1 只有容器自己能连
    第 3 层 链路层（跨容器通信，最关键）
        - 容器间 DNS / TCP    → 本轮 ConnectionRefusedError 只有这层能抓到

本用例覆盖第 2、3 层与镜像层的关键两项；第 1 层的完整构建校验由 T22 手工验证承担
（单次全量构建约 26 分钟，不适合放进测试）。

================================================================================
设计约束（与 AGENTS.md §4 一致）
================================================================================

    - pytestmark = integration：默认被 pytest.ini 的 -m "not integration" 排除，
      不影响离线门禁与覆盖率统计
    - 使用独立 compose project（doc-test），不干扰开发者手工启动的容器
    - 端口走环境变量，本机端口被占用时无需改仓库
    - 健康检查用轮询而非固定 sleep，避免 flaky 也避免拖慢
    - 断言全部基于可观察的外部行为（日志文本、HTTP 状态码、socket 连通），
      不依赖容器内部实现细节
"""

import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest
import requests

pytestmark = pytest.mark.integration

# 独立 project name：与开发者手工 docker compose up 启动的容器隔离，互不影响
COMPOSE_PROJECT = "doc-test"

REPO_ROOT = Path(__file__).resolve().parent.parent

# 宿主端口：默认值取自 docker-compose.yml，可用环境变量覆盖以避开本机端口占用
MCP_HOST_PORT = os.environ.get("MCP_HOST_PORT", "8000")
CLIENT_HOST_PORT = os.environ.get("CLIENT_HOST_PORT", "8080")
UI_HOST_PORT = os.environ.get("UI_HOST_PORT", "8501")

# pytest 运行时容器内应监听的地址：修复前为 127.0.0.1，容器间必然不通
EXPECTED_BIND_HOST = "0.0.0.0"

# 容器启动到可服务通常 < 30s，留足余量；超时视为启动失败而非跳过
HEALTH_TIMEOUT_SECONDS = 120

# MCP SSE 是长连接端点，只验证端口接受连接，不等待流结束
MCP_PROBE_TIMEOUT_SECONDS = 5


def _compose(*args: str, timeout: int = 180) -> subprocess.CompletedProcess:
    """在仓库根目录执行 docker compose 命令，统一注入端口覆盖变量。"""
    env = {
        **os.environ,
        "MCP_HOST_PORT": MCP_HOST_PORT,
        "CLIENT_HOST_PORT": CLIENT_HOST_PORT,
        "UI_HOST_PORT": UI_HOST_PORT,
    }
    return subprocess.run(
        ["docker", "compose", "-p", COMPOSE_PROJECT, *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _service_logs(service: str, tail: str = "200") -> str:
    """取服务日志，合并 stdout 与 stderr。

    这里用 `compose ps -q` 拿容器 ID 再走 `docker logs`，而不是 compose logs：
    后者在非 TTY 的子进程环境里实测会返回空串（同一命令在终端里正常），
    而 docker logs 的行为在两种环境下稳定一致。
    """
    listed = _compose("ps", "-q", service)
    container_id = (listed.stdout or "").strip()
    if not container_id:
        return (
            f"[无法获取 {service} 的容器 ID] "
            f"ps_rc={listed.returncode} ps_err={(listed.stderr or '').strip()[:300]}"
        )
    result = subprocess.run(
        ["docker", "logs", "--tail", tail, container_id],
        capture_output=True,
        text=True,
        timeout=60,
    )
    text = (result.stdout or "") + (result.stderr or "")
    if not text.strip():
        # 便于定位环境差异：把命令本身与返回码一并带出，避免只看到空串无从判断
        inspected = subprocess.run(
            ["docker", "inspect", "--format", "{{.State.Status}}", container_id],
            capture_output=True,
            text=True,
            timeout=60,
        )
        text = (
            f"[docker logs 返回空] cid={container_id[:12]} rc={result.returncode} "
            f"state={(inspected.stdout or '').strip()} "
            f"inspect_err={(inspected.stderr or '').strip()[:200]}"
        )
    return text


def _fail_if_prerequisites_missing() -> None:
    """前置条件缺失时直接 fail，绝不 skip。"""
    if shutil.which("docker") is None:
        pytest.fail("未找到 docker 命令，无法执行容器集成检查")

    version = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Version}}"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if version.returncode != 0:
        pytest.fail(
            "Docker daemon 不可用，请先启动 Docker Desktop；"
            f"错误输出：{(version.stderr or version.stdout).strip()[:300]}"
        )

    # 镜像缺失时明确提示构建命令，而不是让 up 阶段抛出难读的错误
    images = subprocess.run(
        ["docker", "images", "--format", "{{.Repository}}"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    missing = [
        name
        for name in (
            "agent-mcp-deep-researcher-research-server",
            "agent-mcp-deep-researcher-client-server",
            "agent-mcp-deep-researcher-streamlit",
        )
        if name not in images.stdout
    ]
    if missing:
        pytest.fail(
            "缺少镜像：" + ", ".join(missing) + "；请先执行 docker compose build"
        )

    # 端口占用会表现为 up 阶段 bind 失败，提前判定并给出可操作的解法
    for port in (MCP_HOST_PORT, CLIENT_HOST_PORT, UI_HOST_PORT):
        probe = socket.socket()
        probe.settimeout(1)
        try:
            in_use = probe.connect_ex(("127.0.0.1", int(port))) == 0
        except OSError:
            in_use = False
        finally:
            probe.close()
        if in_use:
            pytest.fail(
                f"宿主端口 {port} 已被占用；请先释放，或设置环境变量 "
                f"MCP_HOST_PORT / CLIENT_HOST_PORT / UI_HOST_PORT 改用其他端口"
            )


def _mcp_listening() -> bool:
    """MCP 端口是否已在容器内 LISTEN（读 /proc/net/tcp{,6} 的内核真值）。

    不能用"宿主端口能否 connect"判断就绪：端口可能被上一次运行残留的容器占着，
    会立刻返回成功，掩盖新容器尚未启动的事实（实测踩过：第 2 个用例读到空监听表，
    第 6 个链路用例却通过，正是这个竞态）。
    """
    script = (
        "rows = []\n"
        "for path in ('/proc/net/tcp', '/proc/net/tcp6'):\n"
        "    try:\n"
        "        rows.extend(open(path).read().splitlines()[1:])\n"
        "    except OSError:\n"
        "        pass\n"
        "hit = False\n"
        "for row in rows:\n"
        "    cols = row.split()\n"
        "    if len(cols) > 3 and cols[3] == '0A' and cols[1].endswith(':1F40'):\n"
        "        hit = True\n"
        "print('YES' if hit else 'NO')\n"
    )
    result = _compose("exec", "-T", "research-server", "python", "-c", script, timeout=60)
    return "YES" in (result.stdout or "")


def _wait_until_ready() -> None:
    """轮询到三个服务全部就绪为止；超时即 fail 并附带容器日志。

    就绪判据全部取自服务自身状态：
        - client-server / streamlit：HTTP 200
        - research-server：容器内 /proc 出现 8000 的 LISTEN 项
    client-server（FastAPI）通常 2~3s 就绪，而 research-server 需加载
    docling/torch/browser_use，约 15~25s 才 bind 端口。
    """
    api_url = f"http://127.0.0.1:{CLIENT_HOST_PORT}/openapi.json"
    ui_url = f"http://127.0.0.1:{UI_HOST_PORT}/"
    deadline = time.time() + HEALTH_TIMEOUT_SECONDS
    last_error = ""
    api_ready = ui_ready = mcp_ready = False
    while time.time() < deadline:
        try:
            api_ready = requests.get(api_url, timeout=3).status_code == 200
        except requests.RequestException as exc:
            last_error = str(exc)
        try:
            ui_ready = requests.get(ui_url, timeout=3).status_code == 200
        except requests.RequestException as exc:
            last_error = str(exc)
        mcp_ready = _mcp_listening()
        if api_ready and mcp_ready and ui_ready:
            return
        time.sleep(2)

    logs = _service_logs("research-server")
    pytest.fail(
        f"容器未在 {HEALTH_TIMEOUT_SECONDS}s 内全部就绪"
        f"（api={api_ready}, mcp={mcp_ready}, ui={ui_ready}）；"
        f"最后错误：{last_error}\n--- research-server logs ---\n{logs[-3000:]}"
    )


@pytest.fixture(scope="module")
def stack():
    """拉起完整容器栈，用例结束后无条件回收。"""
    # 先清理上一次运行可能残留的同名 project 容器：残留会占住宿主端口，
    # 使就绪探测误判成功（实测导致"监听表为空"与"链路通过"自相矛盾）。
    # 放在前置检查之前，避免残留容器让端口占用检查产生假失败。
    _compose("down", "-v", timeout=120)

    _fail_if_prerequisites_missing()

    up = _compose("up", "-d", timeout=300)
    if up.returncode != 0:
        pytest.fail(f"docker compose up 失败：{(up.stderr or up.stdout)[-2000:]}")

    try:
        _wait_until_ready()
        yield
    finally:
        _compose("down", "-v", timeout=180)


def test_three_services_running(stack):
    """三个服务都应为 Up；Exited 说明容器起来了但进程崩溃（假活）。"""
    result = _compose("ps", "-a", "--format", "json")
    assert result.returncode == 0, result.stderr

    # compose ps 的 json 格式为逐行一个 JSON 对象，兼容数组式输出
    raw = result.stdout.strip()
    services: dict[str, str] = {}
    if raw.startswith("["):
        for item in json.loads(raw):
            services[item.get("Service", "")] = item.get("State", "")
    else:
        for line in raw.splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            services[item.get("Service", "")] = item.get("State", "")

    for name in ("research-server", "client-server", "streamlit"):
        assert name in services, f"服务 {name} 未出现在 compose ps 输出中：{services}"
        assert services[name] == "running", (
            f"服务 {name} 状态异常：{services[name]}，"
            f"日志：{_service_logs(name, tail='50')[-1500:]}"
        )


def test_research_server_binds_all_interfaces(stack):
    """MCP 服务必须在 0.0.0.0:8000 上 LISTEN。

    绑定 127.0.0.1 时容器内只有自己能访问，其他容器与宿主端口映射都会被内核拒绝。
    这是本轮真实缺陷（ConnectionRefusedError）的直接判据。

    判定方式取容器内 /proc/net/tcp 的 LISTEN 行（内核真值），而不是匹配启动日志：
    日志驱动在不同环境（pytest 子进程 / 容器日志配置）下行为不一致，实测出现过
    `docker logs` 返回空串但服务实际正常的情况，用它做断言会产生假失败。

    /proc/net/tcp 的 local_address 形如 `00000000:1F40`：
        00000000 = 0.0.0.0（通配所有网卡）   0100007F = 127.0.0.1   1F40 = 8000
    IPv4 与 IPv6 必须都查：某些运行时会退化成 IPv6 双栈 socket（`::`，全零），
    此时只读 /proc/net/tcp 会看不到监听项，产生假失败。
    """
    script = (
        "rows = []\n"
        "for path in ('/proc/net/tcp', '/proc/net/tcp6'):\n"
        "    try:\n"
        "        rows.extend(open(path).read().splitlines()[1:])\n"
        "    except OSError:\n"
        "        pass\n"
        "listen = []\n"
        "for row in rows:\n"
        "    cols = row.split()\n"
        "    if len(cols) > 3 and cols[3] == '0A':\n"
        "        listen.append(cols[1])\n"
        "print('LISTEN=' + ','.join(listen))\n"
    )
    result = _compose("exec", "-T", "research-server", "python", "-c", script)
    output = (result.stdout or "") + (result.stderr or "")
    assert result.returncode == 0, f"读取 /proc/net/tcp 失败：{output.strip()[:500]}"

    port_hex = f"{8000:04X}"
    ipv4_wildcard = f"00000000:{port_hex}"
    ipv6_wildcard = f"{'0' * 32}:{port_hex}"
    wildcard_hit = ipv4_wildcard in output or ipv6_wildcard in output
    assert wildcard_hit, (
        f"research-server 未在通配地址监听 8000（期望 {ipv4_wildcard} 或 {ipv6_wildcard}）；"
        f"若仅出现 0100007F:{port_hex} 说明 MCP_HOST 未生效、只绑了 loopback，"
        f"容器间链路必然失败。实际 LISTEN 行：{output.strip()[:500]}"
    )


def test_client_server_openapi_reachable(stack):
    """API 服务对外可用（OpenAPI 文档是稳定探针）。"""
    response = requests.get(
        f"http://127.0.0.1:{CLIENT_HOST_PORT}/openapi.json", timeout=10
    )
    assert response.status_code == 200, f"实际状态码 {response.status_code}"


def test_streamlit_root_reachable(stack):
    """UI 服务对外可用。"""
    response = requests.get(f"http://127.0.0.1:{UI_HOST_PORT}/", timeout=15)
    assert response.status_code == 200, f"实际状态码 {response.status_code}"


def test_mcp_port_accepts_connection_from_host(stack):
    """宿主端口映射可达（MCP SSE 是长连接端点，只验证能建立连接）。"""
    with socket.socket() as sock:
        sock.settimeout(MCP_PROBE_TIMEOUT_SECONDS)
        result = sock.connect_ex(("127.0.0.1", int(MCP_HOST_PORT)))
    assert result == 0, (
        f"宿主 127.0.0.1:{MCP_HOST_PORT} 无法建立 TCP 连接（errno={result}）；"
        "常见原因是容器内绑定 127.0.0.1 导致 DNAT 目标无监听"
    )


def test_container_to_container_link(stack):
    """跨容器链路：client-server 通过服务名访问 research-server:8000。

    这是本用例的核心断言，也是唯一能抓到"服务只监听 loopback"的检查点：
    仅测宿主端口或仅看容器 Up 都会漏判。
    """
    script = (
        "import socket\n"
        "s = socket.socket(); s.settimeout(5)\n"
        "s.connect(('research-server', 8000))\n"
        "print('connect OK')\n"
    )
    result = _compose("exec", "-T", "client-server", "python", "-c", script)
    assert "connect OK" in result.stdout, (
        f"容器间链路失败，退出码 {result.returncode}；"
        f"stdout={result.stdout.strip()!r} stderr={result.stderr.strip()!r}"
    )


def test_image_does_not_contain_dotenv(stack):
    """镜像内不得包含 .env：密钥只能经 env_file 注入，不能烧进镜像层。"""
    result = _compose("exec", "-T", "research-server", "sh", "-c", "ls -a /app")
    assert result.returncode == 0, result.stderr
    assert ".env" not in result.stdout.split(), (
        f"镜像 /app 中发现 .env，属密钥泄漏（P0）；实际文件列表：{result.stdout}"
    )


def test_posthog_importable_in_image(stack):
    """vendored browser_use 依赖的 posthog 必须可导入。

    该包曾是隐式依赖：本地靠 browser-use/deepeval 传递安装，容器内缺失导致启动即
    ModuleNotFoundError。此处锁定 requirements.txt 的显式声明不回退。
    """
    result = _compose(
        "exec", "-T", "research-server", "python", "-c", "import posthog; print('ok')"
    )
    assert result.returncode == 0 and "ok" in result.stdout, (
        "容器内无法导入 posthog，需确认 requirements.txt 已显式声明该依赖；"
        f"stderr={result.stderr.strip()!r}"
    )


def test_browser_server_url_injected(stack):
    """容器内应通过服务名访问 MCP，而非 localhost（environment 优先级高于 env_file）。"""
    result = _compose(
        "exec", "-T", "client-server", "sh", "-c", "echo $BROWSER_SERVER_URL"
    )
    url = result.stdout.strip()
    assert "research-server:8000" in url, (
        f"BROWSER_SERVER_URL 未指向服务名，实际为 {url!r}；"
        "容器内用 localhost 会指向 client-server 自身"
    )
