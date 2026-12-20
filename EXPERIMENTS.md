# 实验复现指南

本指南保留各阶段实验命令。最终交付配置及适用条件以设计文档和 README 为准。


本目录包含代码补丁、可构建的 Docker 测试包和设计文档。Markdown 配套图片位于 `design/l7-design-figures/`，PDF 已内嵌图片。

## 文件结构

- `code/llvm-bolt-layout-optimization.patch` 是 LLVM BOLT 的布局计划校验与函数入口填充补丁。
- `docker/llvm-bolt-docker/` 包含 Linux x86-64 的 `llvm-bolt` 可执行文件、SQLite 测试负载和数据库、运行与验证脚本以及所需动态库。
- `design/多负载布局优化设计文档.md` 是可编辑设计文档。
- `design/布局设计文档.pdf` 是对应 PDF。`LICENSE-LLVM.txt` 保留 LLVM 项目许可文本。

## Docker 使用

进入 `docker/llvm-bolt-docker/` 后构建镜像。

```sh
docker build -t bolt-layout-project:23.1.6 .
```

镜像构建阶段会用随包提供的 BOLT 对负载生成优化版本、基线重建版本和拒绝计划版本，并核对三份只读数据库与已验证 SHA-256。容器以非特权用户运行。入口脚本运行 `smoke.sh`，验证负载选择、回退路径和输出一致性。只有登记的 range 参数与只读数据库都匹配时才选择优化 ELF，其他情况执行基线 ELF。

```sh
docker run --rm bolt-layout-project:23.1.6
```

镜像面向 Linux x86-64。测试数据和 BOLT 工具已包含在包中，镜像构建仍需要可访问的 `ubuntu:24.04` 基础镜像。

`benchmark-range.py` 用于三组 range 输入的 `cycles:u` 配对测量，每组 64 对。`benchmark-fallback.py` 对比直接运行基线 ELF 与经过启动器的调用，可用 `--seeds`、`--cases` 或 `--select` 选择输入及场景。宿主复测前先运行 `./build-launcher.sh` 编译检查器，再运行 `./prepare.sh` 重建 ELF 并记录只读输入元数据。两个脚本都需要有 `perf`、`taskset` 和硬件计数器权限的 Linux 环境，Docker 默认烟雾测试不依赖这些计数器。

## 版本基线

代码补丁与 Docker 中的 `llvm-bolt` 均基于 LLVM/BOLT 23.1.6。

## 多负载函数布局实验

在 Linux x86-64 上进入 `docker/llvm-bolt-docker`。默认 Docker 测试也会检查新选项、函数顺序变化、缺失和格式错误的 profile，以及三组 range 校验和。镜像的业务入口继续使用通过原验证的双位置计划。实验候选在保护测试中被拒绝。

```sh
chmod +x llvm-bolt baseline workload
sh check-layout.sh
sh replay-layout.sh /tmp/layout-replay
python3 measure-layout.py /tmp/layout-replay/control /tmp/layout-replay/refined /tmp/refined-results --pairs 12
python3 measure-layout.py /tmp/layout-replay/control /tmp/layout-replay/pad16 /tmp/pad-results --pairs 16
python3 search-layout.py /tmp/layout-search --pairs 6
```

使用新的输出目录。宿主需要 Python 3、taskset 和可读 cycles:u 的 perf，可用 `--perf` 指定工具。只复现混合 profile 和受约束的函数顺序可用 `search-layout.py` 的 `--generate-only`。完整搜索从开发样本调整一次权重，结果随实测噪声变化。仅开发获选者进入三输入验证，未通过则输出同一混合 profile 的无填充对照 selected。实验路径与 Docker 发布计划独立。

`measurements` 保存开发结果与两轮诊断的原始配对记录。每行依次为种子、模式、轮次、对照周期、候选周期、对照是否先执行。summary.json 的三列为配对中位数、95% 下界和上界，单位为百分比。training 中的 frozen-adaptive.fdata 用于按原参数重放。

在 LLVM 23.1.6 源码根目录应用补丁后，可按如下方式构建。

```sh
git apply /path/to/llvm-bolt-layout-optimization.patch
cmake -S llvm -B build -G Ninja -DLLVM_ENABLE_PROJECTS=bolt -DLLVM_TARGETS_TO_BUILD=X86 -DCMAKE_BUILD_TYPE=Release
cmake --build build --target llvm-bolt
```

## 五负载布局与固定任务

Docker 构建时通过 fixed.sh 生成固定任务。镜像默认烟雾测试检查 15 条任务的程序选择与输出。只有清单内的三条 range 任务使用五负载 ELF，十二条保护任务直接使用 baseline。固定清单限于已核验的只读镜像输入。已有 run-case.sh 仍用于原双位置方案。直接把新 ELF 应用于 update 时存在回退风险。

