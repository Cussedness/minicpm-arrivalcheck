# 到货对单助手

把采购清单和一批送货单照片放在本机，得到一份可入库的草稿和一份逐行带原图的复核清单。适合办公耗材等按件、包、盒交接的单次到货验收。模型只读取照片，采购数量由对单程序单独持有。

直接打开报告，点选商品编码就能在原单上定位证据。视频根据同一批真实模型输出制作，使用虚构样张。[交互报告](https://cussedness.github.io/minicpm-arrivalcheck/) · [32 秒实测回放](evidence/walkthrough.mp4) · [下载单文件离线报告](https://raw.githubusercontent.com/Cussedness/minicpm-arrivalcheck/main/docs/index.html)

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

运行结果位于 `runs/时间戳/`。双击 `report.html`，点击单据或商品编码可查看证据。展开原始输出可看到每次模型回复与耗时。`receiving.csv` 保存可入库的明细，`audit.json` 记录所有单据的来源、识别和决策，`evaluation.json` 保存演示评测。

## 使用自己的单据

将同一批待验收照片集中到一个目录。当前识别范围是带网格的四列中文送货单，从左至右为商品编码、品名、单位、实送数量。表头印有 DN- 开头的送货单号、PO- 开头的采购单号。每张单一页，每个采购行对应一种商品编码和一个整数数量。仅输入本批完整单据，重新开一批会重新判断重复关系。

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
2. 每次只给模型一行原图和列标题，让它提取商品编码、单位和实送数。随后另取数量格交给模型核读。两次结果缺失或不同，触发一次增强图像重读。冲突数字和无可辨字迹的数量格转入复核。
3. 将视觉证据与独立采购清单核对。少货、多货、错单位、漏项、额外商品和未知采购号均有单独的处理理由。相同单号的不同图片按整单内容比对，同一采购单对应多个送货单号时提示核查分批交付。
4. 整批比对结束后生成草稿。源图 SHA-256、原始模型回复、逐行数字和触发的动作一起进入审计记录。推理和生成报告均在本机进行。

## 评测方法与适用范围

`demo/photos` 包含本项目绘制的虚构送货单，覆盖正常交接、数量与单位差异、遮挡、重复拍照、冲突版本、陌生采购号、横拍、倾斜和阴影。`demo/expected.json` 保存预先标注的结果，仅由评分脚本读取。实际识别入口接收图片和采购清单。评测逐张比较处理决定、异常类型、两种单号、可见字段以及最终入库草稿。

对照方法使用同一次真实推理得到的首次行级读数，仅对已读行核对采购数量。该对照忽略单位、漏项、复拍和后续核读，用于观察整套核对流程的作用。测试数据来自固定格式的人工样张。手写单、无框自由版式、跨页表及复杂的拆单收货需要单独验证。

```powershell
python evaluate.py runs/my-demo
```

模型和部署说明见 [OpenBMB 模型卡](https://huggingface.co/openbmb/MiniCPM-OCR-1.0-gguf) 和 [官方部署指南](https://github.com/OpenBMB/MiniCPM-OCR/blob/main/docs/llamacpp_deploy.md)。本项目使用无推测解码的本地服务。源码与样张使用了 AI 辅助开发和制图，作品包不含模型权重、真实企业数据或参赛联系方式。
