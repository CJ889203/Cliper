---
name: "puml-generater"
description: "解析Python文件，提取所有导入的包及其调用的成员，随后为每个标准库/第三方包分别生成一份带有完整签名（参数、返回值）和中文说明的PlantUML .puml类图。用户自定义类/函数（源文件内部定义的 class / def）不会生成独立 puml。当用户要求生成puml类图、分析Python导入内容或基于Python代码创建PlantUML图表时触发执行。"
---

# PlantUML Class Diagram Generator

Analyze a Python source file and produce a set of PlantUML `.puml` class diagram files — one per imported package.

This includes **standard library and third-party packages only**.

## Exclusion list

**Skip** the following — do NOT generate `.puml` for them:
- `newclip` — user's own project modules (as import source packages)
- Any relative/local imports (`.xxx`, `..xxx`)
- **User-defined classes/functions declared inside the analyzed `.py` file itself** (e.g. `class MyClass`, `def my_func`) — only analyze *imported* packages, never the class/function definitions local to the source file.

To add more exclusions, append to this list.

## Output path

All `.puml` files MUST be generated to: `C:\Users\CaoJing\OneDrive\文档\puml`

If the directory does not exist, create it first.

## Manifest file

A manifest file `puml_manifest.json` MUST be maintained at `C:\Users\CaoJing\OneDrive\文档\puml\puml_manifest.json`.
It tracks the mapping from each analyzed `.py` source file to the list of `.puml` files it generated, along with its `mtime` at the time of last analysis.

**Format**:

```json
{
  "version": "1.0",
  "files": {
    "C:\\Users\\CaoJing\\Desktop\\newclip\\newclip\\1.py": {
      "mtime": "2026-07-29 23:55:31",
      "pumls": {
        "builtins.puml": ["str"],
        "builtins.str.puml": ["isdigit", "isalpha", "isalnum", "islower", "isupper", "encode"]
      }
    }
  }
}
```

**version 字段说明**：
- 当前版本 `"1.0"`，用于未来格式升级时区分新旧结构
- 读取 manifest 时若 `version` 字段缺失 → 视为 `"1.0"`（向后兼容），处理完成后写入时补上 `"version": "1.0"`

`pumls` 是一个字典：key 是 `.puml` 文件名，value 是该源文件在此 puml 中贡献的**成员名列表**（模块级函数名、类名、方法名等）。维护此粒度是为了在累积更新时精准判断某个成员的 note 来源，以及支持未来的成员级增减。

**Maintenance rules**:
1. On first run (manifest missing or empty `files` key), create it with `{"version": "1.0", "files": {}}`.
2. After each successful analysis of a `.py` file, update its entry in `files` with:
   - `mtime`: the source file's current `LastWriteTime`
   - `pumls`: a dict mapping each `.puml` filename to the list of member names contributed by this file
3. Entries for files that no longer exist should NOT be automatically deleted; they serve as history. Manual cleanup is allowed.

## Error handling

The following error scenarios MUST be handled explicitly:

| 场景 | 处理方式 |
|------|---------|
| 目标 `.py` 文件不存在或不可读 | 报错退出，提示用户检查路径 |
| 输出目录无写入权限 | 报错退出，提示无权限 |
| 输出目录不存在且创建失败 | 报错退出 |
| `import` 语句解析失败 | 跳过该 import，在输出中给出 warning；若失败比例超过总 import 数 50%，则整体报错退出，提示用户检查文件语法 |
| Step 2.5 静态源码解析找不到类源文件 | 回退到 `inspect.getmro()` 动态获取 |
| Step 2.5 `inspect.getmro()` 运行失败 | 回退到"常见继承关系参考"表；仍无匹配则省略 `extends` |
| manifest 文件被破坏（不是合法 JSON） | 备份为 `puml_manifest.json.bak`，创建新 manifest |

## Workflow

### Step 1: Read the target Python file

Use the `Read` tool to load the full content of the target `.py` file. Obtain its `mtime` via PowerShell:

```
(Get-Item "<absolute_path>").LastWriteTime.ToString("yyyy-MM-dd HH:mm:ss")
```

If the file does not exist or is unreadable, error out as per error handling table.

### Step 2: Identify all imports and used members

