# Rustle 技术调研与建议

2026-12-23 · 研究提案 · [AnTT 实验](../experiments/fits/README.md) · [Anneal 直接接入与生态缺口](anneal.zh-CN.md)

## 1. 先把要证明的事分开

建议让 Rustle 成为 **Cargo 项目可以按函数启用的验证编译器**。开发者保留普通 `.rs` 和现有构建方式，另写契约。Rustle 从指定构建的 rustc 中读取类型化中层中间表示（MIR），为契约生成可复核的证明。首个实验使用 AnTT。根据后续[直接接入结果](anneal.zh-CN.md)，建议首版工程实现复用 Anneal 和 Lean 4，保留 AnTT 作对照。

“编译通过”可以对应三个强度不同的主张。

| 主张 | 必须给出的证据 | Rustle 当前状态 |
| --- | --- | --- |
| 这个数学模型符合契约 | 对模型所有合法输入的定理 | 已完成 `u8` 区间判断的实验，包含自动提取和错误实现的反例 |
| 指定 Rust 函数的 MIR 符合契约 | 绑定实际函数与构建配置，证明提取后各次变换保持行为，明确对 rustc 的信任 | [Anneal 实验](../experiments/anneal/README.md)已覆盖关闭溢出检查时的 `fits`，仍须信任固定工具链的捕获和语义 |
| 发出的机器码符合契约 | 证明代码生成、链接和执行模型之间的行为关系，或逐个验证产物 | 独立的长期课题。当前没有对 rustc 或 LLVM 的正确性证明 |

优先解决第二行。把同一份算法在证明助手里手写一遍很容易漏掉编译器实际选择的溢出、析构或错误路径。即便两个版本都通过样例，也需要说明两者为什么等价。

## 2. Rattle 提供了哪些部件

下面按 [Rattle 的固定版本 `3237c149`](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) 分析。上游标为研究预览，已声明不维护，且披露了已知的可靠性问题。

| 部件 | 实际职责 | Rustle 可以借鉴的地方 |
| --- | --- | --- |
| [Rattle 语言和前端](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md) | 解析语言、类型与借用检查、把函数降到 Rattle MIR。函数可以声明 `requires`、`ensures` 和终止等要求 | 保留 rustc 的解析、宏展开、名称解析、类型和借用检查。另行表达函数行为 |
| [程序逻辑与语义](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/logic/semantics/README.md) | 为 MIR 的值、字节、内存、调用、故障与并发定义含义。编译器利用借用分析等信息生成证明，剩余义务交给策略或手写证明 | 把执行结果与规格写成可审查的定义。让证明检查器检查生成物，逐步减少对生成器的信任 |
| [AnTT](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md) | 基于笛卡尔立方类型论的依赖类型证明助手。把规格和证明细化为核心项，内核检查这些项的类型。可由 Rust 调用 | 先用命令行和可读的 `.antt` 文件，复用 `grind`、`omega` 与内核。待接口稳定后再评估嵌入 |
| [已验证后端](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/refinement/README.md) | 对满足条件的整程序，证明模型中可执行文件的行为能对应到其 MIR 行为。目标是 x86-64 Linux | 参考其行为对应定理。要复用这个后端，Rustle 仍需证明到 Rattle MIR 的翻译满足前提 |

**证明从哪里开始？** Rattle 的[整程序声明](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/logic/guarantees/README.md)以它自己的 MIR 为对象。源码到 MIR 的转换、契约解读、机器模型、检查和构建过程都有受信部分。外部函数的契约会成为公理，含外部代码的程序没有同样的机器码定理。资源耗尽、信号和公平调度也会影响声明的含义。具体限制见[威胁模型](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md)。

**直接交给 Rattle 编译可行吗？** 它的 [Rust 方言](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/dialect/README.md)能读取部分 `.rs`，随后将其展开成 Rattle。该方言溢出会 panic，panic 会终止进程。`.rs` 文件中不能直接写 Rattle 契约，部分 edition、宏和标准库行为也有差异。即使两个编译器都接受同一源码，也不能将这里的证明直接贴到 Cargo 生成的程序上。

