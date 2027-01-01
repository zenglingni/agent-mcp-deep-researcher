"""网页正文读取工具（MCP `LinkReader` 工具的实现后端）。

职责：
    - 用标准库 `urllib` 抓取一个 URL 的 HTML，再用 `html.parser` 剥标签取纯文本；
    - 结果截断到 10 000 字符后返回，供 LLM 作为检索素材。

为什么用标准库而不是 `requests` + `BeautifulSoup`：
    - 本模块被 `research_server` 在工具调用路径上引入，多一个第三方依赖就多一份
      版本漂移风险（`requirements.txt` 未锁版本，见 AGENTS.md §1）；标准库足够完成"取页 + 剥标签"。

已知缺陷（只记录现状，不在本次注释变更中修复）：
    - `ignore_tags` 把 `meta` 记为忽略标签，但清除条件只认同名 endtag，
      而 `<meta>` 是空元素（没有 `</meta>`），于是 `current_ignore_tag` 被永久设为 `meta`，
      `<meta charset=...>` 之后的正文全部丢弃。真实网页几乎都带 meta，故该缺陷触发率极高。
      已由 `tests/test_data.py::test_read_link_drops_all_text_after_void_meta_tag` 锁定（AGENTS.md §8-8）。
    - 无协议白名单：`file://`、内网地址都会被直接 `urlopen`，构成 SSRF / 本地文件读取面
      （工具入参由 LLM 生成）。已由 `tests/test_security.py::test_read_link_should_open_file_scheme` 锁定（AGENTS.md §8-9）。
"""

import logging

# 库模块只取 logger、不做 basicConfig：否则会篡夺宿主的日志配置
logger = logging.getLogger(__name__)


def read_link(url: str) -> str:
    """使用 urllib 读取 URL 内容并提取纯文本。

    参数：
        url: 目标地址。**不做协议/主机校验**（见模块 docstring 的已知缺陷二），原样交给 `urlopen`。

    返回：
        剥掉标签后的纯文本，最长 10 000 字符；失败时**不抛异常**，
        而是返回以 `Error reading URL:` 或 `Unexpected error:` 开头的字符串。

    异常：
        内部捕获 `URLError` 与全部其它异常并转成字符串返回。这样做的原因：
        MCP 工具层若抛出，调用它的 agent 会中断整轮采集；返回错误文本可以让模型
        看到"这一条取不到"并换源，而不是整次请求失败。

    实现注意（局部 import）：三个标准库符号写在函数体内而非模块顶层，
    避免仅 import 本模块做内省时也加载 `urllib.request`（其导入会连带 SSL 上下文初始化）。
    """
    from html.parser import HTMLParser
    from urllib.error import URLError
    from urllib.request import urlopen

    class HTMLTextExtractor(HTMLParser):
        """把 HTML 流式剥成文本片段的最小解析器。

        不使用 DOM 树：`HTMLParser` 是逐标签回调的流式解析器，对 100KB 级页面
        内存占用远低于先建树再遍历。
        """

        def __init__(self):
            """初始化三个解析状态：文本片段列表、忽略标签集合、当前忽略标签。"""
            super().__init__()
            # text 保存待拼接的文本片段；注意其中会混入换行标记 '\n'
            self.text = []
            # 需要整段丢弃内容的标签：脚本、样式、页头、元信息都不属于正文
            # （`meta` 在此处属误登记，见模块 docstring 的已知缺陷一）
            self.ignore_tags = {'script', 'style', 'head', 'meta'}
            # 当前所处的忽略标签名；None 表示不在忽略区间内，文本可以被收集
            self.current_ignore_tag = None

        def handle_starttag(self, tag, attrs):
            """遇到开始标签：若属忽略集合则进入忽略区间。"""
            if tag in self.ignore_tags:
                self.current_ignore_tag = tag

        def handle_endtag(self, tag):
            """遇到结束标签：退出忽略区间，并在块级标签处补一个换行标记。

            退出条件写成 `tag == self.current_ignore_tag`（而非"出栈"）：
            HTML 嵌套在脏页面上未必成对，只认当前登记的那一个可以避免状态错乱。
            """
            if tag == self.current_ignore_tag:
                self.current_ignore_tag = None
            # 添加换行使内容更可读
            if tag in ('p', 'br', 'div', 'section', 'article'):
                self.text.append('\n')

        def handle_data(self, data):
            """遇到文本节点：仅在非忽略区间内、且非空白时收集。"""
            if not self.current_ignore_tag:
                stripped = data.strip()
                if stripped:
                    self.text.append(stripped)

    try:
        logger.info("读取 URL：%s", url)
        with urlopen(url) as response:
            # 固定按 utf-8 解码：响应头里的 charset 未被使用，GBK 站点会出现乱码（现状，未修）
            content = response.read().decode('utf-8')

            # 解析HTML并提取纯文本
            parser = HTMLTextExtractor()
            parser.feed(content)
            # 用空格拼接（而非空串）：保留段落边界，避免相邻块文字粘成一个词
            plain_text = ' '.join(parser.text)

            return plain_text[:10000]  # 限制返回内容长度
    except URLError as e:
        # 网络层失败（DNS、连接、证书、HTTP 错误码）走这条：错误文本里含原始异常
        return f"Error reading URL: {str(e)}"
    except Exception as e:
        # 兜底：解码失败、解析器异常等意料之外的错误，同样降级为文本而不是抛出
        return f"Unexpected error: {str(e)}"
