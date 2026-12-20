# 系统优化项目一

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
