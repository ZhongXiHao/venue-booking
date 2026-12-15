# Lab 3 验证证据

填写约定沿用 [Lab 2 证据说明](../README.md)：命令输出保存原文，不保存任何密码。

| 子目录 | 内容 | 环境 | 状态 |
|---|---|---|---|
| `00-env/` | 集群、节点、资源、Lab 2 功能回归 | 集群同学的电脑，2026-12-10 | ✅ |
| `01-install/` | `kube-prometheus-stack` 安装结果与 values | 同上 | ✅ |
| `02-verify/` | Prometheus Targets 截图、可用指标清单 | 同上 | ✅ |
| `03-api-metrics/` | API 指标接入、抓取目标、负载预演，同时验证安装步骤可复现 | 后端同学的电脑，2026-12-12 | ✅ |
| [Dashboard 配置](../../../observability/dashboards/README.md) | 6 类、28 个面板及 45 条查询 | 后端同学的电脑，2026-12-13 | ✅ 45 条查询无报错，28 个面板都有数据 |
| `04-experiment-a/` | 实验 A：正常业务负载 | 后端同学的电脑，2026-12-13 | ✅ |
| `05-experiment-b/` | 实验 B：工作负载观测（副本、手动 Job、CronJob、DaemonSet） | 集群同学的电脑，2026-12-14 | ✅ |
| `06-experiment-c/` | 实验 C：C1 删除 API Pod，C2 数据库不可用；含 PVC 保留说明 | 后端同学的电脑，2026-12-13；集群同学复核 | ✅ |

[HANDOFF-monitoring-ready.md](HANDOFF-monitoring-ready.md) 是 2026-12-10 监控组件装好时的交接说明，当时 API 还没接入。API 的 ServiceMonitor 以 [k8s/monitoring/servicemonitor.yaml](../../../k8s/monitoring/servicemonitor.yaml) 为准。

## 03 API 指标接入

在另一台电脑的 `k8s-lab`（3 节点，Kubernetes v1.37.0，Docker 可用内存 8 GB）上，用仓库里的 `observability/values-kps.yaml` 重新安装，再部署 `venue-api:lab3` 和 ServiceMonitor。

| 文件 | 内容 | 结果 |
|---|---|---|
| `01-environment.txt` | 节点、Helm release、Pod、ServiceMonitor | 监控组件 7 个 Pod 全部 Running |
| `02-targets.txt` | Prometheus 抓取目标 | 21 个全部 up，其中 API 2 个，等于副本数 |
| `03-endpoint-sample.txt` | 指标端点的原始输出（节选） | 标签含 `uri`、`method`、`status`，没有预约人等信息 |
| `04-load-test.txt` | 负载脚本输出，21:13:48～21:18:49 | 201 与 409 各 407 次；两个 Pod 各处理 1863、1800 个请求 |
| `05-promql.txt` | 该次负载的 PromQL 结果 | 201、409 次数与脚本输出一致 |
| `06-not-exposed.txt` | 经前端访问指标端点 | 404，没有对集群外暴露 |

高峰期（2 分钟窗口）的数值：

| 指标 | 结果 |
|---|---|
| 请求速率 | 约 17.4 次/秒，两个 Pod 分别约 9.0 和 8.4 |
| P95 响应时间 | 约 27 ms |
| 每个 API Pod 的 CPU | 约 0.12～0.13 核（上限 0.5 核） |

Prometheus 中状态码 200 的合计是 2853，比脚本的 2849 多 4 次，因为它统计的是 Pod 启动以来的所有业务请求，包含负载之外的零星访问。

这次是预演，用来确认链路可用。报告中的实验 A 以 Dashboard 完成后的正式执行为准。

## 04 实验 A：正常业务负载

环境与第 03 项相同，另导入了本组 Dashboard。负载时间为 2026-12-13 19:38:49～19:43:50（北京时间）。

| 文件 | 内容 |
|---|---|
| `01-before.txt`、`03-after.txt` | 负载前后的工作负载状态 |
| `02-load-test.txt` | 负载脚本输出 |
| `04-promql.txt` | 请求速率、响应时间、CPU、内存等查询结果 |
| `05-dashboard.png` | Dashboard 截图，19:37:30～19:46:00 |

结果：201 和 409 各 410 次；两个 Pod 分别处理 1854 和 1836 个请求；高峰约 17.6 次/秒，P95 约 23 ms，没有 5xx。

## 05 实验 B：工作负载观测

环境：集群同学的 `k8s-lab`（3 节点）。时间：2026-12-14。详见 [05-experiment-b/README.md](05-experiment-b/README.md)。

| 观测项 | 结果 |
|---|---|
| API / database 副本 | PromQL 与 `kubectl get deploy,sts` 均为 2/2 与 1/1 |
| 手动 Job | `POST /api/reports` 创建 `report-4`，约 17s Complete；`kube_job_status_succeeded=1` |
| CronJob | 临时 `*/1 * * * *`，观察到 `report-cron-*` 成功；已恢复 `0 2 * * *` |
| DaemonSet | `node-check` desired/ready=3，等于 `count(kube_node_info)` |

## 06 实验 C：故障观测

| 文件 | 内容 |
|---|---|
| `01`～`08` | C1：删除一个 API Pod。含操作时间、每秒轮询的状态变化、事件、查询结果和截图 |
| `11`～`19` | C2：数据库缩容到 0 后恢复。另含 API 日志节选 |
| `20-sample-times-and-leftovers.txt` | Prometheus 首次采集到变化的时刻，以及故障遗留的预约 |

| 项目 | C1 删除 API Pod | C2 数据库不可用 |
|---|---|---|
| 故障注入 | 19:47:57 | 19:55:01 |
| API 最少可用副本 | 1 | 0 |
| 恢复操作 | 无，Deployment 自动补足 | 19:56:31 人工改回 1 个副本 |
| API 恢复 2 个可用副本 | 19:48:59 | 19:56:53 |
| 客户端失败次数 | 0 | 147（500 有 7 次，超时或连接失败 140 次） |
| Prometheus 记录的 500 | 0 | 22 次 |

- C2 中两边的失败次数不同：客户端 10 秒超时后，API 可能稍后才记为 500；Pod 从 Service 摘除后，请求没有到达 API，服务端不会有记录。
- 事件文件中 30 多分钟前的 `SandboxChanged`、`Unhealthy` 等记录来自实验前启动集群，与实验无关。
- 实验结束后所有工作负载恢复正常，遗留的 4 条预约已清理。