**内核可以信到哪一步？** [`antt-core`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/core-checker.md)可脱离前端重检证明项。两个内核共享部分输入处理代码。上游称慢内核部分规则经过 Charon、Aeneas 和 Lean 验证，但[该证明未公开](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/kernel/proved.md)，覆盖范围也有限。需要检查展开后的定理、依赖和公理，并使用新缓存。即使列出的公理为空，仍需信任启用的原生扩展和相应实现。

## 3. Rust 已经做了什么，还缺什么

[Rust 的借用检查器](https://rustc-dev-guide.rust-lang.org/borrow-check.html)在 MIR 上检查初始化、移动和借用冲突等规则。在编译器、平台和底层 `unsafe` 抽象健全的前提下，安全 Rust 提供内存安全保障。内存安全允许程序返回错误的布尔值，也允许 panic 或无限循环。

以 `fn fits(start: u8, count: u8, limit: u8) -> bool` 为例，Rust 类型可以表达参数的位宽。开发者还能用新类型、枚举和常量泛型编码一部分约束。但这个签名没有规定返回值必须等于数学上的 `start + count ≤ limit`，也没有排除中间计算溢出。要在不改变运行时 API 的前提下表达这些关系，可以在验证层让命题依赖具体参数和返回值。这样可以先获得依赖类型在规格层的好处，无需改变 Rust 的类型推断和 ABI。

| 要回答的问题 | 可复用的 Rust 能力 | 还需要补的部分 |
| --- | --- | --- |
| 实际编译了哪个函数 | [类型化 MIR](https://rustc-dev-guide.rust-lang.org/mir/index.html)、类型布局、目标参数、Cargo 配置 | 固定工具链、MIR 阶段、泛型实例和构建输入。将证据绑定到同一个函数体与配置 |
| 调用者必须满足什么，返回后保证什么 | nightly 的 [`core::contracts`](https://doc.rust-lang.org/nightly/core/contracts/index.html) 有前后置条件，[`-Zcontract-checks`](https://doc.rust-lang.org/nightly/unstable-book/compiler-flags/contract-checks.html) 可插入运行时检查 | 稳定的契约表达方式、调用点前提、旧值、循环不变式、效果和对所有输入成立的静态证明 |
| 加法、切片、错误路径怎么解释 | rustc 已区分算术、溢出检测、分支、断言与清理边。[Rust Reference](https://doc.rust-lang.org/reference/behavior-not-considered-unsafe.html#integer-overflow) 说明整数溢出的边界 | 对支持的 MIR 子集定义位宽、符号、转换、panic、回绕、终止和未定义行为。每条边都要有含义 |
| 引用与底层内存能否安全组合 | 类型和借用信息、[Miri](https://github.com/rust-lang/miri)、[MiniRust](https://github.com/minirust/minirust)。Rust 项目还在研究[所有权断言](https://goals.rust-lang.org/2026/contracts-ownership-assertions.html) | 可变借用结束时的状态、别名、指针来源、内部可变性与析构语义。[Reference](https://doc.rust-lang.org/reference/behavior-considered-undefined.html) 仍明确保留了未定的别名规则 |
| 交付时如何复核 | Cargo 可协调构建，外部工具已能保存验证结果 | 对准确命题、适用配置、依赖及假设进行复核。若声称覆盖二进制，还要补后端行为保持证明 |

**有契约语法也会出错。** [实验](../experiments/fits/contract.rs)给一个把 `<=` 写成 `<` 的函数加上正确的 nightly 后置条件。打开和关闭契约检查都能编译。用 `(0, 1, 1)` 调用时，关闭检查返回 `false`，开启检查则触发 `failed ensures check`。Rustle 要在构建过程中检查这个条件对所有输入都成立。本例的输入域很小，还可以用穷举独立核对。

## 4. 与现有项目的关系

已实际接入 [Google Anneal](https://github.com/google/anneal/tree/67c96c46aa870c93d8bb0d4df4c82c163db879af)。它已经把 rustc MIR、Lean 语义、规格、证明和带构建信息的验证记录接起来了。[该版本的 alpha 指南](https://github.com/google/anneal/blob/67c96c46aa870c93d8bb0d4df4c82c163db879af/docs/alpha.md)限定了默认标量子集和平台。其 [MIR 数据结构](https://github.com/google/anneal/blob/67c96c46aa870c93d8bb0d4df4c82c163db879af/trusted/mir-ir/src/lib.rs) 与[提取入口](https://github.com/google/anneal/blob/67c96c46aa870c93d8bb0d4df4c82c163db879af/trusted/rustc-capture/src/capture/driver.rs)可供检查捕获边界。我们已用官方发布版对同一个 Rust 函数完成全称证明。

**后续工程问题在于证明的适用范围。** 同一份 Rust 源码改变溢出配置，Anneal 所需的规格类型都可能变化。详见[实测、依赖边界和建议](anneal.zh-CN.md)。单独复用捕获格式不会将 Lean 定理转移给 AnTT。

| 路线 | 适合做什么 | 对 Rustle 的启发 |
| --- | --- | --- |
| [Verus](https://verus-lang.github.io/verus/guide/verus-guarantees.html)、[Creusot](https://github.com/creusot-rs/creusot)、[Flux](https://github.com/flux-rs/flux) | 分别侧重带证明代码的 Rust、Why3 验证条件、精化类型 | 比较契约易读性、自动化和循环证明。保留显式列出假设的能力 |
| [Kani](https://model-checking.github.io/kani/)、[Miri](https://github.com/rust-lang/miri) | 位精确模型检查和具体执行中的未定义行为检测 | 用 Kani 寻找反例，记录循环展开等边界。用 Miri 做差分测试，区分实际执行与全称证明 |
| [Charon](https://github.com/AeneasVerif/charon) 与 [Aeneas](https://aeneasverif.github.io/projects/)、[hax](https://pereq.dev/hax/manual/faq/trust/) | 提取编译器信息，将 Rust 翻译到可证明的表示或现有证明助手 | 需要借用和泛型时优先做复用实验。比较翻译后保留了哪些断言、调用和错误路径 |
| [RefinedRust](https://plv.mpi-sws.org/refinedrust/)、[lean-miri](https://github.com/proofs-rs/lean-miri) | 用程序逻辑研究安全与不安全代码，或在 Lean 中研究 MIR 执行 | 为未来的引用和内存模型提供交叉检查。第一阶段排除裸指针 |
| [RustCompCert](https://arxiv.org/abs/2602.07455) | 面向顺序 Rust 子集，研究到汇编的行为保持和借用检查 | 若首要目标变成机器码保证，应单独比较已验证后端路线和逐次翻译验证 |

表中工具按公开资料比较。仓库包含 rustc、AnTT、小型 Lean 对照证明和 Anneal 实验，没有进行跨工具性能排名。

## 5. 用一个可证伪的实验选路线

给定三个 `u8` 数值，判断从 `start` 开始、长度为 `count` 的区间能否放在上界 `limit` 以内。允许空区间和刚好贴边。契约同时要求正常返回和答案准确，规格中的加法取数学自然数。

```text
∀ start, count, limit ∈ [0, 255],
  execute(start, count, limit) = returned(start + count ≤ limit)
```

[提取器](../experiments/fits/capture.rs)读取 `rustc_public` 返回的结构化 MIR，沿路径解释赋值、比较、分支和溢出断言，将函数体填入[固定的 AnTT 模板](../experiments/fits/model.antt.in)。四种实现使用同一份规格。每个配置使用新的缓存，正例由 `antt-core --kernel both` 复核具名定理。

| [Rust 实现](../experiments/fits/ranges.rs) | 开启溢出检查 | 关闭溢出检查 |
| --- | --- | --- |
| `fits` 先验证 `start <= limit`，再比较剩余空间 | 模型证明通过 | 模型证明通过 |
| `strict` 将第二个比较改成 `<` | 拒绝恰好填满的区间 | 同样出错 |
| `naive` 直接计算 `start + count <= limit` | 溢出时 panic | 回绕可能导致错误放行 |
| `postcheck` 加完后再检查 `start <= end` | 来不及检查就 panic | 模型证明通过 |

[实测记录](../experiments/fits/results.txt)中，八个模型有三个通过双内核复核，另外五个无法完成证明且另有 Rust 反例。额外的异或运算在两个配置中都被提取器拒绝。一般情况下证明失败也可能源自策略能力不足，不能据此断定程序错误。

最有辨别力的是 `postcheck(250, 10, 8)`。检查开启时 MIR 包含产生溢出位的加法和断言，因而 panic。关闭时结果回绕为 4，`250 <= 4` 为假，函数返回正确答案。若忽略断言或按源码复用旧证明，工具可能给出错误的通过结论。

[Rust 穷举程序](../experiments/fits/exhaustive.rs)使用 `u16` 加法作为参照。在两种配置下分别检查全部 16,777,216 组输入，`fits` 零偏差，`strict` 各错 32,896 组。关闭检查时 `naive` 错 5,592,320 组，`postcheck` 零偏差。开启时对后两者穷举所有不溢出的输入，并另外触发一次溢出。独立的 [Lean 对照](../experiments/fits/Reference.lean)用 `BitVec 8` 证明了手写的 `fits` 公式以及减法在分支内不会下溢。

**AnTT 实验的结论有限。** 已经跑通了实际 MIR 到 AnTT 证明项的路径。提取器直接拼出符号表达式，如果它调换了参数、删掉了路径或选错了函数，内核可能证明另一个命题。Lean 对照和穷举能发现部分错误，仍缺少翻译正确性定理。

## 6. 架构选择

| 候选 | 收益 | 主要成本与取舍 | 建议 |
| --- | --- | --- | --- |
| rustc 提取 + AnTT | 保持 Rust 语法，可直接写依赖类型契约并复核核心证明项。实验已验证调用链 | 需要建立 Rust 子集的执行语义和对应证明。上游不维护，需要固定版本和回归测试 | 保留为独立对照实验 |
| 复用 Anneal + Lean 4 | 已有 MIR 语义、配置记录与审核机制，减少新建可信组件 | 已验证一个标量函数。受目标平台、依赖范围和接口演化约束 | **首版验证后端** |
| Rust 子集翻译到 Rattle MIR | 有机会衔接 Rattle 的行为保持定理 | 两套 MIR 在算术、panic、布局、调用约定和内存规则上有差异。需先证明桥接，且机器模型受限 | 后端专题，等最小语义稳定后再做 |
| 修改 rustc 并自研类型论内核 | 能控制语言语法、诊断和证明实现 | 同时承担编译器分支、内核健全性与生态适配。当前瓶颈是语义对应 | 暂缓 |

### 首版验证路径

建议核对目标构建与 Anneal 的编译配置，对可表达的请求直接运行 `cargo-anneal verify`，保留其生成的命题、收据和假设。当前[复现实验](../experiments/anneal/README.md)只使用指定的独立编译。面向 Cargo 真实项目的方案见[接入调研](anneal.zh-CN.md)。

### 若进一步研究独立的 AnTT 后端

以下是第一版实验暴露出的工程义务。独立后端需要另行解决这些问题。

```text
Cargo 中选定的目标与构建配置
  └─ rustc 完成分析
       ├─ 类型化 MIR、布局、来源位置 ──→ 版本化的函数与控制流数据
       │                                │
       │       独立维护的 AnTT 契约 ────→ 执行语义 + 待证命题
       │                                │
       │       自动策略或手写证明 ──────→ 核心证明项 → 复核 → 结果和假设清单
       └─ 现有代码生成与链接 ──────────→ 可执行文件（首阶段证明范围之外）
```

1. **选择被证明的程序。** 设想的入口是 `cargo rustle verify`，目前尚未实现。通过 Cargo 调用固定版本的驱动，记录实际 rustc 调用和目标函数。实验采用 [`rustc_public`](https://rust-lang.github.io/rustc_public/getting-started.html)，其[所用版本](https://github.com/rust-lang/rust/blob/d453bdd8f092d099bc336f0bda4163f809ad18e0/compiler/rustc_public/src/lib.rs)仍依赖 nightly 编译器组件。只用 `--emit=mir` 文本辅助诊断。若实例 MIR 已丢失所需信息，再比较 Anneal 或 [drop 展开之后、优化之前的 MIR](https://rustc-dev-guide.rust-lang.org/mir/passes.html)。改变阶段要重新说明哪些转换需信任。
2. **固定规格与含义。** 第一版把契约放在独立文件，按完整函数标识、实参位置和签名校验绑定。运行时整数保留位宽，数学规格显式提升。前置条件限定输入，后置条件描述正常返回，另列是否允许 panic、是否要求终止。调用者要证明被调用函数的前提。为每个非平凡前提提供满足它的样例，避免因前提不可满足而让证明无意义。
3. **缩小受信翻译器。** 将基本块、局部变量、操作和每一条后继边编码成数据，在 AnTT 中定义执行器。对无环子集检查拓扑序，用路径长度上界解释执行。用尽步数、读到无效状态、出现未知指令一律不能通过。外部工具可生成更简单的符号表达式，但须额外证明它与原始控制流执行结果相同。
4. **检查准确的命题。** 固定被检查的函数数据 `P`、契约 `C`、语义版本和配置 `k`。独立重建目标定理并比较它的类型和依赖，避免拿同名的弱定理交差。策略或求解器可协助寻找证明，只有通过内核复核的证明项才能计入已证明范围。初期使用新缓存，只启用审核过的扩展。
5. **交付可复查的结果。** 保存源码与依赖摘要、rustc 提交、目标与布局、features 和 cfg、优化设置、溢出与 panic 策略、MIR 阶段和内容、契约及语义版本、内核版本、证明项和假设。区分通过、已复现的反例、未证明、不支持和工具错误。未经覆盖的函数必须列出，所选范围有遗漏就不能报告成功。

对于第一版确定性、无环、要求正常返回的函数，建议将检查拆成两条可组合的定理。`S` 是生成器提出的简化表达式，`run` 是直接对已捕获控制流的解释。

```text
∀ x, validInput(P, x)             → run(k, P, x) = eval(S, x)
∀ x, validInput(P, x) ∧ C.pre(x) → ∃ r, eval(S, x) = returned(r) ∧ C.post(x, r)
```

AnTT 实验只做了第二条。Anneal 实验利用上游的符号执行正确性定理，在所选 v1 函数上把这两步连了起来。第一条通过后，符号化时删掉溢出断言这样的错误应在证明中暴露。此时仍要信任 rustc 及 MIR 到数据 `P` 的捕获过程，并审查 `run` 的定义。若将来支持非确定性、外部调用或并发，需要改用对所有允许行为的约束。

## 7. 下一阶段的验收标准

| 顺序 | 可交付成果 | 如何验证 |
| --- | --- | --- |
| 1 | 核对 Cargo 构建与 Anneal 请求 | 同一函数改溢出检查、目标特性、构建脚本输出和依赖，分别报告哪些证明仍适用。无法对齐的构建单列 |
| 2 | 同一数学契约在不同语义档位下的证明 | 为 `fits` 开启溢出检查的 v2 捕获补证明。错误实现、错误规格、不可满足的前提和不支持的操作各有回归测试 |
| 3 | 跨 crate 调用和只读切片 | 先让两个小库的调用点与被调契约能核对。再验证读取两个字节的长度前提、字节序、错误路径和正常返回。缺少组合定理时保留假设 |
| 4 | 单独评审机器码路线 | 先对一个无调用的叶函数定义目标平台、ABI、返回值和失败行为，再比较逐产物验证、桥接 Rattle MIR 或已验证后端。结论必须明确覆盖到哪一层 |

如果继续研究 AnTT 后端，可以复现第 5 节八种结果，并故意交换真假分支、删除 `postcheck` 的可达溢出断言或反转减法操作数，确保等价证明能发现错误。这个实验可以独立推进。
