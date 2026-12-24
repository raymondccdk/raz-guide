# raz-guide 架构

这个仓库分四层。页面只是最后生成出来的成品，源头在数据和脚本里。

## 数据层

- `data/books.json`，98 本 AA 级书目，一本一个对象。字段说明在 `data/schema.md`。
- `data/themes.json`，九个主题的中文名、本数和辅助信息。
- 数据只许从公开事实和官方出处来，核验口径写在 AGENT.md 里。页数逐本数据暂缺，字段留空，不许拿占位文案充数。

## 校验层

- `scripts/validate.py`，纯 Python 标准库。查本数 98、编号 AA-01 到 AA-98 连续、每本词表非空，打印词位总数和主题分布，不过就非零退出。
- `scripts/extract_books.py`，把书目数据从页面里抽回 JSON 的工具，页面和数据对不上时用它对账。
- GitHub Actions（`.github/workflows/validate.yml`），每次 push 和 PR 自动跑数据校验加隐私扫描。隐私扫描词表含家人姓名、小名、公司名和手机号正则，命中就拦下。

## 构建层

- 目标形态，`scripts/build.py` 拿 `data/` 的数据和模板生成 `index.html`，Pages 发的仍然是这一个文件。
- 当前状态，页面还在 Muse 空间里编辑后导出覆盖 `index.html`，构建脚本未落地。过渡期纪律是，空间改版导出后，先跑一遍 extract 对账，确认页面里的数据和 books.json 一致再提交。

## 发布层

- GitHub Pages 从 main 分支根目录发布，地址 https://raymondccdk.github.io/raz-guide/
- 版本号走 tag，规则在 CHANGELOG.md 里。新版流程是改数据或页面、跑校验、更新 CHANGELOG、打 tag、push、打开线上版验一遍。

## 版权边界

仓库只存书名、词汇这类事实性元数据和原创指南内容。原书正文、插图、音频不入库。配套音频视频只放搜索入口和官方站链接，不下载不转存。
