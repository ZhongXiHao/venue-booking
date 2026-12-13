# 场地预约系统 · 面板查询索引

面板编号与 JSON 对应。除 6.6 的集群节点总数外，所有查询使用同一个单选变量 `$namespace`，默认 `venue-booking`。在 Prometheus 自身的查询页面运行时，先将 `$namespace` 替换为实际名称。Grafana 的命名空间选项来自 `label_values(kube_deployment_spec_replicas{deployment="api"}, namespace)`，这条变量查询使用 Grafana 的语法。

默认显示最近 15 分钟，每 15 秒刷新。1 分钟约有 4 个抓取点，用于跟踪 5 分钟负载的阶段变化。2 分钟约有 8 个点，用于稳定分位数、错误比例与资源曲线。Instant 卡片取右端点，Range 曲线逐点求值。计数器按序列先求 rate 再聚合，防止单副本重启干扰其他副本。未采集、没有请求或尚未执行任务会产生空值。实验观察值需在实际运行时核实。

## 01   请求量   /   API 流量与预约操作

### 1.1  业务请求速率

所有 API 副本合计，排除探针和 Prometheus 抓取。

**2 分钟** · Instant，取所选范围终点

**A**　`业务请求速率`

```promql
sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m]))
```

### 1.2  服务端错误率

HTTP 5xx 占有响应的业务请求比例。无流量时不计算。

**2 分钟** · Instant，取所选范围终点

**A**　`服务端错误率`

```promql
100 * (sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*",status=~"5.."}[2m])) or (0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])) > 0)
```

### 1.3  P95 响应时间

按桶合并各副本后估计第 95 百分位。

**2 分钟** · Instant，取所选范围终点

**A**　`P95 响应时间`

```promql
1000 * histogram_quantile(0.95, sum by (le)(rate(http_server_requests_seconds_bucket{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))
```

### 1.4  API 可用副本

颜色按项目默认双副本标注。扩缩容后以 5.1 的实际期望值为准。

**瞬时值** · Instant，取所选范围终点

**A**　`API 可用副本`

```promql
max(kube_deployment_status_replicas_available{namespace="$namespace",deployment="api"})
```

### 1.5  总请求速率与状态码

总曲线含下方各状态码。短窗口便于看出低负载、高峰与回落。

**1 分钟** · Range，逐点计算

**A**　`全部`

```promql
sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[1m]))
```

**B**　`HTTP {{status}}`

```promql
sum by (status)(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[1m]))
```

### 1.6  各 API Pod 请求速率

每个 Pod 独立计算。替换后新 Pod 使用新曲线，消失的旧序列不补零。

**1 分钟** · Range，逐点计算

**A**　`{{pod}}`

```promql
sum by (pod)(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[1m]))
```

### 1.7  各接口请求速率

按方法和路由模板分组。指标中的 uri 不含 /api 前缀。

**2 分钟** · Range，逐点计算

**A**　`{{method}} {{uri}}`

```promql
sum by (method, uri)(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m]))
```

### 1.8  预约操作速率

created 为提交成功，conflict 为时段重叠，cancelled 为取消成功。三个操作分别计数。

**2 分钟** · Range，逐点计算

**A**　`{{result}}`

```promql
sum by (result)(rate(venue_reservation_operations_total{namespace="$namespace",pod=~"api-.+"}[2m]))
```

## 02   错误   /   区分业务冲突与服务故障

### 2.1  HTTP 409、其他 4xx 与 5xx

负载脚本会主动制造 409。缺少某一状态码时仅在总请求序列存在的区间补零。

**2 分钟** · Range，逐点计算

**A**　`409`

```promql
(sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*",status=~"409"}[2m])) or (0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m]))))
```

**B**　`其他 4xx`

```promql
(sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*",status=~"4..",status!="409"}[2m])) or (0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m]))))
```

**C**　`5xx`

```promql
(sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*",status=~"5.."}[2m])) or (0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m]))))
```

### 2.2  服务端错误率与预约冲突率

红线分母为所有业务 HTTP 响应，橙线分母为创建成功与时段冲突之和。分母为零时留空。未到达 API 的失败请对照负载日志。

**2 分钟** · Range，逐点计算

**A**　`HTTP 5xx`

```promql
100 * (sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*",status=~"5.."}[2m])) or (0 * sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])) > 0)
```

**B**　`时段冲突`

