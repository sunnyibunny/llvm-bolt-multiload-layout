# 系统优化项目一

本项目基于 LLVM BOLT 23.1.6，面向 SQLite 的代码布局优化。方案结合多负载 profile、函数入口填充和跨位置函数交换，通过固定任务清单选择执行版本。已验证的范围扫描、聚合和混合任务使用优化版，点查和更新使用基线。

## 文件结构

- `code/llvm-bolt-layout-optimization.patch`：BOLT 源码补丁。
- `docker/llvm-bolt-docker/`：Docker 工程，包含 BOLT、SQLite 负载、数据库和测试脚本。
- `design/`：设计文档 Markdown、配套图片及 PDF。
- `EXPERIMENTS.md`：各阶段实验与性能复测命令。
- `LICENSE-LLVM.txt`：LLVM 许可文本。

## Docker 快速使用

在 Linux x86-64 环境中进入 Docker 工程。构建需要访问 `ubuntu:24.04` 基础镜像。

```sh
cd docker/llvm-bolt-docker
docker build -t bolt-layout-project:23.1.6 .
docker run --rm bolt-layout-project:23.1.6
```

默认烟雾测试检查程序选择、回退和输出一致性。固定清单适用于镜像中已核验的只读输入。

## 从源码构建 BOLT

在 LLVM `llvmorg-23.1.6` 源码根目录应用补丁。需要 CMake、Ninja 和支持 LLVM 构建的 C++ 工具链。

```sh
git apply /path/to/code/llvm-bolt-layout-optimization.patch
cmake -S llvm -B build -G Ninja -DLLVM_ENABLE_PROJECTS=bolt -DLLVM_TARGETS_TO_BUILD=X86 -DCMAKE_BUILD_TYPE=Release
cmake --build build --target llvm-bolt
```

## 性能复现

性能测量在具备 `perf`、`taskset` 和硬件计数器权限的 Linux 环境中执行。完整命令和各阶段对照见 [实验复现指南](EXPERIMENTS.md)，原始记录位于 Docker 工程的 `measurements/`。实验方法、收益与保护边界见 [设计文档](design/多负载布局优化设计文档.md) 和 [PDF](design/布局设计文档.pdf)。