Scan the file for:
- **All imports**: `import os`, `import numpy`, `from typing import Callable, Any`, etc.
- **`from package import *`**: 通配符导入同样计入。处理方式：不枚举 `__all__`，而是按代码中**实际使用的名称**反向匹配——对源文件中每个未通过其他显式 import 引入的独立名称，用 Python 验证其是否属于该包的公开成员：
  ```python
  import <package>
  print("<name>" in dir(<package>))  # 或检查 __all__ 若存在
  ```
  若验证通过 → 计入该包的使用成员，note 中标注 `（来自 import *）`。
- Apply the exclusion list above to skip user-owned modules.
- **跳过文件内声明的用户自定义类/函数**：源文件内部 `class MyClass:` / `def my_func():` 一律不作为独立模块处理，不为其单独生成 .puml 文件。Step 2 仅收集 import 引入的外部包成员。
- 统计总 import 语句数和解析失败数。若任一 import 解析失败，跳过并输出 warning；全部 import 扫描结束后，若 `失败数 / 总数 > 50%` → **整体报错退出**（生成结果质量无保证，避免误导用户）。

For each imported package, list every member actually used in the code. 使用判定遵循以下规则：

#### 成员使用判定规则

以下情况**计入**使用：

- **显式调用/引用**: `foo.bar()`、`Foo()`、`module.CONSTANT`、`@decorator` — 直接通过 import 名调用的函数/类/常量/装饰器
- **类型注解中的类型引用**: `def f(x: Foo) -> Bar`、`var: SomeType = ...` — 参数类型、返回值类型、变量类型注解中出现的类型。在 note 中标注 `（类型引用）`
- **`getattr` 动态调用**: `getattr(obj, 'method_name')()` — 如果能从上下文推断出 method_name 是字面字符串常量，则计入。如 `getattr(obj, "run")` → `run` 计入。若 method_name 是变量无法静态推断 → 不计入，输出 warning
- **`import ... as ...` 别名**: `import numpy as np` 后调用 `np.array()` — 正确追溯到 `numpy.array`
- **`from ... import ...` 导入**: `from os.path import join` 后调用 `join()` — 正确追溯到 `os.path.join`

以下情况**不计入**使用：

- **字符串形式的延迟类型注解**: `def f(x: "Foo")` — 不计入（运行时才解析，无法可靠追踪）
- **`__dunder__` 方法的隐式触发**: `len(obj)` 内部调用了 `obj.__len__()` — 不计入（不算显式调用，见 Dunder 排除规则）
- **未通过 import 引入的隐式可用类型**: 如 `None`、`True`、`False` — 不计入（属于 builtins 常量，若显式使用会归入 builtins 分析）

**别名映射表**：在扫描 import 时建立 `{别名: 完全限定名}` 映射：
- `import numpy as np` → `{"np": "numpy"}`
- `from typing import Callable as Cb` → `{"Cb": "typing.Callable"}`
- 后续代码中遇到 `np.array()` → 查映射表 → 追溯到 `numpy.array`

#### 条件导入处理

对于 `try/except` 块中的条件导入，**分析所有分支**，不遗漏任一分支的包：

```python
try:
    import orjson as json        # → 计入 orjson
except ImportError:
    import json                  # → 计入 json
```

处理规则：
1. **所有分支都分析（含嵌套）**：解析 `try`、`except`、`else`、`finally` 中所有的 `import` 语句。对于嵌套条件导入（try 中嵌套 try、if 中嵌套 try 等），**递归扁平化处理**——将所有嵌套层级中的 import 语句收集到一个扁平的备选列表中，不区分嵌套深度。
   ```python
   try:
       try:
           import ujson as json       # → 计入 ujson
       except ImportError:
           import json                # → 计入 json
   except ImportError:
       import simplejson as json     # → 计入 simplejson
   ```
   上例三个分支的 import 全部计入，按相同别名去重规则处理（归结为 `ujson`，回退链: `json` → `simplejson`）。
2. **相同别名去重**：若多个分支 import 了同名别名（如上例中都用 `json` 作别名），后续代码中对该别名的使用只计入一次（归属于第一个分支的包），并在 note 中标注 `（条件导入，回退方案: <其他分支包名>）`
3. **不同别名分别计入**：若各分支 import 了不同别名，各自独立计入
4. **标记条件导入**：条件导入的成员在 note 中追加标记 `（条件导入）`，让读者知晓该成员可能来自不同包