在 WSL2 的 Linux 文件系统复制一份 docker/llvm-bolt-docker 后，在副本中执行。选择空闲的 CPU 10 和同核 CPU 11，按实际环境指定 perf 路径。以下命令使用新的结果目录。

```sh
chmod +x llvm-bolt baseline
python3 five.py
python3 protect.py
python3 hot.py
cmp hotupdate22.fdata training/hotupdate22.fdata
python3 offset.py
mkdir -p fixed
cp shift2_16 fixed/
sha256sum -c measurements/stability/jobs.sha256
./llvm-bolt workload --data=profile.fdata --reorder-functions=cdsort --reorder-blocks=ext-tsp -o control
python3 stable.py direct-run baseline control shift2_16 --inputs measurements/stability/inputs.txt --pairs 32
python3 stable.py assigned-run baseline assigned --jobs measurements/stability/jobs --inputs measurements/stability/inputs.txt --pairs 32
```

measurements/stability 下的 quiet1 是低干扰复测，fresh32 是第一批新输入，final32 是冻结五负载方案直接执行，ablation 是相对旧方案和无交换对照的消融，assigned32 是镜像清单同路径复测。开发筛查使用 291011。每行 raw.jsonl 包含种子、模式、轮次和按执行顺序记录的各版本周期、墙钟纳秒、上下文切换次数。summary.json 的两行依次为周期和墙钟，各列为中位数、95% 下界、95% 上界，单位为百分比。分派前的调度成本未计入。完整实验边界见设计报告第 4.6 节。

## 跨位置函数交换复验

在 Linux 原生文件系统的 Docker 工程副本中使用 Python 3、perf 和可用的硬件计数器。镜像构建会自动回放两张顺序表并检查摘要，默认烟雾测试覆盖直接执行及固定清单。下面的性能复验在镜像外执行，按机器情况指定空闲的 CPU 编号。

```sh
sh swap-build.sh
sh swap-smoke.sh
data=measurements/exchange
sha256sum -c "$data/frozen.sha256"
./llvm-bolt workload --data=profile.fdata --reorder-functions=cdsort --reorder-blocks=ext-tsp -o control
cp swap/replay swap/bx02_26 .
python3 stable.py direct-exchange baseline replay control bx02_26 --range-controls --inputs "$data/inputs.txt" --pairs 32
python3 effect.py direct-exchange bx02_26
python3 stable.py assigned-exchange baseline assigned --exchange-jobs --jobs "$data/jobs" --inputs "$data/inputs.txt" --pairs 32 --modes point update aggregate mixed
```

`exchange.py` 复现开发阶段的枚举。在执行上述构建后进入 swap，执行 `ln -s ../training training`、`python3 ../exchange.py noswap ex` 和 `python3 ../exchange.py ex01_25 bx`。第二轮的 bx02_26 对应冻结顺序。两个阶段分别由实验人员依据开发数据筛选，未使用独立复验记录重新排名。

`measurements/exchange` 保存两轮筛查 exscreen、bxscreen 和复测 exdev、bxdev，独立复验 swap-final 及同路径复测 swap-assigned。输入可用 swap-inputs.py 另行生成。gate.py 仅从冻结记录重建任务清单，运行 `python3 gate.py measurements/exchange` 后可再次核对 frozen.sha256。三条 range 任务要求相对原基线周期中位数至少减少 3%，相对混合对照和无交换对照各至少减少 0.5%，三个周期区间和对原基线的墙钟区间上界均低于零。保护任务直接使用基线。此清单只适用于随包固定输入，不替换通用启动器。
## 按负载类型复验保护门槛

`--multi-workload-layout` 是补丁中的相邻交换选项。跨位置搜索由 exchange.py 在离线阶段完成。BOLT 23.1.6 通过原有的 `--reorder-functions=user` 和 `--function-order=bx02_26.order` 回放结果。切换为 noswap.order 可做无交换对照。源码入口见 bolt/lib/Passes/ReorderFunctions.cpp 的 assignFunctionOrder 和 computeCacheDirectedLayout 调用处。

第 4.8 节的清单要求每种保护负载在三份输入上的周期和墙钟区间上界全部 ≤ +0.5%。在前一节的 Linux 环境中运行以下命令，镜像烟雾测试也会核验新清单和输出。

```sh
data=measurements/exchange
python3 gate.py "$data" --guarded
sha256sum -c "$data/guarded.sha256"
python3 stable.py guard-repeat baseline assigned --exchange-jobs --guarded --jobs "$data/guarded.jobs" --inputs "$data/inputs.txt" --pairs 64 --modes point update aggregate mixed
```

