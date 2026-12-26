> **维护地址已变更。** [查看新版源码和文档](https://github.com/duyuuu2159/opensource-lab/blob/main/kits/marginmap/README.zh-CN.md) · 本仓库保留原有版本与提交记录。

# MarginMap · 书后索引校对台

[English](README.md) · Python 3.10 及以上 · MIT · 零运行时依赖

给编辑和小型出版社用的离线索引工具。输入**已经分页的书稿**和自定主题词典，输出带页码范围的书后索引、可搜索的原文校样，以及一份单独的待校清单。同一个别名归属两个主题时，先保留证据，**不向任何一方误发页码**。

![校样界面：中英主题、可点击的页码和带行列号的原文](docs/proof-zh.png)

## 五分钟试用

建议在虚拟环境中，从仓库根目录运行：

```shell
python -m pip install .
marginmap examples/harbour.md examples/terms.json -o proof.html
marginmap examples/harbour.md examples/terms.json -o index.json
marginmap examples/harbour.md examples/terms.json --check index.json
marginmap examples/workshop.txt examples/workshop.json --first-page 9 -f text --lang en --strict
```

已有安装包时可离线运行 `python -m pip install --no-index 路径/marginmap-0.1.0-py3-none-any.whl`。示例随源码提供，不在 wheel 内。若命令不在 PATH 中，可以用 `python -m marginmap` 替代 `marginmap`。

双击 **proof.html**，不需要启动服务器。原创双语示例《[雾港声音档案](examples/harbour.md)》共 8 个实际页码，40 处确认命中。“岸听器”包括英文别名 *shore receiver*，页码合并为 **14–16, 21**。有两项故意留下的校对问题：

1. 第 17 页两处 *bank* 可能指“岸线”或“电池组”，都进入待校清单。第 20 页的 *battery bank* 更具体，按最长匹配归入“电池组”。
2. “水听器”参见“校准音”，但后者仅在代码中出现。可在待校列表看到引用来源；打印版不输出空词条或失效引用。

点击页码仅查看该页证据，点击“参见”跳转到相关词条。按 `/` 搜索主题、别名、页码和原文片段；按 `Esc` 清除；列表中支持方向键、Home、End。浏览器搜索是子串筛选，并非重新编索引，也不会修改词典。**打印索引**始终输出完整可排版词条，不受筛选状态影响，不带校对证据。禁用 JavaScript 时仍可查看和打印索引。

另一个[英文示例](examples/workshop.txt)用真实换页符分页、无警告。从第 9 页起算的结果：

```text
Door    9, 11
Gate    See Door
Hinge   9–10 · See also Latch
Latch   10
```

## 不打开浏览器，先定位待校页

`marginmap examples/harbour.md examples/terms.json -f text --strict` 会把可排版的两列索引写到标准输出，把两项待校提示写到标准错误。示例中，第 17 页有 2 处歧义命中暂不计入，另有 1 个词条缺少页码；退出 1 表示报告已生成但还要校对。为避免泄露文稿，提示只列页码和计数，详细上下文在 HTML 或 JSON 里。

`--check` 则只复核已有报告，保留脚本使用的 `current`（一致）和 `stale`（已过期）。它不评估是否还有待校项，不能与 `--strict` 或 `--lang` 合用。

## 书稿格式

使用 UTF-8，可带文件头 BOM。页码必须来自书稿本身，不按字数猜测。三种方式选其一：

- **显式标记**：首段非空内容之前和每页开始处，单独写一行 `<!-- page: 14 -->`。页码必须是 1 至 9 位 ASCII 数字组成的正整数，严格递增，可以跳号。
- **换页符**：使用实际字符 U+000C，默认从第 1 页开始，可设 `--first-page N`。连续换页保留中间空白页；最后一个换页符之后若只有空白，则视为结束符，不多算一页。
- **单页**：不放任何分隔符时按一页处理。

显式标记不能与换页符或 `--first-page` 混用。不处理罗马数字页码、PDF、OCR，也不从页眉推断页码。

后缀 `.md` / `.markdown` 自动启用 Markdown 过滤，可用 `--plain` 或 `--markdown` 覆盖。排除围栏代码块及同一行内成对等宽反引号包围的代码，**上下文片段也不带这些代码**。围栏用至少三个反引号或波浪号，前面至多三个空格；结束符同字符且不短于开头。围栏内的页码标记不生效，未闭合围栏会告警。不是完整的 CommonMark 解析器：标题、缩进代码、普通 HTML/注释、链接地址和其他标记仍可被检索；不支持跨行行内代码。匹配不会跨越行、被排除的片段或分页。

## 词典

```json
{
  "title": "雾港手记",
  "terms": [
    {"label": "岸听器", "aliases": ["shore receiver"], "sort": "an", "see_also": ["回声"]},
    {"label": "回声", "sort": "hui"},
    {"label": "Echo", "see": "回声"}
  ]
}
```

- **label** 为词条标题，规范化后必须唯一，默认参与匹配。**aliases** 添加字面别名，不是正则表达式。复数、译名、繁简变体由编辑明确提供，不自动翻译或分词。
- **see** 为“见”条目，名称作为主词条的另一种写法，命中归入主词条。不可再指定别名或其他引用。**see_also** 为“参见”，不转移命中。目标必须按原样写出主词条标题，未知目标、引用链、自引用均报错。
- **sort** 是手工排序键，可填写拼音。默认按规范化标题排序，不执行地区排序。标题、别名及排序键均为不带首尾空白的非空单行字符串。拒绝重复 JSON 属性及未知字段。

### 哪些算命中？

一次建立共享字面词典树，利用失败链接扫描原文。以一个码点及其后续 Unicode 标记为单位，执行 NFKD → 大小写折叠 → NFKD；同一行的连续空白按一个空格匹配。不会拆开折叠单元，例如 *Straße* 可匹配 *STRASSE*，单个 *s* 不会匹配半个 *ß*。这不是完整的字素切分或地区特有的大小写规则。

大部分汉字允许连续子串匹配。非汉字字母、数字、标记和下划线相邻时视为同一个词：*art* 不匹配 *artist*，而 *LED* 可匹配“LED灯”。标点会分词。先取最靠左的合格匹配，起点相同时取最长者，不交叠计数。歧义词整体暂扣，不退回到更短的词；即使从未出现，共用别名也会提示。工具只确认文字出现位置，是否值得收入主题索引仍需编辑判断。

## 输出与校验

| 参数 | 用途 |
| --- | --- |
| `-o 路径` | 按 .json、.html/.htm、.txt 推断格式；省略时将 JSON 写到标准输出。 |
| `-f json\|html\|text` | 明确格式。text 是无表头的两列文本，以制表符分隔。 |
| `--lang en\|zh` | 终端诊断、HTML 校样与交叉引用默认简体中文，`--lang en` 切回英文，不翻译原文。 |
| `--context N` | 每侧保留 0–240 个码点，默认 42。设为 0 仍保留实际命中文字。 |
| `--strict` | 若有校对警告，仍生成输出，随后返回 1；默认返回 0。 |
| `--check 文件.json` | 使用保存的选项只读复建。输出 current（0）或 stale（1）。不可与其他参数组合。 |
| `--force` | 允许替换现有输出，仍禁止覆盖输入文件或符号链接。上级目录必须已存在。 |

输入、用法或读写错误返回 2，诊断信息写到标准错误。先在目标目录生成临时文件，再发布。POSIX 上不覆盖模式要求文件系统支持硬链接。书稿和报告均载入内存，命中量大时 HTML/JSON 体积会增加。即便没有显示或打印，HTML 中也包含完整的校对证据。对外分享不应附带原文时，请使用 **text** 输出。

`marginmap/1` JSON 报告保存有序词条、去重页码、范围、诊断和版本指纹。SHA-256 分别覆盖去头部 BOM 并统一换行后的书稿，以及包含书名和排序键的已解析排序词典。校验比较**完整复建结果**，因此正文在命中范围以外发生变化也能被发现。这是新鲜度检查，不是作者签名。不同 Python 版本的 Unicode 数据可能导致匹配差异。

## 库调用

```python
from marginmap import build_index, render_html, render_text, verify_index

source = "<!-- page: 27 -->\n风过旧码头，听见一声 echo。"
terms = {"terms": [{"label": "回声", "aliases": ["echo"]}]}
report = build_index(source, terms, markdown=True, context=12)
hit = report["entries"][0]["hits"][0]
line = source.split("\n")[hit["line"] - 1]
assert line[hit["column"] - 1 : hit["end_column"] - 1] == hit["text"]
assert verify_index(source, terms, report)
print(render_text(report, lang="zh"))
html = render_html(report, lang="zh")
```

`line`、`column` 从 1 开始按 Unicode 码点计数，`end_column` 不含结束位置。去掉最前面的一个 BOM，CRLF/CR 统一为 LF，**只按 LF 分行**，不能直接使用会吞掉换页符的 `splitlines()`。制表符占一个码点。`before`、`after` 是可能带省略号的展示片段，不是原文坐标。

## 参与开发

安装后运行 `python -m unittest discover -s tests -v`。测试覆盖随机朴素算法对照、十个页码的全部子集、命令行失败保护、用户标记转义、资源加载和报告复建。可选浏览器检查：用对应的 `--lang` 生成 `dist/harbour-en.html` 和 `dist/harbour-zh.html`，让 Node 可以加载 `playwright-core`，将 `BROWSER_EXE` 指向 Chromium 或 Edge，再运行 `node tools/check-browser.cjs`。生成索引本身不依赖浏览器测试工具。

[MIT 授权](LICENSE)。两篇原创示例采用相同授权。