**安全回退模式判断**（特性检测型条件导入）：

```python
if has_module("fast_json"):
    import fast_json as json     # → 计入 fast_json
else:
    import json                  # → 计入 json
```

此类 `if/else` 结构中不是基于 `ImportError` 而是基于功能检测的条件导入，与 `try/except ImportError` 同等处理：分析所有分支，相同别名去重。

- **内置函数补充** (ALWAYS — 无论文件是否有其他导入): 检查代码中实际使用的 Python 内置函数/方法：
  - **独立内置函数** (`print`, `sum`, `hasattr`, `min`, `max`, `len`, `enumerate`, `isinstance`, `round`, `int`, `str`, `float`, `range`, `zip`, `sorted`, `any`, `all`, `map`, `filter`, `bool`, `type`, `getattr` 等) → 统一生成到 `builtins.puml`
  - **内置类型方法** (`dict.get`, `dict.items`, `list.append`, `str.join`, `str.split`, `str.replace`, `str.strip` 等) → 按类型分别生成独立的 `builtins.<type>.puml` 图表，如 `builtins.dict.puml`、`builtins.list.puml`、`builtins.str.puml`。Class 名使用完整限定名 `builtins.<type>`（如 `builtins.dict`、`builtins.list`、`builtins.str`），stereotype 保持 `<<内置类型>>`，方法作为该类成员列出。遵循与其他包 puml 相同的累积更新规则。
  - **Dunder 方法排除规则**：`__dunder__` 方法（如 `__len__`、`__str__`、`__iter__`、`__getitem__`、`__contains__` 等）默认**不分析不生成**。仅当用户代码中**显式调用**了 dunder 方法（如 `obj.__len__()`）时才纳入类图。由协议隐式触发（如 `len(obj)`、`for x in obj`）不算显式调用。

**At the end of this step, you MUST know the complete list of target `.puml` filenames** that this `.py` file would generate (e.g., `["builtins.puml", "builtins.str.puml", "threading.puml"]`). This list is used in Step 2.1.

### Step 2.1: 增量检查（基于 manifest）

在开始 Step 2.5 和 Step 3 之前，先判断是否需要分析：

1. Read `C:\Users\CaoJing\OneDrive\文档\puml\puml_manifest.json`. If it does not exist or has an empty `files` key, create/initialize it and proceed (this is the first ever analysis).
2. Look up the current `.py` file path in the manifest's `files` dictionary.
3. **全跳过（mtime 未变）**: If the file entry exists AND the recorded `mtime` equals the current `mtime` from Step 1 → this file has not changed, directly output "无变化，跳过" and end the workflow for this file.
4. **成员级增量检查（mtime 已变但成员可能未变）**: If the file entry exists AND the recorded `mtime` differs from current `mtime`:
   - For each target `.puml` filename identified in Step 2, compare the old member list (from `manifest.files["<path>"].pumls["<puml_name>"]`) with the new member list from current analysis.
   - 成员对比是**无序**的（`["isdigit", "isalpha"]` 等于 `["isalpha", "isdigit"]`），使用排序后列表比对。
   - If a `.puml`'s members are **identical** (same members, no additions or removals):
     - **二次确认 — 用法是否变化**: 检查源文件中该包相关成员的实际调用代码是否与之前不同。判断依据：源文件的 import 语句是否改变（如 `from json import loads` → `import json` 后 `json.loads()`），或同一成员的调用参数/模式是否变化。若用法有变化 → 标记为 `changed`（成员列表不变但 note 需要更新）。
     - 若用法也无变化 → 标记为 `unchanged`, **skip rewriting** this `.puml` file.
   - If a `.puml`'s members have **changed** (additions, removals, or renames) → mark it as `changed`, proceed to Step 2.5 and Step 3 **for this `.puml` only**.
   - If **all** `.puml` files are `unchanged` → output "mtime 已变但成员无变化，所有 puml 文件均无需更新" and skip all `.puml` generation (still update mtime in manifest in Step 4, keeping existing `pumls` unchanged).
5. **新文件**: If the file entry does NOT exist in manifest → all `.puml` files are treated as `changed`, proceed to Step 2.5 and Step 3 for all of them.
6. Also proceed if manifest read/parse fails (use error handling fallback).