```promql
100 * sum(rate(venue_reservation_operations_total{namespace="$namespace",pod=~"api-.+",result="conflict"}[2m])) / (sum(rate(venue_reservation_operations_total{namespace="$namespace",pod=~"api-.+",result=~"created|conflict"}[2m])) > 0)
```

## 03   响应时间   /   分布与副本差异

### 3.1  全服务延迟分布

先对每个桶求速率再按 le 合并。均值用总耗时速率除以请求速率。无请求时没有有效分位数。

**2 分钟** · Range，逐点计算

**A**　`P50`

```promql
1000 * histogram_quantile(0.5, sum by (le)(rate(http_server_requests_seconds_bucket{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))
```

**B**　`P95`

```promql
1000 * histogram_quantile(0.95, sum by (le)(rate(http_server_requests_seconds_bucket{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))
```

**C**　`P99`

```promql
1000 * histogram_quantile(0.99, sum by (le)(rate(http_server_requests_seconds_bucket{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))
```

**D**　`均值`

```promql
1000 * sum(rate(http_server_requests_seconds_sum{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])) / (sum(rate(http_server_requests_seconds_count{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])) > 0)
```

### 3.2  各 API Pod 的 P95

按 pod、le 聚合，观察负载迁移时不同副本的尾延迟。

**2 分钟** · Range，逐点计算

**A**　`{{pod}}`

```promql
1000 * histogram_quantile(0.95, sum by (pod, le)(rate(http_server_requests_seconds_bucket{namespace="$namespace",pod=~"api-.+",uri!~"/actuator.*"}[2m])))
```

## 04   资源使用   /   各 Pod

### 4.1  CPU 使用量

选定命名空间中的全部 Pod，按容器累加。短任务可能没有足够的采样点。0.1 核相当于 100 mCPU。

**2 分钟** · Range，逐点计算

**A**　`{{pod}}`

```promql
sum by (pod)(rate(container_cpu_usage_seconds_total{namespace="$namespace",pod!="",container!="",container!="POD"}[2m]))
```

### 4.2  内存工作集

按 Pod 累加工作集字节数并转为 MiB。过滤基础设施容器，保留有采样的临时压测与报告 Pod。

**瞬时值** · Range，逐点计算

**A**　`{{pod}}`

```promql
sum by (pod) (container_memory_working_set_bytes{namespace="$namespace",pod!="",container!="",container!="POD"}) / 1048576
```

## 05   工作负载状态   /   期望值与实际值

### 5.1  Deployment · API

api 的期望数与可用数。重合时用提示框查看两个值。

**瞬时值** · Range，逐点计算

**A**　`期望`

```promql
max(kube_deployment_spec_replicas{namespace="$namespace",deployment="api"})
```

**B**　`可用`

```promql
max(kube_deployment_status_replicas_available{namespace="$namespace",deployment="api"})
```

### 5.2  Deployment · 前端

frontend 的期望数与可用数。重合时用提示框查看两个值。

**瞬时值** · Range，逐点计算

**A**　`期望`

```promql
max(kube_deployment_spec_replicas{namespace="$namespace",deployment="frontend"})
```

**B**　`可用`

```promql
max(kube_deployment_status_replicas_available{namespace="$namespace",deployment="frontend"})
```

### 5.3  StatefulSet · 数据库

同时查看期望、就绪与可用。部分 kube-state-metrics 版本缺少 available 时仍展示 ready，二者分开标注。

**瞬时值** · Range，逐点计算

**A**　`期望`

```promql
max(kube_statefulset_replicas{namespace="$namespace",statefulset="database"})
```

**B**　`就绪`

```promql
max(kube_statefulset_status_replicas_ready{namespace="$namespace",statefulset="database"})
```

**C**　`可用`

```promql
max(kube_statefulset_status_replicas_available{namespace="$namespace",statefulset="database"})
```

### 5.4  各 Pod 的容器累计重启次数

同一 Pod 内各业务容器自启动以来的累计重启次数。删除 Pod 后的新副本使用不同名称，不能将 Pod 替换等同于容器重启。

**瞬时值** · Range，逐点计算

**A**　`{{pod}}`

```promql
sum by (pod) (kube_pod_container_status_restarts_total{namespace="$namespace"})
```

### 5.5  API Pod 就绪状态

1 表示就绪，0 表示尚未就绪。删除使旧序列结束，新 Pod 以新名称出现。采样可能错过短时状态。

**瞬时值** · Range，逐点计算

**A**　`{{pod}}`

