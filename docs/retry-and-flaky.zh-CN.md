# qa-toolkit 偶发失败（Flaky）排查手册

大部分「偶发失败」不是产品有 bug，而是用例之间互相踩了状态：上一个用例往变量池里塞的 token 没清、Session 里的 cookie 被下一条用例继承、前置脚本写了一半就失败、异步接口这次返回快下次返回慢。产品代码一次没改，整批跑挂一片，单跑又全过——这类问题的根源是执行上下文不干净或等待策略不对，不是被测服务的行为差异。排查时先把「状态」和「等待」两类原因排除掉，再谈产品缺陷；否则很容易把用例自己的问题记到产品头上。

## 一、三层重试：用途不同，不要混用

看起来三套机制都在做「失败后再来一次」，语义完全不同。用错了比不用更糟：写操作被重复执行会造出脏数据，整条用例被轮询会跳过本该失败的断言。

- **断言级 retry**：在结构化断言规则里写 `retry: {max_attempts: 3, interval_ms: 200}`。只对幂等读取型断言生效——status / header / body / jq / time / schema / snapshot。失败时按间隔重发该用例的请求再断言。写在 POST/PUT/DELETE 等写操作用例上不会报错，但运行时只评估一次、不重发请求（避免重复提交）；真正会在生成期被拒绝的是 `script` / `variable` 这两类非幂等来源。
- **用例级 poll**：`poll: {expression, interval_ms, max_attempts, timeout_ms}`，整条用例按条件轮询，条件是受限 DSL 表达式。适合「等一个异步任务跑完」这类整体就绪判断。
- **用例级 / 手工重跑**：报告里的 Flaky 判定 + 人工重跑。它不修任何东西，只是把真正的偶发抖动标出来，让人再跑一次确认。

三者同时出现时，**poll 优先于断言 retry**：poll 已经接管了整条用例的节奏，断言仍会执行，但 retry 降级为「只在当前响应上评估一次」，不叠加重试预算（trace 里记 `retry_suppressed_by_poll`）。不要把 poll 当成「加强版 retry」，也不要给同一个用例既配 poll 又给每条断言配 retry。

| 层次 | 写法 | 适用场景 | 开销 | 风险 |
| --- | --- | --- | --- | --- |
| 断言级 retry | `retry: {max_attempts: 3, interval_ms: 200}` | 单个读取型断言偶发不满足，如列表刚写入还没查到 | 只重发该断言对应的请求，最小 | 写操作用例上等于白配（不会重发）；查询条件本身不稳定时会掩盖真实问题 |
| 用例级 poll | `poll: {expression, interval_ms, max_attempts, timeout_ms}` | 整条用例要等异步状态就绪，如任务从 RUNNING 变 DONE | 整条用例重复执行，含前置脚本，较大 | 条件表达式不幂等会重复造数；会掩盖本该立即失败的断言 |
| 重跑 / Flaky 判定 | 报告 Flaky 标记 + 手动重跑该用例 | 前两层都排除后仍偶发，怀疑环境抖动 | 人工成本最高 | 把真 bug 重跑成「偶发」而放过；必须留痕后再重跑 |

## 二、排查配方：按这个顺序走

1. **先确认状态隔离是否生效**。默认每个用例开始前把变量池重置为「环境 + 集合初始变量 + 本用例 iteration_vars」，`requests.Session` 按用例新建。单跑能过、整批跑就挂，九成在这里：用例依赖了上一个用例遗留的变量或 cookie。
2. **看 `carry_over` 是否误用**。需要跨用例传值时，用例显式写 `carry_over: ["token"]`。把它当默认继承用，等于把隔离关掉；还要检查有没有把中间变量一起带出去。
3. **看 `reuse_session` 是否乱开**。只有确实需要 cookie 链的用例才写 `reuse_session: true`。大多数用例不需要，开了就是把 Session 泄漏重新引回来。
4. **看断言 retry 是否用错写操作**。retry 只允许在 status / header / body / jq / time / schema / snapshot 这些读取型来源上声明；`script` / `variable` 会在生成期被拒绝。下单、删除、提交类用例上配了不报错，但不会重发请求，等于白配——先从这里查。
5. **看 poll 条件是否幂等**。poll 会重跑整条用例，条件表达式里不能包含写操作或副作用（发消息、扣库存）。确认 expression 只是读取状态。
6. **用请求级断言暴露真实调用链**。加 `assert_requests` 断言「本次用例确实发出了哪些请求」。像「下单前先查库存」这种因果链没成立时，结果断言照样会通过，但业务路径是错的。
7. **看 trace 四阶段**。打开 `*_trace.json`，按 setup → request → assertion → teardown 逐段看：setup 的变量池快照是否符合预期、request 实际发出的请求和响应摘要、assertion 每条断言的结果、teardown 清理是否报错。先定位卡在哪一段，再回到对应层。
8. **归档时按需留 trace**：`python -m qa_toolkit.cli bundle-report results.json --trace-policy all|failed|none`。排查期用 `all`，交付时 `failed` 只归档失败/重试用例的 trace，`none` 不留。
9. **先分清「偶发抖动」和「字段本来就每次都变」**。时间戳、随机 ID、traceId 这类动态字段如果拿录制响应做精确比对，每次回放都失败，看起来像 flaky，其实是断言口径错了。这类应该用 Step 3 的「回放噪声字段」显式声明（点号路径、支持 `*` 通配，CLI 用 `--noise-field`），比对时只要求字段存在、不比取值；它不会重发请求，也不属于任何一层重试。没命中的路径生成时会给告警，别把写错的路径当成已生效。注意这是刻意少断言，业务关键字段不能放进去。