Note: The manifest-based check is per-source-file. Other `.puml` files that exist in the output directory but were generated by different `.py` files are irrelevant and should NOT influence the skip decision.

### Step 2.5: 检索每个类的父类

在生成 class 定义之前, 对**每一个**将要出现在类图中的类, 必须检索其父类继承关系。不允许跳过此步骤。

#### 检索策略（按优先级回退）

**策略 0 — 静态源码解析（首选，最安全）**:

不执行 `import`，直接读取类所在模块的源文件，解析 `class` 声明行提取父类名。此策略避免了代码执行带来的安全风险和依赖未安装导致的导入失败。

**标准库类**的查找方法：
1. 通过 PowerShell 获取 Python stdlib 路径：`python -c "import sys; print(sys.prefix)"`，拼接 `\Lib\`
2. 按包的导入路径拼接文件名，**区分包 vs 单文件模块**：
   - 先尝试包路径（`__init__.py`）：`logging` → `<prefix>\Lib\logging\__init__.py`，`json` → `<prefix>\Lib\json\__init__.py`
   - 若包路径不存在，回退到单文件模块路径（`.py`）：`os` → `<prefix>\Lib\os.py`，`sys` → `<prefix>\Lib\sys.py`，`re` → `<prefix>\Lib\re.py`
   - 子模块始终用 `.py`：`logging.handlers` → `<prefix>\Lib\logging\handlers.py`
3. 用 `Grep` 在该文件中搜索 `class <ClassName>` 找到定义行
4. 用 `Read` 读取该类定义行，提取括号中的父类名（如 `class Handler(Filterer):` → 父类名为 `Filterer`）
5. 父类名需转换回**完全限定名**（同包的父类要补全模块前缀，如 `Handler` 的父类 `Filterer` → `logging.Filterer`）

**第三方包**类的查找方法：
1. 通过 PowerShell 获取 site-packages 路径：`python -c "import site; print(site.getsitepackages()[0])"`
2. 按包的导入路径拼接文件名（同上）
3. 执行同上 3-5 步

**注意**：许多标准库类和第三方类是 C 扩展（无 `.py` 源文件）或位于 `.pyc` only 的包中。若找不到 `.py` 源文件 → 直接判定策略 0 失败，回退到策略 1。

若静态源码解析成功获取父类 → **直接使用**，不再执行策略 1。

若**找不到源文件**或**解析失败**（如 C 扩展模块、类定义使用了复杂的动态继承）→ 回退到策略 1。

**策略 1 — `inspect.getmro()` 动态获取（回退）**:

仅在策略 0 失败时使用。需先 `import` 目标模块，再通过 MRO 获取继承链。

```python
import inspect
cls = SomeClass
parents = [c.__name__ for c in cls.__mro__[1:]]  # 排除自身
```

**策略 2 — 常见继承关系参考表（回退）**:

若策略 1 因 import 失败或类不存在等异常执行失败，查找下表：

| 子类 | 父类 |
|------|------|
| `logging.Logger` | `logging.Filterer` |
| `logging.Filterer` | 无（直接继承 object） |
| `logging.Handler` | `logging.Filterer` |
| `logging.StreamHandler` | `logging.Handler` |
| `logging.FileHandler` | `logging.Handler` |
| `logging.handlers.RotatingFileHandler` | `logging.Handler` |
| `logging.Formatter` | 无（直接继承 object） |
| `threading.Thread` | 无（直接继承 object，不标注 extends） |
| `concurrent.futures.ThreadPoolExecutor` | `concurrent.futures.Executor` |
| `concurrent.futures.ProcessPoolExecutor` | `concurrent.futures.Executor` |
| `json.JSONDecodeError` | `builtins.ValueError` |
| `pathlib.PosixPath` | `pathlib.PurePosixPath` |
| `pathlib.WindowsPath` | `pathlib.PureWindowsPath` |

**策略 3 — 省略 extends（兜底）**:

若策略 1 失败且策略 2 的表中无匹配 → 省略 `extends` 语句，等价于直接继承 object。

若类直接继承 `object`（如 `threading.Lock`、`threading.Event`），则**不需要** `extends` 语句。

#### 用户自定义类（已跳过）

**用户自定义类（源文件内声明的 class / def）不生成独立 puml**，对应在 Step 2 中已被排除出成员列表。因此 Step 2.5 中无需再对文件内本地定义的类、本地函数做父类检索或类图生成。仅当类作为「import 导入的第三方包 / 标准库类」时才执行父类检索（策略 0→1→2→3 回退链）。

### Step 3: Generate `.puml` files to `C:\Users\CaoJing\OneDrive\文档\puml`（仅处理 Step 2.1 中标记为 `changed` 的 `.puml` 文件）

`unchanged` 的 `.puml` 文件不读取、不重写，直接跳过以节省 I/O。

对于每个 `changed` 的 `.puml` 文件：

**前置步骤 — 读取旧文件**: 若该 `.puml` 已存在于磁盘（非首次生成），必须先用 `Read` 读取当前内容，提取已有的成员列表和 note 文本，供累积更新（Step 3 第 6 条）做 merge 时使用。首次生成的 `.puml`（磁盘上不存在）跳过此步。

生成规则：
- Standard library packages with submodules: e.g., `concurrent.futures` → `concurrent.futures.puml`（NOT `futures.puml`）
- Third-party packages: e.g., `numpy` → `numpy.puml`, `numpy.linalg` → `numpy.linalg.puml`（NOT `linalg.puml`）
- Built-in types: `builtins.str.puml`, `builtins.dict.puml`
- Standalone built-in functions: keep as `builtins.puml`
- **Explicitly forbidden**: Never create a standalone `.puml` file for classes/functions declared locally in the analyzed source file (user-defined modules like `newclip.models.puml` are prohibited).

#### File content rules

Each `.puml` file must be a complete, renderable `@startuml ... @enduml` block.

**CRITICAL**: `@startuml` MUST include a chart title: `@startuml <name>`.
- For standard library/third-party packages: use the **full qualified import path**, e.g., `@startuml concurrent.futures`, `@startuml numpy.linalg`, `@startuml os`, `@startuml numpy`
- For built-in types: use `builtins.<type>`, e.g., `@startuml builtins.str`, `@startuml builtins.dict`
- For standalone built-in functions: `@startuml builtins`
- Never use bare `@startuml` without a title

**CRITICAL**: 在 `@startuml` 标题后，紧接一行 `skinparam groupInheritance 2`（将继承箭头分组绘制）。示例：
```
@startuml json
skinparam groupInheritance 2
class json.全局成员 <<模块>> {
```

1. **Module-level entry** (as a class stereotype `<<模块>>`):  
   List all top-level callables/constants imported from this package, with full signatures including parameter names, types, and return types.  
   类名为 **完全限定导入路径 + `.全局成员` 后缀**（避免与包名关键字冲突），如 `json.全局成员`、`logging.全局成员`、`edge_tts.全局成员`。<br>
   **必须使用 `{static}` 修饰符**（表示模块级函数无需实例化即可调用，PlantUML 渲染为带下划线的静态成员）。示例：`{static} getLogger(name: str | None) : Logger`。<br>
   **例外**：`<<内置类型>>`（如 `builtins.str`、`builtins.list`、`builtins.dict`）的类名不加 `.全局成员` 后缀，实例方法使用 `{method}`。

2. **Related classes** (if any):  
   For classes whose instances are returned or used by the package's members (e.g., `Lock` from `threading.Lock()`, `Logger` from `logging.getLogger()`), create a separate class definition with their own methods and fields, annotated with parameter/return types.
   
   **继承标注（强制执行）**：每个关联类的定义**必须**通过 Step 2.5 检索父类, 并在 class 声明中标注 `extends`。仅当父类为 `object` 时可省略。规则：
   - 父类名使用完全限定名（与子类同一包的父类也要写全限定名）
   - 若检索到的父类本身未在类图中定义, 仍需在 extends 中引用其完全限定名
   - 示例：
     - `class logging.StreamHandler extends logging.Handler {`
     - `class logging.handlers.RotatingFileHandler extends logging.Handler {`
     - `class json.JSONDecodeError extends ValueError {`
     - `class concurrent.futures.ThreadPoolExecutor extends concurrent.futures.Executor {`
     - `class threading.Lock {` — 直接继承 object, 无需 extends

2.5. **Notes 显示开关** (CRITICAL — 所有 puml 文件必须包含):  
   在所有 class 定义完成之后，插入预处理器条件编译开关：<br>
   - 插入 `!define HIDE_NOTES`（默认隐藏 notes，类图简洁；删除此行即可显示 notes）
   - 用 `!ifndef HIDE_NOTES` ... `!endif` **仅包裹** note 块（不要把关系箭头放进去）
   - 关系箭头**始终放在** `!endif` 之后，永不隐藏
   
   结构示例：
   ```
   class requests.Response {
     ...
   }
   class requests.RequestException {
   }
   !define HIDE_NOTES
   !ifndef HIDE_NOTES
     note right of requests.全局成员
       ...
     end note
     note right of requests.Response
       ...
     end note
   !endif
     requests.全局成员 ..> requests.Response
     requests.全局成员 ..> requests.Timeout
   @enduml
   ```

3. **Notes**:  
   每个成员必须有 `note` 块，按以下两级模式控制内容详略：

   #### 两级详略控制

   与 HIDE_NOTES 并列插入第二个预处理器开关 `!define NOTE_SIMPLE`（默认定义，简版模式）：

   ```plantuml
   !define HIDE_NOTES
   !define NOTE_SIMPLE
   ```

   **简版模式** (`NOTE_SIMPLE` 已定义，默认):
   - **语义自明的成员**：`Any`、`Optional`、`int`、`str`、`True`、`None` 等无需解释的类型/常量 → 仅一行 `功能: <一句话描述>`
   - **简单 getter/常量**：`__name__`、`DEBUG`、`MAX_VALUE` 等 → 一行功能描述
   - **其他成员**（函数、方法、复杂类）：完整 note（功能 + 参数 + 返回值 + 代码用法）

   **详版模式** (删除 `!define NOTE_SIMPLE`):
   - 所有成员一律输出完整 note：功能 + 参数 + 返回值 + 代码用法

   结构示例：
   ```
   !define HIDE_NOTES
   !define NOTE_SIMPLE
   !ifndef HIDE_NOTES
     note right of typing.全局成员
       Any: 任意类型占位符，禁用静态类型检查
       --
       Optional: 可选类型，等价于 Union[T, None]
       --
       get_type_hints: 解析类型的提示信息
       参数:
         obj: 目标对象
         ...
     end note
   !endif
   ```

   **判定语义自明的标准**：
   - 类型别名/占位符（`Any`、`Optional`、`Union`、`TypeVar`、`NoReturn` 等 typing 类型）
   - 内置类型转换（`str`、`int`、`float`、`bool`、`list`、`dict` 等）
   - 字面常量/标志位（`DEBUG`、`INFO`、`True`、`False`、`None`）
   - 单属性访问（`__name__`、`__version__`）

   **完整 note 格式**（非简版成员或详版模式）：
   - **功能**: What the member does
   - **参数**: Each parameter with type and meaning
   - **返回值**: Return type and meaning
   - **代码用法**: The actual usage in the analyzed file

   简版成员的 note 用 `--` 分隔（两个短横线），完整 note 成员之间用空行分隔，层次清晰。

4. **Relationships**:  
   Use arrows (`-->`, `..>`) to show dependencies between module-level functions and the classes they return or consume。**关系两端的类名必须使用完全限定名 + `.全局成员` 后缀**（模块端），如 `logging.全局成员 ..> logging.Logger`、`re.全局成员 ..> re.Pattern`，禁止使用短名如 `logging ..> Logger`。关联类名（非 `<<模块>>` 的类）不加后缀。

   **关系箭头合并** (CRITICAL): 当同一 `.puml` 中多个模块级函数产生/消费**同一个目标类**时，必须合并为一条箭头，避免类图过于密集：
   - 同源（同一个 `<<模块>>` 类）到同目标类的箭头 → 合并为一条
   - 合并后在箭头旁用 `note on link` 标注涉及的函数列表，格式：`涉及的成员: func1, func2, func3`
   - 示例：若 `os.path.全局成员` 中 `join()`、`abspath()`、`dirname()` 都返回 `str`，只画一条箭头：

   ```
   os.path.全局成员 ..> builtins.str
   note on link : 涉及的成员: join, abspath, dirname
   ```

   非 `<<模块>>` 的关联类之间的箭头（如 `logging.StreamHandler ..> logging.Handler`）不需要合并（其数量通常很少）。

   > **PlantUML 版本要求**: `note on link` 语法需要 PlantUML **v1.2021.8** 或更高版本。若渲染时 `note on link` 不生效，请升级 PlantUML 或改用独立 `note right of <class>` 逐箭头写说明。

5. **按用途分组** (CRITICAL):  
   当类的成员超过 4 个时, 必须按**功能用途**分组成段, 每组用分隔行 `-- 分组名 --` 隔开, 并附加分组标签说明。

   #### 分组规则来源

   分组规则定义在外部配置文件 `C:\Users\CaoJing\.trae-cn\skills\puml-generater\puml_groups.yaml` 中。每次执行 Step 3 时**必须先读取该配置文件**，按以下规则匹配分组：

   1. **package pattern 匹配**: 配置文件中每个条目有一个 `pattern` 字段（支持 `*` 通配符），用当前 `.puml` 对应的包名去匹配。如包名 `numpy.linalg` 可匹配 `numpy*`、`numpy.linalg` 等。
   2. **成员到分组的映射**: 匹配到条目后，遍历该条目的 `groups` 列表，检查每个 group 的 `members` 是否包含当前成员的**短名**（不含模块前缀的函数名/类名）。若包含 → 归入该分组。
   3. **多条匹配**: 若一个包名匹配多个 `pattern`（如 `numpy.linalg` 同时匹配 `numpy*` 和 `numpy.linalg`），**更具体的 pattern 优先**（字符数更长的优先，因为 `*` 通配符越少越具体）。同一成员在多个 group 中出现时，取第一个匹配。
   4. **未匹配成员**: 未被任何分组覆盖的成员归入 `-- 其他 --` 分组，放在最末尾。
   5. **配置文件缓存**: 若同一次会话中已读取过配置文件且未修改，不需要重复读取。

   配置文件格式参见 `puml_groups.yaml`，已预置常见包的分组规则：
   - `builtins` — 内置函数分组（I/O、类型转换、序列迭代、反射、数学、OOP、逻辑）
   - `typing` — 类型注解分组（泛型容器、特殊注解、迭代器、函数类型）
   - `pathlib` — 文件系统分组（构造、状态检查、文件操作、信息获取、路径变换）
   - `threading` — 并发分组（同步原语、工作线程、线程本地存储）
   - `concurrent.futures` — 并发分组（执行器、工具函数）
   - `numpy*` — 数值计算分组（数组构造、运算变换、数据类型、数学运算）
   - `onnxruntime*` — 推理引擎分组（模型加载、推理执行、模型信息）
   - `cv2*` — 视觉处理分组（视频帧、图像变换、颜色空间、编码、绘图）
   - `json` — 序列化/反序列化分组
   - `logging*` — 日志分组（日志器、处理器、格式化、级别控制）
   - `re` — 正则表达式分组（匹配对象、编译匹配、标志位）
   - `requests` — HTTP 请求分组（请求方法、响应异常、会话）

   分组之间用 `-- 分组名 --` 带标签分隔线隔开（如 `-- I/O 操作 --`）。PlantUML 会将此渲染为带标签的分隔线。**不要**使用 `{static} 分组名`（会被错误解析为静态成员）。对应 note 中每个成员的说明也按分组排列, 保持同一顺序。

   **Fallback 规则**：当配置文件中有匹配的 pattern 条目时，优先使用配置文件的分组；配置文件中没有匹配当前包的条目时，必须根据成员的实际语义自行归纳 2-4 个分组标签。绝不允许成员超过 4 个却不分组。若实在无法判断语义, 至少按 **方法 / 字段** 或 **静态 / 实例** 二分, 禁止成员堆砌。

6. **累积更新** (CRITICAL — 同一 .puml 被多次分析时):  
   当针对不同 `.py` 文件多次运行, 同一个包（如 `typing`）的 `.puml` 会重复命中。更新策略：

   - **成员累积**: 新文件分析出的成员 → 加到类定义中（已有则跳过）。之前其他文件分析出的成员 → 保留不删除。类图是多个分析文件的并集。
   - **note 累积**: 每个成员的代码用法**只保留一条最有代表性的示例**, 不同来源的同类用法不重复添加。只有当新的代码用法与已有用法有**显著差异**（如不同参数组合、不同调用模式、不同使用场景）时才追加, 格式为 `--\n  代码用法 (<模块名>):\n    <具体代码>`。同类用法（如多次 `d.get("xxx", default)`）只保留第一条即可。
   - **示例**: `re.puml` 中 `Pattern` 类的 note 记录 `finditer()` 和 `split()` 两种不同用法, 而非每种用法重复记录多个来源。
   - **分组**: 累积后成员数超过 4 → 按用途分组重组。

7. **Diff 摘要输出** (CRITICAL):  
   每个 `changed` 的 `.puml` 写入完成后，比较新旧内容统计变化，输出简要 diff 摘要给用户。格式如下：

   ```
   [os.path.puml] +3 成员, ~1 note, +2 关系
     新增成员: join, split, realpath
     更新 note: abspath（追加路径规范化用法）
     新增关系: os.path.全局成员 ..> builtins.str（涉及 join, realpath）
   ```

   统计项：
   - **+N 成员**: 新分析中增加、旧 puml 中不存在的成员
   - **~N note**: 成员已存在，但本次新增了有显著差异的代码用法
   - **+N 关系**: 新分析中增加的模块→关联类的箭头（去重合并后计数）
   - 若无任何变化 → 输出 `[xxx.puml] 无变化`

   此摘要**不写入 puml 文件**，仅作为用户提示输出到对话中。

### Step 4: Update manifest

After all `.puml` files have been written, update `puml_manifest.json`:

1. Read the current manifest.
2. Set or update `files["<absolute_path_of_source_py>"]`:
   - `mtime`: the current `mtime` obtained in Step 1
   - `pumls`: the list of `.puml` filenames that were generated or updated by this run
3. Write the updated manifest back to disk.

## Member documentation format

For each member in the diagram, include ALL of the following:

- **Module-level functions** (in `<<模块>>` stereotype classes): use `{static}`:
```
{static} member_name(param1: Type, param2: Type = default) : ReturnType
```
- **Instance methods** (in regular classes or `<<内置类型>>`): use `{method}`:
```
{method} member_name(param1: Type, param2: Type = default) : ReturnType
```

With a note containing:
- **功能**: What the member does
- **参数**: Each parameter with type and meaning
- **返回值**: Return type and meaning
- **代码用法**: The actual usage in the analyzed file

## Class naming rule

- Module-level entry (`<<模块>>`): class name = 完全限定导入路径 + `.全局成员` 后缀（如 `json.全局成员`、`concurrent.futures.全局成员`、`edge_tts.全局成员`）
- Non-builtins related classes: class name = full qualified import path（如 `concurrent.futures.ThreadPoolExecutor`、`json.JSONDecodeError`），**不加 `.全局成员` 后缀**
- Built-in types: class name = `builtins.<type>`（如 `builtins.str`），stereotype 保持 `<<内置类型>>`，**不加 `.全局成员` 后缀**
- Standalone builtins: class name = `builtins.全局成员`，stereotype 保持 `<<模块>>`

## Example

For a `logging` import using `getLogger`:

```plantuml
@startuml logging
skinparam groupInheritance 2
class logging.全局成员 <<模块>> {
  {static} getLogger(name: str | None) : Logger
  {static} basicConfig(**kwargs) : None
}
class logging.Logger extends logging.Filterer {
}
class logging.StreamHandler extends logging.Handler {
}
!define HIDE_NOTES
!define NOTE_SIMPLE
!ifndef HIDE_NOTES
  note right of logging.全局成员
    getLogger: 获取或创建指定名称的 Logger 实例
    参数:
      name: 日志器名称, 通常传 __name__
    返回值: Logger 对象
    代码用法:
      logger = logging.getLogger(__name__)
    --
    basicConfig: 配置日志系统的基础设置
    参数:
      level: 日志级别
      format: 日志格式字符串
    代码用法:
      logging.basicConfig(level=logging.INFO)
  end note
  note right of logging.Logger
    功能: 日志记录器, 用于输出分级日志消息
    代码用法:
      logger.info("处理完成")
  end note
  note right of logging.StreamHandler
    功能: 控制台日志输出处理器
  end note
!endif

  logging.全局成员 ..> logging.Logger
  note on link : 涉及的成员: getLogger, basicConfig
@enduml
```

## Language rule

- Class diagrams: use English for identifiers and types
- Notes and descriptions: use Chinese