本次记录保存在 measurements/exchange/guard64。计时覆盖选定程序启动到退出。guarded.jobs 只覆盖随包的三个固定输入。

## BOLT 内置跨位置交换

在 Docker 工程中执行 `sh swap-build.sh` 后进入 swap 目录。以下命令从 CDSort 顺序出发直接应用两对函数名，省略 `--cross-position-swaps` 即得到无交换对照。

```sh
./llvm-bolt workload --data=hotupdate22.fdata --reorder-functions=cdsort \
    --reorder-blocks=ext-tsp '--pad-funcs-before=^getPageNormal/1$:16' \
    --cross-position-swaps=getCellInfo/1=pthreadMutexLeave/1,sqlite3BtreeNext.isra.0/1=pthreadMutexEnter/1 \
    --generate-function-order=native.order -o native
```

参数按顺序执行，缺失、歧义或相同端点会取消整组交换。该选项与用户顺序文件和相邻交换互斥。exchange.py 在离线阶段选择热点、枚举候选并调用上述内置选项。镜像在构建时核对顺序及非法计划，运行时对固定清单中的 range、aggregate、mixed 使用 swap/native，对 point、update 使用 baseline。

回到 Docker 工程目录，在 Linux 原生文件系统中运行以下复测。每两轮随机选择正序或逆序起步，第二轮颠倒执行顺序。原始记录在 measurements/exchange/native128。

```sh
data=measurements/exchange
python3 stable.py native-repeat baseline assigned --exchange-jobs --guarded --native --balanced \
    --jobs "$data/guarded.jobs" --inputs "$data/inputs.txt" --pairs 128 --modes point update
```

## 回退入口与 A/A 对照

在构建 swap/native 后，于 Linux 原生文件系统中的 Docker 工程副本执行。以直接运行 baseline 为对照，点查和更新额外测量固定清单选中的同一 baseline 和通过 run-case.sh 回退的调用。聚合和混合测量固定清单选中的 swap/native。所有比较使用同一组输入、迭代次数和统计门槛。

```sh
data=measurements/exchange
python3 stable.py entry-repeat baseline assigned entry --entry --exchange-jobs --guarded --native --balanced \
    --jobs "$data/guarded.jobs" --inputs "$data/inputs.txt" --pairs 64 --modes point update aggregate mixed
```

复测原始记录见 measurements/exchange/entry64-complete。固定清单比较从选定程序启动计时。通用入口从 run-case.sh 启动计时，包含运行时回退。

## 筛选适用于五类负载的单一 ELF

`joint-select.py` 从 stable.py 的开发记录筛选布局。它同时检查范围扫描的收益、相对无交换版的独立收益，以及四类保护负载的周期和墙钟上界。更新的开发筛选还要求周期中位数不高于原基线。无布局通过时返回 baseline。该脚本用于离线筛选。

第一轮用第 4.11 节的七个布局筛查。第二轮用此前的 hot.py 生成混合文件，再执行 `sh joint-round2.sh` 生成三对同配置程序。第二轮可用 `python3 joint-select.py measurements/exchange/joint-dev2 --matched --minimum-pairs 24` 重算选择结果。

启动诊断在已构建 swap/native 的 Linux 工程副本中进行。为复现短负载，运行下面的命令。使用 `--long-diagnostic 4 --pairs 16` 另测四倍迭代数的长负载。

```sh
data=measurements/exchange
python3 stable.py dispatch-repeat baseline assigned dispatcher entry --entry \
    --exchange-jobs --guarded --native --balanced --jobs "$data/guarded.jobs" \
    --inputs "$data/inputs.txt" --pairs 32 --modes point update
```

记录位于 measurements/exchange 下的 joint-dev、joint-dev2、dispatch32 和 dispatch-long。

## 保护热点的交换实验

在 Linux 工程副本中先按前文生成 hotupdate22.fdata 和 joint-build 下的 plain22、swap22。运行下列命令，开发输入为已有训练外开发数据库 843011。输入清单使用 stable.py 的五列格式。

```sh
python3 protect-groups.py > group-selected.txt
ln -s baseline aa-baseline
python3 stable.py protected-dev baseline aa-baseline joint-build/plain22 joint-build/swap22 \
    $(cat group-selected.txt) --inputs /path/to/dev.txt --balanced --pairs 24 --diagnostic-events
python3 batch-effects.py protected-dev > protected-dev/batches.json
```

候选顺序、实际地址变化记录、原始样本及批次统计见 measurements/exchange/protected-dev24。函数组阶段通过 BOLT 的用户顺序接口生成布局。