```promql
max by (pod)(kube_pod_status_ready{namespace="$namespace",pod=~"api-.+",condition="true"})
```

### 5.6  API 抓取状态

1 表示本次抓取成功，0 表示抓取失败。被移出服务发现的 Pod 会缺失，不能等同于正常。

**瞬时值** · Range，逐点计算

**A**　`{{pod}}`

```promql
max by (pod)(up{namespace="$namespace",service="api",endpoint="http",pod=~"api-.+"})
```

## 06   后台任务   /   手动报告、定时报告与节点检查

### 6.1  活跃定时任务

report-cron 正在执行的 Job 数。

**瞬时值** · Instant，取所选范围终点

**A**　`活跃定时任务`

```promql
max(kube_cronjob_status_active{namespace="$namespace",cronjob="report-cron"})
```

### 6.2  上次调度 · 上海时间

秒转毫秒。尚未调度时可能没有序列。

**瞬时值** · Instant，取所选范围终点

**A**　`上次调度 · 上海时间`

```promql
1000 * max(kube_cronjob_status_last_schedule_time{namespace="$namespace",cronjob="report-cron"})
```

### 6.3  下次计划 · 上海时间

以控制器记录的调度计划为准。

**瞬时值** · Instant，取所选范围终点

**A**　`下次计划 · 上海时间`

```promql
1000 * max(kube_cronjob_next_schedule_time{namespace="$namespace",cronjob="report-cron"})
```

### 6.4  各报告 Job 的执行状态

完成或失败条件为 1 表示已经终止。运行中曲线为活跃 Pod 数。report-数字 为手动任务，report-cron-数字 为定时任务。无任务时留空。

**瞬时值** · Range，逐点计算

**A**　`完成 · {{job_name}}`

```promql
max by (job_name)(kube_job_complete{namespace="$namespace",job_name=~"report-(cron-)?[0-9]+",condition="true"})
```

**B**　`失败 · {{job_name}}`

```promql
max by (job_name)(kube_job_failed{namespace="$namespace",job_name=~"report-(cron-)?[0-9]+",condition="true"})
```

**C**　`运行中 · {{job_name}}`

```promql
max by (job_name)(kube_job_status_active{namespace="$namespace",job_name=~"report-(cron-)?[0-9]+"})
```

### 6.5  报告 Job 的 Pod 数与重试

只合计采样时仍存在的 Job。重试会产生失败 Pod，最终状态看左图。对象清理后数量可能下降。

**瞬时值** · Range，逐点计算

**A**　`成功 Pod`

```promql
sum(max by (job_name)(kube_job_status_succeeded{namespace="$namespace",job_name=~"report-(cron-)?[0-9]+"}))
```

**B**　`失败 Pod`

```promql
sum(max by (job_name)(kube_job_status_failed{namespace="$namespace",job_name=~"report-(cron-)?[0-9]+"}))
```

**C**　`活跃 Pod`

```promql
sum(max by (job_name)(kube_job_status_active{namespace="$namespace",job_name=~"report-(cron-)?[0-9]+"}))
```

### 6.6  DaemonSet · 节点检查与集群节点数

node-check 的期望和就绪数受 namespace 约束。节点为集群级资源，按节点名去重。非 Linux 节点或不可容忍的污点可能导致期望数少于节点总数。

**瞬时值** · Range，逐点计算

**A**　`期望`

```promql
max(kube_daemonset_status_desired_number_scheduled{namespace="$namespace",daemonset="node-check"})
```

**B**　`就绪`

```promql
max(kube_daemonset_status_number_ready{namespace="$namespace",daemonset="node-check"})
```

**C**　`集群节点`

```promql
count(count by (node) (kube_node_info))
```

### 6.7  最近手动 Job 启动时间

右端点仍保留的手动 Job 中，最近一次的实际启动时间。可在 6.4 对照任务名和终态。

**瞬时值** · Instant，取所选范围终点

**A**　`最近手动 Job 启动时间`

```promql
1000 * max(kube_job_status_start_time{namespace="$namespace",job_name=~"report-[0-9]+"})
```

### 6.8  最近定时 Job 启动时间

由 report-cron 创建的 Job 中，取仍保留的最近启动时间。可与 6.2 的调度时间核对。

**瞬时值** · Instant，取所选范围终点

**A**　`最近定时 Job 启动时间`

```promql
1000 * max(kube_job_status_start_time{namespace="$namespace",job_name=~"report-cron-[0-9]+"})
```
