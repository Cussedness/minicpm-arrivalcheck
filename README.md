# 到货对单助手

把采购清单和一批送货单照片放在本机，得到一份可入库的草稿和一份逐行带原图的复核清单。适合办公耗材等按件、包、盒交接的单次到货验收。模型只读取照片，采购数量由对单程序单独持有。

直接打开报告，点选商品编码就能在原单上定位证据。视频根据同一批真实模型输出制作，使用虚构样张。[交互报告](https://cussedness.github.io/minicpm-arrivalcheck/) · [32 秒实测回放](evidence/walkthrough.mp4) · [下载单文件离线报告](https://raw.githubusercontent.com/Cussedness/minicpm-arrivalcheck/main/docs/index.html)

## 换供应商版式以后

一张送货单可以同时印着订购数量、实送数量、箱数和数字备注。新版先让本地 MiniCPM 逐格读取列标题，再从原图取出商品编码、单位、实送数三列。实送数单独核读一次。点报告里的数字，能看到核读的那一格。如果实送列缺失、有两个不同的实送列，或普通「数量」旁边还印着「订购数量」，整张交给收货人核实。[多版式交互报告](https://cussedness.github.io/minicpm-arrivalcheck/layouts/) · [21 秒实测回放](https://cussedness.github.io/minicpm-arrivalcheck/layouts/replay.mp4)

| 在相同的 12 张照片和采购清单上 | 12 月 4 日公开版 | 按列标题核对 |
|---|---:|---:|
| 整单处理决定与预标注一致 | 6 / 12 | 12 / 12 |
| 应复核却进入草稿 | 2 张 | 0 张 |
| 可正常入草稿的 4 张单据中，正确放行 | 0 张 | 4 张 |
| 本机处理时间（各自启动新服务，排除模型装载） | 19.2 秒 | 52.8 秒 |

对照使用 12 月 4 日公开版本 `de9ddea`。旧版误放了只印订购数的 DN-8509 和数量标题缺失的 DN-8514。新版保留这两张的表头读数并交给人工核实，也能识别换序、带备注和横拍的正常单。旧版输入校验无法接收纯数字货号，因此两张数字货号单只计入新版的 14 张完整测试。在完整批次中，6 张进入草稿，8 张待复核。10 张列意明确的单据全部读对逐行字段，另外 4 张进入表头复核。14 行草稿与预标注逐行一致。[相同输入的版本对照](evidence/layouts/comparison.json) · [全部 14 张的评分](evidence/layouts/evaluation.json) · [模型原始回复](evidence/layouts/audit.json)

旧版遇到额外列会提前结束读取。新版多花的机器时间用于读取列标题和核对相关数字。在这批相同输入上，模型调用由 26 次增至 104 次。整批人工处理时间没有纳入上述计时。

另用暨南大学公开采购手册第 8 页核验了来自第三方的六列表格。人工裁出一个明细表区域后，程序自动读出六个表头，选中第 4 列「数量」，读出货号 1027151 和数量 1，单位格保持空白。这里只检验该印刷表格的字段读取。真实收货现场的准确率和人工节省时间仍待测量。[公开手册第 8 页](https://cgzx.jnu.edu.cn/_upload/article/files/91/c3/5480429a4fd2a368c9ac90998215/89ca8f8f-94a1-47e9-8e07-13aebe609353.pdf#page=8) · [第三方表格核验记录](evidence/layouts/public-table.json)

## 整张公开页面直接读取

把三份公开手册中的四页整页渲染成图片，直接交给平时使用的 `receive.py`。两次运行使用逐字节相同的图片，没有输入裁框或表格坐标。预先记录的检查项包括列名、实收列的位置、逐行字段和复核决定。上一版四页均转复核，只有一张操作说明页满足该页全部检查。新版四页全部满足各自检查。[逐页结果与原始出处](https://cussedness.github.io/minicpm-arrivalcheck/public-pages/) · [预先记录的评分标准](benchmarks/public-pages.json)

- 暨南大学的验收样表下方还印着金额和备注。程序定位出中间的商品行，读到货号 1027151、数量 1，单位留空。
- 北交联合云仓储手册的验货单只列采购数量 215 和 218。另一张入库验收单保留相同采购数，实收栏两格空白。程序在前一张报告没有可确认的实收列，在后一张读出两行货号及单位，将实际入库数量留空。
- 湖南科技大学站点发布的采购操作指南有“确认收货”按钮和订单列表。本页进入人工复核，提取的实送明细为零行。

这四页是用于开发和复测的公开示例。没有与示例配套的独立采购清单，复现程序使用一张无关的控制清单，草稿为零行。在本机报告里，可以点击识别出的表头和实收数，核对它们在整页中的位置。公开结果只收录明细字段、坐标和评分，原始 PDF 可在来源站点查看。

### 首次遇到三张新页面

把上一版程序冻结在 `bec53d7`，另选三份公开资料，先公开原始文件的校验值和逐行评分规则，再运行本机 MiniCPM。前两页一共印有 10 行明细。评分要求货号、行内单位或空白、实际数量、数量列标题都正确，标出的原图位置还必须覆盖实收格并避开订单数或单价。[评分规则的固定版本](https://github.com/Cussedness/minicpm-arrivalcheck/blob/da66f40577d7676a785c0f084cc936870be75027/benchmarks/unseen-pages.json)

| 完整页面 | 冻结版首次测试 | 修正后的同页复测 |
|---|---|---|
| 深色表头的入库验收样单，订单数和实收数逐行相同 | 读对并定位 0 / 8 行 | 8 / 8 行，逐行单位保留空白 |
| 演示文稿里拍歪的签收照片，数量旁边有单价 | 读对并定位 0 / 2 行 | 2 / 2 行，逐行货号、1 瓶和原图数量格都符合标注 |
| 供应商平台上的两张送货单，五行实收栏均为空 | 同页多单，实收数字 0 个 | 同页多单，实收数字 0 个 |

两版都将三页转入复核，入库草稿为 0 行。冻结版运行 33.9 秒，修正后运行 52.6 秒。首次测试暴露了深色表头和照片倾斜两个漏读原因，改进后同页逐行结果为 10 / 10。这些资料覆盖的版式和数量有限，真实现场的处理表现还需要配套采购清单验证。[首次实测原始评分](evidence/unseen-pages/frozen.json) · [修正后逐行读数与坐标](evidence/unseen-pages/adapted.json) · [完整说明与原始出处](https://cussedness.github.io/minicpm-arrivalcheck/public-pages/)

在同一张八行虚构验收单上，另做了两张对照图。只改八行订单数，程序仍读出原来的八个实收数；只改八行实收数，程序逐行跟随新的数值，两次都指向实收格。以第一行为例，订单数从 12 改成 16 时读出 12，实收数从 12 改成 16 时读出 16。两列的合计始终是 81。原图和两张对照图都使用无关采购清单，入库草稿为 0 行。[八行对照得分](evidence/unseen-pages/quantity-swap.json) · [36 张自制样张与四张开发样页的回归实测](evidence/unseen-pages/regression.json)

## 这批样张测到了什么

在 Windows 11、RTX 1000 Ada 笔记本显卡上，MiniCPM-OCR 1.0 完成 93 次本地识别，16 张样单共耗时 53.1 秒。4 张进入入库草稿，11 张转人工复核，1 张判为重复。草稿中的 10 行物料、单位、数量和来源与预标注完全一致。

| 在同一批 16 张自制样单上 | 处理决定与标注一致 | 应复核或去重却被放行 |
|---|---:|---:|
| 仅核对首次读出的各行数量 | 10 / 16 | 6 张 |
| 数量复读、整单核对与跨单版本检查 | 16 / 16 | 0 张 |

采购与送货单号、可见明细和异常类型也逐张对照。上述结果仅覆盖这批固定版式的原创样张。[逐单评分](evidence/evaluation.json) · [模型原始回复](evidence/audit.json) · [入库草稿](evidence/receiving.csv) · [设备与模型校验值](evidence/runtime.json)

![采购清单和送货单数量不一致的本机实测样例](evidence/review-example.png)

## 看一次交接

演示采购单 PO-4102 订了 24 卷纸胶带。送货单 DN-7302 写的是 19 卷。助手先识别明细，再把数量格单独交给模型核读。两个读数一致后，报告指出商品 T-044 少了 5 卷，并保留原单位置供收货人查看。

如果同一送货单被拍了两次，助手把可核实的相同版本指向首张。两个版本数量不同时，两张一起转入复核。照片遮挡数量时，收货人保留原图，补拍整张单据并标明两张照片的对应关系。入库草稿只包含整张核对通过的明细，后续由收货人办理实际入库。

## 看一次补拍

第 7 张原图上能读出 36 支签字笔，档案夹的数量格被遮挡。收货人补拍整页后，模型重新读出送货单号、采购单号、两行商品编码、单位及数量。程序核对原先清晰的字段，保留两张照片和各自的模型输出。点击报告里的「查看补拍图」或「查看原图」，可以在两次读取之间来回核对。

| 补拍得到的证据 | 本机处理结果 |
|---|---|
| DN-7307 的档案夹读出 15 个，与采购清单相符 | 归档遮挡原图，以补拍图为证据将两行物料写入草稿 |
| DN-7408 的档案夹读出 14 个，采购数量是 15 个 | 归档原图，补拍图转入少货复核，草稿无此单 |
| DN-7409 的签字笔从原图可读的 36 支变成 30 支 | 两张均保留在复核队列，草稿无此单 |

这三组虚构单据共有 6 张照片，MiniCPM 在本机读取 27 次，用时 12.5 秒。6 张的决定、异常类型、两种单号和可见行都与预标注一致。生成的草稿只有 DN-7307 的两行。[补拍交互报告](https://cussedness.github.io/minicpm-arrivalcheck/rescans/) · [逐张评分](evidence/rescans/evaluation.json) · [完整模型回复](evidence/rescans/audit.json) · [两行入库草稿](evidence/rescans/receiving.csv)

## 本地运行

Windows x64 演示使用 MiniCPM-OCR 1.0 的 Q8_0 权重、F16 视觉投影器和 llama.cpp b11901。首次准备约下载 1.75 GB。安装 Python 3.10 或更高版本后，在本项目目录执行以下命令。模型与运行组件保存在项目下的 `.runtime` 文件夹。

```powershell
python -m pip install -r requirements.txt
.\setup.ps1
.\run-demo.ps1
```

如果设备没有可用的 Vulkan 驱动，第二行和第三行都加 `-CPU`。演示会启动回环地址上的推理服务，处理样张，完成评测，退出时释放本次启动的模型。已经启动相同服务时会复用该服务。断网重跑需要先备齐组件。

要复现新版多版式测试，运行 `.\run-demo.ps1 -Suite layouts`。补拍案例用 `.\run-demo.ps1 -Suite rescans`。两批的公开照片均为自制虚构数据。版式样张和预标注在识别逻辑更改前已固定。[样张与预标注的固定版本](https://github.com/Cussedness/minicpm-arrivalcheck/tree/a40b59ec9a1148ad77bb25837097efad91beda3f/demo/layouts)

运行结果位于 `runs/时间戳/`。双击 `report.html`，点击单据或商品编码可查看证据。展开原始输出可看到每次模型回复与耗时。`receiving.csv` 保存可入库的明细，`audit.json` 记录所有单据的来源、识别和决策，`evaluation.json` 保存演示评测。

## 使用自己的单据

将同一批待验收照片集中到一个目录。当前整单入口适用于带完整网格的单页中文送货单，须能识别商品编码、单位和本次实送数量三列。这三列可换序，旁边可有品名、采购数、备注、批号、单价或金额等字段。已实测 3 到 6 列布局，货号支持纯数字和字母数字编码，采购 JSON 中用字符串保留前导零。单头仍要印着 DN- 开头的送货单号、PO- 开头的采购单号，每个采购行对应一种商品编码和一个整数数量。同批单据集中运行，程序在批次内检查重复和冲突。

采购清单格式见 `demo/orders.json`。下面是一张纸胶带采购单的输入。

```json
{"PO-4200":[{"sku":"T-044","name":"纸胶带","unit":"卷","qty":24}]}
```

在第一个 PowerShell 窗口运行 `.\start-model.ps1`。在第二个窗口运行下面的命令，将路径替换为你的资料目录。报告目录使用新名称，保留每次交接的原始记录。

```powershell
python receive.py --orders my-orders.json --photos my-photos --out runs/my-receipt
```

补拍时把原图、整页补拍图和同批其他单据一起放进照片目录。每组对应关系用一次 `--rescan 原图文件名 补拍文件名` 指定。在模型服务启动后，可以直接复现项目的三组虚构样例。

```powershell
python receive.py --orders demo/rescans/orders.json --photos demo/rescans/photos `
    --out runs/rescan-example --rescan 07.png 07-retake.jpg `
    --rescan short-original.png short-retake.jpg --rescan changed-original.png changed-retake.jpg
python evaluate.py runs/rescan-example --fixtures demo/rescans
```

## MiniCPM 如何影响下一步

1. 程序根据图像中的线条找到明细行，对横拍或轻微倾斜的原图尝试校正。送货单号和采购单号来自模型读取的表头。
2. 模型逐格识别表头后，程序匹配编码、单位和实送数量的列位置，把三格原图和对应标题交给模型提取一行数据。随后再取实送数量格核读。两次结果缺失或不同，触发一次增强重读。冲突数字和无可辨字迹的数量格转入复核。
3. 将视觉证据与独立采购清单核对。少货、多货、错单位、漏项、额外商品和未知采购号均有单独的处理理由。相同单号的不同图片按整单内容比对，同一采购单对应多个送货单号时提示核查分批交付。
4. 整批比对结束后生成草稿。源图 SHA-256、原始模型回复、逐行数字和触发的动作一起进入审计记录。推理和生成报告均在本机进行。

## 评测方法与适用范围

`demo/photos` 包含本项目绘制的虚构送货单，覆盖正常交接、数量与单位差异、遮挡、重复拍照、冲突版本、陌生采购号、横拍、倾斜和阴影。`demo/expected.json` 保存预先标注的结果，仅由评分脚本读取。实际识别入口接收图片和采购清单。评测逐张比较处理决定、异常类型、两种单号、可见字段以及最终入库草稿。

首批 16 张的「仅核对首次读数」从同一次真实推理取行级读数，仅和采购数量比较，用来观察单位、漏项、复拍和后续核读对结果的影响。新版 12 张的对照使用两个版本分别运行的输出。两批样张和采购清单都可下载复核。手写单、无框自由版式、跨页表及复杂的拆单收货仍需单独验证。[12 张旧版输出](evidence/layouts/previous-12/audit.json) · [同一批 12 张的新版输出](evidence/layouts/current-12/audit.json)

```powershell
python evaluate.py runs/my-demo
```

如需复现 12 张同输入对照，先运行 `python make_layout_demo.py --shared-inputs runs/shared-inputs`。在旧版 `de9ddea` 和当前版分别用 `receive.py` 处理这份清单和照片，另用当前版处理 `demo/layouts` 全集。为分别计时，两版各自启动全新的模型服务。最后运行 `python compare_layout_runs.py 旧版12张目录 新版12张目录 新版14张目录 --out runs/compare`。工具检查照片和采购清单的 SHA-256，并核实同一张照片在新版两种批次中的结果一致。

要复现早期手工裁表试验，可在模型服务启动后安装可选依赖 `pypdf`，将暨南大学公开 PDF 下载到本机，运行 `python probe_public_table.py guide.pdf --out runs/public-check.json`。

### 复现四张公开整页

要复现四张整页的测试，在 `benchmarks/public-pages.json` 中找到三份 PDF 的来源，用其中的 `file` 名称保存到同一目录。启动本地模型后运行下面的命令。脚本校验三个源文件的 SHA-256，渲染完整页面，调用正常收货入口，最后单独评分。运行目录中的 `batch/report.html` 能离线查看原页、字段位置及本机模型回复。

```powershell
python -m pip install pypdfium2==4.30.0
python probe_public_pages.py my-public-pdfs --out runs/public-pages-check
```

三张新页面的原始 PDF 及本机文件名列在 `benchmarks/unseen-pages.json`。用同一渲染器运行下面的命令，可以复现当前版，或在另一个检出目录指定首次测试的冻结版。每次使用新的输出目录，避免覆盖原始记录。

```powershell
python probe_unseen_pages.py my-new-pdfs --out runs/new-pages-current
python probe_unseen_pages.py my-new-pdfs --reader path-to-bec53d7 --out runs/new-pages-frozen
python probe_quantity_swap.py my-new-pdfs --out runs/quantity-swap
```

本项目使用无推测解码的本地服务，源码和虚构样张使用了 AI 辅助开发和制图。第三方公开表格的核验记录附原始出处与复现坐标。模型和部署方法见 [OpenBMB 模型卡](https://huggingface.co/openbmb/MiniCPM-OCR-1.0-gguf) 和 [官方部署指南](https://github.com/OpenBMB/MiniCPM-OCR/blob/main/docs/llamacpp_deploy.md)。