## 三、最小配置示例

### 3.1 跨用例传值：`carry_over`（yaml）

```yaml
# 正确：只把确实要传给下一个用例的 token 带出去
- name: login
  steps:
    - request: {method: POST, path: /api/login}
      extract: {token: ".data.token"}
  carry_over: ["token"]

- name: list_items
  steps:
    - request:
        method: GET
        path: /api/items
        headers: {Authorization: "Bearer {{token}}"}
      assert:
        - {jq: ".data | length", op: ">", value: 0}
```

```yaml
# 错误 1：想传整包变量，等于关掉状态隔离（会被拒绝）
- name: login
  carry_over: "*"

# 错误 2：依赖前一个用例的 token，却没有显式声明
- name: list_items
  steps:
    - request:
        method: GET
        path: /api/items
        headers: {Authorization: "Bearer {{token}}"}   # 隔离后 token 不存在
```

### 3.2 断言 retry 与 poll（yaml）

```yaml
# 正确：只对读取型断言重试
- name: get_item
  steps:
    - request: {method: GET, path: "/api/items/{{item_id}}"}
      assert:
        - jq: ".data.status"
          op: eq
          value: "ready"
          retry: {max_attempts: 3, interval_ms: 200}

# 正确：整条用例等异步任务结束
- name: wait_job
  poll:
    expression: "response('/api/jobs/{{job_id}}').jq('.status') == 'DONE'"
    interval_ms: 500
    max_attempts: 20
    timeout_ms: 12000
```

```yaml
# 错误 1：写操作配 retry 不报错，但不会重发请求（等于白配）
- request: {method: POST, path: /api/orders}
  assert:
    - jq: ".data.id"
      op: exists
      retry: {max_attempts: 3, interval_ms: 200}

# 错误 2：poll 表达式带副作用，每轮都重复下单
- poll:
    expression: "create_order().status == 'paid'"
    interval_ms: 500
    max_attempts: 10
```

### 3.3 请求级断言与响应夹具（json + python）

生成时先准备夹具和认证态自愈配置：

```json
{
  "fixtures": {
    "users.json": {"users": [{"id": 1, "name": "alice"}]}
  },
  "auth_validate": "len(str(token)) > 0",
  "auth_retry": 1
}
```

用例里引用夹具、断言调用链：

```python
# 正确：stub 限定白名单路由，只覆盖读取请求
case = {
    "name": "list_users_with_fixture",
    "stub": {
        "fixture": "users.json",
        "routes": ["/api/users/*"]
    },
    "expected_response": {"fixture": "users.json"},
    "assert_requests": [
        {
            "method": "GET",
            "path_glob": "/api/items/*",
            "count_min": 1,
            "query": {"status": "on_sale"},
            "body_jq": ".data | length"
        }
    ]
}
```

```python
# 错误 1：没有路由白名单，所有请求都被夹具接管（会被拒绝）
case = {"stub": {"fixture": "users.json"}}

# 错误 2：把写接口也 stub 掉，用例和真实链路脱节
case = {
    "stub": {
        "fixture": "users.json",
        "routes": ["/api/orders/*"]
    }
}
```

