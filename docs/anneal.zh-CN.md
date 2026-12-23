# Rustle 直接接入 Anneal 之后，还缺什么

2026-12-23 · [复现实验](../experiments/anneal/README.md) · [原始收据](../experiments/anneal/receipt.json.gz) · [Rattle 与 AnTT 调研](research.zh-CN.md)

**建议直接把 Anneal + Lean 作为 Rustle 的首个验证后端。** 对支持范围内的 Rust 标量函数，已经可以从源码出发，检查一个与实际捕获的 MIR 绑定的全称定理。Rustle 最值得先做的事，是让维护者知道某次 Cargo 构建中的哪些函数有适用的证明，哪些变化要求重证，以及哪一个具体依赖阻止了验证。

实验使用 [cargo-anneal 0.2.0-alpha.19](https://github.com/google/anneal/releases/tag/anneal-v0.2.0-alpha.19) 的官方 Linux 工具链。另行阅读了 [12 月 22 日的主干快照](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af)。下文区分已运行的实验和主干提供的工具。上游仍处于 [Stage 0](https://github.com/google/anneal/issues/32)，信任边界审计和报告完整性都在建设中。

## 直接接上，究竟证明了什么

[同一个 Rust 文件](../experiments/fits/ranges.rs)在本次配置下编入四个函数。我们只选了 `fits`，保留原实现及其他函数。规格独立写成数学加法，避免复制实现里的短路判断和减法。

```rust
pub fn fits(start: u8, count: u8, limit: u8) -> bool {
    start <= limit && count <= limit - start
}
```

[规格](../experiments/anneal/Spec.lean)要求每个合法输入都能得到预期的正常返回，所有终态都必须是该返回，且不允许发散。三个参数各自取 0 到 255，规格里的加法不会回绕。没有假设 `start ≤ limit`，因此拒绝越界起点的分支也必须证明。

| 实际操作 | 观察结果 | 可以下的结论 |
| --- | --- | --- |
| 关闭溢出检查 | 4 个基本块，Profile v1。`selected_unit_verified`，重放 3,657 个声明，公理仅 `propext`，无 `sorry`、无 taint | 该配置下 `fits` 的捕获模型对全部 16,777,216 组输入满足契约。其余三个函数未验证 |
| 仅打开溢出检查 | 5 个基本块，多出 `SubWithOverflow` 和断言。捕获成功，生成 `UnitTheoremV2`，旧规格类型为 `Specs`，要求的是 `SpecsV2` | 这次没有 Anneal 证明。需要适配 v2 并重新证明。使用 Anneal 同一版 rustc 做的独立 Rust 穷举在两种配置下都通过 |
| 关闭检查，把第二个 `<=` 改成 `<` | 仍是 v1，旧证明里的符号执行树与捕获不符 | 另外在 Rust 中可复现 `(0, 1, 1)` 错误返回 `false`。这条反例确认了实现错误 |

[证明](../experiments/anneal/Proof.lean)先用 `treeEval` 让 Lean 检查从 `Captured.program` 算出的符号执行树，随后证明两条路径的算术性质。Anneal 的 [符号执行正确性定理](https://github.com/google/anneal/blob/30f745ebcf00f95a8ec8d326aa1d91b1209aca99/theory/Anneal/MirSymExec/SymTree.lean#L3463-L3488)把路径结果提升为 MIR 行为。构造执行树的步数上限是 32，证明要求成功生成完整的树，输入范围没有因此缩小。此次实验的 28 行规格、160 行证明也说明了一个现实成本。短函数仍需要处理参数编码、算术、路径和顶层验证义务，其中不少可以复用。

这补上了[第一版 AnTT 实验](../experiments/fits/README.md)最重要的缺口。之前要相信 Rustle 自写的 MIR 到表达式翻译器。这次可在 Anneal 语义内检查符号化与捕获程序的关系。若把 Anneal 的 JSON 交给 AnTT，仍需为 AnTT 的执行语义建立对应证明，Lean 定理不会自动转移。建议保留 AnTT 作为研究对照。

**哪些环节还需要信任？** 本次配置是 x86-64 Linux、Rust 2024、`opt-level=0`、`panic=unwind`、关闭 debug assertions 和溢出检查。它并不代表 Cargo 的默认 dev 或 release 构建。收据依赖固定编译器忠实捕获、实验性 MIR 语义、Lean 内核及基础库和完整的执行环境。Linux 沙箱隔离了 Lean 处理过程，rustc 仍以调用者身份运行。[上游信任模型](https://github.com/google/anneal/blob/67c96c46aa870c93d8bb0d4df4c82c163db879af/THREAT_MODEL.md)和本次收据都没有给出“源程序到部署二进制”的正确性证明。`cargo-anneal inspect` 可检查收据，独立的语义对应审计仍需另做。

## 用真实依赖定位接入边界

[探测脚本](../experiments/anneal/probe.py)把三件事分开测量，即 Cargo 能否传入构建、Anneal 能否捕获该函数、证明能否通过复核。以下是小样本，不能据此估计整个 crates.io 的覆盖率。

| 测试 | 观察结果 |
| --- | --- |
| 同一 `zero()`，分别加入未使用的普通路径依赖、空 `build.rs`、仅设置溢出检查的 `[profile.release]` | 三个包都通过 `cargo check --offline`。三个 `--manifest-path` 请求都在 Cargo 阶段返回 `unsupported`，尚未检查证明 |
| 路径依赖改放 `[dev-dependencies]` | 快捷入口成功，所选 `zero()` 的证明通过 |
| 固定同一个 `libhelper.rlib`，分别读取 `helper::BOUND` 和调用 `helper::inside(x)` | 底层捕获器记录了依赖摘要，常量用例可捕获。运行时跨 crate 调用在基本块 0 被拒绝 |
| [byteorder 1.5.0](https://docs.rs/byteorder/1.5.0/byteorder/)，开启默认 `std` | `[profile.bench]` 足以阻止快捷入口。直接捕获 `pack_size`、`extend_sign` 成功，均为 v1。`<BigEndian as ByteOrder>::read_u16` 碰到未支持的 `TryFromSliceError` |
| [itoa 1.0.18](https://docs.rs/itoa/1.0.18/itoa/)，无可选特性 | `divmod100` 可捕获为 v2。`Buffer::new` 碰到未支持的 `MaybeUninit<u8>` |

这里有一个影响架构的接口差异。底层 `anneal-rustc-capture capture --extern` 能固定库文件。发布版 [`cargo-anneal verify` 的请求校验](https://github.com/google/anneal/blob/30f745ebcf00f95a8ec8d326aa1d91b1209aca99/trusted/cargo-anneal/src/verify.rs#L5677-L5687)没有传入这个参数，还会拒绝带 `externs` 的捕获。显式 `request.json` 可以表达一部分已知构建输入，无法单靠改 JSON 验证任意依赖图。两个发布包都没有完成函数证明。

## Rust 生态还缺什么

| 需要的能力 | 现有基础 | 仍然缺的连接 |
| --- | --- | --- |
| 知道一份证明适用于哪一次实际构建 | [Cargo 的编译器包装入口](https://doc.rust-lang.org/cargo/reference/environment-variables.html)能观察 rustc 调用。[Verus](https://verus-lang.github.io/verus/guide/cargo_verus.html)已提供选择多 crate 的增量验证 | 对普通 Rust 项目，核对真实编译和验证编译的工具链、目标、实例、特性、配置及生成文件。特别要解释 [build.rs](https://doc.rust-lang.org/cargo/reference/build-scripts.html) 产生的 cfg、环境变量和 `OUT_DIR` 输入。锁文件相同仍可能编译出不同程序 |
| 一份契约能在调用点复用 | [Rust 原生契约](https://doc.rust-lang.org/nightly/core/contracts/index.html)仍在 nightly 试验。[Definitely Proved](https://docs.rs/definitely-proved/latest/definitely_proved/)已按精确版本和校验和索引外置契约，支持 Rattle 和 Kani | 对齐调用前提、可变借用结束时的状态、写入范围、panic、终止和数学整数含义。把调用者证明依赖的契约，与被调函数的实例、证明及假设逐项对应。不同验证器的结论需要明确的语义桥梁 |
| 常用库有可维护的行为规格 | [Rust Foundation 的标准库验证报告](https://rustfoundation.org/media/how-the-rust-standard-library-verification-contest-scaled-past-manual-proof-engineering/)在 2026 年 9 月记录了两种口径。11,970 个自动生成的验证用例通过了 Kani 支持的未定义行为检查。合并自动与手写用例，有 989 个函数按显式前后置契约验证 | 让下游可直接利用 `slice`、`Result`、`TryFrom`、迭代器和初始化操作的保证。先按实际调用链补最常见的阻断点，并标明哪些结论由证明支持、哪些仍是假设 |
| 内存模型与安全抽象能组合 | Rust 在试验 [`owned` 和 `alloc_block`](https://goals.rust-lang.org/2026/contracts-ownership-assertions.html)。Anneal 有不同的 [MIR 语义档位](https://github.com/google/anneal/blob/67c96c46aa870c93d8bb0d4df4c82c163db879af/docs/semantics/PROFILE_CARD.md) | Rust [别名规则仍有未定部分](https://doc.rust-lang.org/reference/behavior-considered-undefined.html)。Anneal v1 有较强的参考模型对应结果，v2 对指针、切片等的对应范围有限。另有 Tree Borrows 和并发实验入口，不能把这些入口视为完整的内存或并发保证 |
| 失败后开发者能定位和复现问题 | [Kani 的 concrete playback](https://model-checking.github.io/kani/reference/experimental/concrete-playback.html)可以把反例变成 Rust 测试。Anneal 也有 [MIR 具体执行器](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af/tools/anneal-mir-eval) | 将同一条契约、同一构建下的失败归因到代码、模型、配置或证明。显示真实 Rust 复现实例，保留模型检查的边界和未证明项 |

Rust 官方 [Project Zero](https://goals.rust-lang.org/2026/roadmap-project-zero.html) 关注类型系统的已知健全性问题。即便类型系统完全达到这个目标，`strict` 的错误布尔值也完全符合 Rust 类型。业务性质仍需独立规格。若产品承诺延伸到机器码，还要证明后端和链接保持所需行为，或对具体产物做翻译验证。

## Rustle 做什么，哪些交给上游

Anneal 主干已有 [Rust 风格前置与后置条件、外置规格、循环提示及属性测试生成](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af/tools/anneal-spec)。它也提供 [MIR 能力扫描](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af/tools/anneal-corpus-scan)、[按函数记录证据](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af/tools/anneal-spec/obligations)、[证明脚手架](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af/tools/anneal-scaffold)和[收据差异报告](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af/tools/anneal-statement)。这些工具可直接评估复用。生成的 Lean 命题仍需审阅。多 crate 提取和多编译器版本也在[上游路线图](https://github.com/google/anneal/issues/33)里。

**建议首版围绕一个实际问题验收。修改 Cargo 配置或升级依赖后，原有证明还覆盖哪些调用？** 以下是拟议功能，仓库目前提供实验脚本。

1. **构建核对。** 记录用户关心的实际构建和 Anneal 请求。先选无外部运行时调用的叶函数，逐项比较输入并解释差异。若编译器、优化设置或宏生成物无法对齐，保留“仅验证该模型”的标签。禁止静默删除依赖、重写代码或自动关闭溢出检查来换取通过。
2. **按变化决定重证范围。** 每条记录绑定包来源和内容摘要、函数路径与泛型实例、实际特性和目标、rustc 版本及选项、捕获摘要、规格、语义版本、假设与依赖证明。改动任一输入就重新判定适用性，无法确认影响范围时重验。以 `fits` 的两种配置、严格比较变体和 `byteorder` 的两个入口作为回归用例。
3. **跨 crate 组合。** 先在两个小库中试验。被调函数证明 `P → Q`，调用者逐个证明调用点满足 `P`，并验证调用、返回、可修改内存和异常行为的约定一致。最终组合规则必须经过内核复核。缺少规则时显示阻塞的调用边，若显式假设契约则单列为条件结论。依赖的收据本身不能替代这一步。
4. **减少重复证明。** 优先抽取本例的字节编解码、比较与有界减法引理，再把同一数学规格接到 v2 的执行和终止义务上。后续用只读切片读取一个 `u16` 作为验收点，验证长度前提、字节序、返回值和失败行为。把通用 MIR 和标准库支持尽量贡献给 Anneal，Rustle 保留跨构建的复现实例和适用性检查。

以本次试验为例，维护者应该能从一份报告读到以下区别。

| 对象 | 可以报告的状态 | 维护者接下来要处理的事 |
| --- | --- | --- |
| `fits`，关闭检查，匹配本次独立编译 | 所选函数的 MIR 契约已证明 | 审查规格和假设，核对是否对应交付构建 |
| `fits`，开启检查 | 已捕获，当前证明不适用 | 将规格和证明接到 v2，保留原溢出语义 |
| 改成严格比较的 `fits` | 有已复现的反例 | 修正等号边界 |
| `caller::delegate` | 捕获受阻 | 处理 `helper::inside` 调用边，保留未验证标记 |
| `byteorder::pack_size` | 已捕获，未请求证明 | 明确返回字节数的数学规格，再证明它满足规格 |