`expected_response` 里写 `{"fixture": "users.json"}` 是引用响应基线，和 stub 是两回事：前者只做比对，后者才替换响应。stub 默认关闭，且只在请求命中白名单路由时才用夹具响应，避免误把真实服务屏蔽掉。注意 stub 不区分读写：只要 glob 命中就替换，别把写接口也放进白名单。

## 四、常见问题

**1. 单独跑能过、整批跑就挂？**
先看 `carry_over` / `reuse_session`：默认状态隔离下，用例拿不到前序用例的变量和 cookie。如果确实需要传值，改为显式 `carry_over: ["token"]`；如果确实需要 cookie 链，再开 `reuse_session: true`。都排除后去看 trace 的 setup 段，确认变量池快照是不是预期值。

**2. 加了 retry 还是失败？**
先确认断言类型。retry 只对 status / header / body / jq / time / schema / snapshot 生效，写操作用例上配了不重发、等于没配。其次确认失败是不是「确定性」的——接口一直返回 500，重试 3 次仍是 500，这不是抖动，去查服务端。另外别忘了 poll 优先：同用例配了 poll 时，断言里的 retry 不生效。

**3. stub 没生效？**
按顺序查：生成时有没有传 `fixtures`；用例有没有写 `stub`；`routes` 里的 glob 有没有匹配到实际请求路径（看 trace 的 request 段）；夹具名有没有写错。stub 不区分读写，只在命中白名单时才替换响应，其余请求照打真实服务。

**4. token 过期整批挂？**
在生成配置里加认证态自愈：`auth_validate: "len(str(token)) > 0"` 加 `auth_retry: 1`（表达式是受限 DSL，能读到变量池里的变量，不是响应状态码）。前置登录脚本执行后会先校验，失效自动重跑一次前置脚本。如果重跑后仍挂，看是登录接口本身失败，还是 `carry_over` 漏写导致后续用例拿到旧 token。

**5. `carry_over` 写了，下个用例还是读不到？**
只能列具体变量名，不支持通配符；传值的用例必须先把变量提取出来（如 `extract`）；接收方用 `{{token}}` 引用。另外注意隔离的基线是「环境 + 集合初始变量 + 本用例 iteration_vars」，如果集合初始变量里有同名项，本用例的 iteration_vars 会覆盖它。

**6. poll 和断言 retry 都写了，哪个生效？**
poll 优先。polling 已经接管整条用例的节奏，断言仍会执行但 retry 降级为一次评估（trace 里 `retry_suppressed_by_poll: true`）。想用断言级 retry 就去掉 poll，不要两套一起上。

**7. `assert_requests` 报 `count_min` 不满足，但响应是对的？**
这说明结果对了、调用链不对：可能命中了缓存、走了别的接口、或路径 glob 写窄了。对照 trace 的 request 段里实际发出的请求，修调用逻辑或 glob，而不是放宽 `count_min` 了事。

**8. trace 里看不出问题？**
排查期把归档策略设为 `python -m qa_toolkit.cli bundle-report results.json --trace-policy all`，保留全部用例的 trace，对比一次成功和一次失败的 setup / request 差异。定位到具体阶段后，再按上面第 4~7 步回到对应层。

## 五、明确不支持（以及本地怎么替代）

qa-toolkit 是本地 pip 安装的 Streamlit 接口测试工具箱，以下是明确不做的部分，别在排查时往这些方向找原因。

| 不做 | 原因 | 本地替代方案 |
| --- | --- | --- |
| 浏览器驱动 | 没有浏览器，也不做 UI 自动化 | 用接口自动化覆盖服务端行为；需要页面联调时用已有 Mock 服务脚本 |
| DOM 快照 / Time Travel | 接口场景没有 DOM 可回放 | `*_trace.json` 的 setup → request → assertion → teardown 四阶段结构化留痕 |
| 截图录像 | 纯接口应用没有画面可录 | trace + 失败附件 + 报告归档（按需 `--trace-policy failed`） |
| 组件测试 | 不属于工具箱范畴 | 由前端自己的单测/组件测试体系覆盖 |
| 云并行 | 本地优先是产品定位 | 本地串行 + 标签筛选 + 环境矩阵，足够覆盖当前规模 |
| MITM 拦截 | 代理 + 证书成本和风险都远超收益 | `assert_requests` 断言调用链，响应夹具/stub 覆盖边界态，独立 Mock 服务覆盖完整 mock 场景 |

换句话说：遇到 flaky，答案几乎总在变量池、Session、请求时序和调用链里，不在这张表里。
